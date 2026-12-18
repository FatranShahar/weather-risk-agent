"""Tools called directly (no LLM) against a DB built from the committed NRI subset."""

import json
import sqlite3

from app.models import CompareHubsInput, GetHubRiskInput, RankHubsInput
from app.tools import compare_hubs, get_hub_risk, rank_hubs, registry


def _group(risk, group: str) -> float | None:  # noqa: ANN001
    return next(h.score for h in risk.hazards if h.group == group)


def test_q1_midwest_winter_top_is_msp_or_chi(conn: sqlite3.Connection) -> None:
    out = rank_hubs.TOOL.run(RankHubsInput(region="Midwest", hazard="winter"), conn)
    assert out.ranked_by == "winter"
    assert {r.hub.region for r in out.results} == {"Midwest"}
    assert out.results[0].hub.hub_id in {"MSP", "CHI"}
    scores = [_group(r, "winter") for r in out.results]
    assert scores == sorted(scores, reverse=True)


def test_q2_miami_hurricane_above_houston(conn: sqlite3.Connection) -> None:
    out = compare_hubs.TOOL.run(CompareHubsInput(hub_ids=["Miami", "Houston"], hazards=["hurricane", "flood"]), conn)
    mia, hou = out.hubs
    assert (mia.hub.hub_id, hou.hub.hub_id) == ("MIA", "HOU")
    assert _group(mia, "hurricane") > _group(hou, "hurricane")


def test_q4_dallas_dominant_is_tornado(conn: sqlite3.Connection) -> None:
    out = get_hub_risk.TOOL.run(GetHubRiskInput(hub_id="DAL"), conn)
    assert out.dominant_hazard == "tornado"
    assert out.completeness == 1.0 and not out.composite_is_lower_bound


def test_scores_never_show_100(conn: sqlite3.Connection) -> None:
    out = rank_hubs.TOOL.run(RankHubsInput(top_n=20), conn)
    for r in out.results:
        values = [r.composite] + [h.score for h in r.hazards] + [i.pctl for h in r.hazards for i in h.inputs]
        assert all(v is None or (v < 100 and round(v, 1) == v) for v in values)


def test_registry_unknown_hub_is_structured_error(conn: sqlite3.Connection) -> None:
    content, is_error = registry.call("get_hub_risk", {"hub_id": "Boise"}, conn)
    body = json.loads(content)
    assert is_error and body["error"] == "unknown_hub"
    assert "DAL (Dallas, TX)" in body["details"]["known_hubs"]


def test_registry_invalid_input_is_error(conn: sqlite3.Connection) -> None:
    content, is_error = registry.call("compare_hubs", {"hub_ids": ["MIA"]}, conn)
    assert is_error and json.loads(content)["error"] == "invalid_input"


def test_registry_unknown_tool_is_error(conn: sqlite3.Connection) -> None:
    assert registry.call("run_sql", {}, conn)[1] is True


def test_registry_definitions_use_pydantic_schemas() -> None:
    defs = {d["name"]: d for d in registry.definitions()}
    assert set(defs) == {"list_hubs", "rank_hubs", "compare_hubs", "get_hub_risk"}
    assert defs["rank_hubs"]["input_schema"] == RankHubsInput.model_json_schema()
