#!/usr/bin/env bash
# Regenerate the conformance reports the docs' support matrix reads (docs/backends/reports/).
# Needs unienv-sim[conformance] and unienv-sim-mujoco[sim] installed, and a headless GL:
#
#   MUJOCO_GL=egl scripts/refresh_conformance_reports.sh
#
# One report per first-party backend, plus a report-only drift comparison (MuJoCo as anchor).
# Absolute paths in skip/failure messages are made relative to the installed package.
set -uo pipefail
cd "$(dirname "$0")/.."
out=docs/backends/reports
mkdir -p "$out"
status=0
run() {  # name, backend list
  python -m pytest --pyargs unienv_sim.conformance --backend "$2" --report "$out/$1.json" -q -p no:cacheprovider
  local rc=$?
  [ "$rc" -eq 0 ] || status=$rc
}
run reference reference
run mujoco mujoco
run drift mujoco,reference
python - "$out" <<'PY'
import json, re, sys
from pathlib import Path

for path in Path(sys.argv[1]).glob("*.json"):
    text = re.sub(r'(?:[A-Za-z]:)?[^"\s\']*/(unienv_sim[a-z_]*/)', r"\1", path.read_text(encoding="utf-8"))
    json.loads(text)  # still valid
    path.write_text(text, encoding="utf-8")
PY
exit $status
