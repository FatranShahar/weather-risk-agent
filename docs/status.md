# Weather Risk Intelligence Agent: status review

Generated 2026-12-18 22:34 (Asia/Jerusalem) from the repo at HEAD `a730fcf`. Working tree: has changes: M .env.example;  M CLAUDE.md;  M DECISIONS.md;  M PLAN.md;  M README.md;  M docs/ARCHITECTURE.md;  M docs/status.html;  M docs/status.md;  M evals/cases.yaml;  M evals/run_evals.py;  M scripts/gen_status.py;  M server/pyproject.toml;  M server/src/app/chat/mock_client.py;  M server/src/app/chat/system_prompt.md;  M server/src/app/config.py;  M server/src/app/db.py;  M server/src/app/ingest/__main__.py;  M server/src/app/main.py;  M server/src/app/models.py;  M server/src/app/scoring.py;  M server/src/app/tools/base.py;  M server/src/app/tools/compare_hubs.py;  M server/src/app/tools/get_hub_risk.py;  M server/src/app/tools/registry.py;  M server/tests/test_agent_loop.py;  M server/tests/test_api.py;  M server/tests/test_tools.py;  M server/uv.lock; ?? evals/results/live_20261218_222809.json; ?? server/src/app/ingest/nws.py; ?? server/src/app/refresh.py; ?? server/src/app/tools/get_active_alerts.py; ?? server/tests/test_current.py. Every fact below was collected by the generator at that time from git, the SQLite DB, the code (imports), pytest, and the eval results files. Anything that could not be checked is marked “unverified”.

## 1. Time

|  | value |
|---|---|
| Start | 2026-12-18 10:00 Asia/Jerusalem (given) |
| Deadline | 2026-12-19 10:00 Asia/Jerusalem (start + 24h) |
| Now | 2026-12-18 22:34 |
| Elapsed | 12h 34m (52% of 24h) |
| Remaining | 11h 25m |
| Last commit | a730fcf at 2026-12-18 22:20 (0h 13m ago) |

### Commit timeline (git log)

| hash | time (Asia/Jerusalem) | message | since previous commit |
|---|---|---|---|
| 86686e1 | 2026-12-18 13:29 | step 0: plan, scaffold, smoke test passing | 3h 29m (since start) |
| dad66cb | 2026-12-18 14:09 | step 1: NRI ingest + hubs | 0h 39m |
| 80a647c | 2026-12-18 15:30 | steps 2-3: scoring + tools | 1h 21m |
| 3cc524a | 2026-12-18 16:01 | step 4: agent loop + submit_answer | 0h 30m |
| da3bad8 | 2026-12-18 16:15 | step 5: weather stat (Q3) | 0h 13m |
| 71d168b | 2026-12-18 16:35 | step 7: evals | 0h 20m |
| 8314413 | 2026-12-18 19:04 | trace on failure + leaner tool output (Q4 loop not fixed) | 2h 29m |
| 8eba085 | 2026-12-18 19:08 | loop guard for repeated tool calls (+ probe findings) | 0h 03m |
| 90b7425 | 2026-12-18 19:17 | forced final answer on repeat + hub list in prompt | 0h 09m |
| 84633ba | 2026-12-18 19:28 | step 8: frontend + health + run.ps1 + cross-turn grounding | 0h 10m |
| 10c3fd0 | 2026-12-18 19:52 | step 9: README, ARCHITECTURE, session export | 0h 24m |
| a730fcf | 2026-12-18 22:20 | session: main transcript with client assignment text redacted | 2h 28m |

The first interval is measured from the 10:00 start. Work before the first commit (planning, scaffold, NRI download) is not visible in git.

## 2. What we have

### Build steps (PLAN.md)

| # | PLAN.md step | status | commit | evidence |
|---|---|---|---|---|
| 0 | **API smoke test**: NRI CSV download + columns, Open-Meteo Denver 2025, NWS alerts with User-Agent. | done | 86686e1 | smoke test passing (commit message); script re-run unverified in this review |
| 1 | hubs.json + SQLite schema + NRI ingest + percentile computation. Ingest reads the committed `data/nri_counties | done | dad66cb | 10 test functions at commit; nri_county rows now: 22624 |
| 2 | scoring.py + unit tests (incl. missing data, ties). | done | 80a647c | 29 test functions at commit |
| 3 | Tools + tests without the LLM. | done | 80a647c | 6 tools registered now |
| 4 | Agent loop + structured final answer (AgentAnswer) → vertical slice: Q1 end-to-end. | done | 3cc524a | 46 test functions at commit; commit message still says submit_answer, superseded by output_config.format (DECISIONS.md) |
| 5 | Open-Meteo ingest + `get_weather_stat` → Q3. | done | da3bad8 | 57 test functions at commit; daily_weather rows now: 4380 |
| 6 | Q2, Q4, follow-ups (conversation history per session). Folded into steps 4, 5 and 7 (tools + loop in 4, follow | folded into 4, 5, 7 | — | Q2 passes live; Q4 fails live (see Gaps) |
| 7 | Evals runner. | done | 71d168b | mock: 9/9 cases passed, 33/33 checks passed / live: 9/9 cases passed, 33/33 checks passed |
| 8 | Frontend wired to `/chat`: example questions (Q1–Q4), New chat, full history per request, structured details p | done | 84633ba | App.tsx: title, 4 example questions, New chat, structured details (type, hubs, tools, assumptions, caveats), header mode from GET /api/health; `npm run build` not run by the generator; visual check: unverified |
| 9 | README + ARCHITECTURE.md + session export. | partial | 10c3fd0 | session/planning-chat/ empty (claude.ai planning chat, added by the user) |
| 10 | Bonus: NWS alerts ingest + two-layer score (baseline / current) + scheduled refresh + band-change alert (table | done | pending (this commit) | ingest/nws.py: True; nws_alerts rows: 1142; hub_scores snapshots: 48; alerts (band changes): 0; refresh runs: 4 ok; deploy: not started |

Test counts per commit are `def test_` functions in server/tests at that commit (git grep), not collected pytest items: parametrized tests count once.

### pytest (run now)

```text
$ cd server; uv run pytest -q
113 passed in 3.48s
```

### Latest mock eval

File `evals/results/mock_20261218_222637.json` (not committed, gitignored), run at 2026-12-18T22:26:37, model n/a (mock). **mock: 9/9 cases passed, 33/33 checks passed**

| case | result | seconds | checks | failed check detail |
|---|---|---|---|---|
| q1_midwest_winter | PASS | 0.0 | 5/5 | — |
| q2_miami_vs_houston | PASS | 0.0 | 4/4 | — |
| q3_denver_snow_days | PASS | 0.0 | 5/5 | — |
| q4_dallas_why | PASS | 0.0 | 4/4 | — |
| followup_chicago_after_q1 | PASS | 0.0 | 2/2 | — |
| followup_freezing_after_q3 | PASS | 0.0 | 5/5 | — |
| out_of_scope_new_hub | PASS | 0.0 | 3/3 | — |
| unknown_hub_boise | PASS | 0.0 | 2/2 | — |
| active_alerts_now | PASS | 0.0 | 3/3 | — |

### Latest live eval

File `evals/results/live_20261218_222809.json` (not committed, gitignored), run at 2026-12-18T22:28:09, model claude-sonnet-5-5. **live: 9/9 cases passed, 33/33 checks passed**

| case | result | seconds | checks | failed check detail |
|---|---|---|---|---|
| q1_midwest_winter | PASS | 16.2 | 5/5 | — |
| q2_miami_vs_houston | PASS | 7.9 | 4/4 | — |
| q3_denver_snow_days | PASS | 3.6 | 5/5 | — |
| q4_dallas_why | PASS | 6.1 | 4/4 | — |
| followup_chicago_after_q1 | PASS | 26.5 | 2/2 | — |
| followup_freezing_after_q3 | PASS | 10.3 | 5/5 | — |
| out_of_scope_new_hub | PASS | 2.6 | 3/3 | — |
| unknown_hub_boise | PASS | 4.6 | 2/2 | — |
| active_alerts_now | PASS | 6.1 | 3/3 | — |

## 3. Data

Database: `data/app.db` (gitignored). Schema from `sqlite_master`, columns from `PRAGMA table_info`.

### Tables

| table | rows | columns (name type, PK marked) |
|---|---|---|
| alerts | 0 | id INTEGER PK, hub_id TEXT NOT NULL, created_at TEXT NOT NULL, old_band TEXT, new_band TEXT, baseline_composite REAL, current_composite REAL, reason_json TEXT NOT NULL, webhook_status TEXT NOT NULL |
| daily_weather | 4,380 | hub_id TEXT PK NOT NULL, date TEXT PK NOT NULL, snowfall_cm REAL, tmin_c REAL, fetched_at TEXT NOT NULL |
| hub_scores | 48 | hub_id TEXT PK NOT NULL, computed_at TEXT PK NOT NULL, baseline_composite REAL, current_composite REAL, current_band TEXT, dominant_hazard TEXT, completeness REAL NOT NULL, components_json TEXT NOT NULL |
| hubs | 12 | hub_id TEXT PK, name TEXT NOT NULL, city TEXT NOT NULL, state TEXT NOT NULL, county_fips TEXT NOT NULL, county_name TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL, region TEXT NOT NULL, criticality TEXT NOT NULL |
| nri_county | 22,624 | county_fips TEXT PK NOT NULL, state TEXT NOT NULL, county_name TEXT NOT NULL, nri_ver TEXT NOT NULL, area_sq_mi REAL NOT NULL, hazard_code TEXT PK NOT NULL, afreq REAL, rating TEXT NOT NULL, status TEXT NOT NULL, pctl REAL |
| nws_alerts | 1,142 | id TEXT PK NOT NULL, county_fips TEXT PK NOT NULL, event TEXT NOT NULL, severity TEXT NOT NULL, onset TEXT, expires TEXT, fetched_at TEXT NOT NULL, raw_json TEXT NOT NULL |
| refresh_runs | 6 | source TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL, rows INTEGER |
| sqlite_sequence | 0 | name (none), seq (none) |

### Full DDL (sqlite_master)

```sql
CREATE INDEX nws_alerts_county ON nws_alerts (county_fips);

CREATE TABLE alerts (          -- a hub's current band changed between two refreshes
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

CREATE TABLE daily_weather (   -- Open-Meteo archive cache; NULL = missing, never 0
    hub_id      TEXT NOT NULL,
    date        TEXT NOT NULL,  -- local date at the hub (timezone=auto)
    snowfall_cm REAL,
    tmin_c      REAL,
    fetched_at  TEXT NOT NULL,
    PRIMARY KEY (hub_id, date)
);

CREATE TABLE hub_scores (      -- one snapshot per hub per refresh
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

CREATE TABLE hubs (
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

CREATE TABLE nri_county (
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

CREATE TABLE nws_alerts (   -- the active set at the last refresh (replaced each run)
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

CREATE TABLE refresh_runs (
    source      TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    status      TEXT NOT NULL,
    rows        INTEGER
);

CREATE TABLE sqlite_sequence(name,seq);
```

### Sample rows (first 3 per table)

`alerts`: 0 rows.

| daily_weather: hub_id | date | snowfall_cm | tmin_c | fetched_at |
|---|---|---|---|---|
| ATL | 2025-01-01 | 0.0 | 1.9 | 2026-12-18T20:26:10.214080+00:00 |
| ATL | 2025-01-02 | 0.0 | -2.0 | 2026-12-18T20:26:10.214080+00:00 |
| ATL | 2025-01-03 | 0.0 | 0.2 | 2026-12-18T20:26:10.214080+00:00 |

| hub_scores: hub_id | computed_at | baseline_composite | current_composite | current_band | dominant_hazard | completeness | components_json |
|---|---|---|---|---|---|---|---|
| ATL | 2026-12-18T20:26:15.385680+00:00 | 88.8 | 88.8 | High | flood | 1.0 | {"baseline": {"winter": 43.9, "hurricane": 71.5, "flood":... |
| CHI | 2026-12-18T20:26:15.385680+00:00 | 97.5 | 97.5 | Extreme | tornado | 1.0 | {"baseline": {"winter": 67.2, "hurricane": 40.3, "flood":... |
| CMH | 2026-12-18T20:26:15.385680+00:00 | 92.8 | 92.8 | Extreme | flood | 1.0 | {"baseline": {"winter": 64.9, "hurricane": 31.2, "flood":... |

| hubs: hub_id | name | city | state | county_fips | county_name | lat | lon | region | criticality |
|---|---|---|---|---|---|---|---|---|---|
| CHI | Chicago Hub | Chicago | IL | 17031 | Cook | 41.8781 | -87.6298 | Midwest | high |
| IND | Indianapolis Hub | Indianapolis | IN | 18097 | Marion | 39.7684 | -86.1581 | Midwest | medium |
| CMH | Columbus Hub | Columbus | OH | 39049 | Franklin | 39.9612 | -82.9988 | Midwest | medium |

| nri_county: county_fips | state | county_name | nri_ver | area_sq_mi | hazard_code | afreq | rating | status | pctl |
|---|---|---|---|---|---|---|---|---|---|
| 01001 | AL | Autauga | December 2025 | 610.47050844 | WNTW | 1.368421052631578 | Very Low | ok | 9.79643765903308 |
| 01003 | AL | Baldwin | December 2025 | 2047.7387747700002 | WNTW | 0.686210809845523 | Relatively Low | ok | 5.693384223918575 |
| 01005 | AL | Barbour | December 2025 | 913.6465111800001 | WNTW | 0.842105263157892 | Very Low | ok | 6.743002544529262 |

| nws_alerts: id | county_fips | event | severity | onset | expires | fetched_at | raw_json |
|---|---|---|---|---|---|---|---|
| urn:oid:2.49.0.1.840.0.ff7f030c12fc14b9ff801b3c61f6e367ef... | 12086 | Flood Advisory | Minor | 2026-12-18T15:24:00-05:00 | 2026-12-18T16:30:00-05:00 | 2026-12-18T20:29:49+00:00 | {"headline": "Flood Advisory issued December 18 at 3:24PM... |
| urn:oid:2.49.0.1.840.0.9fa24fe6ed46d5cd38e0c3eb6ff2b1b4e6... | 77551 | Small Craft Advisory | Minor | 2026-12-19T00:00:00-06:00 | 2026-12-19T04:30:00-06:00 | 2026-12-18T20:29:49+00:00 | {"headline": "Small Craft Advisory issued December 18 at ... |
| urn:oid:2.49.0.1.840.0.9fa24fe6ed46d5cd38e0c3eb6ff2b1b4e6... | 77553 | Small Craft Advisory | Minor | 2026-12-19T00:00:00-06:00 | 2026-12-19T04:30:00-06:00 | 2026-12-18T20:29:49+00:00 | {"headline": "Small Craft Advisory issued December 18 at ... |

| refresh_runs: source | started_at | finished_at | status | rows |
|---|---|---|---|---|
| nri | 2026-12-18T20:26:09.067514+00:00 | 2026-12-18T20:26:09.215024+00:00 | ok | 22624 |
| open_meteo | 2026-12-18T20:26:09.795044+00:00 | 2026-12-18T20:26:13.729172+00:00 | ok | 4380 |
| refresh | 2026-12-18T20:26:14+00:00 | 2026-12-18T20:26:15+00:00 | ok | 1142 |

`sqlite_sequence`: 0 rows.

No secrets are stored in any table (no keys or contact data); long values are cut at 60 characters.

### ER diagram

Declared foreign keys: none. The relations below are join keys used in the code, not declared FKs.

```mermaid
erDiagram
    alerts {
        INTEGER id PK
        TEXT hub_id
        TEXT created_at
        TEXT old_band
        TEXT new_band
        REAL baseline_composite
        REAL current_composite
        TEXT reason_json
        TEXT webhook_status
    }
    daily_weather {
        TEXT hub_id PK
        TEXT date PK
        REAL snowfall_cm
        REAL tmin_c
        TEXT fetched_at
    }
    hub_scores {
        TEXT hub_id PK
        TEXT computed_at PK
        REAL baseline_composite
        REAL current_composite
        TEXT current_band
        TEXT dominant_hazard
        REAL completeness
        TEXT components_json
    }
    hubs {
        TEXT hub_id PK
        TEXT name
        TEXT city
        TEXT state
        TEXT county_fips
        TEXT county_name
        REAL lat
        REAL lon
        TEXT region
        TEXT criticality
    }
    nri_county {
        TEXT county_fips PK
        TEXT state
        TEXT county_name
        TEXT nri_ver
        REAL area_sq_mi
        TEXT hazard_code PK
        REAL afreq
        TEXT rating
        TEXT status
        REAL pctl
    }
    nws_alerts {
        TEXT id PK
        TEXT county_fips PK
        TEXT event
        TEXT severity
        TEXT onset
        TEXT expires
        TEXT fetched_at
        TEXT raw_json
    }
    refresh_runs {
        TEXT source
        TEXT started_at
        TEXT finished_at
        TEXT status
        INTEGER rows
    }
    sqlite_sequence {
        ANY name
        ANY seq
    }
    hubs ||--o{ nri_county : "county_fips (7 hazard rows)"
    hubs ||--o{ daily_weather : "hub_id"
    hubs ||--o{ hub_scores : "hub_id (table empty)"
    nri_county ||--o{ nws_alerts : "county_fips (table empty)"
```

### nri_county status counts

| status | rows |
|---|---|
| missing | 528 |
| not_applicable | 3624 |
| ok | 18472 |

| hazard_code | status | rows |
|---|---|---|
| CFLD | missing | 88 |
| CFLD | not_applicable | 2644 |
| CFLD | ok | 500 |
| CWAV | missing | 88 |
| CWAV | ok | 3144 |
| HRCN | missing | 88 |
| HRCN | not_applicable | 747 |
| HRCN | ok | 2397 |
| IFLD | missing | 88 |
| IFLD | ok | 3144 |
| ISTM | not_applicable | 231 |
| ISTM | ok | 3001 |
| TRND | missing | 88 |
| TRND | ok | 3144 |
| WNTW | missing | 88 |
| WNTW | not_applicable | 2 |
| WNTW | ok | 3142 |

### daily_weather coverage

| hub_id | first date | last date | rows | snowfall NULL | tmin NULL |
|---|---|---|---|---|---|
| ATL | 2025-01-01 | 2025-12-31 | 365 | 0 | 0 |
| CHI | 2025-01-01 | 2025-12-31 | 365 | 0 | 0 |
| CMH | 2025-01-01 | 2025-12-31 | 365 | 0 | 0 |
| DAL | 2025-01-01 | 2025-12-31 | 365 | 0 | 0 |
| DEN | 2025-01-01 | 2025-12-31 | 365 | 0 | 0 |
| HOU | 2025-01-01 | 2025-12-31 | 365 | 0 | 0 |
| IND | 2025-01-01 | 2025-12-31 | 365 | 0 | 0 |
| MCI | 2025-01-01 | 2025-12-31 | 365 | 0 | 0 |
| MEM | 2025-01-01 | 2025-12-31 | 365 | 0 | 0 |
| MIA | 2025-01-01 | 2025-12-31 | 365 | 0 | 0 |
| MSP | 2025-01-01 | 2025-12-31 | 365 | 0 | 0 |
| ONT | 2025-01-01 | 2025-12-31 | 365 | 0 | 0 |

### Files under data/

| path | git | size |
|---|---|---|
| data/app.db | gitignored | 3,702,784 B |
| data/hubs.json | committed | 2,488 B |
| data/nri_counties_subset.csv | committed | 838,747 B |
| data/nri_counties_subset.meta.json | committed | 703 B |
| data/raw/NRI_Table_Counties.zip | gitignored | 24,966,535 B |

### Data sources

| source | what we use | refresh method | provenance |
|---|---|---|---|
| FEMA National Risk Index (county table) | 7 *_AFREQ + *_RISKR columns (WNTW, ISTM, CWAV, HRCN, IFLD, CFLD, TRND) and AREA, 3232 counties | One-time seed: `python -m app.ingest nri` rebuilds the committed subset from data/raw zip when present | data/nri_counties_subset.meta.json: version 1.20.0 (December 2025), downloaded 2026-12-18, zip sha256 b99dae90a317… |
| Open-Meteo Archive API | daily snowfall_sum (cm), temperature_2m_min (°C) at hub lat/lon, timezone=auto | On demand on cache miss + CLI prefetch `python -m app.ingest open_meteo --year 2025` | daily_weather.fetched_at per row; tool source string: “Open-Meteo historical archive (reanalysis model data, not station observations)” |
| NWS api.weather.gov alerts | active alerts per county (geocode.SAME) → current score layer | APScheduler every 1440 min + POST /api/admin/refresh + CLI `python -m app.ingest refresh` | nws_alerts.fetched_at; refresh_runs (source=refresh); 1142 active alert-county rows |
| data/hubs.json (mock) | 12 hubs, county FIPS mapped manually | Loaded on NRI ingest, validated against NRI county names | hand-written, committed |

## 4. API

### HTTP endpoints

| method | path | handler |
|---|---|---|
| GET | /api/health | health |
| POST | /api/admin/refresh | admin_refresh |
| GET | /api/alerts | alerts |
| POST | /api/chat | chat |

FastAPI also serves its built-in routes: `/openapi.json`, `/docs`, `/docs/oauth2-redirect`, `/redoc`. CORS allows http://localhost:5173.

Request body (`ChatRequest`) JSON schema:

```json
{
  "$defs": {
    "ChatMessage": {
      "properties": {
        "role": {
          "enum": [
            "user",
            "assistant"
          ],
          "title": "Role",
          "type": "string"
        },
        "content": {
          "minLength": 1,
          "title": "Content",
          "type": "string"
        }
      },
      "required": [
        "role",
        "content"
      ],
      "title": "ChatMessage",
      "type": "object"
    }
  },
  "properties": {
    "messages": {
      "items": {
        "$ref": "#/$defs/ChatMessage"
      },
      "minItems": 1,
      "title": "Messages",
      "type": "array"
    }
  },
  "required": [
    "messages"
  ],
  "title": "ChatRequest",
  "type": "object"
}
```

Response body (`ChatResponse`) JSON schema (`structured` is `AgentAnswer`, below):

```json
{
  "$defs": {
    "AgentAnswer": {
      "additionalProperties": false,
      "properties": {
        "answer": {
          "description": "Answer for the analyst. Every number in it must appear in a tool result.",
          "title": "Answer",
          "type": "string"
        },
        "question_type": {
          "enum": [
            "rank",
            "compare",
            "stat",
            "explain",
            "out_of_scope"
          ],
          "title": "Question Type",
          "type": "string"
        },
        "hubs_referenced": {
          "description": "hub_ids mentioned in the answer",
          "items": {
            "type": "string"
          },
          "title": "Hubs Referenced",
          "type": "array"
        },
        "tools_used": {
          "description": "names of the tools called for this answer",
          "items": {
            "type": "string"
          },
          "title": "Tools Used",
          "type": "array"
        },
        "assumptions": {
          "items": {
            "type": "string"
          },
          "title": "Assumptions",
          "type": "array"
        },
        "caveats": {
          "description": "include every caveat string returned by the tools that applies",
          "items": {
            "type": "string"
          },
          "title": "Caveats",
          "type": "array"
        }
      },
      "required": [
        "answer",
        "question_type",
        "hubs_referenced",
        "tools_used",
        "assumptions",
        "caveats"
      ],
      "title": "AgentAnswer",
      "type": "object"
    }
  },
  "properties": {
    "reply": {
      "title": "Reply",
      "type": "string"
    },
    "structured": {
      "$ref": "#/$defs/AgentAnswer"
    }
  },
  "required": [
    "reply",
    "structured"
  ],
  "title": "ChatResponse",
  "type": "object"
}
```

### Error codes (probed now with FastAPI TestClient)

| request / condition | status | body |
|---|---|---|
| valid Q1 (mock client) | 200 | keys=['reply', 'structured'] |
| {"messages": []} | 400 | {"detail": "Invalid request: messages: List should have at least 1 item after validation, not 0"} |
| {"foo": 1} | 400 | {"detail": "Invalid request: messages: Field required"} |
| client raises UpstreamError | 502 | {"detail": "probe"} |
| client raises RuntimeError | 500 | {"detail": "Internal server error."} |

Handlers registered in app/main.py: RequestValidationError and InvalidChatRequest → 400, UpstreamError → 502, Exception → 500. Body is always `{"detail": ...}`.

### Tools (from the registry)

| tool | description | used in eval cases (mock) | used in eval cases (live) | acceptance question |
|---|---|---|---|---|
| list_hubs | List the company's distribution hubs (id, city, state, county FIPS, US Census region). Use to find hub ids or which hubs are in a region. | — | — | none (supporting) |
| rank_hubs | Rank hubs by long-term structural weather exposure (FEMA NRI national percentiles, 0-100). Give `hazard` to rank by one hazard group (winter, hurricane, flood, tornado); omit it to rank by composite (= the hub's highest group score). Optionally filter by US Census region. | q1_midwest_winter | q1_midwest_winter | Q1 |
| compare_hubs | Compare 2-5 hubs side by side: per hazard group score, inputs, composite and dominant hazard, plus each hub's baseline vs current composite and active NWS alerts. `hub_ids` accepts hub ids or exact city names. `hazards` names the groups the question is about. | q2_miami_vs_houston | q2_miami_vs_houston | Q2 |
| get_hub_risk | Full weather-exposure breakdown for one hub: the hub (county, location), each hazard group's score, the NRI inputs behind it (national percentile, method), composite, dominant hazard and completeness. Also the current layer: baseline vs current composite and the active NWS alerts behind any escalation. Use to explain why a hub's risk is high or low. `hub_id` accepts a hub id or exact city name. | q4_dallas_why, followup_chicago_after_q1, unknown_hub_boise | q1_midwest_winter, q4_dallas_why, followup_chicago_after_q1, unknown_hub_boise | Q1, Q4 |
| get_weather_stat | Share of days in a calendar year at a hub's location that were snow days or freezing days, from daily Open-Meteo archive data. Returns value (%), numerator, denominator, missing days, the definition used and whether the year is partial. Use for questions like 'what percentage of days had snowfall'. | q3_denver_snow_days, followup_freezing_after_q3 | q3_denver_snow_days, followup_freezing_after_q3 | Q3 |
| get_active_alerts | Which hubs are under an active NWS weather alert right now, with each hub's baseline vs current composite (current = baseline escalated by the alerts) and the alerts (event, severity, expires). Lists only hubs with alerts; `hubs_checked` says how many hubs were checked. Optionally filter by US Census region. | active_alerts_now | q1_midwest_winter, q2_miami_vs_houston, active_alerts_now | Q1, Q2 |

“Used in eval cases” lists the tools called in the last turn of each case, taken from the trace in the latest results file. The live Q4 run failed before returning, so it recorded no trace.

#### list_hubs

List the company's distribution hubs (id, city, state, county FIPS, US Census region). Use to find hub ids or which hubs are in a region.

Input JSON schema (`input_model.model_json_schema()`):

```json
{
  "properties": {
    "region": {
      "anyOf": [
        {
          "enum": [
            "Midwest",
            "Northeast",
            "South",
            "West"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "US Census region; omit for all hubs",
      "title": "Region"
    }
  },
  "title": "ListHubsInput",
  "type": "object"
}
```

Example call `list_hubs({"region": "Midwest"})` → ok, 1,042 bytes; trimmed output (lists cut to their first item):

```json
{
  "source": "Company hub list (data/hubs.json, mock); each hub mapped to one county FIPS",
  "hubs": [
    {
      "hub_id": "CHI",
      "name": "Chicago Hub",
      "city": "Chicago",
      "state": "IL",
      "county_fips": "17031",
      "county_name": "Cook",
      "lat": 41.8781,
      "lon": -87.6298,
      "region": "Midwest",
      "criticality": "high"
    },
    "... 4 more"
  ]
}
```

#### rank_hubs

Rank hubs by long-term structural weather exposure (FEMA NRI national percentiles, 0-100). Give `hazard` to rank by one hazard group (winter, hurricane, flood, tornado); omit it to rank by composite (= the hub's highest group score). Optionally filter by US Census region.

Input JSON schema (`input_model.model_json_schema()`):

```json
{
  "properties": {
    "region": {
      "anyOf": [
        {
          "enum": [
            "Midwest",
            "Northeast",
            "South",
            "West"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "US Census region; omit for all hubs",
      "title": "Region"
    },
    "hazard": {
      "anyOf": [
        {
          "enum": [
            "winter",
            "hurricane",
            "flood",
            "tornado"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "rank by this hazard group; omit to rank by composite",
      "title": "Hazard"
    },
    "top_n": {
      "default": 5,
      "maximum": 20,
      "minimum": 1,
      "title": "Top N",
      "type": "integer"
    }
  },
  "title": "RankHubsInput",
  "type": "object"
}
```

Example call `rank_hubs({"region": "Midwest", "hazard": "winter", "top_n": 5})` → ok, 4,166 bytes; trimmed output (lists cut to their first item):

```json
{
  "source": "FEMA National Risk Index, December 2025 release, county table. Scores are national perc...",
  "ranked_by": "winter",
  "region": "Midwest",
  "results": [
    {
      "hub": {
        "hub_id": "MSP",
        "name": "Minneapolis Hub",
        "state": "MN",
        "region": "Midwest"
      },
      "hazards": [
        {
          "group": "winter",
          "score": 72.2,
          "data_status": "ok",
          "inputs": [
            {
              "code": "WNTW",
              "pctl": 79.6,
              "data_status": "ok",
              "method": "area_weighted_rate"
            },
            "... 2 more"
          ]
        }
      ],
      "composite": 72.2,
      "composite_is_lower_bound": false,
      "dominant_hazard": "winter",
      "completeness": 1.0,
      "caveats": [
        "Inland flooding is ranked on NRI county-reported flood event-days per square mile. Floo..."
      ]
    },
    "... 4 more"
  ]
}
```

#### compare_hubs

Compare 2-5 hubs side by side: per hazard group score, inputs, composite and dominant hazard, plus each hub's baseline vs current composite and active NWS alerts. `hub_ids` accepts hub ids or exact city names. `hazards` names the groups the question is about.

Input JSON schema (`input_model.model_json_schema()`):

```json
{
  "properties": {
    "hub_ids": {
      "description": "hub ids or exact city names",
      "items": {
        "type": "string"
      },
      "maxItems": 5,
      "minItems": 2,
      "title": "Hub Ids",
      "type": "array"
    },
    "hazards": {
      "anyOf": [
        {
          "items": {
            "enum": [
              "winter",
              "hurricane",
              "flood",
              "tornado"
            ],
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "hazard groups to focus on; omit for all",
      "title": "Hazards"
    }
  },
  "required": [
    "hub_ids"
  ],
  "title": "CompareHubsInput",
  "type": "object"
}
```

Example call `compare_hubs({"hub_ids": ["MIA", "HOU"], "hazards": ["hurricane", "flood"]})` → ok, 2,799 bytes; trimmed output (lists cut to their first item):

```json
{
  "source": "FEMA National Risk Index, December 2025 release, county table. Scores are national perc...",
  "focus": [
    "hurricane",
    "... 1 more"
  ],
  "hubs": [
    {
      "hub": {
        "hub_id": "MIA",
        "name": "Miami Hub",
        "state": "FL",
        "region": "South"
      },
      "hazards": [
        {
          "group": "hurricane",
          "score": 98.9,
          "data_status": "ok",
          "inputs": [
            {
              "code": "HRCN",
              "pctl": 98.9,
              "data_status": "ok",
              "method": "area_weighted_rate"
            }
          ]
        },
        "... 1 more"
      ],
      "composite": 98.9,
      "composite_is_lower_bound": false,
      "dominant_hazard": "hurricane",
      "completeness": 1.0,
      "caveats": [
        "Inland flooding is ranked on NRI county-reported flood event-days per square mile. Floo...",
        "... 1 more"
      ]
    },
    "... 1 more"
  ],
  "current": [
    {
      "hub_id": "MIA",
      "baseline_composite": 98.9,
      "current_composite": 98.9,
      "current_band": "Extreme",
      "escalated_groups": [],
      "alerts": [
        {
          "event": "Flood Advisory",
          "severity": "Minor",
          "group": "flood",
          "expires": "2026-12-18T16:30:00-05:00"
        },
        "... 1 more"
      ],
      "alerts_fetched_at": "2026-12-18T20:29:51+00:00"
    },
    "... 1 more"
  ]
}
```

#### get_hub_risk

Full weather-exposure breakdown for one hub: the hub (county, location), each hazard group's score, the NRI inputs behind it (national percentile, method), composite, dominant hazard and completeness. Also the current layer: baseline vs current composite and the active NWS alerts behind any escalation. Use to explain why a hub's risk is high or low. `hub_id` accepts a hub id or exact city name.

Input JSON schema (`input_model.model_json_schema()`):

```json
{
  "properties": {
    "hub_id": {
      "description": "hub id or exact city name",
      "title": "Hub Id",
      "type": "string"
    }
  },
  "required": [
    "hub_id"
  ],
  "title": "GetHubRiskInput",
  "type": "object"
}
```

Example call `get_hub_risk({"hub_id": "DAL"})` → ok, 1,850 bytes; trimmed output (lists cut to their first item):

```json
{
  "source": "FEMA National Risk Index, December 2025 release, county table. Scores are national perc...",
  "hub": {
    "hub_id": "DAL",
    "name": "Dallas Hub",
    "city": "Dallas",
    "state": "TX",
    "county_fips": "48113",
    "county_name": "Dallas",
    "lat": 32.7767,
    "lon": -96.797,
    "region": "South",
    "criticality": "high"
  },
  "risk": {
    "hub": {
      "hub_id": "DAL",
      "name": "Dallas Hub",
      "state": "TX",
      "region": "South"
    },
    "hazards": [
      {
        "group": "winter",
        "score": 47.3,
        "data_status": "ok",
        "inputs": [
          {
            "code": "WNTW",
            "pctl": 21.5,
            "data_status": "ok",
            "method": "area_weighted_rate"
          },
          "... 2 more"
        ]
      },
      "... 3 more"
    ],
    "composite": 96.2,
    "composite_is_lower_bound": false,
    "dominant_hazard": "tornado",
    "completeness": 1.0,
    "caveats": [
      "Inland flooding is ranked on NRI county-reported flood event-days per square mile. Floo..."
    ]
  },
  "current": {
    "hub_id": "DAL",
    "baseline_composite": 96.2,
    "current_composite": 96.2,
    "current_band": "Extreme",
    "escalated_groups": [],
    "alerts": [],
    "alerts_fetched_at": "2026-12-18T20:29:51+00:00"
  }
}
```

#### get_weather_stat

Share of days in a calendar year at a hub's location that were snow days or freezing days, from daily Open-Meteo archive data. Returns value (%), numerator, denominator, missing days, the definition used and whether the year is partial. Use for questions like 'what percentage of days had snowfall'.

Input JSON schema (`input_model.model_json_schema()`):

```json
{
  "properties": {
    "hub_id": {
      "description": "hub id or exact city name",
      "title": "Hub Id",
      "type": "string"
    },
    "metric": {
      "description": "snow_days_pct: share of days with snowfall; freeze_days_pct: share of days with minimum temperature below freezing",
      "enum": [
        "snow_days_pct",
        "freeze_days_pct"
      ],
      "title": "Metric",
      "type": "string"
    },
    "year": {
      "description": "calendar year, e.g. 2025; the current year is partial, future years are rejected",
      "title": "Year",
      "type": "integer"
    }
  },
  "required": [
    "hub_id",
    "metric",
    "year"
  ],
  "title": "GetWeatherStatInput",
  "type": "object"
}
```

Example call `get_weather_stat({"hub_id": "DEN", "metric": "snow_days_pct", "year": 2025})` → ok, 352 bytes; trimmed output (lists cut to their first item):

```json
{
  "source": "Open-Meteo historical archive (reanalysis model data, not station observations)",
  "hub_id": "DEN",
  "metric": "snow_days_pct",
  "year": 2025,
  "period_start": "2025-01-01",
  "period_end": "2025-12-31",
  "partial_year": false,
  "value": 11.8,
  "numerator": 43,
  "denominator": 365,
  "missing_days": 0,
  "threshold": 0.0,
  "definition": "snow day = daily snowfall_sum > 0.0 cm"
}
```

#### get_active_alerts

Which hubs are under an active NWS weather alert right now, with each hub's baseline vs current composite (current = baseline escalated by the alerts) and the alerts (event, severity, expires). Lists only hubs with alerts; `hubs_checked` says how many hubs were checked. Optionally filter by US Census region.

Input JSON schema (`input_model.model_json_schema()`):

```json
{
  "properties": {
    "region": {
      "anyOf": [
        {
          "enum": [
            "Midwest",
            "Northeast",
            "South",
            "West"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "US Census region; omit for all hubs",
      "title": "Region"
    }
  },
  "title": "GetActiveAlertsInput",
  "type": "object"
}
```

Example call `get_active_alerts({})` → ok, 577 bytes; trimmed output (lists cut to their first item):

```json
{
  "source": "NWS active alerts (api.weather.gov), refreshed on a schedule; escalation floors are unc...",
  "alerts_fetched_at": "2026-12-18T20:29:51+00:00",
  "hubs_checked": 12,
  "hubs_with_alerts": [
    {
      "hub_id": "MIA",
      "baseline_composite": 98.9,
      "current_composite": 98.9,
      "current_band": "Extreme",
      "escalated_groups": [],
      "alerts": [
        {
          "event": "Flood Advisory",
          "severity": "Minor",
          "group": "flood",
          "expires": "2026-12-18T16:30:00-05:00"
        },
        "... 1 more"
      ],
      "alerts_fetched_at": "2026-12-18T20:29:51+00:00"
    }
  ]
}
```

### AgentAnswer schema (sent as output_config.format)

```json
{
  "additionalProperties": false,
  "properties": {
    "answer": {
      "description": "Answer for the analyst. Every number in it must appear in a tool result.",
      "title": "Answer",
      "type": "string"
    },
    "question_type": {
      "enum": [
        "rank",
        "compare",
        "stat",
        "explain",
        "out_of_scope"
      ],
      "title": "Question Type",
      "type": "string"
    },
    "hubs_referenced": {
      "description": "hub_ids mentioned in the answer",
      "items": {
        "type": "string"
      },
      "title": "Hubs Referenced",
      "type": "array"
    },
    "tools_used": {
      "description": "names of the tools called for this answer",
      "items": {
        "type": "string"
      },
      "title": "Tools Used",
      "type": "array"
    },
    "assumptions": {
      "items": {
        "type": "string"
      },
      "title": "Assumptions",
      "type": "array"
    },
    "caveats": {
      "description": "include every caveat string returned by the tools that applies",
      "items": {
        "type": "string"
      },
      "title": "Caveats",
      "type": "array"
    }
  },
  "required": [
    "answer",
    "question_type",
    "hubs_referenced",
    "tools_used",
    "assumptions",
    "caveats"
  ],
  "title": "AgentAnswer",
  "type": "object"
}
```

## 5. Flow and gaps

### Architecture

From docs/ARCHITECTURE.md.

```mermaid
flowchart LR
    UI["React client (Vite :5173)<br/>src/api.ts"] -->|"POST /api/chat, GET /api/health<br/>(Vite proxy /api → :5080)"| API["FastAPI app/main.py<br/>errors → 400/502/500"]
    API --> SVC["ChatService<br/>chat/service.py"]
    SVC --> SW{"ANTHROPIC_API_KEY set?<br/>(main.default_client)"}
    SW -->|yes| CC["ClaudeClient<br/>chat/claude_client.py<br/>tool loop + loop guard"]
    SW -->|no| MC["MockClient<br/>chat/mock_client.py<br/>rule-based"]
    CC <-->|"messages.create<br/>tools + output_config.format"| ANT[("Anthropic API<br/>claude-sonnet-5-5")]
    CC --> REG["tools/registry.py<br/>validate input, errors → is_error"]
    MC --> REG
    REG --> TOOLS["list_hubs · rank_hubs · compare_hubs<br/>get_hub_risk · get_weather_stat<br/>get_active_alerts"]
    TOOLS --> SC["scoring.py<br/>(pure functions)"]
    TOOLS --> DB[("SQLite data/app.db")]
    TOOLS -.->|"cache miss only"| OM["Open-Meteo archive<br/>ingest/open_meteo.py"]
    ING["ingest CLI<br/>python -m app.ingest nri | open_meteo"] --> DB
    NRI["data/nri_counties_subset.csv<br/>+ hubs.json"] --> ING
    OM --> DB
    SCH["refresh.py<br/>APScheduler + POST /api/admin/refresh"] -->|"GET /alerts/active"| NWS[("NWS api.weather.gov")]
    SCH -->|"nws_alerts, hub_scores, alerts"| DB
    SCH -.->|"band change"| WH["ALERT_WEBHOOK_URL<br/>(optional)"]
    EV["evals/run_evals.py<br/>--mode mock|live"] --> CC
    EV --> MC
```

### Sequence: one request (Q4, real client)

```mermaid
sequenceDiagram
    autonumber
    participant U as React client
    participant F as FastAPI /api/chat
    participant S as ChatService
    participant C as ClaudeClient
    participant A as Anthropic API
    participant R as tools/registry
    participant D as SQLite + scoring
    U->>F: POST {"messages":[{"role":"user","content":"Why is the Dallas hub's ... high?"}]}
    F->>S: ChatRequest (Pydantic-validated, else 400)
    S->>C: answer(messages)
    C->>C: system prompt with today, last year and the hub list (from the hubs table)
    loop until stop_reason != tool_use (max 6 tool rounds)
        C->>A: messages.create(system, tools, output_config.format = AgentAnswer schema, messages)
        A-->>C: stop_reason=tool_use: get_hub_risk(hub_id="DAL")
        alt same tool + same args as an earlier call (loop guard)
            C->>C: reuse the earlier result + note, do not execute
            Note over C: next request adds tool_choice none (forced final answer)
        else new call
            C->>R: call(name, input)
            R->>D: validate input, risk(conn, hub)
            D-->>R: HubRisk JSON (or ToolErrorBody, is_error=true)
        end
        C->>C: echo assistant content, then one user message with all tool_results
    end
    A-->>C: stop_reason=end_turn, text = AgentAnswer JSON
    C->>C: AgentAnswer.model_validate_json (invalid → 1 corrective retry → else 502)
    C-->>S: AgentResult(answer, trace)
    S-->>F: ChatResponse(reply=answer.answer, structured=answer)
    F-->>U: 200 JSON (UpstreamError → 502, other exception → 500)
```

### Repo tree (depth 3; .venv, node_modules, .git, __pycache__ skipped)

```text
weather-risk-agent/
├── client/
│   ├── dist/  (gitignored)
│   │   ├── assets/  (gitignored)
│   │   ├── favicon.svg  (gitignored)
│   │   ├── icons.svg  (gitignored)
│   │   └── index.html  (gitignored)
│   ├── public/
│   │   ├── favicon.svg
│   │   └── icons.svg
│   ├── src/
│   │   ├── api.ts
│   │   ├── App.css
│   │   ├── App.tsx
│   │   ├── index.css
│   │   └── main.tsx
│   ├── .oxlintrc.json
│   ├── index.html
│   ├── package-lock.json
│   ├── package.json
│   ├── tsconfig.app.json
│   ├── tsconfig.json
│   ├── tsconfig.node.json
│   └── vite.config.ts
├── data/
│   ├── raw/  (gitignored)
│   │   └── NRI_Table_Counties.zip  (gitignored)
│   ├── app.db  (gitignored)
│   ├── hubs.json
│   ├── nri_counties_subset.csv
│   └── nri_counties_subset.meta.json
├── docs/
│   ├── ARCHITECTURE.md
│   ├── ASSIGNMENT.md  (gitignored)
│   ├── status.html
│   └── status.md
├── evals/
│   ├── results/
│   │   ├── live_20261218_163527.json
│   │   ├── live_20261218_185231.json
│   │   ├── live_20261218_185532.json
│   │   ├── live_20261218_190756.json
│   │   ├── live_20261218_191620.json
│   │   ├── live_20261218_191707.json
│   │   ├── live_20261218_192606.json
│   │   ├── live_20261218_222809.json
│   │   ├── mock_20261218_163310.json  (gitignored)
│   │   ├── mock_20261218_185426.json  (gitignored)
│   │   ├── mock_20261218_190652.json  (gitignored)
│   │   ├── mock_20261218_191327.json  (gitignored)
│   │   ├── mock_20261218_191529.json  (gitignored)
│   │   ├── mock_20261218_192510.json  (gitignored)
│   │   └── mock_20261218_222637.json  (gitignored)
│   ├── cases.yaml
│   └── run_evals.py
├── scripts/
│   ├── export_session.py
│   ├── gen_status.py
│   └── smoke_test.py
├── server/
│   ├── src/
│   │   └── app/
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_agent_loop.py
│   │   ├── test_api.py
│   │   ├── test_current.py
│   │   ├── test_ingest_nri.py
│   │   ├── test_scoring.py
│   │   ├── test_tools.py
│   │   └── test_weather_stat.py
│   ├── .python-version
│   ├── pyproject.toml
│   ├── README.md
│   └── uv.lock
├── session/
│   ├── claude-code/
│   │   ├── fe562117-143b-4f67-8823-e16e031b91a2/
│   │   ├── claude-session-web.txt
│   │   ├── fe562117-143b-4f67-8823-e16e031b91a2.jsonl
│   │   └── fe562117-143b-4f67-8823-e16e031b91a2.md
│   └── README.md
├── .env  (gitignored)
├── .env.example
├── .gitignore
├── CLAUDE.md
├── DECISIONS.md
├── PLAN.md
├── README.md
└── run.ps1
```

### Gaps (priority order)

Effort figures are estimates by the reviewer, not measured. The assignment text is not in the repo, so assignment-level requirements are **unverified** and only what PLAN.md/CLAUDE.md state is checked.

| # | gap | detail | estimated effort |
|---|---|---|---|
| 1 | Open live failures | none in the latest live run. Repeated identical tool calls in the latest live run (caught by the loop guard): 3. | — |
| 2 | Session: planning chat | session/planning-chat/ is empty: the claude.ai planning chat export (added by the user). The assignment calls the full session mandatory. | 10 min (user) |
| 3 | Session export is a snapshot | Re-run scripts/export_session.py right before submission; this session keeps growing after each export. | 2 min |
| 4 | Assignment deliverables | See “Assignment checklist” below: 3 of 16 items not done. | see checklist |
| 5 | Eval robustness (minor) | Live runs in evals/results: 7/8, 1/1, 7/8, 7/8, 8/8, 7/8, 8/8, 9/9 (cases passed, oldest first). Live behaviour varies run to run; no partial/missing-data eval case (covered by pytest only). | 15 min per extra live run |
| 6 | Current-score floors uncalibrated | Severity floors (Extreme 100 / Severe 90 / Moderate 75 / Minor 60) and the event → group map are judgement values; no backtest against outages. | — |
| 7 | Bonus: deploy | Not started; Open-Meteo non-commercial licence noted in README. | 1–2 h |
| 8 | Bonus: voice | Not started; PLAN.md lists Voice under Out of scope. | — (out of scope) |

### Assignment checklist (docs/ASSIGNMENT.md)

Items paraphrase docs/ASSIGNMENT.md (gitignored client text, not copied here); status comes from repo facts collected above.

| assignment item | status | evidence |
|---|---|---|
| Public weather + hazard data | done | FEMA NRI (nri_county 22624 rows) + Open-Meteo archive (daily_weather 4380 rows); NWS not ingested |
| Ranking / comparison KPI | done | rank_hubs / compare_hubs over the PLAN.md KPI (national NRI percentiles) |
| Explains its reasoning | done | get_hub_risk + AgentAnswer assumptions/caveats; latest live q4_dallas_why: True |
| Conversational follow-ups | done | stateless: client sends history; live follow-up cases: followup_chicago_after_q1=True, followup_freezing_after_q3=True |
| Deterministic scoring | done | scoring.py (pure functions) + tests; pytest: 113 passed in 3.48s |
| Chat interface | done | App.tsx adapted |
| Bonus: voice | not started | out of scope in PLAN.md |
| Bonus: alert on score change | done | APScheduler refresh + POST /api/admin/refresh; band change -> alerts table (+ webhook); alerts rows: 0 |
| Agent exposed via API | done | POST /api/chat probed: 200, 400, 400, 502, 500 |
| Structured output (JSON schema) | done | output_config.format = AgentAnswer schema + Pydantic re-validation |
| Eval set + runner | done | evals/cases.yaml + evals/run_evals.py --mode mock\|live; mock: 9/9 cases passed, 33/33 checks passed; live: 9/9 cases passed, 33/33 checks passed |
| Assumptions, uncertainty, scope | done | AgentAnswer assumptions/caveats per answer; README sections Assumptions, Out of scope, Limitations: present |
| Source + run instructions | done | README “How to run”: present; run.ps1: True |
| Deploy to a URL (optional) | not started | no deploy config |
| Design / architecture doc | done | docs/ARCHITECTURE.md: System architecture: yes, Repository structure: yes, Data storage choice: yes |
| Full AI session log (mandatory) | partial | session/claude-code: 1 transcript(s); session/planning-chat: 0 file(s) (mandatory) |
