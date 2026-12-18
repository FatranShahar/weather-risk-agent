"""Open-Meteo historical archive -> daily_weather cache (snowfall_sum, temperature_2m_min) per hub.

Fetched on demand on a cache miss, or prefetched for all hubs by the CLI so the demo needs no network.
"""

import sqlite3
from datetime import UTC, date, datetime, timedelta

import httpx

from app import config
from app.models import Hub

SOURCE = "Open-Meteo historical archive (reanalysis model data, not station observations)"


def fetch_daily(hub: Hub, start: date, end: date) -> list[tuple[str, float | None, float | None]]:
    """(date, snowfall_cm, tmin_c) per day, local to the hub. Missing values stay None."""
    r = httpx.get(config.OPEN_METEO_ARCHIVE_URL, timeout=60, params={
        "latitude": hub.lat, "longitude": hub.lon, "start_date": start.isoformat(), "end_date": end.isoformat(),
        "daily": "snowfall_sum,temperature_2m_min", "timezone": "auto",
    })
    r.raise_for_status()
    body = r.json()
    units = body["daily_units"]
    if units["snowfall_sum"] != "cm" or not units["temperature_2m_min"].endswith("C"):
        raise ValueError(f"unexpected Open-Meteo units: {units}")
    d = body["daily"]
    return list(zip(d["time"], d["snowfall_sum"], d["temperature_2m_min"], strict=True))


def ensure_cached(conn: sqlite3.Connection, hub: Hub, start: date, end: date) -> bool:
    """Fetch the period if any day of it is not cached. Returns True if it fetched."""
    expected = (end - start).days + 1
    (cached,) = conn.execute(
        "SELECT count(*) FROM daily_weather WHERE hub_id = ? AND date BETWEEN ? AND ?",
        (hub.hub_id, start.isoformat(), end.isoformat()),
    ).fetchone()
    if cached >= expected:
        return False
    rows = fetch_daily(hub, start, end)
    now = datetime.now(UTC).isoformat()
    with conn:
        conn.executemany("INSERT OR REPLACE INTO daily_weather VALUES (?, ?, ?, ?, ?)",
                         [(hub.hub_id, day, snow, tmin, now) for day, snow, tmin in rows])
    return True


def load_daily(conn: sqlite3.Connection, hub_id: str, start: date, end: date) -> dict[str, sqlite3.Row]:
    rows = conn.execute(
        "SELECT date, snowfall_cm, tmin_c FROM daily_weather WHERE hub_id = ? AND date BETWEEN ? AND ?",
        (hub_id, start.isoformat(), end.isoformat()),
    ).fetchall()
    return {r["date"]: r for r in rows}


def year_period(year: int, today: date) -> tuple[date, date, bool]:
    """(start, end, partial): a past year is Jan 1 - Dec 31; the current year ends yesterday (partial)."""
    if year > today.year:
        raise ValueError(f"{year} is in the future")
    if year < today.year:
        return date(year, 1, 1), date(year, 12, 31), False
    return date(year, 1, 1), today - timedelta(days=1), True


def prefetch(conn: sqlite3.Connection, hubs: list[Hub], year: int) -> int:
    """Cache a full past year for every hub. Returns the number of hubs fetched (cache misses)."""
    started = datetime.now(UTC).isoformat()
    start, end, _ = year_period(year, date.today())
    fetched = sum(ensure_cached(conn, hub, start, end) for hub in hubs)
    (rows,) = conn.execute("SELECT count(*) FROM daily_weather WHERE date BETWEEN ? AND ?",
                           (start.isoformat(), end.isoformat())).fetchone()
    with conn:
        conn.execute("INSERT INTO refresh_runs VALUES ('open_meteo', ?, ?, 'ok', ?)",
                     (started, datetime.now(UTC).isoformat(), rows))
    return fetched
