---
name: skill-distill
description: Turn a good OpenCode or Antigravity session into a skill that lets a chosen model and harness reproduce the same task. Loops: write the skill, run the student in tmux on a fresh starting state, compare with the reference, fix, repeat, until three trials match and the user accepts. Use for "distill this session", "make a skill out of this session", or "skill-distill". Not for a general skill with no reference session.
---

# skill-distill

You are the **teacher**. A session just went well: the reference. The user names a **student**: an agent
harness plus a model — `opencode` with `provider/model`, or `agy` with an id from `agy models`. Your job is
to produce a skill that lets the student do the same task from the same starting state, with the same
prompt, and get a result as good.

You do not stop at a draft. You test the skill on the student, look at what it actually did, fix the skill
where the student went wrong, and test again. The **user** makes the final pass/fail call. Calling this
skill on a session already tells you the user considers that session good.

Everything deterministic is in `scripts/distill.py` (paths below are relative to this skill's folder).
You do the parts that need judgement: what the skill says, and whether a trial matches.

This skill is installed at `~/.config/opencode/skills/skill-distill` (OpenCode) and
`~/.gemini/config/skills/skill-distill` (Antigravity), both symlinks to
`~/Projects/home/skills/skill-distill`. Run `scripts/...` from there, not from the user's repo.

## This port

- **Teacher:** whichever harness runs this skill, OpenCode or Antigravity. Everything is a shell command.
- **Reference:** an OpenCode session read from `~/.local/share/opencode/opencode.db` (v1 and v2), or an
  Antigravity `--output-format stream-json` capture. Antigravity's own conversation DB is protobuf; do not
  try to read it.
- **Student:** `opencode` or `agy`. Both adapters run under a throwaway `HOME`, so the user's global
  `AGENTS.md`, skills, plugins and MCP servers never reach the student. The workspace's own context files
  still load, because the reference had them too.
- No Claude Code, Codex, omp or pi adapters. Do not use them.

A produced skill is for one task, one model and one harness. To cover OpenCode and Antigravity, or two
models, run a separate distillation for each student.

## 0. Settle the inputs

Get these from the conversation. Ask only for what is missing and cannot be worked out:

| input | default |
|---|---|
| student harness + model | must be named by the user. Check that it answers before going further (step 1) |
| reference session | the current OpenCode session: `scripts/extract_session.py --current opencode --cwd <dir>`, a `ses_...` id, or an Antigravity stream-json log |
| task prompt | the first user message of the reference, verbatim. `distill.py init` takes it from the reference when you omit `--prompt`; never improve it |
| starting state | the git commit the reference started from (`git rev-list -1 --before=<session start> HEAD`), or `empty` |
| where the reference's result lives | the reference's working directory (`init` fills this from the session) |

Finding the session:

```
python3 scripts/extract_session.py --list "query"
python3 scripts/extract_session.py --session ses_... -o /tmp/ref.md --json /tmp/ref.json
```

If the reference started from uncommitted changes, commit them to a throwaway branch first so the start
can be reproduced. If the task needs machines, services or data outside the repo (a GPU box, an API),
write down how each trial gets a clean copy, and pass that as `--setup`. A trial that starts in a dirty
state cannot be judged.

## 1. Check that the student works at all

```
scripts/check_student.sh opencode provider/model
scripts/check_student.sh agy gemini-4-neon-high
```

It runs the adapter on a one-minute task under the same isolated `HOME` a trial uses. A wrong model id, a
missing key, an exhausted quota, or a server that is down shows up here instead of looking like a skill
failure later. Antigravity sometimes answers `backend returned an empty conversation id` for one model;
pick another from `agy models`.

## 2. Create the run

```
python3 scripts/distill.py init runs/<task> \
  --reference ses_... \
  --student opencode:provider/model \
  --base <repo>@<commit> \
  --setup "npm ci" --timeout-min 90
```

`--base` is `empty` or `/path/to/repo[@ref]`. `--reference` may be a session id or a JSONL trace; with
`--prompt prompt.md` instead, the run uses that exact prompt. An Antigravity trace has no user turn, so
pass `--prompt` with it. For a local or custom OpenCode provider, add
`--env STUDENT_CONFIG=/path/to/opencode.json`; the adapter copies it into the throwaway home. `runs/`
holds private material (raw session logs, your machine's paths). Never commit it or publish it.

Read `runs/<task>/reference/reference.md` all the way through, and look at the reference result itself:
open it, run it, read the important files. The summary is a map, not the result.

## 3. Write down what "as good" means

Write `runs/<task>/acceptance.md`: 4–10 observable things that made the reference good, each one a thing
you can check in a trial. For example: "the game starts with no console errors", "walking to a tent and
pressing E feeds a person and the street count drops", "README says how to run it", "tok/s at C1 is within
5% of the reference". Prefer outcomes over method, and say how each is checked.

Then write `runs/<task>/checks.sh`, which checks as much of that list as a script can. It gets `$WORKSPACE`
and `$OUT`. Put screenshots and logs in `$OUT`, and exit 0 only when every scripted check passes.
For web apps, call `scripts/capture_web.py`. Run it on the reference first:

```
python3 scripts/distill.py evidence runs/<task> --reference
```

**The checks must pass on the reference.** If they don't, the checks are wrong. Fix them before you judge
any trial.

## 4. Write the first version of the student skill

Edit `runs/<task>/skill/SKILL.md` (it starts from `templates/student-skill/SKILL.md`). The student is
weaker than you, often has a shorter usable context, and follows text literally. Write for that reader:

- **Order matters.** Number the steps in the order the reference did the work that mattered (skip its
  dead ends). Each step says what to do, the exact command or file, and what the student should see if it
  worked. Add "if you see X instead, do Y" where the reference hit trouble.
- **Pass on the decisions, with reasons.** These are the choices the reference made that shaped the result:
  structure, libraries and versions, file layout, the mechanics or numbers that matter. Give the reason in
  one clause, so the student can adapt when its situation is slightly different.
- **List the traps.** Every dead end the reference hit, and every one you see the student hit, becomes a
  "don't do X, because Y" line.
- **Verification goes in the skill.** End with the exact checks the student must run before it says it is
  done, and what passing looks like. Open models often stop early or report success without checking.
- **Harness notes.** Add what this harness and model get wrong, with the exact command to use instead:
  servers started in the foreground hang the tool call (background them and kill them after), output the
  model truncates, tools it misuses, files it edits by echo instead of the edit tool, and for Antigravity
  which built-in skills it reaches for when it should not.
- **Scripts beat prose.** If the student keeps fumbling a mechanical step (a build command, a check, a
  data conversion), write a script into `skill/scripts/` and tell the student to run it.
- **Do not hand over the answer.** The skill must not contain the reference's finished output, or a script
  that writes it. Short snippets (≤ ~40 lines) are fine for the few parts the student cannot get right
  otherwise; say in the ledger note why each one was needed.
- **Keep SKILL.md short**: under ~250 lines. Move long reference material to `skill/references/*.md` and
  link it from the step that needs it.
- **Strictness audit before the first trial** (from aiforui.dev's "how to write good skills": a skill
  fixes the *process*, so the reasoning stays deterministic while the output stays contextual; vagueness
  is survivable in a prompt because you are there to correct it, but a skill runs unattended forever):
  every rule carries its *why* in one clause, because a rule with a reason generalises to cases you never
  wrote down and a rule without one gets applied blindly where it does not belong; sweep out soft words
  (`reasonably`, `tasteful`, `where appropriate`, `try to`) that cannot be acted on and only dilute the
  lines that matter; give load-bearing rules the weight they deserve (`never`, `always`); delete any line
  that only explains what the student already knows; and for each instruction ask whether a
  wrong-but-plausible reading exists — if yes, rewrite until it does not.

## 5. Run the student

```
python3 scripts/distill.py trial runs/<task> -k 3        # iteration N, 3 trials in tmux
python3 scripts/distill.py status runs/<task>
tmux capture-pane -p -t distill-<task>:i01-t1 | tail -40 # watch one without attaching
python3 scripts/distill.py wait runs/<task> --timeout 540
```

Each trial gets a fresh copy of the starting state, a frozen copy of the skill in `.skill/<name>/`, and the
original prompt plus one line pointing at the skill. Nothing else. Use 3 trials per iteration: open models
are noisy, and one lucky run proves nothing. Keep working while trials run (prepare the next checks,
re-read the reference); check back every few minutes. Don't sit idle, and don't stop trials early unless
they are clearly stuck (same error repeating for 10+ minutes); if you do, say so in the verdict.

## 6. Judge each trial

```
python3 scripts/distill.py evidence runs/<task>
```

For each trial, read `evidence/trace.md` (what the student did), `evidence/checks.log`, and the screenshots,
and open the result yourself when the checks can't capture it. Compare it item by item with `acceptance.md`
and with the reference. Then find the **first divergence**: the earliest point where the student's path went
wrong in a way that explains the gap. Fixing a later symptom usually fails. Record it:

```
python3 scripts/distill.py verdict runs/<task> --iter N --trial K \
  --verdict match|close|miss|broken --score 0-10 \
  --divergence "step 4: started vite in the foreground, tool call hung for 20 min" \
  --note "what it got right / wrong" --fix "what you will change"
```

`match` means you would show this to the user as equal to the reference. Be strict: if you'd hesitate, it's
`close`.

How to judge well (learned on real runs):

- **Judge craft at full resolution, side by side.** Feature parity is not "as good". In the pilot, all
  three trials had every feature and matched at thumbnail size; I scored them 8.5–9 and the user rejected
  them at once ("not even close in quality"). Up close the student worlds were sparse and plain. Capture
  both at 2× scale, look at the same region of each, and list concrete craft gaps (detail per object,
  density, typography, motion) before you score.
- **The student often cannot see.** Give it a number it can check for each visual property you care about.
  In the pilot, "share of screen cells with visible detail" separated the reference (56%) from rejected
  trials (33–40%); the student skill got a script that prints it with a map of the empty regions.
- **The student's final message is not evidence.** Students routinely say "verified, all tests pass".
  Run the result yourself: the checks, then drive it by hand the way a user would (walk up, press the key,
  click the button) and look at the frame.
- **Probe the state, not only the first screen.** If the task has a core loop, check it at three points:
  start, middle and end. For apps with saved state, build a mid-way and a finished state with the student's
  own code, inject it before the page's scripts run (Playwright `add_init_script`; setting it and reloading
  fails because many pages save over it on unload), and check the UI and world show it.
- **When a check fails, suspect the check first.** Rerun it on the reference. In the pilot, three of four
  "failures" were probe bugs: a guessed storage key, Escape opening a pause menu, a dismiss click that
  missed.
- Compare like with like: whatever you do to a trial (live drive, injected state), do to the reference
  too, and put both in the report.

## 7. Fix the skill, then run again

Choose the fix from the kind of failure:

| what happened | fix |
|---|---|
| skipped or never read a step | move it earlier, make it shorter, add a "stop and check" gate |
| misread a step | rewrite it concretely; add an example of the expected result |
| wording was vague, soft, or the rule lacked its reason | rewrite strict, with the reason in one clause and `never`/`always` where it matters; a reasoned rule generalises, a bare one gets applied where it does not belong |
| harness/tool misuse (blocking server, wrong tool, giant output) | harness note at the top, with the exact command to use |
| could not do a hard part even when told what to do | give a short snippet, or a script in `skill/scripts/` |
| declared done without checking, or stopped early | make the verification step mandatory, with the exact command and the expected output |
| lost the thread in a long run (context) | cut prose; split into `references/` files read only at the step that needs them |
| the trial's environment was broken | fix `--setup` or `checks.sh`, not the skill; rerun and don't count the trial |

Make the changes for the failures you saw, in one edit, and say what each change targets in the verdict's
`--fix`. If the next iteration scores worse, revert the change that caused it rather than piling more on top.
Then start the next iteration (step 5).

**When to stop looping:**
- all 3 trials of an iteration are `match` → go to step 8;
- 8 iterations, or 3 in a row with no improvement in the best score → stop, go to step 8 anyway, and tell
  the user what the student still cannot do and what you tried. That is a useful result too.

## 8. The user decides

```
python3 scripts/distill.py report runs/<task>   # report.html: reference vs trials, ledger, the skill
```

Open the report for the user and point them at the best trial's workspace so they can run it themselves.
Ask: is this session as good as the reference? Record the answer:

```
python3 scripts/distill.py accept runs/<task> --iter N --decision pass|fail --note "<their words>"
```

On `fail`, the user's note is the most important evidence you have. Add it to `acceptance.md` and go back to
step 7. On `pass`, the skill is copied to `runs/<task>/final/<name>/`.

## 9. Deliver

Before handing over, add a short "Tested with" line at the end of the final SKILL.md (harness, model,
iterations, how many of the last trials matched), then check the skill contains no secrets, private
hostnames, or personal data copied from the reference. Install it where the student harness looks for
skills, if the user wants that:

| harness | user skills folder |
|---|---|
| OpenCode | `~/.config/opencode/skills/<name>/` |
| Antigravity | `~/.gemini/config/skills/<name>/` |

Report: the skill's path, the pass rate per iteration (from `distill.py ledger`), what changed between
versions and why, and anything the student still does worse than the reference.

## Troubleshooting

| symptom | cause and fix |
|---|---|
| trial dies at once with `provider.quota` or `free-limit` | the model's plan is exhausted; not a skill failure. Pick a model that `check_student.sh` accepts |
| `backend returned an empty conversation id` (agy) | that model is not answering for this account; try another from `agy models` |
| `session.jsonl` is empty or unparseable | opencode needs `--format json` on v2.5+, agy needs `--output-format stream-json`. The adapters set both; if the trace is still empty, the harness changed its flags |
| `no OpenCode session found for <dir>` | pass `--session ses_...` (find it with `--list "query"`), or the real session directory via `--cwd` |
| a trial waits forever | `status`, then `tmux capture-pane -p -t ...`; stop it, record why in the verdict, and fix the skill's harness note, not the check |
