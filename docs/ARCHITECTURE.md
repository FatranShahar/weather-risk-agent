# Architecture

A chat agent that ranks, compares and explains the weather exposure of a logistics company's distribution hubs. A React client talks to a FastAPI server. The server runs a Claude tool-use loop over five deterministic tools, which read SQLite. The LLM chooses tools and writes the answer; it never computes a number. Scope, KPI and assumptions are in [PLAN.md](../PLAN.md); every design decision, with its alternatives, is in [DECISIONS.md](../DECISIONS.md).

## System architecture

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

| Component | Role | Talks to |
|---|---|---|
| React client (`client/`) | Chat UI. It keeps the whole conversation in state and sends it on every request. It shows the answer, plus a details block from the structured answer: question type, hubs, tools used, assumptions, caveats. The header shows real/mock mode and the model. | `POST /api/chat`, `GET /api/health` through the Vite proxy |
| FastAPI (`server/src/app/main.py`) | Thin routes, CORS, error mapping (validation → 400, LLM/upstream → 502, unhandled → 500, body always `{"detail": ...}`). It chooses the real or mock client once at startup. | ChatService |
| ChatService (`chat/service.py`) | Validates the request (non-empty, ends with a user turn) and delegates. | ChatClient |
| ChatClient (`chat/client.py`) | The mock/real abstraction: `answer(messages) -> AgentResult(answer, trace)`. | ClaudeClient or MockClient |
| ClaudeClient (`chat/claude_client.py`) | The tool-use loop against the Anthropic Messages API (see Agent loop). | Anthropic API, tool registry |
| MockClient (`chat/mock_client.py`) | Deterministic keyword routing that calls the same tools. It is used without an API key and for mock evals. | tool registry |
| Tools (`tools/`) | One module per tool; Pydantic input and output models; `registry.call` returns `(json, is_error)`. | scoring, SQLite, Open-Meteo (cache miss) |
| Scoring (`scoring.py`) | Pure functions: percentiles, hazard groups, composite, dominant hazard, completeness, day shares. | — |
| Ingest (`ingest/`) | The only code that touches external APIs. It loads the NRI subset and hubs, and prefetches or caches Open-Meteo days. | SQLite, Open-Meteo, NRI file |
| Evals (`evals/`) | Runs `cases.yaml` against the mock or live client and checks answers and tool traces. | ChatClient |

### One request (Q4, real client)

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

## Agent loop

- **Tools only.** The model calls five tools and nothing else: no SQL, no URLs, no external APIs. Tool input schemas are generated from Pydantic models (`model_json_schema()`) and never hand-written.

| Tool | Serves | Returns |
|---|---|---|
| `list_hubs(region?)` | hub lookup | hubs (id, city, state, county FIPS, region) |
| `rank_hubs(region?, hazard?, top_n)` | Q1 | hubs sorted by one hazard group or by composite |
| `compare_hubs(hub_ids, hazards?)` | Q2 | side-by-side group scores, composite, dominant hazard |
| `get_hub_risk(hub_id)` | Q4, follow-ups | full breakdown: every group, its NRI inputs (national percentile, method), composite, completeness, caveats, plus the full hub record |
| `get_weather_stat(hub_id, metric, year)` | Q3 | share of snow or freezing days, with numerator, denominator, missing days and the definition used |

- **Structured output.** Every request sends the tools plus `output_config.format` = `AgentAnswer` JSON schema. The model calls tools in intermediate rounds, and its final text is schema-constrained JSON: answer, question_type, hubs_referenced, tools_used, assumptions, caveats. The server validates it again with Pydantic. An invalid answer gets one corrective retry, then a 502. `tools_used` is overwritten from the calls actually made. A forced `submit_answer` tool was the original design, but `claude-sonnet-5-5` rejects `tool_choice: any` with a 400.
- **Grounding.** The prompt requires every number to be copied from a tool result. Scores are floored to 1 decimal in tool output, so the model never rounds. The eval checks this: every decimal in an answer must match a tool result from the conversation.
- **Loop guard and forced final answer.** The model sometimes re-calls a tool with identical arguments, which is model-level behaviour. We found no payload bug, and turning off structured output doesn't remove it. Within one request, a repeated call (same name, same canonical JSON arguments) is not re-executed. The earlier result goes back with a note, and every later request in that turn sends `tool_choice: none`, so the model has to answer. The round cap (6) stays as a backstop.
- **Stateless conversation.** The client sends the full history as plain text, so follow-ups work, but earlier tool results are not kept: a follow-up re-calls the tools it needs. A server-side session with stored tool results is a Next step.
- **Trace.** Both clients return the tool calls they made: name, input, output as sent to the model, error flag, round, and repeat flag. An upstream error carries the trace collected so far, so the evals can show what the agent did even when it failed.

## Scoring pipeline

```mermaid
flowchart LR
    A["NRI county table v1.20<br/>7 × *_AFREQ, *_RISKR, AREA"] --> B["status from *_RISKR<br/>Not Applicable → 0 (available)<br/>Insufficient Data → missing<br/>else value as given"]
    B --> C["ranking value<br/>IFLD: AFREQ / AREA<br/>others: AFREQ"]
    C --> D["national percentile per hazard<br/>100 × count(value < x) / N"]
    D --> E["hazard groups<br/>winter = mean(WNTW, ISTM, CWAV)<br/>hurricane = HRCN<br/>flood = max(IFLD, CFLD)<br/>tornado = TRND"]
    E --> F["composite = max(groups)<br/>dominant = argmax (tie order in config)<br/>completeness = available / 4"]
    F --> G["tool output<br/>floored to 1 decimal"]
```

- Percentiles are computed at ingest over all ~3,200 US counties and stored per county and hazard. Hub scores are computed on the fly from them.
- A group is missing if any of its inputs is missing. It is then excluded from the composite (never counted as 0), completeness drops, and `composite_is_lower_bound` is true.
- The weather statistic (Q3) is separate: the share of days in a year at the hub's coordinates (Open-Meteo archive), computed in `scoring.day_share`. Missing days are excluded from the denominator and reported.

## Data storage choice

**SQLite** (stdlib `sqlite3`, no ORM), one file at `data/app.db`.
- **Why it fits:** the data is small and tabular (12 hubs, about 22.6k NRI county×hazard rows, 4.4k cached weather days). Queries are joins on county FIPS and simple aggregates. There is one user, and it needs no setup, so it runs anywhere during an interview.
- **No vector DB:** there is no unstructured text to retrieve.
- **Tables:**
  - `hubs`;
  - `nri_county`, long format, one row per county and hazard: value, rating, status, percentile;
  - `daily_weather`, the Open-Meteo cache: NULL means missing, never 0;
  - `refresh_runs`, the ingest log;
  - `nws_alerts` and `hub_scores` are created but unused (bonus features not built).
- **Committed NRI subset:** the FEMA download host was unreachable from the development network, so the full zip (25 MB) was fetched manually and is gitignored. The repo commits a subset with the original column names (`data/nri_counties_subset.csv`, 0.8 MB) plus `.meta.json`, recording the source URL, NRI version, download date and the zip's sha256.
- **Rebuild from source:** `python -m app.ingest nri` rebuilds the subset when `data/raw/NRI_Table_Counties.zip` exists, otherwise it loads the committed subset. It also fails if a hub's FIPS or county name doesn't match NRI. `python -m app.ingest open_meteo --year 2025` prefetches the weather days, so the demo needs no network. `app.db` itself is not committed and is rebuilt by the two commands.
- **Limits for deploy:**
  - single writer;
  - the file lives on local disk, so a stateless host or container must build it at start or bake it into the image;
  - no migrations: a schema change means deleting the file and re-ingesting;
  - the Open-Meteo cache-on-miss writes during requests.
  
  A multi-user deployment with scheduled refresh would move to Postgres.

## Repository structure

```text
weather-risk-agent/
├── client/                 React + Vite + TS chat UI (port 5173, proxies /api to :5080)
│   └── src/                App.tsx (chat, examples, details block), api.ts (typed fetch wrapper), App.css
├── server/                 Python 3.13 FastAPI app, managed with uv
│   ├── src/app/            main.py (routes), config.py, models.py (all Pydantic models), db.py, scoring.py
│   │   ├── chat/           ChatService, ChatClient protocol, ClaudeClient (tool loop), MockClient, system_prompt.md
│   │   ├── tools/          one module per tool + registry (validation, structured errors)
│   │   └── ingest/         NRI and Open-Meteo ingest (the only code that calls external APIs), CLI
│   └── tests/              pytest: scoring, ingest, tools, weather stat, agent loop (fake Anthropic client), API
├── data/                   hubs.json, committed NRI subset + provenance; app.db and raw/ are gitignored
├── evals/                  cases.yaml, run_evals.py (--mode mock|live), results/ (live runs committed)
├── scripts/                smoke_test.py (external APIs), gen_status.py (docs/status.*), export_session.py
├── docs/                   ARCHITECTURE.md, status.md / status.html (generated project status)
├── session/                AI session logs: Claude Code transcripts (+ readable .md), planning chat
├── PLAN.md                 scope, KPI, schemas, build order (source of truth)
├── DECISIONS.md            one line per decision: proposed, chosen, why
├── CLAUDE.md               instructions for the coding agent
└── run.ps1                 starts server and client in two windows
```

## Testing and evaluation

- **pytest** (`cd server; uv run pytest`) runs without network or LLM. It covers:
  - scoring edge cases: missing groups, ties in the dominant hazard, percentile edges;
  - ingest rules;
  - every tool against a database built from the committed subset;
  - the agent loop with a fake Anthropic client: retries, round cap, loop guard, forced final answer;
  - the HTTP API.
- **Evals** (`evals/run_evals.py`) run the four acceptance questions, two follow-ups, an out-of-scope question and an unknown hub, against the mock or the live client. Checks include question type, tools used, hubs, expected values, tool-output facts (e.g. MIA hurricane > HOU), grounding of every decimal, and forbidden text. Results go to `evals/results/`.
