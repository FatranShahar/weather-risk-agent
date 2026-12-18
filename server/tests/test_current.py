"""Current (operational) layer: NWS alert parsing, escalation floors, bands, refresh snapshots and band alerts.
Fixtures only, no network."""

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app import config
from app.db import connect
from app.ingest import nws
from app.refresh import list_alerts, run_refresh
from app.scoring import band, current_composite, current_group_scores
from app.tools import registry
from app.tools.base import all_hubs, current, risk

FLOORS = config.SEVERITY_FLOORS
LATER = (datetime.now(UTC) + timedelta(hours=6)).isoformat(timespec="seconds")


def feature(event: str, severity: str, same: list[str], status: str = "Actual", id_: str = "urn:a1",
            expires: str = LATER) -> dict[str, Any]:
    return {"properties": {"id": id_, "event": event, "severity": severity, "status": status, "expires": expires,
                           "onset": None, "headline": f"{event} test", "geocode": {"SAME": same}}}


@pytest.fixture
def db(db_path: Path, tmp_path: Path) -> sqlite3.Connection:
    path = tmp_path / "current.db"
    path.write_bytes(db_path.read_bytes())
    conn = connect(path)
    yield conn
    conn.close()


# --- parsing ---

@pytest.mark.parametrize(("code", "fips"), [("048113", "48113"), ("012086", "12086"), ("48113", None),
                                            ("0481130", None), ("04811x", None), (" 048113 ", "48113")])
def test_same_to_fips_drops_first_digit(code: str, fips: str | None) -> None:
    assert nws.same_to_fips(code) == fips


def test_alert_rows_one_per_county_actual_only() -> None:
    rows = nws.alert_rows([feature("Tornado Warning", "Extreme", ["048113", "048085"]),
                           feature("Tornado Warning", "Extreme", ["048113"], status="Test", id_="urn:test"),
                           feature("Special Weather Statement", "Minor", ["012086"], id_="urn:s1")], "now")
    assert sorted((r[0], r[1], r[2]) for r in rows) == [("urn:a1", "48085", "Tornado Warning"),
                                                        ("urn:a1", "48113", "Tornado Warning"),
                                                        ("urn:s1", "12086", "Special Weather Statement")]


def test_event_mapping() -> None:
    m = config.NWS_EVENT_GROUP
    assert (m["Tornado Warning"], m["Winter Storm Warning"], m["Flash Flood Warning"], m["Hurricane Warning"]) == \
        ("tornado", "winter", "flood", "hurricane")
    assert "Special Weather Statement" not in m and "Heat Advisory" not in m  # stored, not scored


# --- pure scoring ---

BASE = {"winter": 47.3, "hurricane": 50.8, "flood": 88.7, "tornado": 96.2}


def test_floor_raises_group_to_severity_floor() -> None:
    cur = current_group_scores(BASE, [("winter", "Severe")], FLOORS)
    assert cur["winter"] == 90.0 and {g: cur[g] for g in BASE if g != "winter"} == {g: v for g, v in BASE.items() if g != "winter"}


def test_floor_never_lowers_and_ignores_unmapped_or_unknown() -> None:
    assert current_group_scores(BASE, [("tornado", "Minor")], FLOORS) == BASE  # 96.2 > 60
    assert current_group_scores(BASE, [(None, "Extreme"), ("flood", "Unknown")], FLOORS) == BASE


def test_most_severe_alert_wins_and_missing_baseline_takes_floor() -> None:
    cur = current_group_scores({**BASE, "hurricane": None}, [("hurricane", "Minor"), ("hurricane", "Extreme")], FLOORS)
    assert cur["hurricane"] == 100.0 and current_composite(cur) == 100.0


def test_no_alerts_current_equals_baseline() -> None:
    assert current_group_scores(BASE, [], FLOORS) == BASE and current_composite(BASE) == 96.2


@pytest.mark.parametrize(("score", "expected"), [(0.0, "Low"), (39.9, "Low"), (40.0, "Medium"), (69.9, "Medium"),
                                                 (70.0, "High"), (89.9, "High"), (90.0, "Extreme"), (100.0, "Extreme"),
                                                 (None, None)])
def test_band_edges(score: float | None, expected: str | None) -> None:
    assert band(score, config.BAND_LIMITS, config.BAND_TOP) == expected


# --- DB-backed: tools and refresh ---

def lowest_hub(db: sqlite3.Connection) -> tuple[Any, Any]:
    """The hub with the lowest baseline composite, so an Extreme alert must change its band."""
    return min(((h, risk(db, h)) for h in all_hubs(db)), key=lambda hr: hr[1].composite)


def test_current_without_alerts_equals_baseline(db: sqlite3.Connection) -> None:
    for hub in all_hubs(db):
        r = risk(db, hub)
        c = current(db, hub, r)
        assert c.current_composite == r.composite and c.escalated_groups == [] and c.alerts == []


def test_tool_output_has_baseline_current_and_alerts(db: sqlite3.Connection) -> None:
    hub, r = lowest_hub(db)
    nws.store(db, nws.alert_rows([feature("Winter Storm Warning", "Severe", ["0" + hub.county_fips])], "t0"))
    out = json.loads(registry.call("get_hub_risk", {"hub_id": hub.hub_id}, db)[0])
    assert out["current"]["baseline_composite"] == r.composite
    assert out["current"]["current_composite"] == max(r.composite, 90.0)
    assert out["current"]["alerts"] == [{"event": "Winter Storm Warning", "severity": "Severe", "group": "winter",
                                         "expires": LATER}]
    compared = json.loads(registry.call("compare_hubs", {"hub_ids": [hub.hub_id, "DAL"]}, db)[0])
    assert [c["hub_id"] for c in compared["current"]] == [hub.hub_id, "DAL"]
    listed = json.loads(registry.call("get_active_alerts", {}, db)[0])
    assert [c["hub_id"] for c in listed["hubs_with_alerts"]] == [hub.hub_id] and listed["hubs_checked"] == 12


def test_expired_alert_is_ignored(db: sqlite3.Connection) -> None:
    hub, r = lowest_hub(db)
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat(timespec="seconds")
    nws.store(db, nws.alert_rows([feature("Tornado Warning", "Extreme", ["0" + hub.county_fips], expires=past)], "t0"))
    assert current(db, hub, r).current_composite == r.composite


def test_band_change_writes_alert(db: sqlite3.Connection) -> None:
    hub, r = lowest_hub(db)
    assert run_refresh(db, fetch=lambda: [], webhook_url="")["band_changes"] == []  # first snapshot: nothing to compare
    result = run_refresh(db, fetch=lambda: [feature("Blizzard Warning", "Extreme", ["0" + hub.county_fips])], webhook_url="")
    (change,) = result["band_changes"]
    assert change["hub_id"] == hub.hub_id and change["new_band"] == "Extreme" and change["webhook_status"] == "not_configured"
    (row,) = list_alerts(db)
    assert row["old_band"] != "Extreme" and row["reason"][0]["event"] == "Blizzard Warning"
    assert db.execute("SELECT count(*) FROM hub_scores").fetchone()[0] == 24  # 12 hubs x 2 refreshes


def test_no_band_change_no_alert(db: sqlite3.Connection) -> None:
    for _ in range(2):
        assert run_refresh(db, fetch=lambda: [], webhook_url="")["band_changes"] == []
    assert list_alerts(db) == []


def test_webhook_failure_is_not_fatal(db: sqlite3.Connection) -> None:
    hub, _ = lowest_hub(db)
    run_refresh(db, fetch=lambda: [], webhook_url="http://hook.invalid")

    def boom(url: str, payload: dict[str, Any]) -> str:
        raise ConnectionError("unreachable")

    result = run_refresh(db, fetch=lambda: [feature("Ice Storm Warning", "Extreme", ["0" + hub.county_fips])],
                         post=boom, webhook_url="http://hook.invalid")
    assert result["status"] == "ok" and result["band_changes"][0]["webhook_status"].startswith("failed: unreachable")


def test_webhook_success_receives_payload(db: sqlite3.Connection) -> None:
    hub, _ = lowest_hub(db)
    sent: list[dict[str, Any]] = []
    run_refresh(db, fetch=lambda: [], webhook_url="http://hook")
    run_refresh(db, fetch=lambda: [feature("Tornado Warning", "Extreme", ["0" + hub.county_fips])],
                post=lambda url, payload: sent.append(payload) or "sent 200", webhook_url="http://hook")
    assert [p["hub_id"] for p in sent] == [hub.hub_id] and list_alerts(db)[0]["webhook_status"] == "sent 200"


def test_nws_failure_logs_error_and_snapshots_nothing(db: sqlite3.Connection) -> None:
    def down() -> list[dict[str, Any]]:
        raise ConnectionError("api.weather.gov down")

    result = run_refresh(db, fetch=down, webhook_url="")
    assert result["status"] == "error" and db.execute("SELECT count(*) FROM hub_scores").fetchone()[0] == 0
    assert db.execute("SELECT status FROM refresh_runs WHERE source = 'refresh'").fetchone()[0] == "error"
