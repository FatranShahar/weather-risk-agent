"""Tool protocol, structured tool error, and the hub lookups the NRI tools share."""

import sqlite3
from typing import Any, Protocol

from pydantic import BaseModel

from app import config, db
from app.models import Hub, HubRisk
from app.scoring import hub_risk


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
