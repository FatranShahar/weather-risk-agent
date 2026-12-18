"""Deterministic, rule-based client for demo/evals without an API key.

Keyword routing on the last user message; answers are built only from real tool output (via the registry),
so every number comes from a tool result. Covers the acceptance questions and the out-of-scope case.
"""

import json
import re
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

from app.chat.client import UpstreamError
from app.db import connect
from app.models import AgentAnswer, ChatMessage, HazardScore, Hub, HubRisk
from app.tools import registry
from app.tools.base import all_hubs

OUT_OF_SCOPE = ("build a new hub", "new hub", "where should i build", "site selection", "forecast", "tomorrow",
                "next week")
HAZARD_WORDS = {
    "winter": ("winter", "snow", "ice", "cold", "freez"),
    "hurricane": ("hurricane",),
    "flood": ("flood",),
    "tornado": ("tornado",),
}
REGIONS = ("Midwest", "Northeast", "South", "West")
SCORE_NOTE = "Scores are national county percentiles from FEMA NRI: a prioritization indicator, not a probability of loss."


class MockClient:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def answer(self, messages: list[ChatMessage]) -> AgentAnswer:
        conn = connect(self.db_path)
        try:
            return route(conn, [m.content for m in messages if m.role == "user"])
        finally:
            conn.close()


STAT_METRICS = {"snow_days_pct": ("snow",), "freeze_days_pct": ("freez", "frost")}


def route(conn: sqlite3.Connection, user_turns: list[str]) -> AgentAnswer:
    """Route on the last user turn; a stat follow-up takes its hub and year from earlier user turns."""
    question = user_turns[-1]
    q = question.casefold()
    if any(k in q for k in OUT_OF_SCOPE):
        return _out_of_scope()
    metric = next((m for m, words in STAT_METRICS.items() if any(w in q for w in words)), None)
    if metric and "day" in q:
        return _stat(conn, user_turns, metric)
    hubs = _mentioned_hubs(conn, question)
    hazards = [g for g, words in HAZARD_WORDS.items() if any(w in q for w in words)]
    if len(hubs) >= 2:
        return _compare(conn, hubs, hazards)
    if len(hubs) == 1:
        return _explain(conn, hubs[0])
    region = next((r for r in REGIONS if r.casefold() in q), None)
    if region or "rank" in q or "most exposed" in q:
        return _rank(conn, region, hazards[0] if hazards else None)
    return _out_of_scope()


def _call(conn: sqlite3.Connection, name: str, args: dict[str, Any]) -> dict[str, Any]:
    content, is_error = registry.call(name, args, conn)
    if is_error:
        raise UpstreamError(f"mock: tool {name} failed: {content}")
    return json.loads(content)


def _mentioned_hubs(conn: sqlite3.Connection, question: str) -> list[Hub]:
    """Hubs named by city or hub name (any case) or hub_id (upper-case word), in order of appearance."""
    found = []
    for hub in all_hubs(conn):
        patterns = [re.escape(hub.city), re.escape(hub.name)]
        positions = [m.start() for p in patterns for m in re.finditer(rf"\b{p}\b", question, re.IGNORECASE)]
        positions += [m.start() for m in re.finditer(rf"\b{re.escape(hub.hub_id)}\b", question)]
        if positions:
            found.append((min(positions), hub))
    return [hub for _, hub in sorted(found, key=lambda x: x[0])]


def _group(r: HubRisk, group: str) -> HazardScore:
    return next(h for h in r.hazards if h.group == group)


def _inputs_text(score: HazardScore) -> str:
    return ", ".join(f"{i.code} {i.pctl}" if i.pctl is not None else f"{i.code} missing" for i in score.inputs)


def _caveats(risks: list[HubRisk]) -> list[str]:
    caveats = list(dict.fromkeys(c for r in risks for c in r.caveats))
    for r in risks:
        if r.composite_is_lower_bound:
            caveats.append(f"{r.hub.hub_id}: some hazard data is missing (completeness {r.completeness}); "
                           f"its composite {r.composite} is a lower bound.")
    return caveats


def _rank(conn: sqlite3.Connection, region: str | None, hazard: str | None) -> AgentAnswer:
    args: dict[str, Any] = {"top_n": 5} | ({"region": region} if region else {}) | ({"hazard": hazard} if hazard else {})
    out = _call(conn, "rank_hubs", args)
    risks = [HubRisk.model_validate(r) for r in out["results"]]
    by = out["ranked_by"]
    lines = []
    for i, r in enumerate(risks, 1):
        score = r.composite if by == "composite" else _group(r, by).score
        detail = f" ({_inputs_text(_group(r, by))})" if by != "composite" else f" (dominant: {r.dominant_hazard})"
        lines.append(f"{i}. {r.hub.city} ({r.hub.hub_id}) {score}{detail}")
    where = f"{region} hubs" if region else "all hubs"
    answer = f"Ranking of {where} by {by} exposure score (0-100): " + "; ".join(lines) + f". {SCORE_NOTE}"
    assumptions = ["Exposure = long-term structural exposure of the hub's county (FEMA NRI)."]
    if region == "Midwest":
        assumptions.append("Midwest = US Census Midwest region.")
    return AgentAnswer(answer=answer, question_type="rank", hubs_referenced=[r.hub.hub_id for r in risks],
                       tools_used=["rank_hubs"], assumptions=assumptions, caveats=_caveats(risks))


def _compare(conn: sqlite3.Connection, hubs: list[Hub], hazards: list[str]) -> AgentAnswer:
    out = _call(conn, "compare_hubs", {"hub_ids": [h.hub_id for h in hubs[:5]]} | ({"hazards": hazards} if hazards else {}))
    risks = [HubRisk.model_validate(r) for r in out["hubs"]]
    parts = []
    for group in out["focus"]:
        per_hub = ", ".join(f"{r.hub.city} ({r.hub.hub_id}) {_group(r, group).score} [{_inputs_text(_group(r, group))}]"
                            for r in risks)
        parts.append(f"{group}: {per_hub}")
    overall = ", ".join(f"{r.hub.hub_id} composite {r.composite}, dominant {r.dominant_hazard}" for r in risks)
    answer = "Comparison by hazard group (score 0-100): " + "; ".join(parts) + f". Overall: {overall}. {SCORE_NOTE}"
    return AgentAnswer(answer=answer, question_type="compare", hubs_referenced=[r.hub.hub_id for r in risks],
                       tools_used=["compare_hubs"], assumptions=["Hub exposure = exposure of its county."],
                       caveats=_caveats(risks))


def _explain(conn: sqlite3.Connection, hub: Hub) -> AgentAnswer:
    r = HubRisk.model_validate(_call(conn, "get_hub_risk", {"hub_id": hub.hub_id})["risk"])
    groups = sorted((h for h in r.hazards if h.score is not None), key=lambda h: -h.score)
    top = groups[0] if groups else None
    drivers = "; ".join(f"{h.group} {h.score} ({_inputs_text(h)})" for h in groups)
    lead = (f"{r.hub.city} ({r.hub.hub_id}) has a composite exposure score of {r.composite}, driven by "
            f"{r.dominant_hazard}" + (f" at {top.score}" if top else "") + ".")
    answer = f"{lead} Hazard groups, highest first: {drivers}. {SCORE_NOTE}"
    return AgentAnswer(answer=answer, question_type="explain", hubs_referenced=[r.hub.hub_id],
                       tools_used=["get_hub_risk"], assumptions=["Hub exposure = exposure of its county."],
                       caveats=_caveats([r]))


def _year(text: str) -> int | None:
    if m := re.search(r"\b(19[4-9]\d|20\d\d)\b", text):
        return int(m.group(1))
    if "last year" in text.casefold():
        return date.today().year - 1
    if "this year" in text.casefold():
        return date.today().year
    return None


def _stat(conn: sqlite3.Connection, user_turns: list[str], metric: str) -> AgentAnswer:
    hub = next((h[0] for t in reversed(user_turns) if (h := _mentioned_hubs(conn, t))), None)
    if hub is None:
        return AgentAnswer(answer="Which hub do you mean? Name a hub or its city.", question_type="stat",
                           hubs_referenced=[], tools_used=[], assumptions=[], caveats=[])
    year = next((y for t in reversed(user_turns) if (y := _year(t)) is not None), date.today().year - 1)
    out = _call(conn, "get_weather_stat", {"hub_id": hub.hub_id, "metric": metric, "year": year})
    label = "snow days" if metric == "snow_days_pct" else "freezing days"
    answer = (f"{hub.city} ({hub.hub_id}), {year}: {out['numerator']} of {out['denominator']} days with data were "
              f"{label} ({out['value']}%).")
    if out["missing_days"]:
        answer += f" {out['missing_days']} days had no data and are excluded."
    if out["partial_year"]:
        answer += f" {year} is not complete: the period is {out['period_start']} to {out['period_end']}."
    assumptions = [f"Definition: {out['definition']}.", f"Year {year}, local calendar days at the hub."]
    return AgentAnswer(answer=answer, question_type="stat", hubs_referenced=[hub.hub_id],
                       tools_used=["get_weather_stat"], assumptions=assumptions, caveats=[out["source"]])


def _out_of_scope() -> AgentAnswer:
    return AgentAnswer(
        answer=("That is outside what I can answer. I assess the long-term weather exposure of the company's "
                "existing hubs; I can't recommend sites for new hubs or give forecasts. I can rank, compare or "
                "explain the exposure of existing hubs, for example by region or hazard."),
        question_type="out_of_scope", hubs_referenced=[], tools_used=[], assumptions=[],
        caveats=["Site selection and forecasts are out of scope."])
