#!/usr/bin/env bash
# Run one check without putting its output in the public log.
#
#   q.sh "<label>" <command> [args...]
#
# The command's stdout and stderr go to a file in $VERIFY_LOGS. The public log
# only shows whether it passed. A failed check's file is renamed to *.failed so
# seal.py can encrypt it for the private repository.
set -uo pipefail

label=$1
shift
dir=${VERIFY_LOGS:?VERIFY_LOGS is not set}
mkdir -p "$dir"
shopt -s nullglob
existing=("$dir"/*)
slug=$(printf '%s' "$label" | tr -c 'A-Za-z0-9' '-')
file="$dir/$(printf '%02d' "${#existing[@]}")-${slug:0:60}.log"

{
  printf '===== %s =====\n' "$label"
  printf '$ %s\n\n' "$*"
} > "$file"

start=$SECONDS
"$@" >> "$file" 2>&1
code=$?
took=$((SECONDS - start))

if [ "$code" -eq 0 ]; then
  echo "✓ $label (${took}s)"
else
  printf '\n[exit code %d after %ds]\n' "$code" "$took" >> "$file"
  mv "$file" "${file%.log}.failed"
  echo "✗ $label failed with exit code $code (${took}s). The full log is sent to the private repository."
fi
exit "$code"
