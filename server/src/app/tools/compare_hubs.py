import sqlite3

from app.models import CompareHubsInput, CompareHubsOutput
from app.scoring import GROUPS
from app.tools.base import nri_source, only_groups, resolve_hub, risk


class CompareHubs:
    name = "compare_hubs"
    description = (
        "Compare 2-5 hubs side by side: per hazard group score, inputs, composite and dominant hazard. "
        "`hub_ids` accepts hub ids or exact city names. `hazards` names the groups the question is about."
    )
    input_model = CompareHubsInput

    def run(self, args: CompareHubsInput, conn: sqlite3.Connection) -> CompareHubsOutput:
        hubs = [risk(conn, resolve_hub(conn, ref)) for ref in args.hub_ids]
        if args.hazards:
            hubs = [only_groups(r, args.hazards) for r in hubs]
        return CompareHubsOutput(source=nri_source(conn), focus=args.hazards or list(GROUPS), hubs=hubs)


TOOL = CompareHubs()
