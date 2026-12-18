# Weather Risk Intelligence Agent

A chat agent that helps a logistics company's analysts see which distribution hubs are most exposed to weather disruption, and why. It answers ranking, comparison, explanation and weather-statistic questions about the company's hubs, using public FEMA and Open-Meteo data, a deterministic score, and Claude with tool use.

Scope, KPI and schemas: [PLAN.md](PLAN.md) · Every decision with its alternatives: [DECISIONS.md](DECISIONS.md) · Design: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · AI session logs: [session/](session/)

## Problem

Severe weather shuts hubs down, delays shipments and costs money. Each year the company picks a handful of hubs for resilience investment. Analysts need to see which hubs are most structurally exposed, by which hazard, and on what evidence. The agent answers questions such as:

1. Which hubs in the Midwest are most exposed to winter disruption?
2. Compare Miami and Houston in terms of hurricane and flood exposure.
3. What percentage of days in Denver last year had snowfall?
4. Why is the Dallas hub's weather disruption risk high?

It also supports follow-ups ("And what about Chicago specifically?").

## Assumptions

- **Hubs are mock data.** No hub list was given, so `data/hubs.json` has 12 hubs, each mapped by hand to one county (5-digit FIPS). A hub's exposure is its county's exposure.
- **The score is long-term structural exposure** for an investment horizon. It is a prioritization indicator, not a probability of damage or loss, and not a forecast.
- **"Midwest"** is the US Census Midwest region (IL, IN, MI, OH, WI, IA, KS, MN, MO, NE, ND, SD). **"Last year"** is the previous calendar year (2025).
- **Hazard data:** FEMA National Risk Index v1.20 (December 2025), county table, annualized frequency of 7 hazards.
  - Inland flooding is the only hazard NRI counts per county (reported event-days), so it is divided by county area before ranking. The other six are already area-weighted rates.
  - Flood reports also concentrate in populous counties (Spearman ρ = 0.45 with population). This is stated as a caveat.
- **NRI coastal flooding includes the Great Lakes shoreline,** so Chicago has coastal flood exposure. This is a caveat when it applies.
- **Weather statistics:** Open-Meteo historical archive at the hub's coordinates, in local days. This is reanalysis model data, not station observations.
  - A snow day has daily snowfall > 0 cm; a freezing day has a minimum temperature < 0 °C.
  - Missing days are excluded from the denominator and reported.
- **Missing data is never 0.** A missing hazard group is excluded, completeness drops below 1, and the composite is reported as a lower bound.
- **Two score layers.** The NRI score above is the **baseline**: long-term exposure, the investment priority. A **current** score is the baseline escalated by NWS active alerts in the hub's county: today's operational exposure. Rankings (`rank_hubs`) stay on the baseline, so investment priorities don't swing with today's weather.
  - Alerts come from `api.weather.gov/alerts/active` (status "Actual" only). An alert's counties come from its SAME codes (6 digits; the first digit is dropped to get the 5-digit FIPS).
  - Each NWS event maps to a hazard group through a config dict (e.g. Winter Storm Warning → winter, Flash Flood Warning → flood). Unmapped events (e.g. Rip Current Statement, Heat Advisory) are stored and shown but don't change the score.
  - The severity floors (Extreme 100, Severe 90, Moderate 75, Minor 60) and the event map are **uncalibrated** judgement calls in `config.py`.
- **Licensing:** the free Open-Meteo API is for non-commercial use, so production use needs a licensing check. FEMA NRI data is used here, but this product is not endorsed by FEMA.

## Architecture

React chat client → FastAPI (`POST /api/chat`, `GET /api/health`) → ChatService → ChatClient. The client is either the real Claude tool-use loop or a deterministic mock, chosen by whether `ANTHROPIC_API_KEY` is set. Six tools read SQLite and call pure scoring functions.
- An in-process scheduler (APScheduler) refreshes NWS alerts, snapshots both scores per hub and records band changes as alerts (table + optional webhook). `POST /api/admin/refresh` runs it on demand; `GET /api/alerts` lists the band-change alerts.
- The LLM only chooses tools and writes the answer; every number comes from a tool result.
- The final answer is JSON constrained by a schema (`output_config.format` = the `AgentAnswer` Pydantic model) and validated again on the server.
- External APIs are called only by the ingest code.

Diagrams, the agent loop, the scoring pipeline, the data storage choice and the repository structure are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## KPI

Per hazard group, a score from 0 to 100 = national percentile rank across all ~3,200 US counties, computed in our code:

```
pctl(x)   = 100 × count(counties with value < x) / N        per hazard, N = counties with data
winter    = mean(pctl(WNTW), pctl(ISTM), pctl(CWAV))          winter weather, ice storm, cold wave
hurricane = pctl(HRCN)
flood     = max(pctl(IFLD / county area), pctl(CFLD))         inland, coastal
tornado   = pctl(TRND)
composite = max(groups)        dominant_hazard = argmax(groups)        completeness = available groups / 4
```

- **Annualized frequency, not expected annual loss.** NRI's loss figures scale with the value of buildings in the county. How often a hazard happens is closer to operational disruption at a hub.
- **National percentile, not min–max over our hubs.** A national percentile is absolute and stable, and it doesn't shift when hubs are added. It also reads plainly: "higher than 96% of US counties".
- **`max`, not a weighted mean.** A single extreme hazard is not diluted by mild ones, and there are no weights to defend. The investment question is "what is the biggest threat here?".

Scores are floored to 1 decimal in tool output, so a 99.97 never shows as 100.

**Current layer (operational exposure):**

```
current_g         = max(baseline_g, floor(severity))   for each active, unexpired alert mapped to group g
floor(severity)   = Extreme 100 · Severe 90 · Moderate 75 · Minor 60      (config, uncalibrated)
current_composite = max(current_g)                     no alerts → current = baseline
band              = Low < 40 ≤ Medium < 70 ≤ High < 90 ≤ Extreme
```

- An alert can only raise a group, never lower it: a hub already at the 99th percentile for floods is not changed by a Minor flood advisory.
- Ranking stays on the baseline. The current composite and the alerts behind any escalation are returned by `get_hub_risk`, `compare_hubs` and `get_active_alerts`.

## Out of scope

- Voice.
- Site selection for new hubs.
- Short-term forecasts and day-to-day operations. The current layer uses alerts already issued, not forecasts, and gives no operational advice.
- Operational precautions or document retrieval (RAG).
- Using hub criticality in the score: it is stored but not scored.
- Authentication and weight calibration.
- OpenFEMA disaster history.

The agent answers out-of-scope questions with `question_type: out_of_scope` and says what it can do instead.

## Limitations

- **The server is stateless.** The client sends the full conversation as plain text on every request, and earlier tool results are not kept. A follow-up answer can quote a number from an earlier answer (e.g. a score from the previous ranking), and the server can't check at runtime that it came from a tool. The eval can: its grounding check compares every decimal in an answer with the tool results of all turns in the conversation. Next step: a server-side session that stores tool results across turns, so runtime grounding and follow-ups don't need to re-call tools.
- **The model sometimes re-calls a tool with identical arguments.** This is model-level behaviour: there is no payload bug, and turning off structured output doesn't remove it. The server ends it deterministically: a repeated call is not re-executed, and the next request allows no tools, so the model must answer. A cap of 6 tool rounds remains as a backstop.
- **Live answers vary between runs.** Tool choice and wording can change; the numbers come from tools. See Evals.
- **The current-score floors and the event map are uncalibrated.** They are reasonable defaults, not fitted to the company's disruption history. A county-wide alert is applied to the whole county, even when it covers only part of it.
- **`POST /api/admin/refresh` has no authentication.** Fine for a local demo; it must be protected before deploy.
- **County-level data.** A hub's exposure is its whole county's, and large counties (e.g. San Bernardino for the Inland Empire hub) average over very different terrain.

## Next steps

- Calibrate the score against the company's own downtime and cost data. The current score is uncalibrated exposure.
- Add a server-side conversation session that keeps tool results across turns (runtime grounding, fewer repeated tool calls).
- Calibrate the current-score floors against past alerts and actual hub downtime; use the alert's polygon instead of whole counties.
- Deploy to a URL once the prerequisites in [Deployment](#deployment) are met.
- Add an OpenFEMA disaster-declaration layer as empirical evidence next to the modelled frequencies.
- Add a `score_location(county_fips)` tool for candidate sites, and tract-level NRI instead of county level.
- Add a forecast layer for short-term operations (a different question from investment).

## How to run

Prerequisites: [uv](https://docs.astral.sh/uv/) (it installs Python 3.13) and Node.js (developed with v26). Optional: an Anthropic API key.

```powershell
git clone <repo> weather-risk-agent; cd weather-risk-agent
copy .env.example .env          # then set ANTHROPIC_API_KEY=... (leave empty for mock mode)
cd server; uv sync; cd ..
npm install --prefix client
```

`.env` is read from the repo root and is gitignored. Settings:
- `ANTHROPIC_API_KEY`: empty = mock mode.
- `NWS_CONTACT`: a contact email for the NWS User-Agent header (NWS asks for one). Used by the alerts refresh and `scripts/smoke_test.py`.
- `REFRESH_INTERVAL_MINUTES`: how often the server refreshes alerts and scores (default 1440 = daily; the first run is at startup).
- `ALERT_WEBHOOK_URL`: optional. When set, each band-change alert is also POSTed there as JSON. A failed POST is logged and never stops the refresh.

Build the database (`data/app.db`, gitignored), once:

```powershell
cd server
uv run python -m app.ingest nri                    # hubs + NRI from the committed subset (or data/raw/NRI_Table_Counties.zip if present)
uv run python -m app.ingest open_meteo --year 2025 # prefetch 2025 daily weather for all hubs (needs network once)
cd ..
```

Start the app:

```powershell
./run.ps1        # Windows: opens the server (:5080) and the client (:5173) in two windows
```

On other systems, run these in two terminals from the repo root:

```bash
cd server && uv run uvicorn app.main:app --port 5080
npm run dev --prefix client
```

Open http://localhost:5173. The header shows which client answers:
- **Live · claude-sonnet-5-5** when `ANTHROPIC_API_KEY` is set;
- **Mock client (no API key)** otherwise. The mock is deterministic and rule-based: it calls the same tools and answers the example questions, so the app runs without a key.

The server log also states the mode at startup. `GET http://localhost:5080/api/health` returns `{mode, model, nri_version, hubs}`.

Alerts and the current score:

```powershell
cd server; uv run python -m app.ingest refresh; cd ..      # one refresh from the CLI: NWS alerts, both scores, band changes
Invoke-RestMethod -Method Post http://localhost:5080/api/admin/refresh   # same, on the running server
Invoke-RestMethod http://localhost:5080/api/alerts                       # band-change alerts, newest first
```

The running server also refreshes on startup and then every `REFRESH_INTERVAL_MINUTES`. Each run logs a row in `refresh_runs`. If NWS is unreachable, the run is logged as an error and no snapshot is written.

Tests and checks:

```powershell
cd server; uv run pytest; cd ..                     # 113 tests, no network, no LLM
uv run --project server python scripts/smoke_test.py # external APIs reachable with the expected fields
```

## Deployment

The app is **not deployed to a URL, on purpose**; it runs locally (the assignment prefers a URL but doesn't require it). The reason is the API key, though not that it would leak to the browser:
- The key stays on the server in all cases. It is read from `.env` by the FastAPI process and is never sent to the client or included in the client bundle.
- The risk is the public endpoint. Anyone who finds the URL could send chat requests that the key pays for, and nothing here limits that: `POST /api/chat` and `POST /api/admin/refresh` have no authentication, no rate limit and no spending cap.

To demo, run it locally as above: with your own key in your own `.env` for live mode, or with no key at all (mock mode, the same tools and the same deterministic scores).

Before a public deploy:
- authentication (or at least a shared access token) on every route, and the admin refresh restricted to operators;
- per-user rate limits, and a spending limit on the Anthropic key (set in the Anthropic Console);
- the key in the host's secret store, never in the image or the repo;
- the database built at startup or baked into the image (see docs/ARCHITECTURE.md, Data storage choice).

## Evals

`evals/cases.yaml` holds 9 cases:
- the 4 acceptance questions;
- 2 follow-ups ("And what about Chicago specifically?" after Q1, freezing days after Q3);
- an out-of-scope question ("Where should I build a new hub?");
- an unknown hub ("What's the risk for the Boise hub?");
- active alerts ("Is any hub under an active weather alert right now?"). Its checks don't depend on alerts existing: it must call `get_active_alerts`, every hub the tool reports must be in the answer's hubs (true when there are none), and every decimal must be grounded.

Each case declares its checks:
- question type;
- expected tools are a subset of the tools used;
- expected first hub or hub set;
- an expected value (11.8 for Q3);
- facts read from the tool output (Miami's hurricane score > Houston's; Dallas's dominant hazard = tornado);
- grounding: every decimal in the answer equals a number in the conversation's tool results after the same rounding;
- forbidden text;
- no scores for the unknown hub.

```powershell
uv run --project server python evals/run_evals.py              # mock (default): deterministic, no key
uv run --project server python evals/run_evals.py --mode live  # real Claude API, needs ANTHROPIC_API_KEY
uv run --project server python evals/run_evals.py --mode live --case q4_dallas_why
```

The runner prints a pass/fail table per case and check, exits non-zero on any failure, and writes `evals/results/<mode>_<timestamp>.json` with each turn's answer and full tool trace. Live results are committed; mock results are regenerated on every run.

Latest results (2026-12-18): **mock 9/9 cases, 33/33 checks; live (`claude-sonnet-5-5`) 9/9 cases, 33/33 checks** (`evals/results/live_20261218_222809.json`). Earlier live runs, all committed, show the run-to-run variance and the fixes that followed:
- a Q4 tool-call loop that hit the round cap (fixed by the loop guard and forced final answer);
- a follow-up that quoted a number from the previous turn (handled by cross-turn grounding).

DECISIONS.md has the details.

## How I used AI

- **Planning:** I worked out the scope, KPI and build order with Claude in a planning chat. The result is PLAN.md, and I kept refining the scope as the work went on.
- **Guidelines:** I wrote CLAUDE.md as rules for the coding agent: PLAN.md is the source of truth, one build step at a time, log every decision, never claim something works without running it.
- **Code:** Claude Code wrote the code step by step. Each step ended with the commands it ran and their real output, and I reviewed that before moving on.
- **Prompts:** I used AI to help phrase the agent's system prompt and my instructions to the coding agent.
- **Progress:** The agent kept the decision log (DECISIONS.md) and a generated status page (docs/status.md) up to date at every step.
- **Checking the AI:** I didn't take its output on trust. Running the code against real data caught a wrong NRI column in the AI-written plan and a "missing → 0" rule that would have corrupted 72 values. Failing eval runs are committed, not hidden.

Full transcripts: [session/](session/).
