# CLAUDE.md

Weather Risk Intelligence Agent. React + Vite + TS client, Python FastAPI server, Claude Messages API with tool use. Home assignment with a 24h limit: keep it small.

## Ground rules

- **`PLAN.md` is the source of truth** for scope, KPI, schemas and build order. Read it before any task.
- **No scope beyond `PLAN.md`.** If something seems missing, stop and ask; don't add it.
- **Log decisions** in `DECISIONS.md`: one line each, saying what was proposed, what was chosen and why. This includes proposals the user rejected.
- **One build step at a time**, as in `PLAN.md`. Finish, test, report, stop.
- **Never claim something works without running it.** Report the actual command and output.
- **Regenerate the status before every step commit** (`uv run --project server python scripts/gen_status.py`) and include `docs/status.md` and `docs/status.html` in that commit. `docs/ASSIGNMENT.md` is the client's text: read it, never commit it (gitignored).

## Structure

```
server/                       Python 3.13, FastAPI (port 5080), managed with uv
  pyproject.toml
  src/app/
    main.py                   wiring, CORS, error handlers, routes, refresh scheduler, startup mode log
    refresh.py                NWS ingest + both scores per hub + hub_scores snapshot + band-change alert (table, webhook)
    config.py                 settings from env (model, max_tokens, max_tool_rounds, db path)
    models.py                 ALL Pydantic models: domain, tool I/O, AgentAnswer, chat DTOs
    db.py                     sqlite3 connection + schema creation
    scoring.py                pure functions, no I/O: percentiles, hazard groups, composite, current score, bands
    ingest/                   nri.py, open_meteo.py, nws.py (active alerts); __main__.py = CLI
    tools/
      base.py                 Tool protocol: name, description, input model, run()
      registry.py             tools by name; validates input; errors -> is_error
      <one module per tool>   list_hubs, rank_hubs, compare_hubs, get_hub_risk, get_weather_stat, get_active_alerts
    chat/
      service.py              request validation, delegates to ChatClient
      client.py               ChatClient protocol (the mock/real abstraction)
      claude_client.py        Anthropic SDK + tool loop
      system_prompt.md        system prompt ({today}, {last_year} injected per request)
      mock_client.py          deterministic, rule-based tool calls (for evals/demo without a key)
  tests/                      pytest
client/                       React + Vite + TS (port 5173), proxies /api -> :5080
  src/api.ts                  fetch wrapper for /api/chat, shows error `detail`
  src/App.tsx                 chat UI
data/
  hubs.json                   mock hubs (county_fips as 5-char string)
  raw/                        downloaded source files (gitignored)
  app.db                      SQLite (gitignored)
evals/
  cases.yaml                  eval cases
  run_evals.py                runs deterministic + agent evals, prints a pass/fail table
scripts/smoke_test.py         checks each external API is reachable and has the expected fields
docs/ARCHITECTURE.md
session/                      exported AI session logs
PLAN.md  DECISIONS.md  README.md  run.ps1
```

## Architecture rules

- **Layering:** route -> `ChatService` -> `ChatClient` -> tools -> `scoring` / `db`. Routes stay thin.
- **The agent only calls our tools.** No external API calls, no SQL, no URLs from the LLM. External APIs are touched only in `ingest/`.
- **The LLM never computes numbers.** Every number in an answer must come from a tool result. Scoring is deterministic and lives in `scoring.py`.
- **Missing data is never 0.** Mark it with `data_status="missing"`, lower `completeness`, and state it in the answer.
- **Structured output:** every request sends the tools plus `output_config.format` = `AgentAnswer.model_json_schema()` (structured outputs). The model calls tools in intermediate rounds; the loop ends when it stops without `tool_use`, and its final text is the `AgentAnswer` JSON. Validate again with Pydantic. If it is invalid, retry once, then return 502. No `submit_answer` tool and no forced `tool_choice`: `claude-sonnet-5-5` rejects `tool_choice: any` with a 400 (see DECISIONS.md).
- **Pydantic is the single source of truth:** tool `input_schema` = `Model.model_json_schema()`. Never hand-write JSON schemas.
- **Conversation:** stateless server. The client sends the full message history each request, which is how follow-ups work.

## Conventions

- **Mock/real switch:** chosen once in `main.py` by whether `ANTHROPIC_API_KEY` is set. Nothing else branches on mode. The startup log states the mode.
- **Tools:** adding a tool = one module in `app/tools/` + one registry line. Both clients get tools from the registry.
- **Tool loop:** echo assistant content back unchanged; one `tool_result` per `tool_use` in a single user message; tool failures go back with `is_error: true`; loop capped by `max_tool_rounds`.
- **Config:** env vars `CLAUDE_MODEL` (default `claude-sonnet-5-5`), `CLAUDE_MAX_TOKENS` (4096), `CLAUDE_MAX_TOOL_ROUNDS`, `DB_PATH`, `NWS_CONTACT`, `REFRESH_INTERVAL_MINUTES` (1440), `ALERT_WEBHOOK_URL`. Never hardcode or commit API keys. `.env` is gitignored.
- **Errors:** validation -> 400, upstream LLM/API -> 502, unhandled -> 500; body always `{"detail": "..."}`.
- **Data:** county FIPS is always a 5-char string. NWS requests send a `User-Agent` header.
- **Style:** type hints everywhere, Pydantic v2, small functions, stdlib `sqlite3` (no ORM), no agent frameworks (no LangChain etc.).
- **No over-engineering:** no repository pattern, no extra layers, no abstractions without a second implementation. Prefer deleting code to adding it.
- **Tests:** `scoring.py` must have tests for missing groups, ties in `dominant_hazard`, and percentile edges. Tools are tested without the LLM.
- **Client:** plain React state, no state library, no UI kit. API calls go through `src/api.ts`.

## API contract (keep the client working)

`POST /api/chat`
- request: `{"messages":[{"role":"user"|"assistant","content":"..."}]}`
- response: `{"reply": "<AgentAnswer.answer>", "structured": <AgentAnswer>}`
- error: `{"detail": "..."}`

`GET /api/health` -> `{"mode": "real"|"mock", "model": "<id>"|null, "nri_version": "...", "hubs": 12}` (the UI header shows mode + model)

`GET /api/alerts?limit=50` -> `{"alerts": [...]}` (band-change alerts, newest first)

`POST /api/admin/refresh` -> refresh summary; 502 `{"detail": ...}` if NWS fails (no auth: local demo only)

## Commands

```powershell
./run.ps1                                            # server + client
cd server; uv run uvicorn app.main:app --reload --port 5080
cd server; uv run python -m app.ingest nri           # then: open_meteo --year 2025
cd server; uv run python -m app.ingest refresh       # NWS alerts + score snapshot + band-change alerts
cd server; uv run pytest
uv run --project server python evals/run_evals.py    # from repo root
uv run --project server python scripts/smoke_test.py
uv run --project server python scripts/gen_status.py  # writes docs/status.md + docs/status.html
uv run --project server python scripts/export_session.py  # session/claude-code/ (redacted)
npm run dev --prefix client
npm run build --prefix client
```

Verify after changes: `POST http://localhost:5080/api/chat` with `{"messages":[{"role":"user","content":"Which hubs in the Midwest are most exposed to winter disruption?"}]}` returns `{"reply": ..., "structured": {...}}`.