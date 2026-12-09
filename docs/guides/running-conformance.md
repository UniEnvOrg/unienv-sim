# Running the Conformance Kit

The [conformance kit](../concepts/conformance.md) is a pytest plugin installed with `unienv-sim`. Run it on any installed backend:

Use the `unienv_sim_conformance` pytest entry point, not its Python module
name. This works with or without pytest plugin autoload.

```bash
pip install -e "packages/unienv-sim[conformance]"

pytest -p unienv_sim_conformance --pyargs unienv_sim.conformance --backend reference --report reference.json
MUJOCO_GL=egl pytest -p unienv_sim_conformance --pyargs unienv_sim.conformance --backend mujoco --report mujoco.json
CUDA_VISIBLE_DEVICES=0 pytest -p unienv_sim_conformance --pyargs unienv_sim.conformance --backend genesis --report genesis.json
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
MUJOCO_GL=egl pytest -p unienv_sim_conformance --pyargs unienv_sim.conformance --backend mujoco,genesis,mjwarp \
  -k test_report_only_drift --report drift.json
```

MuJoCo is the anchor when it is in the list; `--drift-anchor NAME` picks another. Each pair runs the kit's arm and box-drop scenes from the same L1 start with the same actuator commands at matching control ticks, and records RMS and maximum L0 differences per field. Drift is reported, not gated. Only simulators are compared: backends whose `BackendSpec.purpose` is `"testing"` (the reference backends) are left out even when requested.

## Reading the report

Failed tests carry pytest's message; skipped tests carry a `skip_reason` naming what was not claimed (`"tendons not claimed"`) or not available (`"drift requires two simulator backends"`). Controller tests record tracking errors under `controller`, render tests the graphics devices used under `render_devices` (also summarized under `graphics_paths`), and drift tests the comparisons under `drift`. The [support matrix](../backends/support-matrix.md) shows the committed reports in full.

### Probe configurations in self-contact

The standard loaded-parity probe can sample a configuration in self-contact.
The small-signal actuator oracle does not model contact forces, so it cannot
assess drive response at that pose. When the evidence isolates the failures to
self-contact, record the row as `incomplete` with cause `coverage` and name the
contact pair and configuration. Keep the raw result; a diagnostic rerun does
not replace it. The tracked fix is deterministic contact-free sampling for
all assets in the standard probe, rather than picking a new seed per asset.

### Loaded parity for closed chains

For scalar joints and point closures, the small-signal actuator oracle finds
an interior pose with coincident anchors using canonical forward kinematics.
It projects inertia, damping and the drive perturbation onto the tangent of
the point closures and affine joint equalities. The report records the anchor
residual, Jacobian rank and remaining degrees of freedom. It checks for
penetration using the loaded model when available, otherwise the canonical
MJCF reference (not a check of the backend's cooked collision state).

Weld closures, non-scalar joints, and point loops without a feasible pose or
usable tangent remain `incomplete` with cause `coverage`. The transient test
models ideal constraints, not finite constraint compliance. Keep travel,
symmetry and loop-anchor measurements alongside it, not in its place.

## Refreshing the reports on this site

Use the GPU verification entry point on the verification host. It needs no
self-hosted GitHub runner and does not install packages:

Configure one executable per backend under `[python]` in
`$XDG_CONFIG_HOME/unienv-sim/nightly.toml` (default: `~/.config/unienv-sim/nightly.toml`).
For example, `mujoco = "/absolute/path/to/bin/python"`. `--config` selects another
file; repeat `--python BACKEND=/absolute/path/to/bin/python` to supply or override
entries. `--plan` validates the configuration without starting simulators.
The remote Blender benchmark uses `[python].blender` or `--host-python`.

```bash
export OMNI_KIT_ACCEPT_EULA=YES  # only if you accept NVIDIA's Isaac Sim EULA
python3 scripts/nightly.py --output-dir build/nightly
```

Run from any working directory with Python 3.11+ and PyYAML on Linux. Install each backend's
documented simulator extra and `pytest` in the corresponding interpreter. The
Isaac interpreters must retain their upstream MuJoCo/Warp versions: install
`pytest`, not the `conformance` extra, there. The runner overlays this checkout's
code and entry points without writing to the environments. If needed, set the
optional top-level `uni_env_source = "/path/to/UniEnvPy"` before `[python]`, or
pass `--uni-env-source` to use a compatible UniEnv source checkout instead of
the installed UniEnv.

GPU jobs run serially under one user-level lock. A GPU can admit a job while
other work is running if it has enough free VRAM and its utilization is at or
below `--max-gpu-utilization` (default 50%). `--plan` shows the per-backend
VRAM floors; split pairings require the sum of the two budgets. These are
admission checks, not reservations. The runner prefers physical GPU 0, falls
back to GPU 1 where supported. Kit and its pairings are pinned to GPU 0 (Kit
has not started reliably on this host's RTX 3080). The Genesis conformance
job is also pinned to GPU 0: the 3080 ran the renderer probes, but other work
on the shared card left the full deformables/render suite without enough
VRAM. Genesis split pairings still use normal admission. Use `--preferred-gpu`,
repeatable `--fallback-gpu`, or `--no-gpu-fallback` to change selection for other
jobs.
A job that cannot be admitted within `--gpu-wait` (default 60 seconds) is
marked **deferred**, not failed; the runner moves on to the next job.

Use `--dry-run` for a timed smoke run (selected conformance cases, drift,
parity and pairings), `--backend` to select a subset, or `--no-publish` for a
complete run without updating the docs inputs. Dry and partial runs never
publish tiers.

Every run writes `summary.json`, `summary.md`, raw reports and child logs in a
UTC-dated directory, including the selected physical GPU and admission wait
for each GPU job. Pytest logs the active test and writes native stderr directly
to the job log; a terminated child also records its signal in the log and
summary. Stdout is one result line with regression names and deferred jobs.
The exit status is nonzero for a failed check or drift regression; a run with
only deferrals shows `DEFERRED` and exits zero, not `PASSED`. A full
run with no deferrals refreshes `docs/backends/reports/<backend>.json` and
`nightly-pairings.json`, including failed results rather than retaining a stale
passing tier. Publication keeps archived package-level results, supplemental
probes and any pairings the nightly did not rerun. A deferred run retains the
previous support snapshot. The runner
does not commit or push reports. A release maintainer reviews
and commits the intended snapshot. See [`baselines/drift.json`](https://github.com/UniEnvOrg/unienv-sim/blob/main/baselines/drift.json)
for the frozen pre-release inputs; pass `--baseline` for a reviewed release
snapshot. An isolated conformance invocation remains report-only.

The summaries also compare each backend's `verified_with` versions against
stable upstream releases. New versions and unavailable lookups are advisory:
they do not change the nightly result, the support tier, or installed packages.
Only simulator and renderer releases, or dependencies named in a backend's
upstream limitation ledger, prompt a parity rescan. A sharp-bits ledger is
also considered if one is present; missing ledgers are silently ignored.

The default asset jobs run portable package parity and open the bundled
corpus's generated MJCF and USD in their native readers. Each selected
physics backend also runs loaded parity against the canonical IR for the
bundled box, arm and free base, the hosted fixture, and any checked-in asset
manifests. A mismatch, failed load, or undocumented missing observation fails
that backend's check. If every unavailable observation in an incomplete result
is a coverage gap explicitly keyed to that backend's upstream ledger, the
nightly summary lists it as documented incomplete without failing the job.
The raw parity report remains incomplete. Nightly runs each
loaded-parity job in the configured backend interpreter. Use `--asset-package` and `--corpus-source`
to include other local assets.
The explicit pairing list exercises in-use split combinations by projecting a
moving rigid link into the renderer after physics steps. Same-backend fused
rendering is checked by conformance. Where both roles advertise cloth surfaces, the
pairing also projects stepped and masked cloth vertices. Unsupported cloth
routes record a `not_applicable` reason. Add an in-use pair
with `--pair PHYSICS=RENDERER.VARIANT`. Blender is always hosted in its own
interpreter.

**Tiers.** Verified requires passing conformance, no unresolved skips,
all applicable drift covered and within baseline, and passing scheduled asset
and pairing checks. Best effort allows documented capability skips and
explicitly unbaselined metrics; experimental means no qualifying full nightly,
failed conformance/checks, or regressed drift. Renderer-only Blender and the
MuJoCo anchor do not require a drift comparison against themselves. Reference
backends are test doubles and do not receive a simulator tier.

When adding tests, use `record_property("backend.<backend>.<key>", value)` for
backend-specific observations. The report groups those under `backend_extensions`
without requiring a change to the conformance plugin.
