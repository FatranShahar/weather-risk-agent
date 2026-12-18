import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from app import config
from app.db import connect
from app.ingest import nri


@pytest.fixture(scope="session")
def db_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """SQLite built from the committed subset + hubs.json (no zip, no network)."""
    path: Path = tmp_path_factory.mktemp("db") / "test.db"
    c = connect(path)
    nri.ingest(c, config.NRI_SUBSET_PATH, config.HUBS_PATH)
    c.close()
    return path


@pytest.fixture(scope="session")
def conn(db_path: Path) -> Iterator[sqlite3.Connection]:
    c = connect(db_path)
    yield c
    c.close()
