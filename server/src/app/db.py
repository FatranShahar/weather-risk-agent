"""sqlite3 connection + schema creation."""

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS hubs (
    hub_id      TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    city        TEXT NOT NULL,
    state       TEXT NOT NULL,
    county_fips TEXT NOT NULL CHECK (length(county_fips) = 5),
    county_name TEXT NOT NULL,
    lat         REAL NOT NULL,
    lon         REAL NOT NULL,
    region      TEXT NOT NULL,
    criticality TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS nri_county (
    county_fips TEXT NOT NULL CHECK (length(county_fips) = 5),
    state       TEXT NOT NULL,
    county_name TEXT NOT NULL,
    nri_ver     TEXT NOT NULL,
    hazard_code TEXT NOT NULL,
    afreq       REAL,           -- NULL when status = 'missing'
    rating      TEXT NOT NULL,  -- NRI *_RISKR as published
    status      TEXT NOT NULL CHECK (status IN ('ok', 'missing', 'not_applicable')),
    pctl        REAL,           -- NULL when status = 'missing'
    PRIMARY KEY (county_fips, hazard_code)
);
CREATE TABLE IF NOT EXISTS daily_weather (
    hub_id      TEXT NOT NULL,
    date        TEXT NOT NULL,
    snowfall_cm REAL,
    precip_mm   REAL,
    tmin_c      REAL,
    tmax_c      REAL,
    PRIMARY KEY (hub_id, date)
);
CREATE TABLE IF NOT EXISTS nws_alerts (
    id          TEXT PRIMARY KEY,
    county_fips TEXT,
    event       TEXT,
    severity    TEXT,
    onset       TEXT,
    expires     TEXT,
    fetched_at  TEXT NOT NULL,
    raw_json    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hub_scores (
    hub_id          TEXT NOT NULL,
    computed_at     TEXT NOT NULL,
    composite       REAL,
    dominant_hazard TEXT,
    completeness    REAL NOT NULL,
    components_json TEXT NOT NULL,
    PRIMARY KEY (hub_id, computed_at)
);
CREATE TABLE IF NOT EXISTS refresh_runs (
    source      TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    status      TEXT NOT NULL,
    rows        INTEGER
);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn
