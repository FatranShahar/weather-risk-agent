"""get_weather_stat: stat math on synthetic series, missing days, year rules, caching. No network."""

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

from app.db import connect
from app.ingest import open_meteo
from app.models import Hub
from app.scoring import day_share, pct1
from app.tools import registry


def test_day_share_excludes_missing_from_denominator() -> None:
    values = [0.0, 1.2, None, 3.0, None, 0.0]
    assert day_share(values, lambda v: v > 0) == (2, 4, 2)  # 2 events, 4 days with data, 2 missing
    assert pct1(2, 4) == 50.0


def test_pct1_rounding_and_empty() -> None:
    assert pct1(43, 365) == 11.8
    assert pct1(0, 365) == 0.0
    assert pct1(0, 0) is None  # no data is not 0%


def synthetic_year(year: int, snow_days: int, missing: set[int] = frozenset(), absent: set[int] = frozenset(),
                   end: date | None = None):  # noqa: ANN201
    """First `snow_days` days snow 1 cm; tmin -1 on odd days, +1 on even; `missing` days are None; `absent` dropped."""
    start = date(year, 1, 1)
    end = end or date(year, 12, 31)
    rows = []
    for i in range((end - start).days + 1):
        if i in absent:
            continue
        day = (start + timedelta(days=i)).isoformat()
        if i in missing:
            rows.append((day, None, None))
        else:
            rows.append((day, 1.0 if i < snow_days else 0.0, -1.0 if i % 2 else 1.0))
    return rows


@pytest.fixture
def stat_conn(db_path: Path, tmp_path: Path) -> sqlite3.Connection:
    """Copy of the test DB, so cached weather rows don't leak between tests."""
    path = tmp_path / "stat.db"
    path.write_bytes(db_path.read_bytes())
    c = connect(path)
    yield c
    c.close()


def fake_fetch(monkeypatch: pytest.MonkeyPatch, rows_for: callable) -> list:  # noqa: ANN001
    calls = []

    def fetch(hub: Hub, start: date, end: date) -> list:
        calls.append((hub.hub_id, start, end))
        return rows_for(start, end)

    monkeypatch.setattr(open_meteo, "fetch_daily", fetch)
    return calls


def stat(conn: sqlite3.Connection, **args) -> tuple[dict, bool]:  # noqa: ANN003
    content, is_error = registry.call("get_weather_stat", args, conn)
    return json.loads(content), is_error


def test_snow_days_full_year(stat_conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_fetch(monkeypatch, lambda s, e: synthetic_year(2025, snow_days=43))
    out, err = stat(stat_conn, hub_id="Denver", metric="snow_days_pct", year=2025)
    assert not err
    assert (out["value"], out["numerator"], out["denominator"], out["missing_days"]) == (11.8, 43, 365, 0)
    assert out["partial_year"] is False and out["threshold"] == 0.0 and "> 0.0 cm" in out["definition"]
    assert "not station observations" in out["source"]


def test_missing_days_excluded_and_reported(stat_conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    # day 0 (a snow day) is NULL, day 1 is absent from the response: both missing, neither counted as 0
    fake_fetch(monkeypatch, lambda s, e: synthetic_year(2025, snow_days=43, missing={0}, absent={1}))
    out, _ = stat(stat_conn, hub_id="DEN", metric="snow_days_pct", year=2025)
    assert (out["numerator"], out["denominator"], out["missing_days"]) == (41, 363, 2)
    assert out["value"] == 11.3


def test_freeze_days(stat_conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_fetch(monkeypatch, lambda s, e: synthetic_year(2025, snow_days=0))
    out, _ = stat(stat_conn, hub_id="DEN", metric="freeze_days_pct", year=2025)
    assert (out["numerator"], out["denominator"]) == (182, 365)  # odd day indexes have tmin -1
    assert "< 0.0 °C" in out["definition"]


def test_cache_hit_does_not_fetch_again(stat_conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake_fetch(monkeypatch, lambda s, e: synthetic_year(2025, snow_days=10))
    stat(stat_conn, hub_id="DEN", metric="snow_days_pct", year=2025)
    stat(stat_conn, hub_id="DEN", metric="freeze_days_pct", year=2025)
    assert len(calls) == 1


def test_future_year_is_error(stat_conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake_fetch(monkeypatch, lambda s, e: [])
    out, err = stat(stat_conn, hub_id="DEN", metric="snow_days_pct", year=date.today().year + 1)
    assert err and out["error"] == "future_year" and calls == []


def test_current_year_is_flagged_partial(stat_conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    today = date.today()
    if today.timetuple().tm_yday == 1:
        pytest.skip("no completed day in the current year on Jan 1")
    fake_fetch(monkeypatch, lambda s, e: synthetic_year(today.year, snow_days=5, end=e))
    out, _ = stat(stat_conn, hub_id="DEN", metric="snow_days_pct", year=today.year)
    assert out["partial_year"] is True and out["period_end"] == (today - timedelta(days=1)).isoformat()
    assert out["denominator"] == today.timetuple().tm_yday - 1


def test_network_failure_is_structured_error(stat_conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(hub: Hub, start: date, end: date) -> list:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(open_meteo, "fetch_daily", boom)
    out, err = stat(stat_conn, hub_id="DEN", metric="snow_days_pct", year=2025)
    assert err and out["error"] == "weather_unavailable"


def test_unknown_hub_and_bad_metric(stat_conn: sqlite3.Connection) -> None:
    assert stat(stat_conn, hub_id="Boise", metric="snow_days_pct", year=2025)[0]["error"] == "unknown_hub"
    assert stat(stat_conn, hub_id="DEN", metric="heavy_precip_days_pct", year=2025)[0]["error"] == "invalid_input"
