"""ClaudeClient tool loop with a fake Anthropic client (no network)."""

import copy
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.chat.claude_client import OUTPUT_FORMAT, ClaudeClient
from app.chat.client import UpstreamError
from app.models import AgentAnswer, AgentResult, ChatMessage

VALID = AgentAnswer(answer="MSP is most exposed.", question_type="rank", hubs_referenced=["MSP"],
                    tools_used=["made_up"], assumptions=[], caveats=[]).model_dump_json()


def text(s: str, stop: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=s)])


def tool_use(name: str, args: dict[str, Any], id_: str = "tu_1") -> SimpleNamespace:
    return SimpleNamespace(stop_reason="tool_use",
                           content=[SimpleNamespace(type="tool_use", id=id_, name=name, input=args)])


class FakeAnthropic:
    def __init__(self, responses: list[SimpleNamespace]) -> None:
        self.responses, self.requests = list(responses), []
        self.messages = self

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.requests.append(copy.deepcopy(kwargs))
        return self.responses.pop(0)


def run(db_path: Path, responses: list[SimpleNamespace]) -> tuple[FakeAnthropic, Any]:
    fake = FakeAnthropic(responses)
    client = ClaudeClient(fake, db_path, "claude-sonnet-5-5", 2048, max_tool_rounds=3)  # type: ignore[arg-type]
    try:
        result = client.answer([ChatMessage(role="user", content="Which Midwest hubs are most exposed to winter?")])
        assert isinstance(result, AgentResult)
        return fake, result.answer
    except UpstreamError as e:
        return fake, e


def test_tool_round_then_valid_answer(db_path: Path) -> None:
    fake, answer = run(db_path, [tool_use("rank_hubs", {"region": "Midwest", "hazard": "winter"}), text(VALID)])
    assert isinstance(answer, AgentAnswer)
    assert answer.tools_used == ["rank_hubs"]  # recorded from real calls, not the model's "made_up"
    first, second = fake.requests
    assert first["output_config"] == OUTPUT_FORMAT and "tool_choice" not in first
    assert {t["name"] for t in first["tools"]} == {"list_hubs", "rank_hubs", "compare_hubs", "get_hub_risk", "get_weather_stat", "get_active_alerts"}
    results = second["messages"][-1]["content"]
    assert second["messages"][-1]["role"] == "user" and len(results) == 1
    assert results[0]["tool_use_id"] == "tu_1" and results[0]["is_error"] is False
    assert json.loads(results[0]["content"])["ranked_by"] == "winter"


def test_invalid_answer_retried_once_then_502(db_path: Path) -> None:
    fake, err = run(db_path, [text('{"answer": "x"}'), text("not json")])
    assert isinstance(err, UpstreamError) and "after one retry" in str(err)
    assert len(fake.requests) == 2
    assert "invalid" in fake.requests[1]["messages"][-1]["content"]


def test_invalid_answer_then_valid_on_retry(db_path: Path) -> None:
    fake, answer = run(db_path, [text("{}"), text(VALID)])
    assert isinstance(answer, AgentAnswer) and len(fake.requests) == 2


def test_truncated_answer_counts_as_invalid(db_path: Path) -> None:
    _, err = run(db_path, [text(VALID[:20], stop="max_tokens"), text(VALID[:20], stop="max_tokens")])
    assert isinstance(err, UpstreamError) and "max_tokens" in str(err)


def test_tool_error_passed_back_with_is_error(db_path: Path) -> None:
    fake, answer = run(db_path, [tool_use("get_hub_risk", {"hub_id": "Boise"}), text(VALID)])
    assert isinstance(answer, AgentAnswer)
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True and json.loads(result["content"])["error"] == "unknown_hub"


def test_tool_round_cap_gives_502(db_path: Path) -> None:
    _, err = run(db_path, [tool_use("list_hubs", {}, f"tu_{i}") for i in range(4)])
    assert isinstance(err, UpstreamError) and "tool rounds" in str(err)
    # the calls made before the failure travel with the error, numbered by round
    assert [(c.name, c.round) for c in err.trace] == [("list_hubs", 1), ("list_hubs", 2), ("list_hubs", 3)]


def test_trace_records_model_text_of_the_round(db_path: Path) -> None:
    response = tool_use("list_hubs", {})
    response.content.insert(0, SimpleNamespace(type="text", text="Let me look up the hubs."))
    fake = FakeAnthropic([response, text(VALID)])
    client = ClaudeClient(fake, db_path, "claude-sonnet-5-5", 2048, max_tool_rounds=3)  # type: ignore[arg-type]
    (call,) = client.answer([ChatMessage(role="user", content="List hubs")]).trace
    assert call.model_text == "Let me look up the hubs." and call.round == 1


def test_refusal_gives_502(db_path: Path) -> None:
    _, err = run(db_path, [SimpleNamespace(stop_reason="refusal", content=[])])
    assert isinstance(err, UpstreamError)


@pytest.mark.parametrize("today, year", [("2026-12-18", "2025"), ("2027-01-02", "2026")])
def test_system_prompt_injects_dates(today: str, year: str, conn: Any) -> None:
    from datetime import date

    from app.chat.claude_client import system_prompt
    p = system_prompt(date.fromisoformat(today), conn)
    assert f"Today is {today}" in p and f"calendar year, {year}" in p and "{" not in p.split("## Final")[0]


def test_system_prompt_lists_hubs_from_db(conn: Any) -> None:
    from datetime import date

    from app.chat.claude_client import system_prompt
    p = system_prompt(date(2026, 12, 18), conn)
    n_hubs = conn.execute("SELECT COUNT(*) FROM hubs").fetchone()[0]
    assert "- DEN: Denver, CO (West)" in p and "- DAL: Dallas, TX (South)" in p
    assert sum(line.startswith("- ") and ": " in line and line.endswith(")") for line in p.splitlines()) >= n_hubs


def test_repeat_forces_final_answer_with_tool_choice_none(db_path: Path) -> None:
    args = {"hub_id": "DAL"}
    fake, answer = run(db_path, [tool_use("get_hub_risk", args, "tu_1"), tool_use("get_hub_risk", args, "tu_2"),
                                 text(VALID)])
    assert isinstance(answer, AgentAnswer)
    assert ["tool_choice" in r for r in fake.requests] == [False, False, True]
    forced = fake.requests[2]
    assert forced["tool_choice"] == {"type": "none"}
    assert forced["output_config"] == OUTPUT_FORMAT and forced["tools"]  # schema stays on; tools stay for the history


def test_no_forcing_without_a_repeat(db_path: Path) -> None:
    fake, answer = run(db_path, [tool_use("get_hub_risk", {"hub_id": "DAL"}, "tu_1"),
                                 tool_use("get_hub_risk", {"hub_id": "MIA"}, "tu_2"), text(VALID)])
    assert isinstance(answer, AgentAnswer) and not any("tool_choice" in r for r in fake.requests)


def test_trace_records_calls_and_outputs(db_path: Path) -> None:
    fake = FakeAnthropic([tool_use("get_hub_risk", {"hub_id": "Boise"}), text(VALID)])
    client = ClaudeClient(fake, db_path, "claude-sonnet-5-5", 2048, max_tool_rounds=3)  # type: ignore[arg-type]
    result = client.answer([ChatMessage(role="user", content="Boise?")])
    (call,) = result.trace
    assert (call.name, call.input, call.is_error) == ("get_hub_risk", {"hub_id": "Boise"}, True)
    assert call.output == fake.requests[1]["messages"][-1]["content"][0]["content"]  # exactly what the model saw


def test_loop_guard_returns_earlier_result_without_re_executing(db_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.chat import claude_client
    from app.tools import registry

    executed: list[str] = []
    real_call = registry.call

    def counting_call(name: str, raw: dict[str, Any], conn: Any) -> tuple[str, bool]:
        executed.append(name)
        return real_call(name, raw, conn)

    monkeypatch.setattr(claude_client.registry, "call", counting_call)
    args = {"region": "Midwest", "hazard": "winter"}
    same_args_reordered = {"hazard": "winter", "region": "Midwest"}
    fake = FakeAnthropic([tool_use("rank_hubs", args, "tu_1"), tool_use("rank_hubs", same_args_reordered, "tu_2"),
                          tool_use("rank_hubs", {"region": "South"}, "tu_3"), text(VALID)])
    client = ClaudeClient(fake, db_path, "claude-sonnet-5-5", 2048, max_tool_rounds=6)  # type: ignore[arg-type]
    result = client.answer([ChatMessage(role="user", content="Which Midwest hubs are most exposed to winter?")])

    assert executed == ["rank_hubs", "rank_hubs"]  # the repeat was not re-executed; different args were
    assert [c.repeat for c in result.trace] == [False, True, False]
    assert result.trace[1].output == result.trace[0].output
    repeat_result = fake.requests[2]["messages"][-1]["content"][0]
    assert repeat_result["tool_use_id"] == "tu_2" and repeat_result["is_error"] is False
    assert repeat_result["content"][0]["text"] == claude_client.REPEAT_NOTE
    assert repeat_result["content"][1]["text"] == result.trace[0].output


def test_loop_guard_repeats_errors_too(db_path: Path) -> None:
    fake = FakeAnthropic([tool_use("get_hub_risk", {"hub_id": "Boise"}, "tu_1"),
                          tool_use("get_hub_risk", {"hub_id": "Boise"}, "tu_2"), text(VALID)])
    client = ClaudeClient(fake, db_path, "claude-sonnet-5-5", 2048, max_tool_rounds=6)  # type: ignore[arg-type]
    trace = client.answer([ChatMessage(role="user", content="Risk for the Boise hub?")]).trace
    assert [(c.is_error, c.repeat) for c in trace] == [(True, False), (True, True)]


def test_round_cap_still_applies_to_repeats(db_path: Path) -> None:
    _, err = run(db_path, [tool_use("list_hubs", {}, f"tu_{i}") for i in range(4)])  # cap 3 in run()
    assert isinstance(err, UpstreamError) and [c.repeat for c in err.trace] == [False, True, True]
