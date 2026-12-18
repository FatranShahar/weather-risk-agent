import sqlite3

from app.models import ListHubsInput, ListHubsOutput
from app.tools.base import all_hubs


class ListHubs:
    name = "list_hubs"
    description = (
        "List the company's distribution hubs (id, city, state, county FIPS, US Census region). "
        "Use to find hub ids or which hubs are in a region."
    )
    input_model = ListHubsInput

    def run(self, args: ListHubsInput, conn: sqlite3.Connection) -> ListHubsOutput:
        return ListHubsOutput(hubs=all_hubs(conn, args.region))


TOOL = ListHubs()
