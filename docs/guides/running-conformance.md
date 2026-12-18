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

The loaded-parity actuator probe tries at most 128 configurations from the
joint ranges and position control limits, honoring affine joint couplings.
It tries the midpoint and authored home/reference first, then uses a seeded
search. Each candidate must be free of active contacts in MuJoCo's CPU
collision model of the canonical asset. Where native contact readback exists,
the selected backend's assembled model must also be contact-free. The report
records the seed, rejected pairs, and selected configuration; a native contact
result of `null` means the backend did not provide readback.

A floating base can be pinned only when it is an isolated entity-placement
coordinate and the MJCF-family probe can reuse the same selected source and
dependencies. A floating joint inside a wrapper (for example, a mobile base
beside an authored floor) is missing coverage: the probe does not rebuild it
from the portable IR or move the floor to manufacture a pass. If no pose
clears within the budget, the actuator check is `incomplete` with cause
`coverage`: the small-signal oracle cannot assess drive response in contact.
Do not change an asset's seed or ignore a contact pair to turn it into a pass.

### Loaded parity for closed chains

For scalar joints and point closures, the small-signal actuator oracle finds
an interior pose with coincident anchors using canonical forward kinematics.
It projects inertia, damping and the drive perturbation onto the tangent of
the point closures and affine joint equalities. The report records the anchor
residual, Jacobian rank and remaining degrees of freedom. The fitted pose must
still clear the same canonical and available native contact checks described
above. The response must agree across all joint velocities, including passive
followers. Where a spring is authored, a separate zero-command baseline checks
its projected preload; a subresolution baseline is a coverage gap.

The same pose and each drive that actuates the loop are used for a second,
100 ms constant-command check. It compares all joint travel against the local
constrained model and checks terminal point-anchor and affine equality
residuals. The zero-command spring hold is measured separately. The tolerances
and horizon are identical for every backend. It reuses the standard G7 position
tolerance (10 μm) at the point anchors and the joint limit tolerance (10⁻⁵ m or
rad) for affine errors. The absolute travel tolerance is the G7 response
velocity resolution times 100 ms, with the same relative response tolerance.
Contact and stops are outside the local model's coverage. Non-default MJCF
equality `solref` and `solimp` are carried by the IR.
MuJoCo-family and Newton restore the native parameters; Genesis maps the
positive time-constant/damping-ratio form and refuses the unsupported direct
form. Plain USD, URDF, GLB and the PhysX build report the unsupported tuning
as a loss; they do not silently change the closure or certify the transient.

New G7 runs use the canonical source's physics timestep on every backend:
MJCF `<option timestep>` (or MuJoCo's 2 ms default), or authored USD Physics
Scene `timeStepsPerSecond` (not the animation clock). Without a source step,
G7 uses the backend default. MJCF timing comes from the native compiler,
including its include resolution; G7 doesn't infer whether it was authored.
Conflicting effective part clocks in a recipe are incomplete. The control
interval is the positive integer multiple closest to 10 ms (ties choose the
longer interval). The report records the requested step, control interval, and
loaded solver step and substep, including for hosted runs. G7 does not certify a
retimed probe or a backend with no native clock readback. Previous evidence
retains its originally recorded step.

For authored MJCF equality tuning, MuJoCo, MJWarp, MJX and Newton with
`SolverMuJoCo` can instead compare the one-step response against a separate
native MuJoCo solve of the pinned canonical file or recipe. Plain MuJoCo
compiles the original files, without the tested adapter's model loader or
controller binding. The reference checks includes and native resources against
the import-time hashes and any release manifest hashes; changed dependencies
fail the equality audit. A supplied Newton USD must pass the strict realization
check and match its full pinned source closure. Other Newton solvers keep the
hard-tangent probe. Hosted runs return equality readback, not native handles.
The solve uses the same scene options, integrator and source step; the report
records the MuJoCo version, solver where applicable, source hashes, compiled
equality parameters and full-DOF responses. This also checks absolute spring
preload, independently of the command response. The hard-tangent prediction
remains a diagnostic. This path does not certify a different collision source
and does not change the 100 ms check or the tolerances.

For a nested MJCF recipe or one with position-gain overrides, Newton G7 can
use either a checked anonymous assembly of generated part USDs or one generated
USD for the whole graft. It requires a strict, unreplayed realization without
aliases or alternate sources. The probe checks the anonymous layer against its
build-time hash, matches the loaded layers to the selected exports, compares
them with disk and rechecks their hashes after compiling the reference. Each
USD export must be self-contained. Each recipe must pin its parts by digest or
by the verifier's rewritten manifest paths; the probe checks the recipe hashes,
mounts and overrides recursively.

The independent solve applies only static `kp`/`kd` patches to existing scalar
position drives, inside out and in joint units (accounting for gear squared).
It checks the effective gains, directed equality pairs, active states and tuning.
Missing proof or unsupported edits leave the transient `incomplete`, not a
hard-tangent pass; changed pinned inputs or mismatched equalities fail. Direct,
unpatched part references retain their separate equality-signature check.

Otherwise, the hard-tangent one-step check assumes ideal constraints. A
mismatch remains a failure unless a matched native control reproduces it and
isolates an integration or equality realization difference. Such a transient
remains `incomplete` (`unverified_closed_chain_transient`); G7 can admit the row
only with passing sustained evidence and no other blocking results. Weld
closures, non-scalar joints, and point loops without a feasible pose or usable
tangent are still coverage gaps.

## Loaded parity with custom physics options

For a diagnostic run with the same solver settings as an application, pass
`--physics-options PATH_OR_JSON` alongside `--backends`. Each value uses that
backend's `make_world(options=...)` schema. For example, save this as `physics.json`:

```json
{
  "mujoco": {
    "timestep": 0.00202,
    "option": {"cone": "elliptic", "impratio": 10, "iterations": 100,
               "ls_iterations": 50, "tolerance": 1e-8, "disableflags": ["filterparent"]}
  },
  "isaaclab-newton": {
    "timestep": 0.00202,
    "solver": {"cone": "elliptic", "impratio": 10, "iterations": 100,
               "ls_iterations": 50, "tolerance": 1e-8, "enable_multiccd": true}
  }
}
```

```bash
python -m unienv_sim assets parity TREE --backends mujoco --device cpu \
  --physics-options physics.json --out measured.json
python -m unienv_sim assets parity TREE --backends mujoco --device cpu \
  --physics-options '{"mujoco":{"timestep":0.00098}}' --out retimed.json
```

Only selected backends run. The CLI validates all profile entries, including
backend names and native option groups. Omitted fields keep their parity
settings. For example, MuJoCo's `disableflags` replaces the entire flag set;
keeping `filterparent` and omitting `multiccd` enables multiCCD. `timestep` is
in seconds and overrides the source clock. The harness schedules an integral
number of world ticks without rounding the physics step. Thresholds do not change.

The report records the requested `physics_options` by selected backend. Each
row also records its own request. `physics_options_sha256` hashes the adjacent
object serialized with `json.dumps(..., sort_keys=True, separators=(',', ':'))`
encoded as UTF-8. Inspect `evidence.native_probe_options` for the merged world
options and `evidence.timestep_after_probe.solver_readback` (or
`evidence.timestep.solver_readback` before stepping) for MuJoCo and Newton's
actual solver settings. Newton's MJWarp solver floors tolerance at `1e-6`.
Where the independent soft-equality solve runs, compare
`evidence.transient_oracle.reference_solver`; it uses the requested settings,
not a copy of the readback. An option that the reference cannot represent
leaves the check incomplete.

**Release G7 only accepts defaults.** Supplying the flag, even with `{}`, marks
the report and rows `options: "custom"`. Verification and publishing reject
these receipts. Omit the flag to retain the standard unstamped report format.

## Refreshing the reports on this site

Use the GPU verification entry point on the verification host. It needs no
self-hosted GitHub runner and does not install packages:

Configure one executable per backend under `[python]` in
`$XDG_CONFIG_HOME/unienv-sim/nightly.toml` (default: `~/.config/unienv-sim/nightly.toml`).
For example, `mujoco = "/absolute/path/to/bin/python"`. `--config` selects another
file; repeat `--python BACKEND=/absolute/path/to/bin/python` to supply or override
entries. Configure OvPhysX with `ovphysx = "/absolute/path/to/bin/python"`
using an interpreter with the Kit-less OvPhysX/OVRTX runtime. On the
verification host this is the `unienv-sim-newton-ovrtx` environment, also used
for OvPhysX G7 cells. If the `ovphysx` entry is absent, the nightly defers its
conformance, loaded-asset checks, and any requested pairings that require it.
Other backends still run; a deferred nightly does not publish support reports.
`--plan` lists unconfigured interpreters without starting simulators.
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

Add `--range-top` to repeat the selected backends with a wheel set in
`scripts/version_matrix.toml` **after** the normal jobs. The extra lane runs the
conformance kit and drift, not the asset corpus or pairings. Even MuJoCo at the
upper endpoint is compared with the floor MuJoCo CPU interpreter. Use `--plan`
to see the selection without installing anything. The runner checks the shared
floor versions, installs only the hash-locked top wheels in a private overlay
(CPython 3.12 on Linux x86-64), and reuses the same GPU admission rules. Top
failures affect the run status; the `range_top` results and `range-top-*.json`
files never replace the floor's published backend reports. For a standalone
command see `python3 scripts/backend_overlay.py --help`.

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
that backend's check. A report can mark an observation unavailable with a
reference to that backend's upstream ledger. Nightly verifies all of those
references before accepting `passed_with_documented_gaps`, and does not count it
as a measured pass. Nightly runs each
loaded-parity job in the configured backend interpreter. Use `--asset-package` and `--corpus-source`
to include other local assets.

For a direct loaded `python -m unienv_sim assets parity` run on POSIX, pass
`--progress-dir` with an existing owner-only local directory (for example,
`mktemp -d`). Each invocation uses a fresh `parity-progress-*/latest.json` in
that directory. It is a best-effort snapshot of the worker's last recorded
stage, pair number and phase, without asset paths. It may lag, show the previous
pair or phase, or be absent if a worker exits, is killed, or cannot write.
It is not a verdict and does not track discovery or host startup before the
worker launches. No progress is written to stderr; the controller never reads
or waits on the snapshot. Remove the caller-owned scratch directory when done.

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

## Release G7 scope

Stock publish verification defaults to full MuJoCo parity and an OvPhysX
rest check (native mass, inertia and pose, plus five steps). A nonblank OVRTX
still from the stock card renderer, bound to the exact package and part
digests, is required. Run `--backends all` for the full diagnostic matrix.
Default release rows on Genesis, Kit, Newton, MJX and MJWarp say
`not_verified` and do not count as passes; they can be verified later.

Release verification takes fresh measurements for every selected backend that
is not covered by an explicit disposition. The raw loaded matrix is bound to
its verification report for dispositions and inspection notes; the sidecar
hash binds ordinary verdicts. See the [asset publisher guide](https://github.com/UniEnvOrg/unienv-sim/tree/main/packages/unienv-sim-assets#readme)
for the verification and publication commands.

For NVIDIA SimReady intake and motion review, the 2026-12-11 release decision
accepts joint anchor/pose discrepancies up to 2 mm and 2° and measured stop-push
overshoot (both peak and final) up to 2 mm for sliders or 2° for hinges. The
source-frame and stop-push reports retain the measurements on passes as well as
failures. This does not change the check of the authored limit values, the
source rest coordinate, or rest penetration.

In loaded G7 for SimReady USD packages, the pose bounds apply to the anchor and
pose of each source-authored hinge/slider child, not to root placement, fixed
links, attachment frames, or other assets. The `simready_joint_poses` evidence
contains the measured residuals even when they pass. Joint-state readback and
other loaded checks retain their existing tolerances.
