#!/usr/bin/env python3
"""Turn an OpenCode or Antigravity session into a compact, readable reference.

Formats (auto-detected for files):
  opencode       OpenCode SQLite DB: v2 session_v2/session_message/session_part, v1 session/message/part
  opencode-json  `opencode run --format json` stdout (JSONL)
  agy            `agy --output-format stream-json` stdout, or the plain `--output-format json` object

Usage:
  extract_session.py LOG [-o reference.md] [--json reference.json] [--format FMT]
  extract_session.py --session ses_... [--db PATH] [-o ...]
  extract_session.py --current opencode [--cwd DIR] [-o ...]
  extract_session.py --list [QUERY]

System, developer and harness-injected text is dropped: it is private to the machine and is not part
of what the agent did. Long tool inputs and outputs are clipped in the summary only; the original log
is never modified and the database is opened read-only.
"""
import argparse, json, os, re, sqlite3, sys
from pathlib import Path

CLIP_CMD = 600      # chars of a tool input shown per step
CLIP_OUT = 400      # chars of a tool output shown per step
DB = Path(os.environ.get("OPENCODE_DB") or Path.home() / ".local/share/opencode/opencode.db")
INJECTED = re.compile(r"<(system-reminder|environment_context|user_instructions|permissions instructions|"
                      r"collaboration_mode|skill|turn_aborted)[^>]*>.*?</\1>", re.S)
INJECTED_PREFIX = ("# AGENTS.md instructions", "<environment_context>", "<user_instructions>", "<INSTRUCTIONS>",
                   "Caveat: The messages below", "<command-name>", "<local-command-stdout>",
                   "Called the Read tool", "Called the Bash tool")


def clip(s, n):
    s = s if isinstance(s, str) else json.dumps(s, ensure_ascii=False)
    s = s.strip()
    return s if len(s) <= n else s[:n] + f" …[+{len(s) - n} chars]"


def clean_user(text):
    text = INJECTED.sub("", text or "").strip()
    return "" if text.startswith(INJECTED_PREFIX) else text


def read_jsonl(path):
    out = []
    for line in open(path, encoding="utf-8", errors="replace"):
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def text_of(content):
    if isinstance(content, str):
        return content
    parts = []
    for b in content or []:
        if isinstance(b, dict):
            if b.get("type") in ("text", "input_text", "output_text"):
                parts.append(b.get("text", ""))
        elif isinstance(b, str):
            parts.append(b)
    return "\n".join(parts)


# ---------------------------------------------------------------- OpenCode DB

def open_db(path):
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"OpenCode database not found: {path}")
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def table_exists(con, name):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def tool_output(state):
    """Return (text, is_error) for an OpenCode tool state (DB part or JSONL event)."""
    state = state or {}
    if state.get("status") == "error":
        err = state.get("error") or {}
        return (err.get("message") if isinstance(err, dict) else str(err)) or json.dumps(err), True
    out = state.get("output")
    if not isinstance(out, str) or not out.strip():
        out = text_of(state.get("content"))
    exit_code = (state.get("metadata") or {}).get("exit")
    return out, exit_code not in (None, 0)


def parse_opencode_v2(con, sid):
    for mid, mtype, data in con.execute(
            "SELECT id, type, data FROM session_message WHERE session_id=? ORDER BY seq", (sid,)):
        m = json.loads(data)
        if mtype == "user":
            t = clean_user(m.get("text") or (m.get("metadata") or {}).get("displayText") or "")
            if t:
                yield ("user", t)
        elif mtype == "assistant":
            for (pdata,) in con.execute(
                    "SELECT data FROM session_part WHERE message_id=? ORDER BY ordinal", (mid,)):
                p = json.loads(pdata)
                if p.get("type") == "text" and (p.get("text") or "").strip():
                    yield ("assistant", p["text"])
                elif p.get("type") == "tool":
                    state = p.get("state") or {}
                    yield ("tool", p.get("name") or p.get("tool"), state.get("input"))
                    out, err = tool_output(state)
                    yield ("result", out, err)


def parse_opencode_v1(con, sid):
    for mid, mdata in con.execute(
            "SELECT id, data FROM message WHERE session_id=? ORDER BY time_created, id", (sid,)):
        m = json.loads(mdata)
        role = m.get("role")
        for (pdata,) in con.execute(
                "SELECT data FROM part WHERE message_id=? ORDER BY time_created, id", (mid,)):
            p = json.loads(pdata)
            t = p.get("type")
            if role == "user" and t == "text":
                txt = clean_user(p.get("text") or "")
                if txt:
                    yield ("user", txt)
            elif role == "assistant" and t == "text" and (p.get("text") or "").strip():
                yield ("assistant", p["text"])
            elif role == "assistant" and t == "tool":
                state = p.get("state") or {}
                yield ("tool", p.get("tool") or p.get("name"), state.get("input"))
                out, err = tool_output(state)
                yield ("result", out, err)
            elif role == "assistant" and t == "patch":
                yield ("tool", "patch", {"files": p.get("files") or []})


def parse_opencode_db(con, sid):
    """Prefer whichever store has the fuller transcript; partially migrated v1 sessions exist in both."""
    v2 = table_exists(con, "session_v2") and con.execute("SELECT 1 FROM session_v2 WHERE id=?", (sid,)).fetchone()
    v1 = table_exists(con, "session") and con.execute("SELECT 1 FROM session WHERE id=?", (sid,)).fetchone()
    events_v2 = list(parse_opencode_v2(con, sid)) if v2 else []
    events_v1 = list(parse_opencode_v1(con, sid)) if v1 else []
    if not v2 and not v1:
        raise SystemExit(f"no OpenCode session {sid} in {DB}")
    return iter(events_v2 if len(events_v2) >= len(events_v1) else events_v1)


def resolve_sid(con, sid):
    """Return the full session id for an exact id or unique prefix."""
    for table in ("session_v2", "session"):
        if not table_exists(con, table):
            continue
        row = con.execute(f"SELECT id FROM {table} WHERE id=?", (sid,)).fetchone()
        if row:
            return row[0]
        rows = con.execute(f"SELECT id FROM {table} WHERE id LIKE ? LIMIT 2", (sid + "%",)).fetchall()
        if len(rows) == 1:
            return rows[0][0]
    con.close()
    raise SystemExit(f"no OpenCode session {sid} in {DB} (prefix must be unique)")


def db_session(con, sid):
    """Return (cwd, title) for a resolved session id."""
    found = []
    for table in ("session_v2", "session"):
        if not table_exists(con, table):
            continue
        try:
            row = con.execute(f"SELECT directory, title FROM {table} WHERE id=?", (sid,)).fetchone()
            if row:
                found.append((row[0] or "", row[1] or ""))
        except sqlite3.Error:
            pass
    cwd = next((c for c, _ in found if c), "")
    title = next((t for _, t in found if t), "")
    return cwd, title


def current_opencode(cwd):
    con = open_db(DB)
    cwd = os.path.realpath(cwd)
    rows = con.execute(
        "SELECT id, directory, title FROM session_v2 WHERE parent_id IS NULL "
        "ORDER BY time_updated DESC LIMIT 500").fetchall()
    match = next((r for r in rows if r[1] and os.path.realpath(r[1]) == cwd), None)
    if not match:
        recent = "\n".join(f"  {r[0]}  {r[1]}  {r[2]}" for r in rows[:5])
        raise SystemExit(f"no OpenCode session found for {cwd}\nnewest sessions:\n{recent}")
    return match[0]


def list_sessions(query="", limit=20):
    con = open_db(DB)
    q = f"%{(query or '').lower()}%"
    rows = con.execute(
        "SELECT id, time_updated, directory, title FROM session_v2 WHERE parent_id IS NULL "
        "AND (LOWER(COALESCE(title,'')) LIKE ? OR LOWER(COALESCE(directory,'')) LIKE ? OR LOWER(id) LIKE ?) "
        "ORDER BY time_updated DESC LIMIT ?", (q, q, q, limit)).fetchall()
    for sid, ts, directory, title in rows:
        print(f"{sid}  {ts}  {directory}  {title}")


# ---------------------------------------------------------------- JSONL traces

def detect(rows):
    for o in rows[:50]:
        if o.get("type") in ("step_start", "tool_use", "step_finish"):
            return "opencode-json"
        if o.get("type") == "text" and "part" in o:
            return "opencode-json"
        if o.get("event") in ("init", "step_update", "result"):
            return "agy"
        if o.get("conversation_id") and "status" in o and "response" in o:
            return "agy"
    raise SystemExit("unknown session format")


def parse_opencode_json(rows):
    for o in rows:
        t = o.get("type")
        p = o.get("part") or {}
        if t == "text" and (p.get("text") or "").strip():
            yield ("assistant", p["text"])
        elif t == "tool_use":
            state = p.get("state") or {}
            yield ("tool", p.get("tool") or p.get("name"), state.get("input"))
            out, err = tool_output(state)
            yield ("result", out, err)
        elif t == "error":
            err = o.get("error") or {}
            yield ("result", err.get("message") if isinstance(err, dict) else str(err), True)


def parse_agy(rows):
    if len(rows) == 1 and rows[0].get("conversation_id") and "status" in rows[0]:
        o = rows[0]
        if o.get("status") == "ERROR":
            yield ("result", o.get("error") or "error", True)
        elif (o.get("response") or "").strip():
            yield ("assistant", o["response"])
        return
    buffers = {}
    for o in rows:
        e = o.get("event")
        p = o.get(e) or {}
        if e == "step_update":
            kind, state, idx = p.get("step_type"), p.get("state"), p.get("step_index")
            if kind == "agent_response":
                buffers[idx] = buffers.get(idx, "") + (p.get("text_delta") or "")
                if state == "DONE" and buffers[idx].strip():
                    yield ("assistant", buffers.pop(idx))
            elif kind == "tool" and state == "ACTIVE":
                yield ("tool", p.get("tool_name"), (p.get("tool_info") or {}).get("parameters"))
        elif e == "result":
            r = o.get("result") or {}
            if r.get("status") == "ERROR":
                yield ("result", r.get("error") or "error", True)


PARSERS = {"opencode-json": parse_opencode_json, "agy": parse_agy}
PATH_KEYS = ("file_path", "path", "filePath", "notebook_path", "Path")


def files_from(name, args):
    files = set()
    if isinstance(args, dict):
        for k in PATH_KEYS:
            if isinstance(args.get(k), str) and name and re.search(r"write|edit|patch|create|notebook|replace", name, re.I):
                files.add(args[k])
        for ch in args.get("changes") or []:
            if isinstance(ch, dict) and ch.get("path"):
                files.add(ch["path"])
        for f in args.get("files") or []:
            if isinstance(f, str):
                files.add(f)
    blob = args if isinstance(args, str) else json.dumps(args) if args else ""
    for m in re.finditer(r"\*\*\* (?:Add|Update) File: (\S+)", blob):
        files.add(m.group(1))
    return files


def summarize(events, source, fmt, cwd=""):
    events = list(events)
    task = next((e[1] for e in events if e[0] == "user"), "")
    finals = [e[1] for e in events if e[0] == "assistant"]
    steps, files, n_tools, n_err = [], set(), 0, 0
    for e in events:
        if e[0] == "user" and e[1] != task:
            steps.append(f"**user:** {clip(e[1], 1500)}")
        elif e[0] == "assistant":
            steps.append(f"**agent:** {clip(e[1], 1200)}")
        elif e[0] == "tool":
            n_tools += 1
            files |= files_from(e[1], e[2])
            arg = e[2]
            if isinstance(arg, dict) and ("command" in arg or "cmd" in arg):
                arg = arg.get("command") or arg.get("cmd")
            steps.append(f"`{e[1]}` {clip(arg, CLIP_CMD)}")
        elif e[0] == "result":
            if e[2]:
                n_err += 1
            if steps:
                steps[-1] += f"\n    → {'ERROR ' if e[2] else ''}{clip(e[1] or '', CLIP_OUT)}"
    return {
        "source": str(source), "format": fmt, "cwd": cwd or "",
        "task": task, "final": finals[-1] if finals else "",
        "user_turns": sum(1 for e in events if e[0] == "user"),
        "tool_calls": n_tools, "tool_errors": n_err,
        "files_written": sorted(files), "steps": steps,
    }


def to_markdown(s):
    out = [f"# Session reference ({s['format']})", "",
           f"tool calls: {s['tool_calls']} · tool errors: {s['tool_errors']} · user turns: {s['user_turns']}", "",
           f"working directory: {s['cwd'] or 'unknown'}", "",
           "## Task (first user message)", "", s["task"], "",
           "## Final answer", "", s["final"], "",
           "## Files written", ""] + [f"- {f}" for f in s["files_written"]] + ["", "## Steps", ""]
    out += [f"{i + 1}. {st}" for i, st in enumerate(s["steps"])]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log", nargs="?", help="JSONL session log (opencode --format json, agy stream-json)")
    ap.add_argument("--session", help="OpenCode session id or unique prefix, read from --db")
    ap.add_argument("--current", choices=["opencode"], help="newest OpenCode session for --cwd")
    ap.add_argument("--list", nargs="?", const="", metavar="QUERY", help="list OpenCode sessions")
    ap.add_argument("--db", help=f"OpenCode database (default: {DB})")
    ap.add_argument("--cwd", default=os.getcwd())
    ap.add_argument("--format", choices=list(PARSERS))
    ap.add_argument("-o", "--out")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.db:
        globals()["DB"] = Path(a.db)
    if a.list is not None:
        list_sessions(a.list)
        return
    if a.session or a.current:
        con = open_db(DB)
        sid = resolve_sid(con, a.session) if a.session else current_opencode(a.cwd)
        cwd, _ = db_session(con, sid)
        s = summarize(parse_opencode_db(con, sid), f"{DB}#{sid}", "opencode", cwd)
    else:
        if not a.log:
            ap.error("give a LOG, --session, --current opencode, or --list")
        rows = read_jsonl(a.log)
        fmt = a.format or detect(rows)
        cwd = ""
        if fmt == "agy":
            for o in rows:
                if o.get("event") == "init":
                    cwd = (o.get("init") or {}).get("cwd") or ""
                    break
        s = summarize(PARSERS[fmt](rows), a.log, fmt, cwd)
    if a.out:
        Path(a.out).write_text(to_markdown(s))
        print(f"wrote {a.out} ({s['tool_calls']} tool calls, {len(s['files_written'])} files) from {s['source']}")
    else:
        sys.stdout.write(to_markdown(s))
    if a.json:
        Path(a.json).write_text(json.dumps(s, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
