# Weather Risk Intelligence Agent: status review

Generated 2026-12-18 19:17 (Asia/Jerusalem) from the repo at HEAD `8eba085`. Working tree: has changes: M DECISIONS.md;  M server/src/app/chat/claude_client.py;  M server/src/app/chat/system_prompt.md;  M server/tests/test_agent_loop.py; ?? evals/results/live_20261218_191620.json; ?? evals/results/live_20261218_191707.json. Every fact below was collected by the generator at that time from git, the SQLite DB, the code (imports), pytest, and the eval results files. Anything that could not be checked is marked “unverified”.

## 1. Time

|  | value |
|---|---|
| Start | 2026-12-18 10:00 Asia/Jerusalem (given) |
| Deadline | 2026-12-19 10:00 Asia/Jerusalem (start + 24h) |
| Now | 2026-12-18 19:17 |
| Elapsed | 9h 17m (39% of 24h) |
| Remaining | 14h 42m |
| Last commit | 8eba085 at 2026-12-18 19:08 (0h 09m ago) |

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

The first interval is measured from the 10:00 start. Work before the first commit (planning, scaffold, NRI download) is not visible in git.

## 2. What we have

### Build steps (PLAN.md)

| # | PLAN.md step | status | commit | evidence |
|---|---|---|---|---|
| 0 | **API smoke test**: NRI CSV download + columns, Open-Meteo Denver 2025, NWS alerts with User-Agent. | done | 86686e1 | smoke test passing (commit message); script re-run unverified in this review |
| 1 | hubs.json + SQLite schema + NRI ingest + percentile computation. Ingest reads the committed `data/nri_counties | done | dad66cb | 10 test functions at commit; nri_county rows now: 22624 |
| 2 | scoring.py + unit tests (incl. missing data, ties). | done | 80a647c | 29 test functions at commit |
| 3 | Tools + tests without the LLM. | done | 80a647c | 5 tools registered now |
| 4 | Agent loop + structured final answer (AgentAnswer) → vertical slice: Q1 end-to-end. | done | 3cc524a | 46 test functions at commit; commit message still says submit_answer, superseded by output_config.format (DECISIONS.md) |
| 5 | Open-Meteo ingest + `get_weather_stat` → Q3. | done | da3bad8 | 57 test functions at commit; daily_weather rows now: 4380 |
| 6 | Q2, Q4, follow-ups (conversation history per session). Folded into steps 4, 5 and 7 (tools + loop in 4, follow | folded into 4, 5, 7 | — | Q2 passes live; Q4 fails live (see Gaps) |
| 7 | Evals runner. | done | 71d168b | mock: 8/8 cases passed, 30/30 checks passed / live: 7/8 cases passed, 29/30 checks passed |
| 8 | Frontend wired to `/chat`. | partial | — (template from initial commit) | client/src/api.ts posts to /api/chat and Vite proxies /api → :5080; App.tsx is the unmodified template (title “Chat”, hint “Which branches are in Tel Aviv?”) and shows only `reply`, not `structured`; not run in this review |
| 9 | README + ARCHITECTURE.md + session export. | not started | — | docs/ARCHITECTURE.md exists: False; session/ files: 0; README.md 654 B (notes only) |
| 10 | If time: NWS alerts + scheduled refresh + score-change alert → deploy. | not started | — | server/src/app/ingest/nws.py exists: False; nws_alerts rows: 0; refresh_runs rows: 3 |

Test counts per commit are `def test_` functions in server/tests at that commit (git grep), not collected pytest items: parametrized tests count once.

### pytest (run now)

```text
$ cd server; uv run pytest -q
80 passed in 3.97s
```

### Latest mock eval

File `evals/results/mock_20261218_191529.json` (not committed, gitignored), run at 2026-12-18T19:15:29, model n/a (mock). **mock: 8/8 cases passed, 30/30 checks passed**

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

### Latest live eval

File `evals/results/live_20261218_191707.json` (not committed, gitignored), run at 2026-12-18T19:17:07, model claude-sonnet-5-5. **live: 7/8 cases passed, 29/30 checks passed**

| case | result | seconds | checks | failed check detail |
|---|---|---|---|---|
| q1_midwest_winter | PASS | 6.1 | 5/5 | — |
| q2_miami_vs_houston | PASS | 6.8 | 4/4 | — |
| q3_denver_snow_days | PASS | 2.7 | 5/5 | — |
| q4_dallas_why | PASS | 4.4 | 4/4 | — |
| followup_chicago_after_q1 | FAIL | 11.9 | 1/2 | grounded: ungrounded: ['72.2'] |
| followup_freezing_after_q3 | PASS | 5.9 | 5/5 | — |
| out_of_scope_new_hub | PASS | 2.0 | 3/3 | — |
| unknown_hub_boise | PASS | 3.6 | 2/2 | — |

## 3. Data

Database: `data/app.db` (gitignored). Schema from `sqlite_master`, columns from `PRAGMA table_info`.

### Tables

| table | rows | columns (name type, PK marked) |
|---|---|---|
| daily_weather | 4,380 | hub_id TEXT PK NOT NULL, date TEXT PK NOT NULL, snowfall_cm REAL, tmin_c REAL, fetched_at TEXT NOT NULL |
| hub_scores | 0 | hub_id TEXT PK NOT NULL, computed_at TEXT PK NOT NULL, composite REAL, dominant_hazard TEXT, completeness REAL NOT NULL, components_json TEXT NOT NULL |
| hubs | 12 | hub_id TEXT PK, name TEXT NOT NULL, city TEXT NOT NULL, state TEXT NOT NULL, county_fips TEXT NOT NULL, county_name TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL, region TEXT NOT NULL, criticality TEXT NOT NULL |
| nri_county | 22,624 | county_fips TEXT PK NOT NULL, state TEXT NOT NULL, county_name TEXT NOT NULL, nri_ver TEXT NOT NULL, area_sq_mi REAL NOT NULL, hazard_code TEXT PK NOT NULL, afreq REAL, rating TEXT NOT NULL, status TEXT NOT NULL, pctl REAL |
| nws_alerts | 0 | id TEXT PK, county_fips TEXT, event TEXT, severity TEXT, onset TEXT, expires TEXT, fetched_at TEXT NOT NULL, raw_json TEXT NOT NULL |
| refresh_runs | 3 | source TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL, rows INTEGER |

### Full DDL (sqlite_master)

```sql
CREATE TABLE daily_weather (   -- Open-Meteo archive cache; NULL = missing, never 0
    hub_id      TEXT NOT NULL,
    date        TEXT NOT NULL,  -- local date at the hub (timezone=auto)
    snowfall_cm REAL,
    tmin_c      REAL,
    fetched_at  TEXT NOT NULL,
    PRIMARY KEY (hub_id, date)
);

CREATE TABLE hub_scores (
    hub_id          TEXT NOT NULL,
    computed_at     TEXT NOT NULL,
    composite       REAL,
    dominant_hazard TEXT,
    completeness    REAL NOT NULL,
    components_json TEXT NOT NULL,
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

CREATE TABLE nws_alerts (
    id          TEXT PRIMARY KEY,
    county_fips TEXT,
    event       TEXT,
    severity    TEXT,
    onset       TEXT,
    expires     TEXT,
    fetched_at  TEXT NOT NULL,
    raw_json    TEXT NOT NULL
);

CREATE TABLE refresh_runs (
    source      TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    status      TEXT NOT NULL,
    rows        INTEGER
);
```

### Sample rows (first 3 per table)

| daily_weather: hub_id | date | snowfall_cm | tmin_c | fetched_at |
|---|---|---|---|---|
| ATL | 2025-01-01 | 0.0 | 1.9 | 2026-12-18T14:14:04.379515+00:00 |
| ATL | 2025-01-02 | 0.0 | -2.0 | 2026-12-18T14:14:04.379515+00:00 |
| ATL | 2025-01-03 | 0.0 | 0.2 | 2026-12-18T14:14:04.379515+00:00 |

`hub_scores`: 0 rows.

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

`nws_alerts`: 0 rows.

| refresh_runs: source | started_at | finished_at | status | rows |
|---|---|---|---|---|
| nri | 2026-12-18T14:14:03.311007+00:00 | 2026-12-18T14:14:03.460798+00:00 | ok | 22624 |
| open_meteo | 2026-12-18T14:14:04.005514+00:00 | 2026-12-18T14:14:08.922795+00:00 | ok | 4380 |
| open_meteo | 2026-12-18T14:14:09.461139+00:00 | 2026-12-18T14:14:09.462191+00:00 | ok | 4380 |

No secrets are stored in any table (no keys or contact data); long values are cut at 60 characters.

### ER diagram

Declared foreign keys: none. The relations below are join keys used in the code, not declared FKs.

```mermaid
erDiagram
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
        REAL composite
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
        TEXT county_fips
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
| data/app.db | gitignored | 2,850,816 B |
| data/hubs.json | committed | 2,488 B |
| data/nri_counties_subset.csv | committed | 838,747 B |
| data/nri_counties_subset.meta.json | committed | 703 B |
| data/raw/NRI_Table_Counties.zip | gitignored | 24,966,535 B |

### Data sources

| source | what we use | refresh method | provenance |
|---|---|---|---|
| FEMA National Risk Index (county table) | 7 *_AFREQ + *_RISKR columns (WNTW, ISTM, CWAV, HRCN, IFLD, CFLD, TRND) and AREA, 3232 counties | One-time seed: `python -m app.ingest nri` rebuilds the committed subset from data/raw zip when present | data/nri_counties_subset.meta.json: version 1.20.0 (December 2025), downloaded 2026-12-18, zip sha256 b99dae90a317… |
| Open-Meteo Archive API | daily snowfall_sum (cm), temperature_2m_min (°C) at hub lat/lon, timezone=auto | On demand on cache miss + CLI prefetch `python -m app.ingest open_meteo --year 2025` | daily_weather.fetched_at per row; tool source string: “Open-Meteo historical archive (reanalysis model data, not station observations)” |
| NWS api.weather.gov alerts | not used yet | not implemented (no ingest/nws.py) | nws_alerts: 0 rows; checked only by scripts/smoke_test.py |
| data/hubs.json (mock) | 12 hubs, county FIPS mapped manually | Loaded on NRI ingest, validated against NRI county names | hand-written, committed |

## 4. API

### HTTP endpoints

| method | path | handler |
|---|---|---|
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
| compare_hubs | Compare 2-5 hubs side by side: per hazard group score, inputs, composite and dominant hazard. `hub_ids` accepts hub ids or exact city names. `hazards` names the groups the question is about. | q2_miami_vs_houston | q2_miami_vs_houston | Q2 |
| get_hub_risk | Full weather-exposure breakdown for one hub: the hub (county, location), each hazard group's score, the NRI inputs behind it (national percentile, method), composite, dominant hazard and completeness. Use to explain why a hub's risk is high or low. `hub_id` accepts a hub id or exact city name. | q4_dallas_why, followup_chicago_after_q1, unknown_hub_boise | q2_miami_vs_houston, q4_dallas_why, followup_chicago_after_q1, unknown_hub_boise | Q2, Q4 |
| get_weather_stat | Share of days in a calendar year at a hub's location that were snow days or freezing days, from daily Open-Meteo archive data. Returns value (%), numerator, denominator, missing days, the definition used and whether the year is partial. Use for questions like 'what percentage of days had snowfall'. | q3_denver_snow_days, followup_freezing_after_q3 | q3_denver_snow_days, followup_freezing_after_q3 | Q3 |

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

Compare 2-5 hubs side by side: per hazard group score, inputs, composite and dominant hazard. `hub_ids` accepts hub ids or exact city names. `hazards` names the groups the question is about.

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

Example call `compare_hubs({"hub_ids": ["MIA", "HOU"], "hazards": ["hurricane", "flood"]})` → ok, 2,231 bytes; trimmed output (lists cut to their first item):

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
  ]
}
```

#### get_hub_risk

Full weather-exposure breakdown for one hub: the hub (county, location), each hazard group's score, the NRI inputs behind it (national percentile, method), composite, dominant hazard and completeness. Use to explain why a hub's risk is high or low. `hub_id` accepts a hub id or exact city name.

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

Example call `get_hub_risk({"hub_id": "DAL"})` → ok, 1,665 bytes; trimmed output (lists cut to their first item):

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

```mermaid
flowchart LR
    UI["React client (Vite :5173)<br/>src/api.ts"] -->|"POST /api/chat<br/>(proxy /api → :5080)"| API["FastAPI app/main.py<br/>error handlers 400/502/500"]
    API --> SVC["ChatService<br/>chat/service.py"]
    SVC --> SW{"ANTHROPIC_API_KEY set?<br/>(main.default_client)"}
    SW -->|yes| CC["ClaudeClient<br/>chat/claude_client.py"]
    SW -->|no| MC["MockClient<br/>chat/mock_client.py"]
    CC <-->|"messages.create<br/>tools + output_config.format"| ANT[("Anthropic API<br/>claude-sonnet-5-5")]
    CC --> REG["tools/registry.py<br/>validate input, errors → is_error"]
    MC --> REG
    REG --> TOOLS["list_hubs · rank_hubs · compare_hubs<br/>get_hub_risk · get_weather_stat"]
    TOOLS --> SC["scoring.py<br/>(pure functions)"]
    TOOLS --> DB[("SQLite data/app.db")]
    TOOLS -.->|"cache miss only"| OM["Open-Meteo archive<br/>ingest/open_meteo.py"]
    ING["ingest CLI<br/>python -m app.ingest nri | open_meteo"] --> DB
    NRI["data/nri_counties_subset.csv<br/>+ hubs.json"] --> ING
    OM --> DB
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
    loop until stop_reason != tool_use (max 6 tool rounds)
        C->>A: messages.create(system, tools=registry.definitions(), output_config.format=AgentAnswer schema, messages)
        A-->>C: stop_reason=tool_use, e.g. get_hub_risk(hub_id="DAL")
        C->>R: call(name, input) per tool_use block
        R->>D: validate input, risk(conn, hub)
        D-->>R: HubRisk JSON (or ToolErrorBody, is_error=true)
        R-->>C: (json, is_error), appended to trace
        C->>C: echo assistant content, then one user message with all tool_results
    end
    Note over C,A: round 6+1 with tool_use → UpstreamError (this is the live Q4 failure)
    A-->>C: stop_reason=end_turn, text = AgentAnswer JSON
    C->>C: AgentAnswer.model_validate_json (invalid → 1 corrective retry → else UpstreamError)
    Note over C: refusal → UpstreamError, tools_used overwritten from trace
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
│   │   ├── mock_20261218_163310.json  (gitignored)
│   │   ├── mock_20261218_185426.json  (gitignored)
│   │   ├── mock_20261218_190652.json  (gitignored)
│   │   ├── mock_20261218_191327.json  (gitignored)
│   │   └── mock_20261218_191529.json  (gitignored)
│   ├── cases.yaml
│   └── run_evals.py
├── scripts/
│   ├── gen_status.py
│   └── smoke_test.py
├── server/
│   ├── src/
│   │   └── app/
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_agent_loop.py
│   │   ├── test_api.py
│   │   ├── test_ingest_nri.py
│   │   ├── test_scoring.py
│   │   ├── test_tools.py
│   │   └── test_weather_stat.py
│   ├── .python-version
│   ├── pyproject.toml
│   ├── README.md
│   └── uv.lock
├── session/
├── .env  (gitignored)
├── .env.example
├── .gitignore
├── CLAUDE.md
├── DECISIONS.md
├── PLAN.md
└── README.md
```

### Gaps (priority order)

Effort figures are estimates by the reviewer, not measured. The assignment text is not in the repo, so assignment-level requirements are **unverified** and only what PLAN.md/CLAUDE.md state is checked.

| # | gap | detail | estimated effort |
|---|---|---|---|
| 1 | Open live failures | followup_chicago_after_q1: ungrounded: ['72.2'] (calls: rank_hubs, get_hub_risk, get_hub_risk). Latest live run also shows repeated identical tool calls in passing cases (see the trace in the results file). | 1–2 h (diagnose the re-call loop, then fix with your approval) |
| 2 | PLAN step 8: frontend | App.tsx is the unmodified template: generic title, a “Tel Aviv branches” hint, shows only `reply` (no hubs, assumptions or caveats from `structured`), no example questions. Not run in this review. | 1–1.5 h |
| 3 | run.ps1 missing | CLAUDE.md lists `./run.ps1` (server + client) as the main command; the file does not exist. | 15 min |
| 4 | PLAN step 9: README | README.md is 654 B with notes only: no setup (uv, npm, .env, ingest, prefetch), run, eval commands, KPI summary, assumptions or Next steps (PLAN.md lists Next steps for the README). Sections the assignment requires: unverified. | 45 min |
| 5 | PLAN step 9: docs/ARCHITECTURE.md | Missing (docs/ is empty apart from this review). Diagrams from section 5 can seed it. | 30–45 min |
| 6 | PLAN step 9: session export | session/ is empty (0 files). PLAN.md: Claude Code transcripts + claude.ai planning chat export. Needs a check for secrets/PII (contact email) before committing. | 20–30 min |
| 7 | Assignment deliverables | See “Assignment checklist” below: 9 of 16 items not done. | see checklist |
| 8 | Eval robustness (minor) | Single live run; no partial/missing-data eval case (covered by pytest only); mock results file predates commit 71d168b by about 2 minutes (code unchanged except DECISIONS.md, per the commit). | 15 min to rerun mock + live |
| 9 | Bonus: NWS alerts ingest | Not started (no ingest/nws.py; nws_alerts 0 rows). PLAN: “If time”. | 1.5–2 h |
| 10 | Bonus: score-change alert + scheduled refresh | Not started (hub_scores 0 rows, refresh_runs 3 rows = manual ingest CLI runs, no scheduler). | 1.5–2 h |
| 11 | Bonus: deploy | Not started; Open-Meteo non-commercial licence noted in README. | 1–2 h |
| 12 | Bonus: voice | Not started; PLAN.md lists Voice under Out of scope. | — (out of scope) |

### Assignment checklist (docs/ASSIGNMENT.md)

Each item is a line of docs/ASSIGNMENT.md (the generator checks the text is still there); status comes from repo facts collected above.

| assignment item | status | evidence |
|---|---|---|
| Use public APIs to gather weather and hazard data | done | FEMA NRI (nri_county 22624 rows) + Open-Meteo archive (daily_weather 4380 rows); NWS not ingested |
| Rank or compare hubs based on your defined logic or KPI | done | rank_hubs / compare_hubs over the PLAN.md KPI (national NRI percentiles) |
| Explain its reasoning clearly | done | get_hub_risk + AgentAnswer assumptions/caveats; latest live q4_dallas_why: True |
| Support conversational follow-up questions | partial | stateless: client sends history; live follow-up cases: followup_chicago_after_q1=False, followup_freezing_after_q3=True |
| Include some deterministic scoring or ranking logic | done | scoring.py (pure functions) + tests; pytest: 80 passed in 3.97s |
| Include a chat interface to talk with the agent | partial | client/src/App.tsx is the unmodified template (shows reply only) |
| (voice is a bonus) | not started | out of scope in PLAN.md |
| Bonus: a scheduled or webhook-triggered alert when a hub's risk score changes | not started | hub_scores 0 rows; no scheduler |
| Expose the agent through an API that the chat interface uses | done | POST /api/chat probed: 200, 400, 400, 502, 500 |
| Enforce a structured output format (JSON schema) between the LLM and your code | done | output_config.format = AgentAnswer schema + Pydantic re-validation |
| Include a small evaluation set and a way to run it | done | evals/cases.yaml + evals/run_evals.py --mode mock\|live; mock: 8/8 cases passed, 30/30 checks passed; live: 7/8 cases passed, 29/30 checks passed |
| Clearly communicate assumptions, uncertainty and scoping | partial | AgentAnswer assumptions/caveats, PLAN.md Assumptions/Out of scope; README does not state them yet |
| Source code, with instructions to run it | partial | README has no run instructions |
| Deploying it to a URL is preferred, but not mandatory | not started | no deploy config |
| Short design/architecture document | not started | docs/ARCHITECTURE.md exists: False (must cover architecture, repo structure, data storage choice) |
| The full session with the AI agent you worked with | not started | session/ files: 0 (mandatory) |
