"""Agent evals: run evals/cases.yaml against the mock or the live client and check answers + tool traces.

    uv run --project server python evals/run_evals.py [--mode mock|live]

Prints a pass/fail table per case and check, writes evals/results/<mode>_<timestamp>.json, exits 1 on failure.
"""

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from app import config
from app.chat.client import ChatClient, UpstreamError
from app.models import AgentResult, ChatMessage, ToolCall

EVALS_DIR = Path(__file__).resolve().parent
DECIMAL = re.compile(r"(?<![\w.])\d+\.\d+(?![\d.])")
NUMBER = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")


def make_client(mode: str) -> ChatClient:
    if mode == "mock":
        from app.chat.mock_client import MockClient
        return MockClient(config.DB_PATH)
    if not config.HAS_ANTHROPIC_KEY:
        sys.exit("--mode live needs ANTHROPIC_API_KEY (env or .env)")
    import anthropic

    from app.chat.claude_client import ClaudeClient
    return ClaudeClient(anthropic.Anthropic(), config.DB_PATH, config.CLAUDE_MODEL, config.CLAUDE_MAX_TOKENS,
                        config.CLAUDE_MAX_TOOL_ROUNDS)


# --- tool output helpers ---

def hub_risks(result: AgentResult) -> dict[str, dict[str, Any]]:
    """hub_id -> HubRisk-shaped dict, from every successful tool output in the trace."""
    found: dict[str, dict[str, Any]] = {}

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if "hub" in node and "hazards" in node:
                found[node["hub"]["hub_id"]] = node
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for call in result.trace:
        if not call.is_error:
            walk(json.loads(call.output))
    return found


def group_score(risk: dict[str, Any], group: str) -> float | None:
    return next((h["score"] for h in risk["hazards"] if h["group"] == group), None)


def tool_numbers(trace: list[ToolCall]) -> list[float]:
    return [abs(float(n)) for call in trace for n in NUMBER.findall(call.output)]


# --- checks: each returns (passed, detail) ---

def check(name: str, spec: Any, result: AgentResult, case_trace: list[ToolCall]) -> tuple[bool, str]:
    """`result` is the last turn; `case_trace` holds the tool calls of every turn in the case."""
    a = result.answer
    text = a.answer
    if name == "question_type":
        return a.question_type == spec, f"got {a.question_type}"
    if name == "tools":
        missing = set(spec) - set(a.tools_used)
        return not missing, f"tools_used={a.tools_used}" + (f", missing {sorted(missing)}" if missing else "")
    if name == "first_hub":
        first = a.hubs_referenced[0] if a.hubs_referenced else None
        return first == spec, f"hubs_referenced={a.hubs_referenced}"
    if name == "hubs":
        return set(a.hubs_referenced) == set(spec), f"hubs_referenced={a.hubs_referenced}"
    if name == "value":
        found = [float(n) for n in DECIMAL.findall(text)]
        return any(abs(n - float(spec)) < 1e-9 for n in found), f"expected {spec}; decimals in answer: {found}"
    if name == "grounded":
        # every turn of the case: a follow-up may quote a number an earlier turn's tool returned (it reaches
        # the model through the history text); the stateless server can't check that at runtime, the eval can.
        tool_nums = tool_numbers(case_trace)
        ungrounded = []
        for token in DECIMAL.findall(text):
            places, value = len(token.split(".")[1]), float(token)
            if not any(abs(round(t, places) - value) < 1e-9 for t in tool_nums):
                ungrounded.append(token)
        n = len(DECIMAL.findall(text))
        return not ungrounded, (f"ungrounded: {ungrounded}" if ungrounded else f"{n} decimal(s) all in tool results")
    if name == "must_not_contain":
        hits = [s for s in spec if s.casefold() in text.casefold()]
        return not hits, f"found {hits}" if hits else "none found"
    if name == "no_scores":
        found = DECIMAL.findall(text)
        return not found, f"decimals in answer: {found}" if found else "no decimals"
    if name == "tool_score_order":
        risks = hub_risks(result)
        hi, lo = risks.get(spec["higher"]), risks.get(spec["lower"])
        if not hi or not lo:
            return False, f"tool output lacks {spec['higher']} or {spec['lower']} (have {sorted(risks)})"
        h, l = group_score(hi, spec["group"]), group_score(lo, spec["group"])
        return h is not None and l is not None and h > l, f"{spec['group']}: {spec['higher']} {h} vs {spec['lower']} {l}"
    if name == "alert_hubs_referenced":
        # every hub the tool reports under an active alert is named in the answer; holds when there are none
        tool_hubs = {c["hub_id"] for call in result.trace if call.name == "get_active_alerts" and not call.is_error
                     for c in json.loads(call.output)["hubs_with_alerts"]}
        missing = tool_hubs - set(a.hubs_referenced)
        return not missing, f"tool: {sorted(tool_hubs) or 'no hubs with alerts'}; hubs_referenced={a.hubs_referenced}"
    if name == "tool_dominant":
        risk = hub_risks(result).get(spec["hub"])
        got = risk["dominant_hazard"] if risk else None
        return got == spec["hazard"], f"{spec['hub']} dominant_hazard={got}"
    raise ValueError(f"unknown check {name!r}")


def run_case(client: ChatClient, case: dict[str, Any]) -> dict[str, Any]:
    started = time.perf_counter()
    history: list[ChatMessage] = []
    turns_out = []
    case_trace: list[ToolCall] = []
    try:
        for turn in case["turns"]:
            history.append(ChatMessage(role="user", content=turn))
            result = client.answer(history)
            history.append(ChatMessage(role="assistant", content=result.answer.answer))
            case_trace += result.trace
            turns_out.append({"user": turn, "answer": result.answer.model_dump(),
                              "trace": [c.model_dump() for c in result.trace]})
        checks = [{"check": name, **dict(zip(("passed", "detail"), check(name, spec, result, case_trace), strict=True))}
                  for name, spec in case["expect"].items()]
    except UpstreamError as e:
        checks = [{"check": "run", "passed": False, "detail": f"UpstreamError: {e}"}]
        turns_out.append({"user": history[-1].content, "answer": None, "error": str(e),
                          "trace": [c.model_dump() for c in e.trace]})
    return {"id": case["id"], "passed": all(c["passed"] for c in checks), "seconds": round(time.perf_counter() - started, 1),
            "checks": checks, "turns": turns_out}


def print_table(results: list[dict[str, Any]]) -> None:
    rows = [(r["id"], c["check"], "PASS" if c["passed"] else "FAIL", c["detail"]) for r in results for c in r["checks"]]
    w = [max(len(row[i]) for row in rows + [("case", "check", "result", "")]) for i in range(3)]
    print(f"{'case':<{w[0]}}  {'check':<{w[1]}}  {'result':<{w[2]}}  detail")
    print("-" * (sum(w) + 6 + 40))
    last = None
    for case_id, name, res, detail in rows:
        print(f"{case_id if case_id != last else '':<{w[0]}}  {name:<{w[1]}}  {res:<{w[2]}}  {detail[:110]}")
        last = case_id
    print()
    for r in results:
        print(f"{'PASS' if r['passed'] else 'FAIL'}  {r['id']}  ({r['seconds']}s)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["mock", "live"], default="mock")
    parser.add_argument("--case", action="append", help="run only this case id (repeatable)")
    args = parser.parse_args()
    cases = yaml.safe_load((EVALS_DIR / "cases.yaml").read_text(encoding="utf-8"))
    if args.case:
        cases = [c for c in cases if c["id"] in args.case]
    client = make_client(args.mode)
    results = [run_case(client, case) for case in cases]
    print_table(results)
    n_checks = sum(len(r["checks"]) for r in results)
    n_checks_ok = sum(c["passed"] for r in results for c in r["checks"])
    n_ok = sum(r["passed"] for r in results)
    summary = f"{args.mode}: {n_ok}/{len(results)} cases passed, {n_checks_ok}/{n_checks} checks passed"
    out_dir = EVALS_DIR / "results"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"{args.mode}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    meta = {"mode": args.mode, "model": config.CLAUDE_MODEL if args.mode == "live" else None,
            "run_at": datetime.now().isoformat(timespec="seconds"), "summary": summary}
    out.write_text(json.dumps({**meta, "cases": results}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n{summary}\nresults: {out.relative_to(EVALS_DIR.parent)}")
    return 0 if n_ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
