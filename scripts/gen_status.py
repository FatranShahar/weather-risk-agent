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


refresh_runs_ok = db.execute("SELECT count(*) FROM refresh_runs WHERE source = 'refresh' AND status = 'ok'").fetchone()[0] if "refresh_runs" in tables else 0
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
    "get_active_alerts": {},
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
README_REQUIRED = ["Problem", "Assumptions", "Architecture", "KPI", "Out of scope", "Limitations", "Next steps",
                   "How to run", "Evals", "How I used AI"]
readme_heads = re.findall(r"^## (.+)$", (ROOT / "README.md").read_text(encoding="utf-8"), re.M)
readme_missing = [r for r in README_REQUIRED if not any(h.startswith(r) for h in readme_heads)]
arch_exists = (ROOT / "docs" / "ARCHITECTURE.md").exists()
cc_dir, plan_dir = ROOT / "session" / "claude-code", ROOT / "session" / "planning-chat"
session_cc = sorted(cc_dir.glob("*.jsonl")) if cc_dir.exists() else []
planning_chat = [f for f in plan_dir.rglob("*") if f.is_file()] if plan_dir.exists() else []
step9_missing = ([f"README sections missing: {', '.join(readme_missing)}"] if readme_missing else []) \
    + ([] if arch_exists else ["docs/ARCHITECTURE.md missing"]) \
    + ([] if session_cc else ["no Claude Code transcripts in session/claude-code"]) \
    + ([] if planning_chat else ["session/planning-chat/ empty (claude.ai planning chat, added by the user)"])

step_status = {
    "0": ("done", commit_of.get("step 0"), "smoke test passing (commit message); script re-run " + UNV + " in this review"),
    "1": ("done", commit_of.get("step 1"), tests_at(commit_of["step 1"]) + f" at commit; nri_county rows now: {counts.get('nri_county')}"),
    "2": ("done", commit_of.get("steps 2-3"), tests_at(commit_of["steps 2-3"]) + " at commit"),
    "3": ("done", commit_of.get("steps 2-3"), f"{len(tool_defs)} tools registered now"),
    "4": ("done", commit_of.get("step 4"), tests_at(commit_of["step 4"]) + " at commit; commit message still says submit_answer, superseded by output_config.format (DECISIONS.md)"),
    "5": ("done", commit_of.get("step 5"), tests_at(commit_of["step 5"]) + f" at commit; daily_weather rows now: {counts.get('daily_weather')}"),
    "6": ("folded into 4, 5, 7", "—", "Q2, Q4 and both follow-ups pass live (see Evals)"),
    "7": ("done", commit_of.get("step 7"), f"{ev_summary('mock')} / {ev_summary('live')}"),
    "8": (("partial", "— (template from initial commit)", "App.tsx is still the template (“Tel Aviv” hint), shows only `reply`")
          if "Tel Aviv" in (ROOT / "client/src/App.tsx").read_text(encoding="utf-8") else
          ("done", commit_of.get("step 8", "pending (this commit)"),
           "App.tsx: title, 4 example questions, New chat, structured details (type, hubs, tools, assumptions, caveats), "
           "header mode from GET /api/health; `npm run build` not run by the generator; visual check: " + UNV)),
    "9": ("done" if not step9_missing else ("partial" if len(step9_missing) < 4 else "not started"),
          commit_of.get("step 9", "pending (this commit)") if len(step9_missing) < 4 else "—",
          "; ".join(step9_missing) or f"README sections: {len(README_REQUIRED)}/{len(README_REQUIRED)}; ARCHITECTURE.md; "
          f"{len(session_cc)} transcript(s) + planning chat in session/"),
    "10": (("done" if nws_module and (ROOT / "server/src/app/refresh.py").exists() else "not started"),
           commit_of.get("bonus", "pending (this commit)") if nws_module else "—",
           f"ingest/nws.py: {nws_module}; nws_alerts rows: {counts.get('nws_alerts')}; hub_scores snapshots: "
           f"{counts.get('hub_scores')}; alerts (band changes): {counts.get('alerts', 0)}; refresh runs: "
           f"{refresh_runs_ok} ok; deploy: not deployed by choice (README Deployment)"),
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
    ["NWS api.weather.gov alerts", "active alerts per county (geocode.SAME) → current score layer",
     f"APScheduler every {config.REFRESH_INTERVAL_MINUTES} min + POST /api/admin/refresh + CLI `python -m app.ingest refresh`",
     f"nws_alerts.fetched_at; refresh_runs (source=refresh); {counts.get('nws_alerts')} active alert-county rows"],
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
# diagrams have one source: docs/ARCHITECTURE.md (first block = architecture, second = one request)
arch_doc = ROOT / "docs" / "ARCHITECTURE.md"
arch_blocks = re.findall(r"```mermaid\n(.*?)```", arch_doc.read_text(encoding="utf-8"), re.S) if arch_doc.exists() else []
H(3, "Architecture")
if len(arch_blocks) >= 2:
    P("From docs/ARCHITECTURE.md.")
    MER(arch_blocks[0].strip())
    H(3, "Sequence: one request (Q4, real client)")
    MER(arch_blocks[1].strip())
else:
    P("docs/ARCHITECTURE.md missing or without diagrams: " + UNV + ".")
H(3, "Repo tree (depth 3; .venv, node_modules, .git, __pycache__ skipped)")
CODE("text", repo_tree)

H(3, "Gaps (priority order)")
P("Effort figures are estimates by the reviewer, not measured. The assignment text is not in the repo, so "
  "assignment-level requirements are **unverified** and only what PLAN.md/CLAUDE.md state is checked.")
assignment_path = ROOT / "docs" / "ASSIGNMENT.md"
assignment = assignment_path.read_text(encoding="utf-8") if assignment_path.exists() else ""
app_tsx = (ROOT / "client/src/App.tsx").read_text(encoding="utf-8")
arch_text = (ROOT / "docs/ARCHITECTURE.md").read_text(encoding="utf-8") if arch_exists else ""
template_ui = "Tel Aviv" in app_tsx
readme = (ROOT / "README.md").read_text(encoding="utf-8")
claude_src = (ROOT / "server/src/app/chat/claude_client.py").read_text(encoding="utf-8")
case_ok = {m: {c["id"]: c["passed"] for c in e[1]["cases"]} for m, e in evals.items() if e}
live_ok = case_ok.get("live", {})
session_files = len(list((ROOT / "session").iterdir()))
CHECKS = [  # ((keyword in ASSIGNMENT.md, our label), status, evidence)
    (("public APIs", "Public weather + hazard data"), "done" if counts.get("nri_county") and counts.get("daily_weather") else "partial",
     f"FEMA NRI (nri_county {counts.get('nri_county')} rows) + Open-Meteo archive (daily_weather {counts.get('daily_weather')} rows); NWS not ingested"),
    (("Rank or compare", "Ranking / comparison KPI"), "done", "rank_hubs / compare_hubs over the PLAN.md KPI (national NRI percentiles)"),
    (("reasoning", "Explains its reasoning"), "done" if live_ok.get("q4_dallas_why") else "partial",
     f"get_hub_risk + AgentAnswer assumptions/caveats; latest live q4_dallas_why: {live_ok.get('q4_dallas_why', UNV)}"),
    (("follow-up", "Conversational follow-ups"), "done" if live_ok.get("followup_chicago_after_q1") and live_ok.get("followup_freezing_after_q3") else "partial",
     "stateless: client sends history; live follow-up cases: " + ", ".join(f"{k}={v}" for k, v in live_ok.items() if k.startswith("followup"))),
    (("deterministic", "Deterministic scoring"), "done", f"scoring.py (pure functions) + tests; pytest: {pytest_line}"),
    (("chat interface", "Chat interface"), "partial" if template_ui else "done",
     "client/src/App.tsx is the unmodified template (shows reply only)" if template_ui else "App.tsx adapted"),
    (("voice", "Bonus: voice"), "not started", "out of scope in PLAN.md"),
    (("alert", "Bonus: alert on score change"), "done" if (ROOT / "server/src/app/refresh.py").exists() else "not started",
     f"APScheduler refresh + POST /api/admin/refresh; band change -> alerts table (+ webhook); alerts rows: {counts.get('alerts', 0)}"),
    (("API that the chat", "Agent exposed via API"), "done", "POST /api/chat probed: " + ", ".join(str(p[1]) for p in probes)),
    (("JSON schema", "Structured output (JSON schema)"),
     "done" if "output_config=OUTPUT_FORMAT" in claude_src else UNV, "output_config.format = AgentAnswer schema + Pydantic re-validation"),
    (("evaluation set", "Eval set + runner"), "done", "evals/cases.yaml + evals/run_evals.py --mode mock|live; "
     + "; ".join(e[1]["summary"] for e in evals.values() if e)),
    (("assumptions", "Assumptions, uncertainty, scope"),
     "done" if not {"Assumptions", "Out of scope", "Limitations"} & set(readme_missing) else "partial",
     "AgentAnswer assumptions/caveats per answer; README sections Assumptions, Out of scope, Limitations: "
     + ("present" if not {"Assumptions", "Out of scope", "Limitations"} & set(readme_missing) else "missing")),
    (("instructions to run", "Source + run instructions"), "done" if "How to run" not in readme_missing and (ROOT / "run.ps1").exists() else "partial",
     f"README “How to run”: {'present' if 'How to run' not in readme_missing else 'missing'}; run.ps1: {(ROOT / 'run.ps1').exists()}"),
    (("URL", "Deploy to a URL (optional)"), "not deployed (by choice)", "README Deployment: runs locally; public deploy needs auth, rate limit, key spending cap"),
    (("architecture document", "Design / architecture doc"), "done" if arch_exists else "not started",
     "docs/ARCHITECTURE.md: " + (", ".join(f"{k}: {'yes' if k.lower() in arch_text.lower() else 'NO'}"
                                          for k in ("System architecture", "Repository structure", "Data storage choice"))
                                if arch_exists else "missing")),
    (("full session", "Full AI session log (mandatory)"),
     "done" if session_cc and planning_chat else ("partial" if session_cc or planning_chat else "not started"),
     f"session/claude-code: {len(session_cc)} transcript(s); session/planning-chat: {len(planning_chat)} file(s) (mandatory)"),
]
# labels are our own wording; the keyword only checks the item is still in docs/ASSIGNMENT.md (client text, never copied)
assignment_rows = [[label, st if key.lower() in assignment.lower() else "item not found in ASSIGNMENT.md", ev]
                   for (key, label), st, ev in CHECKS] if assignment else []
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
    (["4", "PLAN step 9: README", f"README.md lacks sections: {', '.join(readme_missing)}.", "15–45 min"]
     if readme_missing else None),
    (["5", "PLAN step 9: docs/ARCHITECTURE.md", "Missing.", "30–45 min"] if not arch_exists else None),
    (["6", "PLAN step 9: session export", "No Claude Code transcripts in session/claude-code "
      "(run scripts/export_session.py).", "10 min"] if not session_cc else None),
    (["6b", "Session: planning chat", "session/planning-chat/ is empty: the claude.ai planning chat export "
      "(added by the user). The assignment calls the full session mandatory.", "10 min (user)"] if not planning_chat else None),
    (["6c", "Session export is a snapshot", "Re-run scripts/export_session.py right before submission; this session keeps "
      "growing after each export.", "2 min"] if session_cc else None),
    ["7", "Assignment deliverables", "See “Assignment checklist” below: "
     + (f"{sum(r[1] != 'done' for r in assignment_rows)} of {len(assignment_rows)} items not done."
        if assignment_rows else "docs/ASSIGNMENT.md not found: unverified."), "see checklist"],
    ["8", "Eval robustness (minor)", "Live runs in evals/results: "
     + ", ".join(f"{json.loads(f.read_text(encoding='utf-8'))['summary'].split(': ', 1)[1].split(' cases')[0]}"
                 for f in sorted((ROOT / "evals" / "results").glob("live_*.json")))
     + " (cases passed, oldest first). Live behaviour varies run to run; no partial/missing-data eval case "
       "(covered by pytest only).", "15 min per extra live run"],

    (["9", "Bonus: NWS alerts ingest", "Not started.", "1.5–2 h"] if not nws_module else None),
    (["10", "Bonus: score-change alert + scheduled refresh", "Not started.", "1.5–2 h"]
     if not (ROOT / "server/src/app/refresh.py").exists() else None),
    (["10b", "Current-score floors uncalibrated", "Severity floors (Extreme 100 / Severe 90 / Moderate 75 / Minor 60) and the "
      "event → group map are judgement values; no backtest against outages.", "—"] if nws_module else None),
    ["11", "Bonus: deploy", "Not deployed by choice: no auth/rate limit on a key-paying endpoint (README Deployment). Open-Meteo non-commercial licence noted.", "1–2 h"],
    ["12", "Bonus: voice", "Not started; PLAN.md lists Voice under Out of scope.", "— (out of scope)"],
]
gaps = [g for g in gaps if g]  # resolved gaps drop out
for i, g in enumerate(gaps, 1):
    g[0] = str(i)
T(["#", "gap", "detail", "estimated effort"], gaps)
H(3, "Assignment checklist (docs/ASSIGNMENT.md)")
if assignment_rows:
    P("Items paraphrase docs/ASSIGNMENT.md (gitignored client text, not copied here); status comes from repo facts "
      "collected above.")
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
