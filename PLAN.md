# PLAN — Weather Risk Intelligence Agent

Source of truth for scope and decisions. Anything not here is out of scope until this file changes.

## Problem
Logistics company with regional distribution hubs across the US. Analysts choose a few hubs per year for resilience investment. The agent helps them see which hubs are most exposed to weather disruption, and why.

## Acceptance questions (= eval seed)
1. Which hubs in the Midwest are most exposed to winter disruption?
2. Compare Miami and Houston in terms of hurricane and flood exposure.
3. What percentage of days in Denver last year had snowfall? ("last year" = 2025)
4. Why is the Dallas hub's weather disruption risk high?

## Assumptions
- Hub list is not given → mock of ~12 hubs in `data/hubs.json`. Each hub is mapped manually to one county FIPS.
- Score = **long-term structural exposure** (investment horizon), not a short-term forecast.
- Score is a **prioritization indicator**, not a probability of damage or loss.
- "Midwest" = US Census Midwest region (IL, IN, MI, OH, WI, IA, KS, MN, MO, NE, ND, SD).
- Hub exposure = exposure of its county.
- Flood mixes two time bases: IFLD_AFREQ is an annualized frequency from 1996–2023 events, while CFLD_AFREQ is a probability from a single 2025 dataset (`NRI_HazardInfo.csv` FrequencyModel). Each is converted to a national percentile before the `max`, so the scales line up, but the inputs differ in kind.
- **Only IFLD is divided by county area.** Per NRI Technical Documentation v1.20 §5.2.2 / Table 5, Inland Flooding is the only one of our 7 hazards counted directly at county level (NCEI event-days in the county / years), so it grows with county size. The other 6 are area-weighted aggregations of block- or fishnet-level rates and are used as published. IFLD is ranked on `IFLD_AFREQ / AREA` (event-days per sq mi per year); `method` = `county_reported_events_per_area` for IFLD, `area_weighted_rate` for the rest.
- NRI coastal flooding (CFLD) includes the Great Lakes shoreline (Technical Documentation v1.20, Coastal Flooding), so Great Lakes counties such as Cook County (Chicago) have coastal flood exposure. Tools return this as a caveat whenever CFLD applies to a hub.
- IFLD also carries a fixed caveat: flood reports concentrate in populous counties (Spearman ρ = 0.45 between IFLD_AFREQ and population), so urban counties may rank higher partly because of reporting.

## Data sources
| Source | Use | MVP | Refresh |
|---|---|---|---|
| FEMA National Risk Index v1.20 (county CSV) | Hazard annualized frequency per county → score | Yes | One-time seed |
| Open-Meteo Archive API | Daily snowfall_sum + temperature_2m_min (reanalysis model data, not station observations) for `get_weather_stat` | Yes | On demand on cache miss + CLI prefetch |
| NWS api.weather.gov alerts | Active alerts per county → current (operational) score layer | Bonus | Scheduled refresh (APScheduler, default daily) + POST /api/admin/refresh |
| OpenFEMA Disaster Declarations v2 | Empirical history | No (Next steps) | — |

Notes: NWS requires a `User-Agent` header. FIPS is stored as a 5-char string (leading zero). Verify NRI column names against the v1.20 data dictionary.

## KPI (deterministic)
Per hazard group, 0–100, using **national percentile rank across all US counties** (computed in our code from the full NRI CSV):
```
winter    = mean(pctl(WNTW_AFREQ), pctl(ISTM_AFREQ), pctl(CWAV_AFREQ))
hurricane = pctl(HRCN_AFREQ)
flood     = max(pctl(IFLD_AFREQ / AREA), pctl(CFLD_AFREQ))
tornado   = pctl(TRND_AFREQ)
composite = max(groups)          # invest against the biggest threat
dominant_hazard = argmax(groups) # ties broken by config.DOMINANT_TIE_ORDER: winter, hurricane, flood, tornado
completeness = available_groups / total_groups
```
- Annualized frequency, not EAL: EAL scales with building value, while frequency is closer to operational disruption.
- National percentile, not min-max over hubs: absolute and stable, and it doesn't shift when hubs are added.
- `max`, not a weighted mean: a single extreme hazard is not diluted, and no weights need defending.
- Missing group → excluded, `data_status="missing"`. If completeness < 1, composite is a **lower bound** and must be stated as one. Missing data is never 0.
- A group is missing if **any** of its inputs is missing (no partial mean/max). Computation is full precision; scores and percentiles in tool output are **floored to 1 decimal** (never displays 100).
- **Status comes from the NRI `*_RISKR` rating, not from the value** (a blank or 0 value is ambiguous). The rating only detects two cases:
  | `*_RISKR` | value used | status | in scoring / percentile population |
  |---|---|---|---|
  | Not Applicable | 0 | `not_applicable` | yes (counts as available) |
  | Insufficient Data | none | `missing` | no |
  | any other rating, incl. No Rating | as given | `ok` | yes |
  "No Rating" is about risk/EAL, not events: 72 county-hazard cells carry a non-zero frequency under it, so it must not be read as 0.
- **Percentile:** `pctl(x) = 100 × count(value < x) / N`, per hazard, over the N non-missing counties. The lowest value (0) → 0, the max is < 100, ties get the same pctl.
- Open-Meteo does **not** feed the score. It is evidence/statistics only, so all groups use one consistent method.
- Weather stats: snow day = daily `snowfall_sum` > 0 cm; freeze day = daily `temperature_2m_min` < 0 °C (thresholds in config). Days are local to the hub (`timezone=auto`), at the hub's lat/lon. Missing days are excluded from the denominator and reported, never counted as 0. Future years are rejected; the current year is flagged `partial_year` (period ends yesterday). Value = numerator / denominator in %, rounded to 1 decimal.

## Two-layer score (bonus)
- **Baseline** = the NRI score above, unchanged. `rank_hubs` ranks by baseline: investment decisions are long-term and must not swing with today's weather.
- **Current** = baseline escalated by active NWS alerts. Per group: `current_g = max(baseline_g, severity_floor)` for each active alert in the hub's county whose event maps to that group (config dict; unmapped events are stored but ignored). Floors (config, uncalibrated): Extreme 100, Severe 90, Moderate 75, Minor 60. `current_composite = max(current_g)`. No alerts → current = baseline.
- **Bands** on current_composite: Low < 40 ≤ Medium < 70 ≤ High < 90 ≤ Extreme.
- **Refresh** (in-process APScheduler every REFRESH_INTERVAL_MINUTES, default 1440, plus POST /api/admin/refresh): NWS ingest (replace the active set; county = geocode.SAME minus its first digit) → both scores per hub → snapshot into hub_scores → a band change writes a row to `alerts` and POSTs to ALERT_WEBHOOK_URL if set (failure logged, never fatal) → refresh_runs row. GET /api/alerts lists them.
- get_hub_risk and compare_hubs return baseline_composite, current_composite and the active alerts behind any escalation (event, severity, expires).

## Architecture
```
External APIs ──> ingest (CLI / scheduled) ──> SQLite
                                                │
React chat UI ──> FastAPI /chat ──> Agent loop ──> Tools (Python fns) ──> services/scoring ──> SQLite
                                     │   ▲
                                     ▼   │
                                  Anthropic API (tool use + structured output: final answer = AgentAnswer JSON)
```
- The agent never calls external APIs, never writes SQL, never computes numbers. It only calls the tools below.
- Every number in an answer comes from a tool result.
- No router/classifier: the tool-use loop is the router.
- Mock LLM mode when `ANTHROPIC_API_KEY` is absent (deterministic, for evals/demo).

## Stack
Python 3.12+, FastAPI, Pydantic v2, httpx, sqlite3, anthropic SDK, pytest. Frontend: React/Vite/TS reused from `fde-template`.
Pydantic models are the single source of truth: tool input schemas, validation and the LLM output schema.

## Storage — SQLite
Sources are flat/tabular, queries are FIPS joins and aggregates, single user, zero setup, runs anywhere in the interview. No vector DB: there is no unstructured text to retrieve.
```
hubs(hub_id, name, city, state, county_fips, county_name, lat, lon, region, criticality)
nri_county(county_fips, state, county_name, nri_ver, area_sq_mi, hazard_code, afreq, rating, status, pctl)   -- long format
daily_weather(hub_id, date, snowfall_cm, tmin_c, fetched_at)           -- Open-Meteo cache; NULL = missing
nws_alerts(id, county_fips, event, severity, onset, expires, fetched_at, raw_json)  -- PK (id, county_fips): one alert covers many counties; replaced on each refresh
hub_scores(hub_id, computed_at, baseline_composite, current_composite, current_band, dominant_hazard, completeness, components_json)
alerts(id, hub_id, created_at, old_band, new_band, baseline_composite, current_composite, reason_json, webhook_status)
refresh_runs(source, started_at, finished_at, status, rows)
```

## Schemas (Pydantic, sketch)
```
HazardGroup = Literal["winter","hurricane","flood","tornado"]
DataStatus  = Literal["ok","missing","stale","not_applicable"]

Hub: hub_id, name, city, state, county_fips, county_name, lat, lon, region, criticality
Method      = Literal["area_weighted_rate","county_reported_events_per_area"]
HubRef: hub_id, name, state, region
HazardInput: code, pctl, data_status, method      # method is per input: flood mixes IFLD and CFLD; afreq and the NRI rating stay in the DB, not in tool output
HazardScore: group, score: float|None, data_status, inputs: list[HazardInput]
HubRisk: hub: HubRef, hazards: list[HazardScore], composite, composite_is_lower_bound, dominant_hazard, completeness, caveats: list[str]
Every tool output has one top-level `source` string. rank_hubs(hazard=…) and compare_hubs(hazards=…) return only the requested groups in `hazards`; composite, dominant_hazard and caveats still cover all groups. get_hub_risk returns {source, hub: Hub, risk: HubRisk} with all groups (the full hub only here).

Tools:
list_hubs(region: str|None) -> list[Hub]
rank_hubs(region: str|None, hazard: HazardGroup|None, top_n: int=5) -> list[HubRisk] (sorted)
compare_hubs(hub_ids: list[str] (2..5), hazards: list[HazardGroup]|None) -> list[HubRisk]
get_hub_risk(hub_id: str) -> {source, hub: Hub, risk: HubRisk}
get_weather_stat(hub_id: str, metric: Literal["snow_days_pct","freeze_days_pct"], year: int) -> {source, hub_id, metric, year, period_start, period_end, partial_year, value, numerator, denominator, missing_days, threshold, definition}

AgentAnswer (final answer via output_config.format = AgentAnswer JSON schema):
answer: str
question_type: Literal["rank","compare","stat","explain","out_of_scope"]
hubs_referenced: list[str]
tools_used: list[str]
assumptions: list[str]
caveats: list[str]
```
Unknown hub / city → tool returns a structured error, and the agent says so. It does not guess.

## Build order (backend first, vertical slice first)
0. **API smoke test**: NRI CSV download + columns, Open-Meteo Denver 2025, NWS alerts with User-Agent.
1. hubs.json + SQLite schema + NRI ingest + percentile computation. Ingest reads the committed `data/nri_counties_subset.csv` (rebuilt from `data/raw/NRI_Table_Counties.zip` when present) and fails if a hub's FIPS is not in NRI or its `county_name` doesn't match.
2. scoring.py + unit tests (incl. missing data, ties).
3. Tools + tests without the LLM.
4. Agent loop + structured final answer (AgentAnswer) → vertical slice: Q1 end-to-end.
5. Open-Meteo ingest + `get_weather_stat` → Q3.
6. ~~Q2, Q4, follow-ups (conversation history per session).~~ Folded into steps 4, 5 and 7 (tools + loop in 4, follow-ups verified live in 4 and 5, Q2/Q4 live end-to-end in the step 7 eval run).
7. Evals runner.
8. Frontend wired to `/chat`: example questions (Q1–Q4), New chat, full history per request, structured details per answer (question type, hubs, tools, assumptions, caveats); `GET /api/health` so the header shows real/mock + model; `run.ps1`.
9. README + ARCHITECTURE.md + session export.
10. Bonus: NWS alerts ingest + two-layer score (baseline / current) + scheduled refresh + band-change alert (table + webhook). Deploy if time.

## Eval set (`evals/cases.yaml`)
- Deterministic (no LLM): scoring math, percentile, max/argmax, ties, missing group → completeness < 1 and not 0.
- Agent (mock + live): the 4 acceptance questions → expected tool(s), expected hubs in top results, numbers equal tool output.
- Follow-up: "And what about Chicago?" after Q1.
- Out of scope: "Where should I build a new hub?" → `out_of_scope` + explanation.
- Unknown hub: "Risk for Boise hub?" → no fabrication.

## Out of scope
Voice; OpenFEMA; site selection for new hubs; forecasts / short-term operations; precautions / RAG; criticality in the score (stored, not scored); auth; weight calibration.

## Next steps (README)
Calibrate with client downtime/cost data; server-side conversation session that keeps tool results across turns (so follow-ups don't re-call tools); OpenFEMA empirical layer; `score_location(county_fips)` for site candidates; tract-level NRI; forecast layer.

## Process
- `DECISIONS.md`: one line per decision (what was proposed, what was chosen, why).
- Commit per build step.
- Session logs: Claude Code transcripts + export of the claude.ai planning chat → `session/`.
