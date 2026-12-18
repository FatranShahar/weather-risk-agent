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
    area_sq_mi  REAL NOT NULL,  -- NRI AREA; IFLD is ranked on afreq / area_sq_mi
    hazard_code TEXT NOT NULL,
    afreq       REAL,           -- NULL when status = 'missing'
    rating      TEXT NOT NULL,  -- NRI *_RISKR as published
    status      TEXT NOT NULL CHECK (status IN ('ok', 'missing', 'not_applicable')),
    pctl        REAL,           -- NULL when status = 'missing'; full precision (tools floor to 1 decimal)
    PRIMARY KEY (county_fips, hazard_code)
);
CREATE TABLE IF NOT EXISTS daily_weather (   -- Open-Meteo archive cache; NULL = missing, never 0
    hub_id      TEXT NOT NULL,
    date        TEXT NOT NULL,  -- local date at the hub (timezone=auto)
    snowfall_cm REAL,
    tmin_c      REAL,
    fetched_at  TEXT NOT NULL,
    PRIMARY KEY (hub_id, date)
);
CREATE TABLE IF NOT EXISTS nws_alerts (   -- the active set at the last refresh (replaced each run)
    id          TEXT NOT NULL,              -- NWS alert id
    county_fips TEXT NOT NULL CHECK (length(county_fips) = 5),  -- from geocode.SAME minus its first digit
    event       TEXT NOT NULL,
    severity    TEXT NOT NULL,              -- Extreme | Severe | Moderate | Minor | Unknown
    onset       TEXT,
    expires     TEXT,
    fetched_at  TEXT NOT NULL,
    raw_json    TEXT NOT NULL,              -- trimmed properties (headline, status, urgency, ...)
    PRIMARY KEY (id, county_fips)
);
CREATE INDEX IF NOT EXISTS nws_alerts_county ON nws_alerts (county_fips);
CREATE TABLE IF NOT EXISTS hub_scores (      -- one snapshot per hub per refresh
    hub_id             TEXT NOT NULL,
    computed_at        TEXT NOT NULL,
    baseline_composite REAL,
    current_composite  REAL,
    current_band       TEXT,
    dominant_hazard    TEXT,
    completeness       REAL NOT NULL,
    components_json    TEXT NOT NULL,       -- baseline and current group scores + active alerts
    PRIMARY KEY (hub_id, computed_at)
);
CREATE TABLE IF NOT EXISTS alerts (          -- a hub's current band changed between two refreshes
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    hub_id             TEXT NOT NULL,
    created_at         TEXT NOT NULL,
    old_band           TEXT,
    new_band           TEXT,
    baseline_composite REAL,
    current_composite  REAL,
    reason_json        TEXT NOT NULL,       -- active alerts behind the change
    webhook_status     TEXT NOT NULL        -- not_configured | sent <code> | failed: <error>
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
    conn.execute("PRAGMA journal_mode=WAL")  # readers (chat) don't block the refresh writer
    conn.executescript(SCHEMA)
    return conn


def fetch_hubs(conn: sqlite3.Connection, region: str | None = None) -> list[sqlite3.Row]:
    sql = "SELECT * FROM hubs" + (" WHERE region = ?" if region else "") + " ORDER BY hub_id"
    return conn.execute(sql, (region,) if region else ()).fetchall()


def nri_release(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT group_concat(DISTINCT nri_ver) FROM nri_county").fetchone()
    return row[0] or "unknown"


def fetch_nri(conn: sqlite3.Connection, county_fips: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT hazard_code, afreq, pctl, rating, status FROM nri_county WHERE county_fips = ?", (county_fips,)
    ).fetchall()
