# Running the Conformance Kit

The [conformance kit](../concepts/conformance.md) is a pytest plugin installed with `unienv-sim`. Run it on any installed backend:

```bash
pip install -e "packages/unienv-sim[conformance]"

pytest --pyargs unienv_sim.conformance --backend reference --report reference.json
MUJOCO_GL=egl pytest --pyargs unienv_sim.conformance --backend mujoco --report mujoco.json
CUDA_VISIBLE_DEVICES=0 pytest --pyargs unienv_sim.conformance --backend genesis --report genesis.json
```

| Option | Meaning |
| --- | --- |
| `--backend NAME` | The backend(s) to check; repeat or separate by commas. Default: `reference`. |
| `--graphics-path BACKEND.VARIANT/API/DEVICE` | Force a specific documented projection/render path, even if unverified (e.g. `mujoco.filament/vulkan/cpu`). Repeat for several paths. Without it, the probe runs once per verified local path, including fused and split arrangements. An unavailable forced path fails with its reason. |
| `--report PATH` | Where to write the JSON report. Without it, the kit writes `conformance-<backends>.json` in the invocation directory. |
| `--drift-anchor NAME` | Add a report-only drift comparison against this backend |

Ordinary pytest options work as usual: `-k test_report_only_drift` runs only the drift test, `-rfs` lists failures and skip reasons, `-x` stops at the first failure.

## Drift between backends

Name two or more backends to also compare them:

```bash
MUJOCO_GL=egl pytest --pyargs unienv_sim.conformance --backend mujoco,genesis,mjwarp \
  -k test_report_only_drift --report drift.json
```

MuJoCo is the anchor when it is in the list; `--drift-anchor NAME` picks another. Each pair runs the kit's arm and box-drop scenes from the same L1 start with the same actuator commands at matching control ticks, and records RMS and maximum L0 differences per field. Drift is reported, not gated. Only simulators are compared: backends whose `BackendSpec.purpose` is `"testing"` (the reference backends) are left out even when requested.

## Reading the report

Failed tests carry pytest's message; skipped tests carry a `skip_reason` naming what was not claimed (`"tendons not claimed"`) or not available (`"drift requires two simulator backends"`). Controller tests record tracking errors under `controller`, render tests the graphics devices used under `render_devices` (also summarized under `graphics_paths`), and drift tests the comparisons under `drift`. The [support matrix](../backends/support-matrix.md) shows the committed reports in full.

## Refreshing the reports on this site

The support matrix reads one report per first-party backend, plus a drift report, from `docs/backends/reports/`. To refresh them, on a machine with the MuJoCo and Genesis backends, a headless GL and a CUDA GPU:

```bash
MUJOCO_GL=egl CUDA_VISIBLE_DEVICES=0 scripts/refresh_conformance_reports.sh            # all, plus drift
MUJOCO_GL=egl CUDA_VISIBLE_DEVICES=0 scripts/refresh_conformance_reports.sh genesis    # one backend
```

The script runs the kit once per backend (`<backend>.json`) and once for drift across all physics backends (`drift.json`), then makes absolute paths in messages relative to the package. It exits non-zero if any run failed, but still writes the reports, so a failing backend shows as **failing** in the matrix instead of disappearing. Commit the updated JSON files; the next docs build regenerates the matrix from them.

When a new first-party backend package registers a `unienv_sim.backends` entry point in `packages/*/pyproject.toml`, the matrix picks up its spec automatically; add it to the script's default list so it also gets a report.
