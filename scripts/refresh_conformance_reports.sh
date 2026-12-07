#!/usr/bin/env bash
# Regenerate the conformance reports the docs' support matrix reads (docs/backends/reports/).
# The default run needs unienv-sim[conformance] and the MuJoCo, Genesis, MuJoCo Warp and MJX
# [sim] extras, headless GL, and compatible JAX and PyTorch CUDA installations:
#
#   MUJOCO_GL=egl CUDA_VISIBLE_DEVICES=0 XLA_PYTHON_CLIENT_PREALLOCATE=false scripts/refresh_conformance_reports.sh
#
# One report per first-party backend, plus a report-only drift comparison of every physics
# backend against MuJoCo. Pass backend names to refresh only some (e.g. `... genesis`).
# Absolute paths in skip/failure messages are made relative to the installed package.
set -uo pipefail
cd "$(dirname "$0")/.."
out=docs/backends/reports
mkdir -p "$out"
status=0
run() {  # report name, backend list, extra pytest arguments
  python -m pytest --pyargs unienv_sim.conformance --backend "$2" --report "$out/$1.json" -q -p no:cacheprovider "${@:3}"
  local rc=$?
  [ "$rc" -eq 0 ] || status=$rc
}
backends=("${@:-reference mujoco genesis mjwarp mjx}")
for name in ${backends[*]}; do
  if [ "$name" = mjx ]; then
    run "$name" "$name" --drift-anchor mujoco
  else
    run "$name" "$name"
  fi
done
if [ $# -eq 0 ]; then
  run drift mujoco,genesis,mjwarp,mjx -k test_report_only_drift  # simulators only: testing backends are never compared
fi
python - "$out" <<'PY'
import json, re, sys
from pathlib import Path

for path in Path(sys.argv[1]).glob("*.json"):
    text = re.sub(r'(?:[A-Za-z]:)?[^"\s\']*/(unienv_sim[a-z_]*/)', r"\1", path.read_text(encoding="utf-8"))
    json.loads(text)  # still valid
    path.write_text(text, encoding="utf-8")
PY
exit $status
