#!/usr/bin/env bash
# Compatibility wrapper for the verification entry point. A partial run does
# not publish incomplete evidence to the support matrix.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
args=()
for backend in "$@"; do args+=(--backend "$backend"); done
exec python3 "$root/scripts/nightly.py" "${args[@]}"
