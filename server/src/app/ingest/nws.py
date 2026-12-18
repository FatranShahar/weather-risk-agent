"""NWS active alerts (api.weather.gov) -> nws_alerts. The table holds the active set of the last refresh."""

import json
import sqlite3
from datetime import UTC, datetime
from typing import Any

import httpx

from app import config

SOURCE = "NWS active alerts (api.weather.gov), refreshed on a schedule; escalation floors are uncalibrated"
TRIMMED = ("headline", "status", "messageType", "urgency", "certainty", "senderName", "areaDesc")


def fetch_active() -> list[dict[str, Any]]:
    """GeoJSON features of all active alerts. NWS requires a User-Agent (with a contact, from NWS_CONTACT)."""
    r = httpx.get(config.NWS_ALERTS_URL, headers={"User-Agent": config.NWS_USER_AGENT, "Accept": "application/geo+json"},
                  timeout=30)
    r.raise_for_status()
    return r.json().get("features", [])


def same_to_fips(code: str) -> str | None:
    """SAME code = 1 digit (state subdivision, usually 0) + 5-digit county FIPS. Anything else -> None."""
    code = code.strip()
    return code[1:] if len(code) == 6 and code.isdigit() else None


def alert_rows(features: list[dict[str, Any]], fetched_at: str) -> list[tuple[Any, ...]]:
    """One row per (alert, county). Only status "Actual" (no tests or exercises)."""
    rows = {}
    for f in features:
        p = f.get("properties") or {}
        if p.get("status") != "Actual" or not p.get("id") or not p.get("event"):
            continue
        raw = json.dumps({k: (str(p.get(k))[:300] if p.get(k) is not None else None) for k in TRIMMED})
        for code in (p.get("geocode") or {}).get("SAME") or []:
            fips = same_to_fips(code)
            if fips:
                rows[(p["id"], fips)] = (p["id"], fips, p["event"], p.get("severity") or "Unknown", p.get("onset"),
                                         p.get("expires") or p.get("ends"), fetched_at, raw)
    return list(rows.values())


def store(conn: sqlite3.Connection, rows: list[tuple[Any, ...]]) -> int:
    """Replace the active set in one transaction."""
    with conn:
        conn.execute("DELETE FROM nws_alerts")
        conn.executemany("INSERT INTO nws_alerts VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    return len(rows)


def ingest(conn: sqlite3.Connection, fetch: Any = None) -> int:
    fetched_at = datetime.now(UTC).isoformat(timespec="seconds")
    return store(conn, alert_rows((fetch or fetch_active)(), fetched_at))
