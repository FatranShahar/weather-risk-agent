"""Scheduled / on-demand refresh: NWS active alerts -> baseline + current score per hub -> snapshot -> band alerts.

A band change of current_composite between two refreshes writes a row to `alerts` and POSTs it to ALERT_WEBHOOK_URL
when set. A webhook failure is logged and recorded, never fatal. Each run is logged in refresh_runs.
"""

import json
import logging
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx

from app import config
from app.ingest import nws
from app.tools.base import all_hubs, current, risk

log = logging.getLogger(__name__)


def post_webhook(url: str, payload: dict[str, Any]) -> str:
    r = httpx.post(url, json=payload, timeout=10)
    r.raise_for_status()
    return f"sent {r.status_code}"


def _previous_band(conn: sqlite3.Connection, hub_id: str, before: str) -> tuple[bool, str | None]:
    row = conn.execute("SELECT current_band FROM hub_scores WHERE hub_id = ? AND computed_at < ? "
                       "ORDER BY computed_at DESC LIMIT 1", (hub_id, before)).fetchone()
    return (row is not None, row["current_band"] if row else None)


def run_refresh(conn: sqlite3.Connection, fetch: Callable[[], list[dict[str, Any]]] | None = None,
                post: Callable[[str, dict[str, Any]], str] = post_webhook, webhook_url: str | None = None) -> dict[str, Any]:
    """One refresh. Returns a summary. On NWS failure nothing is snapshotted (no band changes from stale data)."""
    started = datetime.now(UTC).isoformat(timespec="seconds")
    url = config.ALERT_WEBHOOK_URL if webhook_url is None else webhook_url
    try:
        n_rows = nws.ingest(conn, fetch)
    except Exception as e:  # network, HTTP or payload error: log the run, keep the previous state
        log.exception("refresh: NWS ingest failed")
        _log_run(conn, started, "error", None)
        return {"status": "error", "detail": f"NWS ingest failed: {e}", "started_at": started}

    now = datetime.now(UTC).isoformat(timespec="microseconds")  # snapshot key: two runs may share a second
    changes, hubs_scored, hubs_alerted = [], 0, []
    for hub in all_hubs(conn):
        r = risk(conn, hub)
        cur = current(conn, hub, r)
        had_previous, old_band = _previous_band(conn, hub.hub_id, now)
        components = {"baseline": {h.group: h.score for h in r.hazards}, "escalated_groups": cur.escalated_groups,
                      "alerts": [a.model_dump() for a in cur.alerts]}
        with conn:
            conn.execute("INSERT OR REPLACE INTO hub_scores VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (hub.hub_id, now, r.composite, cur.current_composite, cur.current_band, r.dominant_hazard,
                          r.completeness, json.dumps(components)))
        hubs_scored += 1
        if cur.alerts:
            hubs_alerted.append(hub.hub_id)
        if had_previous and old_band != cur.current_band:
            changes.append(_band_alert(conn, hub.hub_id, now, old_band, cur, url, post))
    _log_run(conn, started, "ok", n_rows)
    return {"status": "ok", "started_at": started, "alert_rows": n_rows, "hubs_scored": hubs_scored,
            "hubs_with_alerts": hubs_alerted, "band_changes": changes}


def _band_alert(conn: sqlite3.Connection, hub_id: str, now: str, old_band: str | None, cur: Any, url: str,
                post: Callable[[str, dict[str, Any]], str]) -> dict[str, Any]:
    payload = {"hub_id": hub_id, "created_at": now, "old_band": old_band, "new_band": cur.current_band,
               "baseline_composite": cur.baseline_composite, "current_composite": cur.current_composite,
               "alerts": [a.model_dump() for a in cur.alerts]}
    status = "not_configured"
    if url:
        try:
            status = post(url, payload)
        except Exception as e:  # never fatal: the alert row is the record
            log.warning("webhook POST failed for %s: %s", hub_id, e)
            status = f"failed: {e}"[:300]
    with conn:
        conn.execute("INSERT INTO alerts (hub_id, created_at, old_band, new_band, baseline_composite, current_composite, "
                     "reason_json, webhook_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     (hub_id, now, old_band, cur.current_band, cur.baseline_composite, cur.current_composite,
                      json.dumps(payload["alerts"]), status))
    log.info("band change %s: %s -> %s (webhook: %s)", hub_id, old_band, cur.current_band, status)
    return {**payload, "webhook_status": status}


def _log_run(conn: sqlite3.Connection, started: str, status: str, rows: int | None) -> None:
    with conn:
        conn.execute("INSERT INTO refresh_runs VALUES (?, ?, ?, ?, ?)",
                     ("refresh", started, datetime.now(UTC).isoformat(timespec="seconds"), status, rows))


def list_alerts(conn: sqlite3.Connection, limit: int = 50) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{**dict(r), "reason": json.loads(r["reason_json"])} for r in rows]
