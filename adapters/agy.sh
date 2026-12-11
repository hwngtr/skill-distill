#!/usr/bin/env bash
# Antigravity student. MODEL is an id from `agy models`, e.g. gemini-4-neon-high.
#
# Isolation: the run gets a throwaway HOME, so the user's ~/.gemini config, skills,
# plugins and GEMINI.md do not reach the student. Antigravity's own built-in skills
# still exist; --disable-slash-commands keeps them from being expanded implicitly.
# AGY conversation history goes to the throwaway HOME, never to the real one.
set -uo pipefail
HOME_DIR="$TRACE_DIR/home"
mkdir -p "$HOME_DIR"
cd "$WORKSPACE" || exit 1
HOME="$HOME_DIR" agy \
  --disable-slash-commands --dangerously-skip-permissions \
  --output-format stream-json \
  ${MODEL:+--model "$MODEL"} ${STUDENT_ARGS:-} \
  --print "$(cat "$PROMPT_FILE")" \
  | tee "$TRACE_DIR/session.jsonl"
exit ${PIPESTATUS[0]}
