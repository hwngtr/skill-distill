# Harness adapters

Each adapter runs one headless agent session and exits. `distill.py trial` calls it inside a tmux
window, so you can watch it live with `tmux attach -t <session>`.

Environment passed in:

| var | meaning |
|---|---|
| `WORKSPACE` | fresh copy of the starting state; the agent's cwd |
| `PROMPT_FILE` | the original task prompt plus the line that points at the skill |
| `MODEL` | model id in the harness's own syntax |
| `TRACE_DIR` | where the adapter must leave `session.jsonl` (any format `extract_session.py` reads) |
| `STUDENT_ARGS` | extra flags, appended verbatim |
| `STUDENT_CONFIG` | optional path to an OpenCode config file, for models that need a custom provider |

Contract: write the harness's session log to `$TRACE_DIR/session.jsonl`, stream human-readable output to
stdout, and exit with the harness's exit code.

## Isolation

Both adapters set `HOME` to `$TRACE_DIR/home` before starting the student. That is the only reliable way
to stop the harness from loading the user's global instructions and skills:

- **OpenCode** reads `~/.config/opencode/AGENTS.md` and `~/.config/opencode/skills/` from `HOME`.
  The adapter symlinks `~/.local/share/opencode/auth.json` into the throwaway home so provider logins
  still work. Everything else, including the session DB, stays inside `$TRACE_DIR`.
- **Antigravity** reads `~/.gemini/config/` (GEMINI.md, skills, plugins) from `HOME`. Its built-in
  skills (`agy-customizations`, `antigravity-guide`, ...) still exist, because they ship in the binary.
  `--disable-slash-commands` stops implicit skill and slash-command expansion.

The workspace's own `AGENTS.md` or `GEMINI.md` still loads in a trial. That is correct: the reference
had it too, and it is part of the starting state.

## Adding a harness

Copy an adapter, change the command, and check that `extract_session.py` reads the log (add a parser
there if it doesn't). Keep the `HOME` isolation.
