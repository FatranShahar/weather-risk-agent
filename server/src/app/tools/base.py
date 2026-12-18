"""Tool protocol, structured tool error, and the hub lookups the NRI tools share."""

import sqlite3
from datetime import UTC, datetime
from typing import Any, Protocol

from pydantic import BaseModel

from app import config, db
from app.models import ActiveAlert, CurrentExposure, Hub, HubRisk
from app.scoring import band, current_composite, current_group_scores, hub_risk


class Tool(Protocol):
    name: str
    description: str
    input_model: type[BaseModel]

    def run(self, args: Any, conn: sqlite3.Connection) -> BaseModel: ...


class ToolError(Exception):
    """Expected failure (e.g. unknown hub). Returned to the model as a structured is_error result."""

    def __init__(self, error: str, message: str, details: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.error, self.message, self.details = error, message, details or {}


HUBS_SOURCE = "Company hub list (data/hubs.json, mock); each hub mapped to one county FIPS"


def nri_source(conn: sqlite3.Connection) -> str:
    return (f"FEMA National Risk Index, {db.nri_release(conn)} release, county table. Scores are national "
            "percentiles across US counties (0-100), computed by this app; a prioritization indicator, "
            "not a probability of loss.")


def only_groups(r: HubRisk, groups: list[str]) -> HubRisk:
    """Keep only the requested hazard groups; composite, dominant and caveats still cover all groups."""
    return r.model_copy(update={"hazards": [h for h in r.hazards if h.group in groups]})


def all_hubs(conn: sqlite3.Connection, region: str | None = None) -> list[Hub]:
    return [Hub.model_validate(dict(r)) for r in db.fetch_hubs(conn, region)]


def resolve_hub(conn: sqlite3.Connection, ref: str) -> Hub:
    """Exact, case-insensitive match on hub_id, then city, then name. Never guesses."""
    key = ref.strip().casefold()
    hubs = all_hubs(conn)
    for field in ("hub_id", "city", "name"):
        for hub in hubs:
            if getattr(hub, field).casefold() == key:
                return hub
    raise ToolError(
        "unknown_hub",
        f"No hub matches {ref!r}. Use one of the known hubs; do not guess.",
        {"known_hubs": [f"{h.hub_id} ({h.city}, {h.state})" for h in hubs]},
    )


def risk(conn: sqlite3.Connection, hub: Hub) -> HubRisk:
    nri = {r["hazard_code"]: (r["afreq"], r["pctl"], r["rating"], r["status"]) for r in db.fetch_nri(conn, hub.county_fips)}
    return hub_risk(hub, nri, config.DOMINANT_TIE_ORDER)


def active_alerts(conn: sqlite3.Connection, county_fips: str, now: datetime | None = None) -> list[ActiveAlert]:
    """Stored active alerts for a county that have not expired yet (the set may be hours old)."""
    now = now or datetime.now(UTC)
    out, seen = [], set()
    for r in conn.execute("SELECT event, severity, expires FROM nws_alerts WHERE county_fips = ? ORDER BY event",
                          (county_fips,)):
        if r["expires"] and datetime.fromisoformat(r["expires"]) <= now:
            continue
        key = (r["event"], r["severity"], r["expires"])
        if key not in seen:
            seen.add(key)
            out.append(ActiveAlert(event=r["event"], severity=r["severity"], expires=r["expires"],
                                   group=config.NWS_EVENT_GROUP.get(r["event"])))  # type: ignore[arg-type]
    return out


def alerts_fetched_at(conn: sqlite3.Connection) -> str | None:
    """When the active set was last refreshed: newest nws refresh run (the set can be empty)."""
    row = conn.execute("SELECT max(finished_at) FROM refresh_runs WHERE source = 'refresh' AND status = 'ok'").fetchone()
    return row[0]


def current(conn: sqlite3.Connection, hub: Hub, r: HubRisk, now: datetime | None = None) -> CurrentExposure:
    """Baseline group scores escalated by the hub county's active alerts (scoring.current_group_scores).
    `r` must hold all hazard groups (the untrimmed risk)."""
    alerts = active_alerts(conn, hub.county_fips, now)
    baseline = {h.group: h.score for h in r.hazards}
    cur = current_group_scores(baseline, [(a.group, a.severity) for a in alerts], config.SEVERITY_FLOORS)
    comp = current_composite(cur)
    return CurrentExposure(
        hub_id=hub.hub_id, baseline_composite=r.composite, current_composite=comp,
        current_band=band(comp, config.BAND_LIMITS, config.BAND_TOP),  # type: ignore[arg-type]
        escalated_groups=[g for g in baseline if (cur[g] or 0) > (baseline[g] or 0)],
        alerts=alerts, alerts_fetched_at=alerts_fetched_at(conn),
    )
