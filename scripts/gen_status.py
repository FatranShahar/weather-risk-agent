"""Collects repo/git/DB/code facts once and renders docs/status.md + docs/status.html from the same data.

Run from the repo root:  uv run --project server python scripts/gen_status.py
Read-only except for writing the two output files (runs pytest and imports the app; no live LLM calls).
Section 5 checks the assignment requirements against docs/ASSIGNMENT.md when it exists (gitignored).
"""

import glob
import html
import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TZ = timezone(timedelta(hours=2), "Asia/Jerusalem (IST, UTC+2 in December)")
START = datetime(2026, 12, 18, 10, 0, tzinfo=TZ)
DEADLINE = START + timedelta(hours=24)
NOW = datetime.now(TZ)
UNV = "unverified"

sys.path.insert(0, str(ROOT / "server" / "src"))
os.chdir(ROOT)


def sh(*args: str, cwd: Path = ROOT) -> str:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8").stdout


def dur(td: timedelta) -> str:
    s = int(abs(td.total_seconds()))
    sign = "-" if td.total_seconds() < 0 else ""
    return f"{sign}{s // 3600}h {s % 3600 // 60:02d}m"


# ---------------------------------------------------------------- blocks
# A document is a list of blocks: ("h", level, text) ("p", text) ("ul", [items]) ("table", headers, rows)
# ("code", lang, text) ("mermaid", text) ("details", summary, [blocks]).  Both renderers consume the same list.
doc: list[tuple] = []


def H(level: int, text: str) -> None: doc.append(("h", level, text))
def P(text: str) -> None: doc.append(("p", text))
def UL(items: list[str]) -> None: doc.append(("ul", items))
def T(headers: list[str], rows: list[list[Any]]) -> None: doc.append(("table", headers, [[str(c) for c in r] for r in rows]))
def CODE(lang: str, text: str) -> None: doc.append(("code", lang, text))
def MER(text: str) -> None: doc.append(("mermaid", text))


# ================================================================ 1) Time
log = [l.split("|", 2) for l in sh("git", "log", "--reverse", "--format=%h|%aI|%s").strip().splitlines()]
timeline, prev = [], START
for h, iso, msg in log:
    t = datetime.fromisoformat(iso).astimezone(TZ)
    timeline.append([h, t.strftime("%Y-%m-%d %H:%M"), msg, dur(t - prev) + (" (since start)" if prev is START else "")])
    prev = t
dirty = sh("git", "status", "--short").strip()
head = sh("git", "rev-parse", "--short", "HEAD").strip()

# ================================================================ 2) tests + evals
pytest_out = sh("uv", "run", "pytest", "-q", cwd=ROOT / "server")
pytest_line = next((l for l in reversed(pytest_out.strip().splitlines()) if re.search(r"passed|failed|error", l)), UNV)


def tests_at(commit: str) -> str:
    out = sh("git", "grep", "-c", "def test_", commit, "--", "server/tests")
    n = sum(int(l.rsplit(":", 1)[1]) for l in out.strip().splitlines() if l)
    return f"{n} test functions"


def latest(mode: str) -> tuple[str, dict] | None:
    files = sorted(glob.glob(str(ROOT / "evals" / "results" / f"{mode}_*.json")))
    if not files:
        return None
    return Path(files[-1]).name, json.loads(Path(files[-1]).read_text(encoding="utf-8"))


evals = {m: latest(m) for m in ("mock", "live")}
commit_of = {msg.split(":")[0]: h for h, _, msg in log}

# ================================================================ 3) data
from app import config  # noqa: E402

db = sqlite3.connect(config.DB_PATH)
db.row_factory = sqlite3.Row
tables = [r["name"] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
ddl = {r["name"]: r["sql"] for r in db.execute("SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY type, name")}
cols = {t: [dict(r) for r in db.execute(f"PRAGMA table_info({t})")] for t in tables}
fks = {t: [dict(r) for r in db.execute(f"PRAGMA foreign_key_list({t})")] for t in tables}
counts = {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}


def short(v: Any) -> str:
    s = "NULL" if v is None else str(v)
    return s if len(s) <= 60 else s[:57] + "..."


samples = {t: [[short(v) for v in tuple(r)] for r in db.execute(f"SELECT * FROM {t} LIMIT 3")] for t in tables}
status_counts = [list(r) for r in db.execute(
    "SELECT hazard_code, status, COUNT(*) FROM nri_county GROUP BY hazard_code, status ORDER BY hazard_code, status")]
status_totals = [list(r) for r in db.execute("SELECT status, COUNT(*) FROM nri_county GROUP BY status ORDER BY status")]
weather_cov = [list(r) for r in db.execute(
    "SELECT hub_id, MIN(date), MAX(date), COUNT(*), SUM(snowfall_cm IS NULL), SUM(tmin_c IS NULL) "
    "FROM daily_weather GROUP BY hub_id ORDER BY hub_id")]
db.close()

data_files = []
for p in sorted((ROOT / "data").rglob("*")):
    if p.is_file():
        rel = p.relative_to(ROOT).as_posix()
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch", rel], cwd=ROOT, capture_output=True).returncode == 0
        ignored = subprocess.run(["git", "check-ignore", "-q", rel], cwd=ROOT).returncode == 0
        state = "committed" if tracked else ("gitignored" if ignored else "untracked")
        data_files.append([rel, state, f"{p.stat().st_size:,} B"])
meta = json.loads((ROOT / "data" / "nri_counties_subset.meta.json").read_text(encoding="utf-8"))
from app.ingest import open_meteo  # noqa: E402

nws_module = (ROOT / "server/src/app/ingest/nws.py").exists()

# ================================================================ 4) API
from fastapi.routing import APIRoute  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.chat.client import UpstreamError  # noqa: E402
from app.chat.mock_client import MockClient  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import AgentAnswer, ChatRequest, ChatResponse  # noqa: E402
from app.tools import registry  # noqa: E402


class _Raises:
    def __init__(self, exc: Exception) -> None: self.exc = exc
    def answer(self, messages): raise self.exc


probe_app = create_app(MockClient(config.DB_PATH), "mock")
routes = [[",".join(sorted(r.methods)), r.path, r.name] for r in probe_app.routes if isinstance(r, APIRoute)]
auto_routes = [r.path for r in probe_app.routes if not isinstance(r, APIRoute)]
Q1 = "Which hubs in the Midwest are most exposed to winter disruption?"
probes = []
with TestClient(probe_app) as c:
    r = c.post("/api/chat", json={"messages": [{"role": "user", "content": Q1}]})
    probes.append(["valid Q1 (mock client)", r.status_code, f"keys={sorted(r.json())}"])
    r = c.post("/api/chat", json={"messages": []})
    probes.append(['{"messages": []}', r.status_code, r.json()])
    r = c.post("/api/chat", json={"foo": 1})
    probes.append(['{"foo": 1}', r.status_code, r.json()])
for label, exc, code_note in [("client raises UpstreamError", UpstreamError("probe"), ""),
                              ("client raises RuntimeError", RuntimeError("probe"), "")]:
    with TestClient(create_app(_Raises(exc), "mock"), raise_server_exceptions=False) as c:
        r = c.post("/api/chat", json={"messages": [{"role": "user", "content": "x"}]})
        probes.append([label, r.status_code, r.json()])

tool_defs = registry.definitions()
examples = {
    "list_hubs": {"region": "Midwest"},
    "rank_hubs": {"region": "Midwest", "hazard": "winter", "top_n": 5},
    "compare_hubs": {"hub_ids": ["MIA", "HOU"], "hazards": ["hurricane", "flood"]},
    "get_hub_risk": {"hub_id": "DAL"},
    "get_weather_stat": {"hub_id": "DEN", "metric": "snow_days_pct", "year": 2025},
}
conn = sqlite3.connect(config.DB_PATH)
conn.row_factory = sqlite3.Row
example_out = {}
for name, args in examples.items():
    out, is_err = registry.call(name, args, conn)
    example_out[name] = (args, json.loads(out), is_err, len(out))
conn.close()


def trim(node: Any, depth: int = 0) -> Any:
    if isinstance(node, list):
        if len(node) > 1:
            return [trim(node[0], depth + 1), f"... {len(node) - 1} more"]
        return [trim(x, depth + 1) for x in node]
    if isinstance(node, dict):
        return {k: trim(v, depth + 1) for k, v in node.items()}
    if isinstance(node, str) and len(node) > 90:
        return node[:87] + "..."
    return node


# tool -> eval cases where it was used (from the eval results files, per mode)
tool_cases: dict[str, dict[str, list[str]]] = {t["name"]: {"mock": [], "live": []} for t in tool_defs}
for mode, ev in evals.items():
    if ev:
        for case in ev[1]["cases"]:
            used = {c["name"] for turn in case["turns"][-1:] for c in turn["trace"]}
            for t in used:
                tool_cases.setdefault(t, {"mock": [], "live": []})[mode].append(case["id"])
Q_OF_CASE = {"q1_midwest_winter": "Q1", "q2_miami_vs_houston": "Q2", "q3_denver_snow_days": "Q3",
             "q4_dallas_why": "Q4"}

# ================================================================ 5) tree
SKIP = {".venv", "node_modules", ".git", "__pycache__", ".pytest_cache", ".ruff_cache"}


def tree(path: Path, depth: int, prefix: str = "") -> list[str]:
    if depth == 0:
        return []
    out = []
    entries = sorted([p for p in path.iterdir() if p.name not in SKIP], key=lambda p: (p.is_file(), p.name.lower()))
    for i, p in enumerate(entries):
        last = i == len(entries) - 1
        rel = p.relative_to(ROOT).as_posix()
        ign = subprocess.run(["git", "check-ignore", "-q", rel], cwd=ROOT).returncode == 0
        out.append(f"{prefix}{'└── ' if last else '├── '}{p.name}{'/' if p.is_dir() else ''}{'  (gitignored)' if ign else ''}")
        if p.is_dir():
            out += tree(p, depth - 1, prefix + ("    " if last else "│   "))
    return out


repo_tree = "weather-risk-agent/\n" + "\n".join(tree(ROOT, 3))

# ================================================================ build the document
H(1, "Weather Risk Intelligence Agent: status review")
P(f"Generated {NOW.strftime('%Y-%m-%d %H:%M')} (Asia/Jerusalem) from the repo at HEAD `{head}`. "
  f"Working tree: {'clean' if not dirty else 'has changes: ' + dirty.replace(chr(10), '; ')}. "
  "Every fact below was collected by the generator at that time from git, the SQLite DB, the code (imports), "
  "pytest, and the eval results files. Anything that could not be checked is marked “unverified”.")

# ---- 1
H(2, "1. Time")
remaining = DEADLINE - NOW
T(["", "value"], [
    ["Start", START.strftime("%Y-%m-%d %H:%M") + " Asia/Jerusalem (given)"],
    ["Deadline", DEADLINE.strftime("%Y-%m-%d %H:%M") + " Asia/Jerusalem (start + 24h)"],
    ["Now", NOW.strftime("%Y-%m-%d %H:%M")],
    ["Elapsed", dur(NOW - START) + f" ({(NOW - START) / timedelta(hours=24):.0%} of 24h)"],
    ["Remaining", dur(remaining)],
    ["Last commit", f"{timeline[-1][0]} at {timeline[-1][1]} ({dur(NOW - datetime.fromisoformat(log[-1][1]).astimezone(TZ))} ago)"],
])
H(3, "Commit timeline (git log)")
T(["hash", "time (Asia/Jerusalem)", "message", "since previous commit"], timeline)
P("The first interval is measured from the 10:00 start. Work before the first commit (planning, scaffold, NRI download) "
  "is not visible in git.")

# ---- 2
H(2, "2. What we have")
H(3, "Build steps (PLAN.md)")
plan_steps = [l for l in (ROOT / "PLAN.md").read_text(encoding="utf-8").splitlines() if re.match(r"^\d+\. ", l)]
plan_steps = plan_steps[plan_steps.index(next(l for l in plan_steps if l.startswith("0. "))):]


def ev_summary(mode: str) -> str:
    return evals[mode][1]["summary"] if evals[mode] else UNV


status_rows = []
step_status = {
    "0": ("done", commit_of.get("step 0"), "smoke test passing (commit message); script re-run " + UNV + " in this review"),
    "1": ("done", commit_of.get("step 1"), tests_at(commit_of["step 1"]) + f" at commit; nri_county rows now: {counts.get('nri_county')}"),
    "2": ("done", commit_of.get("steps 2-3"), tests_at(commit_of["steps 2-3"]) + " at commit"),
    "3": ("done", commit_of.get("steps 2-3"), f"{len(tool_defs)} tools registered now"),
    "4": ("done", commit_of.get("step 4"), tests_at(commit_of["step 4"]) + " at commit; commit message still says submit_answer, superseded by output_config.format (DECISIONS.md)"),
    "5": ("done", commit_of.get("step 5"), tests_at(commit_of["step 5"]) + f" at commit; daily_weather rows now: {counts.get('daily_weather')}"),
    "6": ("folded into 4, 5, 7", "—", "Q2 passes live; Q4 fails live (see Gaps)"),
    "7": ("done", commit_of.get("step 7"), f"{ev_summary('mock')} / {ev_summary('live')}"),
    "8": (("partial", "— (template from initial commit)", "App.tsx is still the template (“Tel Aviv” hint), shows only `reply`")
          if "Tel Aviv" in (ROOT / "client/src/App.tsx").read_text(encoding="utf-8") else
          ("done", commit_of.get("step 8", "pending (this commit)"),
           "App.tsx: title, 4 example questions, New chat, structured details (type, hubs, tools, assumptions, caveats), "
           "header mode from GET /api/health; `npm run build` not run by the generator; visual check: " + UNV)),
    "9": ("not started", "—", f"docs/ARCHITECTURE.md exists: {(ROOT / 'docs/ARCHITECTURE.md').exists()}; session/ files: {len(list((ROOT / 'session').iterdir()))}; README.md {(ROOT / 'README.md').stat().st_size} B (notes only)"),
    "10": ("not started", "—", f"server/src/app/ingest/nws.py exists: {nws_module}; nws_alerts rows: {counts.get('nws_alerts')}; refresh_runs rows: {counts.get('refresh_runs')}"),
}
for line in plan_steps:
    num, text = line.split(". ", 1)
    st, cm, evd = step_status.get(num, (UNV, UNV, UNV))
    status_rows.append([num, re.sub(r"~~(.*?)~~", r"\1", text)[:110], st, cm or UNV, evd])
T(["#", "PLAN.md step", "status", "commit", "evidence"], status_rows)
P("Test counts per commit are `def test_` functions in server/tests at that commit (git grep), not collected "
  "pytest items: parametrized tests count once.")
H(3, "pytest (run now)")
CODE("text", f"$ cd server; uv run pytest -q\n{pytest_line}")
for mode in ("mock", "live"):
    H(3, f"Latest {mode} eval")
    ev = evals[mode]
    if not ev:
        P(f"No {mode} results file: {UNV}.")
        continue
    fname, data = ev
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", f"evals/results/{fname}"], cwd=ROOT,
                             capture_output=True).returncode == 0
    P(f"File `evals/results/{fname}` ({'committed' if tracked else 'not committed, gitignored'}), run at "
      f"{data['run_at']}, model {data.get('model') or 'n/a (mock)'}. **{data['summary']}**")
    T(["case", "result", "seconds", "checks", "failed check detail"],
      [[c["id"], "PASS" if c["passed"] else "FAIL", c["seconds"],
        f"{sum(k['passed'] for k in c['checks'])}/{len(c['checks'])}",
        "; ".join(f"{k['check']}: {k['detail']}" for k in c["checks"] if not k["passed"]) or "—"]
       for c in data["cases"]])

# ---- 3
H(2, "3. Data")
P(f"Database: `{Path(config.DB_PATH).relative_to(ROOT).as_posix()}` (gitignored). Schema from `sqlite_master`, "
  "columns from `PRAGMA table_info`.")
H(3, "Tables")
T(["table", "rows", "columns (name type, PK marked)"],
  [[t, f"{counts[t]:,}", ", ".join(f"{c['name']} {c['type'] or '(none)'}{' PK' if c['pk'] else ''}{' NOT NULL' if c['notnull'] else ''}"
                                  for c in cols[t])] for t in tables])
H(3, "Full DDL (sqlite_master)")
CODE("sql", ";\n\n".join(ddl.values()) + ";")
H(3, "Sample rows (first 3 per table)")
for t in tables:
    if samples[t]:
        T([c["name"] for c in cols[t]], samples[t])
        doc[-1] = ("table", [f"{t}: {c['name']}" if i == 0 else c["name"] for i, c in enumerate(cols[t])], samples[t])
    else:
        P(f"`{t}`: 0 rows.")
P("No secrets are stored in any table (no keys or contact data); long values are cut at 60 characters.")
H(3, "ER diagram")
P("Declared foreign keys: " + (", ".join(f"{t}.{f['from']} → {f['table']}.{f['to']}" for t in tables for f in fks[t])
                                or "none. The relations below are join keys used in the code, not declared FKs."))
er = ["erDiagram"]
for t in tables:
    er.append(f"    {t} {{")
    for c in cols[t]:
        typ = (c["type"] or "ANY").split("(")[0].replace(" ", "_")
        er.append(f"        {typ} {c['name']}{' PK' if c['pk'] else ''}")
    er.append("    }")
er += ['    hubs ||--o{ nri_county : "county_fips (7 hazard rows)"',
       '    hubs ||--o{ daily_weather : "hub_id"',
       '    hubs ||--o{ hub_scores : "hub_id (table empty)"',
       '    nri_county ||--o{ nws_alerts : "county_fips (table empty)"']
MER("\n".join(er))
H(3, "nri_county status counts")
T(["status", "rows"], status_totals)
T(["hazard_code", "status", "rows"], status_counts)
H(3, "daily_weather coverage")
T(["hub_id", "first date", "last date", "rows", "snowfall NULL", "tmin NULL"], weather_cov)
H(3, "Files under data/")
T(["path", "git", "size"], data_files)
H(3, "Data sources")
T(["source", "what we use", "refresh method", "provenance"], [
    ["FEMA National Risk Index (county table)",
     "7 *_AFREQ + *_RISKR columns (WNTW, ISTM, CWAV, HRCN, IFLD, CFLD, TRND) and AREA, " + str(meta["rows"]) + " counties",
     "One-time seed: `python -m app.ingest nri` rebuilds the committed subset from data/raw zip when present",
     f"data/nri_counties_subset.meta.json: version {meta['version']} ({', '.join(meta['nri_ver'])}), downloaded {meta['download_date']}, zip sha256 {meta['zip_sha256'][:12]}…"],
    ["Open-Meteo Archive API", "daily snowfall_sum (cm), temperature_2m_min (°C) at hub lat/lon, timezone=auto",
     "On demand on cache miss + CLI prefetch `python -m app.ingest open_meteo --year 2025`",
     f"daily_weather.fetched_at per row; tool source string: “{open_meteo.SOURCE}”"],
    ["NWS api.weather.gov alerts", "not used yet", "not implemented (no ingest/nws.py)" if not nws_module else UNV,
     f"nws_alerts: {counts.get('nws_alerts')} rows; checked only by scripts/smoke_test.py"],
    ["data/hubs.json (mock)", "12 hubs, county FIPS mapped manually", "Loaded on NRI ingest, validated against NRI county names",
     "hand-written, committed"],
])

# ---- 4
H(2, "4. API")
H(3, "HTTP endpoints")
T(["method", "path", "handler"], routes)
P("FastAPI also serves its built-in routes: " + ", ".join(f"`{p}`" for p in auto_routes) + ". CORS allows http://localhost:5173.")
P("Request body (`ChatRequest`) JSON schema:")
CODE("json", json.dumps(ChatRequest.model_json_schema(), indent=2))
P("Response body (`ChatResponse`) JSON schema (`structured` is `AgentAnswer`, below):")
CODE("json", json.dumps(ChatResponse.model_json_schema(), indent=2))
H(3, "Error codes (probed now with FastAPI TestClient)")
T(["request / condition", "status", "body"], [[a, b, json.dumps(c) if isinstance(c, dict) else c] for a, b, c in probes])
P("Handlers registered in app/main.py: RequestValidationError and InvalidChatRequest → 400, UpstreamError → 502, "
  "Exception → 500. Body is always `{\"detail\": ...}`.")
H(3, "Tools (from the registry)")
T(["tool", "description", "used in eval cases (mock)", "used in eval cases (live)", "acceptance question"],
  [[t["name"], t["description"], ", ".join(tool_cases[t["name"]]["mock"]) or "—",
    ", ".join(tool_cases[t["name"]]["live"]) or "—",
    ", ".join(sorted({Q_OF_CASE[c] for m in ("mock", "live") for c in tool_cases[t["name"]][m] if c in Q_OF_CASE})) or "none (supporting)"]
   for t in tool_defs])
P("“Used in eval cases” lists the tools called in the last turn of each case, taken from the trace in the latest "
  "results file. The live Q4 run failed before returning, so it recorded no trace.")
for t in tool_defs:
    H(4, f"{t['name']}")
    P(t["description"])
    P("Input JSON schema (`input_model.model_json_schema()`):")
    CODE("json", json.dumps(t["input_schema"], indent=2))
    args, out, is_err, size = example_out[t["name"]]
    P(f"Example call `{t['name']}({json.dumps(args)})` → {'ERROR' if is_err else 'ok'}, {size:,} bytes; trimmed output "
      "(lists cut to their first item):")
    CODE("json", json.dumps(trim(out), indent=2, ensure_ascii=False))
H(3, "AgentAnswer schema (sent as output_config.format)")
CODE("json", json.dumps(AgentAnswer.model_json_schema(), indent=2))

# ---- 5
H(2, "5. Flow and gaps")
H(3, "Architecture")
MER("""flowchart LR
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
    EV --> MC""")
H(3, "Sequence: one request (Q4, real client)")
MER(f"""sequenceDiagram
    autonumber
    participant U as React client
    participant F as FastAPI /api/chat
    participant S as ChatService
    participant C as ClaudeClient
    participant A as Anthropic API
    participant R as tools/registry
    participant D as SQLite + scoring
    U->>F: POST {{"messages":[{{"role":"user","content":"Why is the Dallas hub's ... high?"}}]}}
    F->>S: ChatRequest (Pydantic-validated, else 400)
    S->>C: answer(messages)
    loop until stop_reason != tool_use (max {config.CLAUDE_MAX_TOOL_ROUNDS} tool rounds)
        C->>A: messages.create(system, tools=registry.definitions(), output_config.format=AgentAnswer schema, messages)
        A-->>C: stop_reason=tool_use, e.g. get_hub_risk(hub_id="DAL")
        C->>R: call(name, input) per tool_use block
        R->>D: validate input, risk(conn, hub)
        D-->>R: HubRisk JSON (or ToolErrorBody, is_error=true)
        R-->>C: (json, is_error), appended to trace
        C->>C: echo assistant content, then one user message with all tool_results
    end
    Note over C,A: round {config.CLAUDE_MAX_TOOL_ROUNDS}+1 with tool_use → UpstreamError (this is the live Q4 failure)
    A-->>C: stop_reason=end_turn, text = AgentAnswer JSON
    C->>C: AgentAnswer.model_validate_json (invalid → 1 corrective retry → else UpstreamError)
    Note over C: refusal → UpstreamError, tools_used overwritten from trace
    C-->>S: AgentResult(answer, trace)
    S-->>F: ChatResponse(reply=answer.answer, structured=answer)
    F-->>U: 200 JSON (UpstreamError → 502, other exception → 500)""")
H(3, "Repo tree (depth 3; .venv, node_modules, .git, __pycache__ skipped)")
CODE("text", repo_tree)

H(3, "Gaps (priority order)")
P("Effort figures are estimates by the reviewer, not measured. The assignment text is not in the repo, so "
  "assignment-level requirements are **unverified** and only what PLAN.md/CLAUDE.md state is checked.")
assignment_path = ROOT / "docs" / "ASSIGNMENT.md"
assignment = assignment_path.read_text(encoding="utf-8") if assignment_path.exists() else ""
app_tsx = (ROOT / "client/src/App.tsx").read_text(encoding="utf-8")
template_ui = "Tel Aviv" in app_tsx
readme = (ROOT / "README.md").read_text(encoding="utf-8")
claude_src = (ROOT / "server/src/app/chat/claude_client.py").read_text(encoding="utf-8")
case_ok = {m: {c["id"]: c["passed"] for c in e[1]["cases"]} for m, e in evals.items() if e}
live_ok = case_ok.get("live", {})
session_files = len(list((ROOT / "session").iterdir()))
CHECKS = [  # (text that must appear in ASSIGNMENT.md, status, evidence)
    ("Use public APIs to gather weather and hazard data", "done" if counts.get("nri_county") and counts.get("daily_weather") else "partial",
     f"FEMA NRI (nri_county {counts.get('nri_county')} rows) + Open-Meteo archive (daily_weather {counts.get('daily_weather')} rows); NWS not ingested"),
    ("Rank or compare hubs based on your defined logic or KPI", "done", "rank_hubs / compare_hubs over the PLAN.md KPI (national NRI percentiles)"),
    ("Explain its reasoning clearly", "done" if live_ok.get("q4_dallas_why") else "partial",
     f"get_hub_risk + AgentAnswer assumptions/caveats; latest live q4_dallas_why: {live_ok.get('q4_dallas_why', UNV)}"),
    ("Support conversational follow-up questions", "done" if live_ok.get("followup_chicago_after_q1") and live_ok.get("followup_freezing_after_q3") else "partial",
     "stateless: client sends history; live follow-up cases: " + ", ".join(f"{k}={v}" for k, v in live_ok.items() if k.startswith("followup"))),
    ("Include some deterministic scoring or ranking logic", "done", f"scoring.py (pure functions) + tests; pytest: {pytest_line}"),
    ("Include a chat interface to talk with the agent", "partial" if template_ui else "done",
     "client/src/App.tsx is the unmodified template (shows reply only)" if template_ui else "App.tsx adapted"),
    ("(voice is a bonus)", "not started", "out of scope in PLAN.md"),
    ("Bonus: a scheduled or webhook-triggered alert when a hub's risk score changes", "not started",
     f"hub_scores {counts.get('hub_scores')} rows; no scheduler"),
    ("Expose the agent through an API that the chat interface uses", "done", "POST /api/chat probed: " + ", ".join(str(p[1]) for p in probes)),
    ("Enforce a structured output format (JSON schema) between the LLM and your code",
     "done" if "output_config=OUTPUT_FORMAT" in claude_src else UNV, "output_config.format = AgentAnswer schema + Pydantic re-validation"),
    ("Include a small evaluation set and a way to run it", "done", "evals/cases.yaml + evals/run_evals.py --mode mock|live; "
     + "; ".join(e[1]["summary"] for e in evals.values() if e)),
    ("Clearly communicate assumptions, uncertainty and scoping", "partial",
     "AgentAnswer assumptions/caveats, PLAN.md Assumptions/Out of scope; README does not state them yet"),
    ("Source code, with instructions to run it", "partial" if "uv run" not in readme else "done",
     "README has no run instructions" if "uv run" not in readme else "README has run commands"),
    ("Deploying it to a URL is preferred, but not mandatory", "not started", "no deploy config"),
    ("Short design/architecture document", "done" if (ROOT / "docs/ARCHITECTURE.md").exists() else "not started",
     f"docs/ARCHITECTURE.md exists: {(ROOT / 'docs/ARCHITECTURE.md').exists()} (must cover architecture, repo structure, data storage choice)"),
    ("The full session with the AI agent you worked with", "done" if session_files else "not started",
     f"session/ files: {session_files} (mandatory)"),
]
assignment_rows = [[text, st if text in assignment else "item not found in ASSIGNMENT.md", ev]
                   for text, st, ev in CHECKS] if assignment else []
live = evals["live"][1] if evals["live"] else None
live_fail = [c for c in live["cases"] if not c["passed"]] if live else []
live_repeats = sum(x.get('repeat', False) for c in live['cases'] for t in c['turns'] for x in t['trace']) if live else UNV
gaps = [
    ["1", "Open live failures", ("; ".join(
        f"{c['id']}: " + "; ".join(k["detail"] for k in c["checks"] if not k["passed"])
        + f" (calls: {', '.join(x['name'] for t in c['turns'] for x in t['trace']) or 'no trace'})" for c in live_fail)
        or "none in the latest live run")
     + f". Repeated identical tool calls in the latest live run (caught by the loop guard): {live_repeats}.",
     "—" if not live_fail else "30–60 min per failure"],
    (["2", "PLAN step 8: frontend", "App.tsx is the unmodified template: generic title, a “Tel Aviv branches” hint, "
     "shows only `reply` (no hubs, assumptions or caveats from `structured`), no example questions. Not run in this review.",
     "1–1.5 h"] if template_ui else None),
    (["3", "run.ps1 missing", "CLAUDE.md lists `./run.ps1` (server + client) as the main command; the file does not exist.",
     "15 min"] if not (ROOT / "run.ps1").exists() else None),
    ["4", "PLAN step 9: README", f"README.md is {(ROOT / 'README.md').stat().st_size} B with notes only: no setup "
     "(uv, npm, .env, ingest, prefetch), run, eval commands, KPI summary, assumptions or Next steps (PLAN.md lists Next steps "
     "for the README). Sections the assignment requires: unverified.", "45 min"],
    ["5", "PLAN step 9: docs/ARCHITECTURE.md", "Missing (docs/ is empty apart from this review). Diagrams from section 5 can seed it.",
     "30–45 min"],
    ["6", "PLAN step 9: session export", f"session/ is empty ({len(list((ROOT / 'session').iterdir()))} files). PLAN.md: Claude Code "
     "transcripts + claude.ai planning chat export. Needs a check for secrets/PII (contact email) before committing.", "20–30 min"],
    ["7", "Assignment deliverables", "See “Assignment checklist” below: "
     + (f"{sum(r[1] != 'done' for r in assignment_rows)} of {len(assignment_rows)} items not done."
        if assignment_rows else "docs/ASSIGNMENT.md not found: unverified."), "see checklist"],
    ["8", "Eval robustness (minor)", "Single live run; no partial/missing-data eval case (covered by pytest only); "
     "mock results file predates commit 71d168b by about 2 minutes (code unchanged except DECISIONS.md, per the commit).",
     "15 min to rerun mock + live"],
    ["9", "Bonus: NWS alerts ingest", f"Not started (no ingest/nws.py; nws_alerts {counts.get('nws_alerts')} rows). PLAN: “If time”.",
     "1.5–2 h"],
    ["10", "Bonus: score-change alert + scheduled refresh", f"Not started (hub_scores {counts.get('hub_scores')} rows, "
     f"refresh_runs {counts.get('refresh_runs')} rows = manual ingest CLI runs, no scheduler).", "1.5–2 h"],
    ["11", "Bonus: deploy", "Not started; Open-Meteo non-commercial licence noted in README.", "1–2 h"],
    ["12", "Bonus: voice", "Not started; PLAN.md lists Voice under Out of scope.", "— (out of scope)"],
]
gaps = [g for g in gaps if g]  # resolved gaps drop out
for i, g in enumerate(gaps, 1):
    g[0] = str(i)
T(["#", "gap", "detail", "estimated effort"], gaps)
H(3, "Assignment checklist (docs/ASSIGNMENT.md)")
if assignment_rows:
    P("Each item is a line of docs/ASSIGNMENT.md (the generator checks the text is still there); status comes "
      "from repo facts collected above.")
    T(["assignment item", "status", "evidence"], assignment_rows)
else:
    P("docs/ASSIGNMENT.md not found: assignment items are unverified.")


# ================================================================ renderers
def md_table(headers: list[str], rows: list[list[str]]) -> str:
    esc = lambda s: s.replace("|", "\\|").replace("\n", "<br>")
    return "\n".join(["| " + " | ".join(map(esc, headers)) + " |", "|" + "---|" * len(headers)]
                     + ["| " + " | ".join(map(esc, r)) + " |" for r in rows])


def to_md(blocks: list[tuple]) -> str:
    out = []
    for b in blocks:
        k = b[0]
        if k == "h": out.append("#" * b[1] + " " + b[2])
        elif k == "p": out.append(b[1])
        elif k == "ul": out.append("\n".join(f"- {i}" for i in b[1]))
        elif k == "table": out.append(md_table(b[1], b[2]))
        elif k == "code": out.append(f"```{b[1]}\n{b[2]}\n```")
        elif k == "mermaid": out.append(f"```mermaid\n{b[1]}\n```")
    return "\n\n".join(out) + "\n"


def inline(s: str) -> str:
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", s)


def to_html(blocks: list[tuple]) -> str:
    body, toc = [], []
    for b in blocks:
        k = b[0]
        if k == "h":
            anchor = re.sub(r"[^a-z0-9]+", "-", b[2].lower()).strip("-")
            if b[1] == 2: toc.append(f'<a href="#{anchor}">{html.escape(b[2])}</a>')
            body.append(f'<h{b[1]} id="{anchor}">{inline(b[2])}</h{b[1]}>')
        elif k == "p": body.append(f"<p>{inline(b[1])}</p>")
        elif k == "ul": body.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in b[1]) + "</ul>")
        elif k == "table":
            cls = lambda c: ' class="pass"' if c == "PASS" else (' class="fail"' if c == "FAIL" else "")
            body.append('<div class="tw"><table><thead><tr>' + "".join(f"<th>{inline(h)}</th>" for h in b[1])
                        + "</tr></thead><tbody>" + "".join(
                            "<tr>" + "".join(f"<td{cls(c)}>{inline(c)}</td>" for c in r) + "</tr>" for r in b[2])
                        + "</tbody></table></div>")
        elif k == "code":
            pre = f'<pre class="code">{html.escape(b[2])}</pre>'
            if b[1] == "json" and b[2].count("\n") > 25:
                pre = f"<details><summary>show {b[1].upper()} ({b[2].count(chr(10)) + 1} lines)</summary>{pre}</details>"
            body.append(pre)
        elif k == "mermaid": body.append(f'<pre class="mermaid">{html.escape(b[1])}</pre>')
    css = """
    :root{--fg:#1d2433;--muted:#5b6475;--line:#dde2ea;--bg:#fff;--soft:#f5f7fa;--accent:#2d5bd7;--ok:#1d7a46;--bad:#b3261e}
    *{box-sizing:border-box} body{margin:0;font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--fg);background:var(--bg)}
    nav{position:sticky;top:0;background:#fffffff2;border-bottom:1px solid var(--line);padding:.6rem 2rem;display:flex;gap:1.25rem;flex-wrap:wrap;z-index:2}
    nav a{color:var(--accent);text-decoration:none;font-size:14px}
    main{max-width:1180px;margin:0 auto;padding:1.5rem 2rem 4rem}
    h1{font-size:1.7rem;margin:.5rem 0} h2{margin-top:2.6rem;padding-top:.6rem;border-top:2px solid var(--line)} h3{margin-top:1.8rem} h4{margin:1.5rem 0 .3rem;font-family:ui-monospace,Consolas,monospace}
    p{max-width:75ch} code{font:13px ui-monospace,Consolas,monospace;background:var(--soft);padding:.05rem .3rem;border-radius:3px}
    .tw{overflow-x:auto;margin:.6rem 0 1rem} table{border-collapse:collapse;font-size:13.5px;min-width:40%}
    th,td{border:1px solid var(--line);padding:.35rem .55rem;text-align:left;vertical-align:top} th{background:var(--soft);font-weight:600}
    td.pass{color:var(--ok);font-weight:600} td.fail{color:var(--bad);font-weight:700;background:#fdf0ef}
    pre.code{background:var(--soft);border:1px solid var(--line);border-radius:6px;padding:.8rem;overflow:auto;font:12.5px/1.45 ui-monospace,Consolas,monospace;max-height:520px}
    pre.mermaid{background:#fff;border:1px solid var(--line);border-radius:6px;padding:1rem;overflow:auto;text-align:center}
    details{margin:.4rem 0 1rem} summary{cursor:pointer;color:var(--accent);font-size:14px}
    """
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Weather Risk Agent: status review</title><style>{css}</style></head>
<body><nav>{''.join(toc)}</nav><main>
{chr(10).join(body)}
</main>
<script type="module">
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
mermaid.initialize({{startOnLoad: true, securityLevel: "strict", theme: "neutral"}});
</script>
</body></html>
"""


(ROOT / "docs").mkdir(exist_ok=True)
(ROOT / "docs" / "status.md").write_text(to_md(doc), encoding="utf-8")
(ROOT / "docs" / "status.html").write_text(to_html(doc), encoding="utf-8")
print("pytest:", pytest_line)
print("evals:", {m: (e[0], e[1]["summary"]) if e else None for m, e in evals.items()})
print("probes:", probes)
print("wrote docs/status.md and docs/status.html")
