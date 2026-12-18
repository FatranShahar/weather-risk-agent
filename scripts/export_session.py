"""Export this project's Claude Code transcripts into session/claude-code/, redacted, plus a readable .md of each.

    uv run --project server python scripts/export_session.py [--project-dir PATH]

Copies every *.jsonl of the project (main sessions and subagents) and redacts, before writing:
  - Anthropic API keys (sk-ant-...)
  - every non-empty value from the repo's .env (matched literally, read at runtime: never written here)
  - email addresses (except the commit trailer noreply@anthropic.com)
Redaction works on parsed JSON string values, so every line stays valid JSON. Prints what was redacted, per file and category.
Re-run before submission: the current session keeps growing.
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "session" / "claude-code"
KEY = re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}")
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
EMAIL_KEEP = {"noreply@anthropic.com"}
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)


def project_dir(override: str | None) -> Path:
    if override:
        return Path(override)
    projects = Path.home() / ".claude" / "projects"
    want = re.sub(r"[^A-Za-z0-9]", "-", str(ROOT)).casefold()
    matches = [p for p in projects.iterdir() if p.is_dir() and p.name.casefold() == want]
    if not matches:
        sys.exit(f"no Claude Code project folder for {ROOT} under {projects}")
    return matches[0]


def env_values() -> dict[str, str]:
    env = ROOT / ".env"
    if not env.exists():
        return {}
    out = {}
    for line in env.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if len(v) >= 6:
                out[k.strip()] = v
    return out


def redact(text: str, env: dict[str, str], counts: Counter) -> str:
    for name, value in env.items():
        n = text.count(value)
        if n:
            counts[f".env {name}"] += n
            text = text.replace(value, f"[REDACTED .env {name}]")

    def key_sub(m: re.Match) -> str:
        counts["sk-ant key"] += 1
        return "[REDACTED sk-ant key]"

    def email_sub(m: re.Match) -> str:
        if m.group(0).lower() in EMAIL_KEEP:
            return m.group(0)
        counts["email"] += 1
        return "[REDACTED email]"

    return EMAIL.sub(email_sub, KEY.sub(key_sub, text))


def redact_obj(node: Any, env: dict[str, str], counts: Counter) -> Any:
    if isinstance(node, str):
        return redact(node, env, counts)
    if isinstance(node, list):
        return [redact_obj(x, env, counts) for x in node]
    if isinstance(node, dict):
        return {k: redact_obj(v, env, counts) for k, v in node.items()}
    return node


# ---------------------------------------------------------------- markdown rendering

def tool_line(block: dict[str, Any]) -> str:
    inp = block.get("input") or {}
    for field in ("description", "command", "file_path", "pattern", "prompt", "query", "url"):
        if isinstance(inp.get(field), str) and inp[field].strip():
            summary = inp[field].strip().splitlines()[0]
            break
    else:
        summary = json.dumps(inp, ensure_ascii=False)
    return f"- `{block.get('name')}`: {summary[:160]}"


def user_text(content: Any) -> str:
    if isinstance(content, str):
        parts = [content]
    else:
        parts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
    return REMINDER.sub("", "\n".join(parts)).strip()


def render(jsonl: Path) -> str:
    out = [f"# Claude Code session `{jsonl.stem}`", "",
           "Readable rendering of the redacted transcript next to this file: user prompts, assistant replies, and one "
           "line per tool call. Tool results and thinking are omitted (they are in the .jsonl).", ""]
    pending_tools: list[str] = []

    def flush() -> None:
        if pending_tools:
            out.extend(["<details><summary>tool calls (" + str(len(pending_tools)) + ")</summary>", ""]
                       + pending_tools + ["", "</details>", ""])
            pending_tools.clear()

    for line in jsonl.read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        kind, msg = d.get("type"), d.get("message")
        att = d.get("attachment")
        if kind == "attachment" and isinstance(att, dict) and att.get("type") == "queued_command" and att.get("humanTurn"):
            text = user_text(att.get("prompt") or "")  # a message the user sent while Claude was working
            if text:
                flush()
                out += [f"## User (sent mid-turn) · {d.get('timestamp', '')[:19].replace('T', ' ')} UTC", "", text, ""]
            continue
        if kind not in ("user", "assistant") or not isinstance(msg, dict) or d.get("isMeta"):
            continue  # isMeta: injected skill bodies and other harness text, not typed by the user
        content = msg.get("content")
        if kind == "user":
            text = user_text(content)
            if text and not text.startswith("[Request interrupted"):
                flush()
                label = "Context summary (conversation compacted)" if d.get("isCompactSummary") else "User"
                out += [f"## {label} · {d.get('timestamp', '')[:19].replace('T', ' ')} UTC", "", text, ""]
        else:
            for b in content if isinstance(content, list) else []:
                if b.get("type") == "tool_use":
                    pending_tools.append(tool_line(b))
                elif b.get("type") == "text" and b.get("text", "").strip():
                    flush()
                    out += ["**Claude:**", "", b["text"].strip(), ""]
    flush()
    return "\n".join(out) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-dir")
    src = project_dir(parser.parse_args().project_dir)
    env = env_values()
    report: list[tuple[str, Counter]] = []
    for path in sorted(src.rglob("*.jsonl")):
        rel = path.relative_to(src)
        dest = OUT / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        counts: Counter = Counter()
        # redact parsed string values (not raw text, which would break JSON escapes), then re-serialize
        lines = [json.dumps(redact_obj(json.loads(l), env, counts), ensure_ascii=False)
                 for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        dest.with_suffix(".md").write_text(render(dest), encoding="utf-8")
        report.append((rel.as_posix(), counts))
    print(f"source: {src}")
    for rel, counts in report:
        print(f"{rel}: " + (", ".join(f"{k} ×{v}" for k, v in sorted(counts.items())) or "nothing to redact"))


if __name__ == "__main__":
    main()
