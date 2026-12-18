import sqlite3

from app.models import HubRisk, RankHubsInput, RankHubsOutput
from app.tools.base import all_hubs, nri_source, only_groups, risk


class RankHubs:
    name = "rank_hubs"
    description = (
        "Rank hubs by long-term structural weather exposure (FEMA NRI national percentiles, 0-100). "
        "Give `hazard` to rank by one hazard group (winter, hurricane, flood, tornado); omit it to rank "
        "by composite (= the hub's highest group score). Optionally filter by US Census region."
    )
    input_model = RankHubsInput

    def run(self, args: RankHubsInput, conn: sqlite3.Connection) -> RankHubsOutput:
        risks = [risk(conn, h) for h in all_hubs(conn, args.region)]

        def score(r: HubRisk) -> float | None:
            if args.hazard is None:
                return r.composite
            return next(s.score for s in r.hazards if s.group == args.hazard)

        risks.sort(key=lambda r: (score(r) is None, -(score(r) or 0.0), r.hub.hub_id))
        top = risks[: args.top_n]
        if args.hazard is not None:
            top = [only_groups(r, [args.hazard]) for r in top]
        return RankHubsOutput(source=nri_source(conn), ranked_by=args.hazard or "composite", region=args.region,
                              results=top)


TOOL = RankHubs()
