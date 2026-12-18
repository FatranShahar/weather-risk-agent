import sqlite3

from app.models import GetHubRiskInput, GetHubRiskOutput
from app.tools.base import nri_source, resolve_hub, risk


class GetHubRisk:
    name = "get_hub_risk"
    description = (
        "Full weather-exposure breakdown for one hub: each hazard group's score, the NRI inputs behind it "
        "(frequency, percentile, rating, method), composite, dominant hazard and completeness. "
        "Use to explain why a hub's risk is high or low. `hub_id` accepts a hub id or exact city name."
    )
    input_model = GetHubRiskInput

    def run(self, args: GetHubRiskInput, conn: sqlite3.Connection) -> GetHubRiskOutput:
        return GetHubRiskOutput(source=nri_source(conn), risk=risk(conn, resolve_hub(conn, args.hub_id)))


TOOL = GetHubRisk()
