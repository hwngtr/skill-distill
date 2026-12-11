# skill-distill (OpenCode + Antigravity port)

A frontier model did a task well. Can another model do the same task, given the right instructions?

This is a port of [sybil-solutions/skill-distill](https://github.com/sybil-solutions/skill-distill) (MIT)
for a machine that runs **OpenCode** and **Antigravity**, and never Claude Code or OpenAI Codex.

You call it at the end of a good session and name a **student**: a harness plus a model, for example
`opencode` with `opencode-go/glm-5.3-flash`, or `agy` with `gemini-4-neon-high`. The teacher then loops:

1. reads the session and writes a skill for the student;
2. starts the student in tmux, on a fresh copy of the starting state, with the original prompt and the skill;
3. compares what the student produced with what the reference produced;
4. finds the first place the student went wrong and fixes the skill there;
5. runs again, three trials per version, until the student matches the reference.

You make the final call: the teacher shows you the reference and the student's best results side by side,
and the skill counts as done only when you accept it.

The result is two things: the reusable **operator skill** in this repo, and a **produced skill** for one task,
one model and one harness.

## What is different from upstream

| area | upstream | here |
|---|---|---|
| reference | Claude Code, Codex, omp logs | OpenCode SQLite (`~/.local/share/opencode/opencode.db`, v1 and v2) or an Antigravity stream-json capture |
| student harnesses | omp, pi, Codex, Claude Code, opencode (untested) | OpenCode and Antigravity only |
| OpenCode adapter | `opencode run --dir ...`, no isolation | `--standalone`, `--archived`, `cd` (this OpenCode has no `--dir`), throwaway `HOME` |
| Antigravity adapter | none | `agy --print --output-format stream-json`, throwaway `HOME`, `--disable-slash-commands` |
| prompt | always a file | `init` takes the first user message from the reference when `--prompt` is omitted |

The reason for the throwaway `HOME`: OpenCode loads `~/.config/opencode/AGENTS.md` and
`~/.config/opencode/skills/` from `HOME`, and Antigravity loads `~/.gemini/config/` the same way. Without
it, a student trial gets the user's entire skill library and global instructions, and the skill under test
is not the thing being measured. Only the provider login is carried into the sandbox (`auth.json` for
OpenCode; Antigravity's credentials live outside `HOME`).

## Requirements

`tmux`, `git`, Python 3.10+, and the student harness installed and logged in. For web checks,
`pip install playwright pillow && playwright install chromium`.

## Install

The skill lives in the home repo at `skills/skill-distill`. This machine installs it with the managed sync:

```
python3 ~/Projects/home/tools/sync-skills.py sync
python3 ~/Projects/home/tools/check-skills.py ~/Projects/home/skills/skill-distill
```

That creates `~/.config/opencode/skills/skill-distill` and `~/.gemini/config/skills/skill-distill` through
`~/.agents/skills/skill-distill`. To link manually instead:

```
ln -s ~/Projects/home/skills/skill-distill ~/.config/opencode/skills/skill-distill
ln -s ~/Projects/home/skills/skill-distill ~/.gemini/config/skills/skill-distill
```

## Use

At the end of a session that went well:

> distill this session into a skill for opencode with deepseek-v4.1-flash

or, to pick the session yourself:

> distill ses_ed5760f60ffeJtRV36s3ZQpH9g into a skill for agy with gemini-4-neon-high

The teacher follows [`SKILL.md`](SKILL.md). Watch the students with `tmux attach -t distill-<task>`.

## What's in it

| path | what |
|---|---|
| `SKILL.md` | the loop the teacher follows |
| `scripts/distill.py` | run bookkeeping: `init`, `trial`, `status`, `wait`, `evidence`, `verdict`, `ledger`, `report`, `accept` |
| `scripts/extract_session.py` | OpenCode DB (v1/v2), OpenCode JSON trace, Antigravity stream-json → readable reference |
| `scripts/check_student.sh` | one-minute health check through the real adapter and its isolation |
| `scripts/capture_web.py` | serve a web app, drive it in headless Chromium, save screenshots and errors |
| `adapters/opencode.sh`, `adapters/agy.sh` | one script per student harness |
| `templates/student-skill/` | the starting shape of a produced skill |

## Rules the teacher follows

- The student gets the reference's prompt verbatim, a clean starting state, and the skill. Nothing else:
  global context files and skills are turned off by the adapters.
- The skill may not contain the reference's finished output or a script that writes it. It teaches the
  steps, decisions, traps and checks; short snippets only where the student can't get a part right otherwise.
- Three trials per skill version. One lucky run proves nothing.
- Checks are tested on the reference first. A check that fails on the reference is a broken check.
- Raw session logs stay in `runs/`, which is git-ignored: they contain your machine's paths and context.

## Limitations

- **Antigravity as a reference session** must be captured as `stream-json`; its conversation database is
  protobuf and is not parsed. OpenCode sessions are read directly.
- Antigravity's built-in skills remain inside the isolated `HOME`; they ship in the binary. The skill under
  test is pointed at explicitly, and `--disable-slash-commands` stops implicit expansion.
- A model's plan quota is not isolation. An exhausted OpenCode Go or free-model limit reads like a broken
  skill; `check_student.sh` surfaces it first.

## License

MIT, copyright Sybil Solutions. See [LICENSE](LICENSE). This port keeps the upstream license and adds the
OpenCode/Antigravity adapters and extractors.
