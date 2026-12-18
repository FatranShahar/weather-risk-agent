"""Tools by name. Validates input; every failure comes back as (json, is_error=True)."""

import logging
import sqlite3
from typing import Any

from pydantic import ValidationError

from app.models import ToolErrorBody
from app.tools import compare_hubs, get_active_alerts, get_hub_risk, get_weather_stat, list_hubs, rank_hubs
from app.tools.base import Tool, ToolError

log = logging.getLogger(__name__)

TOOLS: dict[str, Tool] = {
    t.name: t for t in (list_hubs.TOOL, rank_hubs.TOOL, compare_hubs.TOOL, get_hub_risk.TOOL, get_weather_stat.TOOL,
              get_active_alerts.TOOL)
}


def definitions() -> list[dict[str, Any]]:
    """Anthropic tool definitions; input_schema comes from the Pydantic input model."""
    return [{"name": t.name, "description": t.description, "input_schema": t.input_model.model_json_schema()}
            for t in TOOLS.values()]


def call(name: str, raw_input: dict[str, Any], conn: sqlite3.Connection) -> tuple[str, bool]:
    """Run a tool. Returns (JSON content, is_error)."""
    tool = TOOLS.get(name)
    if tool is None:
        return _error("unknown_tool", f"No tool named {name!r}.", {"tools": list(TOOLS)})
    try:
        args = tool.input_model.model_validate(raw_input)
        return tool.run(args, conn).model_dump_json(), False
    except ValidationError as e:
        return _error("invalid_input", "Tool input failed validation.",
                      {"errors": e.errors(include_url=False, include_context=False)})
    except ToolError as e:
        return _error(e.error, e.message, e.details)
    except Exception:
        log.exception("tool %s failed", name)
        return _error("internal_error", f"Tool {name!r} failed unexpectedly.")


def _error(error: str, message: str, details: dict[str, object] | None = None) -> tuple[str, bool]:
    return ToolErrorBody(error=error, message=message, details=details or {}).model_dump_json(), True
