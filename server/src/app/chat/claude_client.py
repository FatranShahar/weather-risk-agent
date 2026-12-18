"""Claude Messages API tool loop.

Every request carries the tools and output_config.format = AgentAnswer JSON schema, so the model calls tools
in intermediate rounds and its final text is schema-constrained JSON. (claude-sonnet-5-5 rejects forced
tool_choice "any", so there is no submit_answer tool; see DECISIONS.md.) Pydantic validates the final answer
again; one corrective retry, then UpstreamError (502).
"""

import json
import logging
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

import anthropic
from pydantic import ValidationError

from app.chat.client import UpstreamError
from app.db import connect, fetch_hubs
from app.models import AgentAnswer, AgentResult, ChatMessage, ToolCall
from app.tools import registry

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (Path(__file__).parent / "system_prompt.md").read_text(encoding="utf-8")
REPEAT_NOTE = "Already called with these arguments; result unchanged. Use it to answer."
OUTPUT_FORMAT = {"format": {"type": "json_schema", "schema": AgentAnswer.model_json_schema()}}


def system_prompt(today: date, conn: sqlite3.Connection) -> str:
    """Fills {today}, {last_year} and {hubs} (generated from the hubs table, so the list never drifts from the data)."""
    hubs = "\n".join(f"- {h['hub_id']}: {h['city']}, {h['state']} ({h['region']})" for h in fetch_hubs(conn))
    return (SYSTEM_PROMPT.replace("{today}", today.isoformat()).replace("{last_year}", str(today.year - 1))
            .replace("{hubs}", hubs))


class ClaudeClient:
    def __init__(self, client: anthropic.Anthropic, db_path: Path, model: str, max_tokens: int,
                 max_tool_rounds: int) -> None:
        self.client, self.db_path, self.model = client, db_path, model
        self.max_tokens, self.max_tool_rounds = max_tokens, max_tool_rounds

    def answer(self, messages: list[ChatMessage]) -> AgentResult:
        conn = connect(self.db_path)
        try:
            return self._loop(conn, [m.model_dump() for m in messages])
        finally:
            conn.close()

    def _loop(self, conn: sqlite3.Connection, convo: list[dict[str, Any]]) -> AgentResult:
        trace: list[ToolCall] = []
        try:
            return self._rounds(conn, convo, trace)
        except UpstreamError as e:
            e.trace = list(trace)  # keep the calls made so far for diagnosis
            raise

    def _rounds(self, conn: sqlite3.Connection, convo: list[dict[str, Any]], trace: list[ToolCall]) -> AgentResult:
        system, tools = system_prompt(date.today(), conn), registry.definitions()
        force_answer = False  # set once the loop guard catches a repeat: later requests allow no tool calls
        tool_rounds, retried = 0, False
        while True:
            response = self._create(system, tools, convo, force_answer)
            convo.append({"role": "assistant", "content": response.content})  # echoed back unchanged
            if response.stop_reason == "tool_use":
                tool_rounds += 1
                if tool_rounds > self.max_tool_rounds:
                    raise UpstreamError(f"Agent exceeded {self.max_tool_rounds} tool rounds without answering.")
                before = len(trace)
                convo.append({"role": "user", "content": _run_tools(response.content, conn, trace, tool_rounds)})
                if not force_answer and any(c.repeat for c in trace[before:]):
                    force_answer = True
                    log.warning("repeated tool call; next request uses tool_choice none to force the final answer")
                continue
            if response.stop_reason == "refusal":
                raise UpstreamError("The model declined to answer this request.")
            try:
                answer = _parse(response)
            except ValueError as e:
                if retried:
                    raise UpstreamError(f"Model returned an invalid answer after one retry: {e}") from e
                retried = True
                log.warning("invalid final answer, retrying once: %s", e)
                convo.append({"role": "user", "content": f"Your final answer was invalid ({e}). "
                                                         "Reply again with only the final answer JSON."})
                continue
            # tools_used is recorded from the calls actually made, not taken from the model
            tools_used = list(dict.fromkeys(c.name for c in trace))
            return AgentResult(answer=answer.model_copy(update={"tools_used": tools_used}), trace=trace)

    def _create(self, system: str, tools: list[dict[str, Any]], convo: list[dict[str, Any]], force_answer: bool) -> Any:
        # tools stay in the request (the history holds tool_use blocks); tool_choice none forbids new calls.
        # Live-checked: claude-sonnet-5-5 accepts tool_choice none with output_config.format (it rejects any/tool).
        extra: dict[str, Any] = {"tool_choice": {"type": "none"}} if force_answer else {}
        try:
            return self.client.messages.create(
                model=self.model, max_tokens=self.max_tokens, system=system, tools=tools,
                output_config=OUTPUT_FORMAT, messages=convo, **extra,
            )
        except anthropic.APIStatusError as e:
            raise UpstreamError(f"Anthropic API error {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise UpstreamError("Could not reach the Anthropic API.") from e


def _run_tools(content: list[Any], conn: sqlite3.Connection, trace: list[ToolCall], round_: int) -> list[dict[str, Any]]:
    """One tool_result per tool_use, all in one user message; failures go back with is_error.

    Loop guard: a call with the same name and identical args as an earlier call in this request is not re-executed;
    the earlier result goes back unchanged, preceded by REPEAT_NOTE (the model sometimes re-calls in a loop)."""
    results = []
    text = "".join(b.text for b in content if b.type == "text")
    for block in content:
        if block.type == "tool_use":
            earlier = next((c for c in trace if not c.repeat and c.name == block.name and _key(c.input) == _key(block.input)), None)
            if earlier is not None:
                output, is_error = earlier.output, earlier.is_error
                result_content: str | list[dict[str, str]] = [{"type": "text", "text": REPEAT_NOTE},
                                                               {"type": "text", "text": output}]
            else:
                output, is_error = registry.call(block.name, block.input, conn)
                result_content = output
            trace.append(ToolCall(name=block.name, input=block.input, output=output, is_error=is_error,
                                  round=round_, model_text=text, repeat=earlier is not None))
            log.info("tool %s(%s) -> %s bytes%s%s", block.name, block.input, len(output),
                     " ERROR" if is_error else "", " (repeat, not re-executed)" if earlier else "")
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": result_content,
                            "is_error": is_error})
    return results


def _key(args: dict[str, Any]) -> str:
    return json.dumps(args, sort_keys=True, separators=(",", ":"))


def _parse(response: Any) -> AgentAnswer:
    if response.stop_reason == "max_tokens":
        raise ValueError("answer was cut off at max_tokens")
    text = "".join(b.text for b in response.content if b.type == "text")
    if not text.strip():
        raise ValueError("no final answer text")
    try:
        return AgentAnswer.model_validate_json(text)
    except ValidationError as e:
        raise ValueError(f"schema validation failed: {e.error_count()} error(s): {e.errors()[0]['msg']}") from e
