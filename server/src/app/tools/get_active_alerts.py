import sqlite3

from app.ingest.nws import SOURCE
from app.models import GetActiveAlertsInput, GetActiveAlertsOutput
from app.tools.base import alerts_fetched_at, all_hubs, current, risk


class GetActiveAlerts:
    name = "get_active_alerts"
    description = (
        "Which hubs are under an active NWS weather alert right now, with each hub's baseline vs current composite "
        "(current = baseline escalated by the alerts) and the alerts (event, severity, expires). Lists only hubs with "
        "alerts; `hubs_checked` says how many hubs were checked. Optionally filter by US Census region."
    )
    input_model = GetActiveAlertsInput

    def run(self, args: GetActiveAlertsInput, conn: sqlite3.Connection) -> GetActiveAlertsOutput:
        hubs = all_hubs(conn, args.region)
        cur = [current(conn, h, risk(conn, h)) for h in hubs]
        return GetActiveAlertsOutput(source=SOURCE, alerts_fetched_at=alerts_fetched_at(conn), hubs_checked=len(hubs),
                                     hubs_with_alerts=[c for c in cur if c.alerts])


TOOL = GetActiveAlerts()
