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
- **Licensing:** the free Open-Meteo API is for non-commercial use, so production use needs a licensing check. FEMA NRI data is used here, but this product is not endorsed by FEMA.

## Architecture

React chat client → FastAPI (`POST /api/chat`, `GET /api/health`) → ChatService → ChatClient. The client is either the real Claude tool-use loop or a deterministic mock, chosen by whether `ANTHROPIC_API_KEY` is set. Five tools read SQLite and call pure scoring functions.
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

## Out of scope

- Voice.
- Site selection for new hubs.
- Short-term forecasts and day-to-day operations.
- Operational precautions or document retrieval (RAG).
- Using hub criticality in the score: it is stored but not scored.
- Authentication and weight calibration.
- OpenFEMA disaster history.
- The bonus score-change alert: tables exist, but no scheduler, NWS ingest or alerting was built.

The agent answers out-of-scope questions with `question_type: out_of_scope` and says what it can do instead.

## Limitations

- **The server is stateless.** The client sends the full conversation as plain text on every request, and earlier tool results are not kept. A follow-up answer can quote a number from an earlier answer (e.g. a score from the previous ranking), and the server can't check at runtime that it came from a tool. The eval can: its grounding check compares every decimal in an answer with the tool results of all turns in the conversation. Next step: a server-side session that stores tool results across turns, so runtime grounding and follow-ups don't need to re-call tools.
- **The model sometimes re-calls a tool with identical arguments.** This is model-level behaviour: there is no payload bug, and turning off structured output doesn't remove it. The server ends it deterministically: a repeated call is not re-executed, and the next request allows no tools, so the model must answer. A cap of 6 tool rounds remains as a backstop.
- **Live answers vary between runs.** Tool choice and wording can change; the numbers come from tools. See Evals.
- **County-level data.** A hub's exposure is its whole county's, and large counties (e.g. San Bernardino for the Inland Empire hub) average over very different terrain.

## Next steps

- Calibrate the score against the company's own downtime and cost data. The current score is uncalibrated exposure.
- Add a server-side conversation session that keeps tool results across turns (runtime grounding, fewer repeated tool calls).
- Add the bonus: NWS active alerts ingest, a scheduled score refresh, and an alert when a hub's score changes.
- Deploy to a URL, with the database built at startup or baked into the image.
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

`.env` is read from the repo root and is gitignored. `NWS_CONTACT` is used only by `scripts/smoke_test.py` (the NWS User-Agent).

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

Tests and checks:

```powershell
cd server; uv run pytest; cd ..                     # 82 tests, no network, no LLM
uv run --project server python scripts/smoke_test.py # external APIs reachable with the expected fields
```

## Evals

`evals/cases.yaml` holds 8 cases:
- the 4 acceptance questions;
- 2 follow-ups ("And what about Chicago specifically?" after Q1, freezing days after Q3);
- an out-of-scope question ("Where should I build a new hub?");
- an unknown hub ("What's the risk for the Boise hub?").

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

Latest results (2026-12-18): **mock 8/8 cases, 30/30 checks; live (`claude-sonnet-5-5`) 8/8 cases, 30/30 checks** (`evals/results/live_20261218_192606.json`). Earlier live runs, all committed, show the run-to-run variance and the fixes that followed:
- a Q4 tool-call loop that hit the round cap (fixed by the loop guard and forced final answer);
- a follow-up that quoted a number from the previous turn (handled by cross-turn grounding).

DECISIONS.md has the details.

## How I used AI

> **DRAFT.** To be rewritten by the author in their own words.

- Planning came first. A claude.ai planning chat produced PLAN.md (scope, KPI, schemas, build order), and CLAUDE.md set the working rules for Claude Code:
  - PLAN.md is the source of truth;
  - one build step at a time;
  - log every decision, including rejected proposals;
  - never claim something works without running it.

  Each step ended with the commands and their actual output.
- The AI-written plan assumed an NRI column `RFLD_AFREQ` (riverine flooding). The step-0 smoke test against the real v1.20 file showed it doesn't exist. The data dictionary showed Inland Flooding (`IFLD`) replaced Riverine, and the plan was corrected before any ingest code was written.
- A status rule I approved, "No Rating → value 0", was wrong. An ingest guard (raise when a non-zero value would be forced to 0) stopped the first ingest before any write: 72 county-hazard cells have non-zero frequencies under "No Rating". The rule was changed to keep the value.
- A proposal to divide all seven hazard frequencies by county area was rejected on evidence. It moved Denver's tornado percentile from 27.2 to 96.3 and San Bernardino's from 90.8 to 7.5 purely from county size. The NRI Technical Documentation (§5.2.2) and the data (IFLD = event-days / 28 in 100% of counties) showed only inland flooding is a raw county count, so only it is normalized.
- The original design forced a `submit_answer` tool with `tool_choice: any`. A live probe showed `claude-sonnet-5-5` rejects that with a 400. Before switching, a second live probe checked that structured outputs (`output_config.format`) work alongside tool calls; the switch came after that.
- A refusal-fallback feature that the AI's API guidance recommends by default was rejected: it was outside the plan and added a beta dependency.
- Q4 ("Why is Dallas high?") sometimes looped on identical tool calls until the round cap. My hypothesis was that contradictory tool output (EAL-based ratings vs our percentiles) confused the model. The AI added trace capture, and the trace looked consistent, so the cleanup was applied. A full live run then showed repeats on tools that never had those fields, so the hypothesis was recorded as not confirmed. Timeboxed probes ruled out a payload bug and structured outputs. The fix became deterministic in code: a loop guard and a forced final answer.
- While implementing a requested prompt line, the AI added a second, unrequested prompt sentence. It disclosed this itself; the sentence was removed, the two eval runs made with it were discarded, and the evals were rerun with only the requested change.
- Eval failures were reported as they happened, not tuned away: failing live runs are committed, and each fix is logged with its evidence in DECISIONS.md.
- Privacy: a guard blocked hardcoding a contact email into a script, so it moved to `.env`. The exported session transcripts are redacted (keys, `.env` values, email addresses) by `scripts/export_session.py`.
