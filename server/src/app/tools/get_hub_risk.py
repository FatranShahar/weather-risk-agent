import sqlite3

from app.models import GetHubRiskInput, GetHubRiskOutput
from app.tools.base import current, nri_source, resolve_hub, risk


class GetHubRisk:
    name = "get_hub_risk"
    description = (
        "Full weather-exposure breakdown for one hub: the hub (county, location), each hazard group's score, "
        "the NRI inputs behind it (national percentile, method), composite, dominant hazard and completeness. "
        "Also the current layer: baseline vs current composite and the active NWS alerts behind any escalation. "
        "Use to explain why a hub's risk is high or low. `hub_id` accepts a hub id or exact city name."
    )
    input_model = GetHubRiskInput

    def run(self, args: GetHubRiskInput, conn: sqlite3.Connection) -> GetHubRiskOutput:
        hub = resolve_hub(conn, args.hub_id)
        r = risk(conn, hub)
        return GetHubRiskOutput(source=nri_source(conn), hub=hub, risk=r, current=current(conn, hub, r))


TOOL = GetHubRisk()
