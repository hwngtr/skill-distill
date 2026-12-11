#!/usr/bin/env bash
# Check that a student harness plus model answers and can use a tool, before a distillation starts.
#   scripts/check_student.sh opencode opencode-go/deepseek-v4.1-flash
#   scripts/check_student.sh agy gemini-4-neon-high
set -uo pipefail
harness=${1:?usage: check_student.sh opencode|agy <model>}
model=${2:?usage: check_student.sh opencode|agy <model>}
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/ws" "$tmp/trace"
git -C "$tmp/ws" init -q
printf 'Create hello.txt containing hi, then reply DONE.\n' > "$tmp/prompt.md"
echo "checking $harness / $model (2 min limit) ..."
WORKSPACE="$tmp/ws" PROMPT_FILE="$tmp/prompt.md" MODEL="$model" TRACE_DIR="$tmp/trace" \
  timeout 150 bash "$here/../adapters/$harness.sh" > "$tmp/out.log" 2>&1
code=$?
if [ -f "$tmp/ws/hello.txt" ] && grep -qi "done" "$tmp/out.log"; then
  echo "OK: $harness / $model answered and wrote hello.txt"
  exit 0
fi
echo "FAIL (exit $code): $harness / $model did not create hello.txt"
echo "--- last 15 lines ---"
tail -15 "$tmp/out.log"
echo "--- trace ---"
grep -oE '"type":"[^"]+"|"event":"[^"]+"' "$tmp/trace/session.jsonl" 2>/dev/null | sort | uniq -c | head -10
exit 1
