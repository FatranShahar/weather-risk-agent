import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from app import config
from app.db import connect
from app.ingest import nri


@pytest.fixture(scope="session")
def conn(tmp_path_factory: pytest.TempPathFactory) -> Iterator[sqlite3.Connection]:
    """SQLite built from the committed subset + hubs.json (no zip, no network)."""
    path: Path = tmp_path_factory.mktemp("db") / "test.db"
    c = connect(path)
    nri.ingest(c, config.NRI_SUBSET_PATH, config.HUBS_PATH)
    yield c
    c.close()
