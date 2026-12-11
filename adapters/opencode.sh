#!/usr/bin/env bash
# OpenCode student. MODEL is provider/model[#variant] from `opencode models`.
#
# Isolation: the run gets a throwaway HOME, so the user's global AGENTS.md, skills,
# plugins and MCP servers do not reach the student. Only the provider login is carried
# over, plus STUDENT_CONFIG if the model needs a custom provider block.
set -uo pipefail
HOME_DIR="$TRACE_DIR/home"
mkdir -p "$HOME_DIR/.config/opencode" "$HOME_DIR/.local/share/opencode" "$HOME_DIR/.local/state"
if [ ! -e "$HOME_DIR/.local/share/opencode/auth.json" ] && [ -f "$HOME/.local/share/opencode/auth.json" ]; then
  ln -s "$HOME/.local/share/opencode/auth.json" "$HOME_DIR/.local/share/opencode/auth.json"
fi
if [ -n "${STUDENT_CONFIG:-}" ]; then
  cp "$STUDENT_CONFIG" "$HOME_DIR/.config/opencode/opencode.json"
fi
cd "$WORKSPACE" || exit 1
HOME="$HOME_DIR" \
XDG_CONFIG_HOME="$HOME_DIR/.config" \
XDG_DATA_HOME="$HOME_DIR/.local/share" \
XDG_STATE_HOME="$HOME_DIR/.local/state" \
opencode run --standalone --archived --format json --auto \
  ${MODEL:+-m "$MODEL"} ${STUDENT_ARGS:-} "$(cat "$PROMPT_FILE")" \
  | tee "$TRACE_DIR/session.jsonl"
exit ${PIPESTATUS[0]}
