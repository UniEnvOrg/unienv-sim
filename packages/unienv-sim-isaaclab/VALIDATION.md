# Isaac Lab 3 validation

See [the support matrix](https://unienvorg.github.io/unienv-sim/dev/backends/support-matrix/) for published
conformance coverage and [README.md](README.md) for runtime setup. Do not
install the MuJoCo 4.x anchor into any Isaac interpreter.

## Reproduce the full suites

Run from the checkout root. Set absolute interpreter paths (`KIT_PYTHON`,
`NEWTON_PYTHON`, `CPU_ANCHOR_PYTHON`) and select appropriate physical devices
as `KIT_GPU` and `NEWTON_GPU`. Run one Kit or Newton GPU process at a time. Set the EULA
variable only if you accept the terms. Use the same checkout on `PYTHONPATH`
for the tests and the separate CPU anchor.

```sh
export CUDA_DEVICE_ORDER=PCI_BUS_ID PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PYTHONPATH="$(printf '%s:' "$PWD"/packages/*/src)${PYTHONPATH:+$PYTHONPATH}"
: "${CPU_ANCHOR_PYTHON:?Absolute path to the CPU MuJoCo 4.x Python}"
mkdir -p build
pkg=packages/unienv-sim-isaaclab
run_isaac() (
    backend=$1; shift
    case "$backend" in
        isaaclab)
            export OMNI_KIT_ACCEPT_EULA=YES  # only if you accept the EULA
            export CUDA_VISIBLE_DEVICES="${KIT_GPU:?Select a Kit GPU}"
            python="${KIT_PYTHON:?Absolute path to Kit Python}" ;;
        isaaclab-newton)
            export CUDA_VISIBLE_DEVICES="${NEWTON_GPU:?Select a Newton GPU}"
            python="${NEWTON_PYTHON:?Absolute path to Newton Python}" ;;
        *) return 2 ;;
    esac
    "$python" -u "$@"
)
for backend in isaaclab isaaclab-newton; do
    run_isaac "$backend" -m pytest -p unienv_sim_conformance \
        packages/unienv-sim/src/unienv_sim/conformance "$pkg/tests" --backend "$backend" \
        --drift-anchor mujoco --anchor-subprocess --anchor-python "$CPU_ANCHOR_PYTHON" \
        --report "build/$backend.json"
    # Kit's fast shutdown can replace pytest's process status. Check the report.
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["counts"]); sys.exit(r["exit_code"])' \
        "build/$backend.json" || exit "$?"
done
```

The [nightly](../../docs/guides/running-conformance.md#refreshing-the-reports-on-this-site)
also supports interpreter configuration and GPU admission. The committed
[Kit](../../docs/backends/reports/isaaclab.json) and
[Newton](../../docs/backends/reports/isaaclab-newton.json) reports are snapshots,
not requirements for count-for-count parity. The matrix uses versioned capability
declarations while stale archived reports await the next complete nightly
publication; do not substitute a focused pytest report for a published suite.
Tests use typed `SelectionError`
for preflight refusals. Unsupported runtime edits raise `NotImplementedError`;
malformed or out-of-range data raises `ValueError`.

## Newton renderer environments

Use an interpreter with the `[newton]` extra for the full suite. Shared rendering
cases exercise the default OVRTX route and explicit Warp outputs, including
both in the same Newton world. To keep an existing Warp-only interpreter for
physically isolated investigations, add a separate interpreter to the local
nightly configuration:

```toml
[alternate_python]
isaaclab-newton-ovrtx = "/absolute/path/to/unienv-sim-newton-ovrtx/bin/python"
```

The runner still looks up `isaaclab-newton` under `[python]`, so copy the OVRTX
interpreter path there for a regular full nightly. The alternate entry does
not select a renderer or change how missing packages are handled.

## OvPhysX on a separate interpreter

Install `[ovphysx]` in a dedicated Kit-less interpreter with the pinned
NVIDIA dependencies. With `PYTHONPATH` set as above, run the same shared and
adapter suites together. The plugin registration must come from this checkout
(e.g. install the adapter editable in the dedicated test environment).

```sh
: "${OVPHYSX_PYTHON:?Absolute path to the Kit-less OvPhysX Python}"
"$OVPHYSX_PYTHON" -m pytest -p unienv_sim_conformance --backend ovphysx \
    packages/unienv-sim/src/unienv_sim/conformance packages/unienv-sim-isaaclab/tests \
    --drift-anchor mujoco --anchor-subprocess --anchor-python "$CPU_ANCHOR_PYTHON" \
    --report build/ovphysx.json
```

Record rigid comparison data against Kit in a separate process with the
same scene and effective physics tick. The two-clone check uses
`conformance.scenes.contact_scene()` and `arm_scene()`: write the Kit L0
packet into OvPhysX before stepping, record root pose/twist and native
`Contact.net_force` for 120 box-drop steps, and record arm joint position
and velocity for 200 steps at 5 ms. Write the two sinusoidal arm targets
`[.25*sin(7*t), .35*sin(5*t)]` and their negation every four steps.
Keep the displayed frame comparisons separate from the numerical physics test.

## Drift reference

The drift probe uses a sinusoidal position target for the two-link arm (1 s)
and a box drop (0.6 s), with samples every 20 ms. Reported metrics are RMS and
maximum absolute values; translation and twist errors use vector norms, and
quaternion differences use shortest angles. The nightly gates against
[`baselines/drift.json`](../../baselines/drift.json).

### PhysX joint-dynamics ablation

The stock drift arm has nonzero joint damping (shoulder 0.20, elbow 0.15
N·m·s/rad), but zero armature and dry friction. The supplemental arm uses the
same trace and adds 0.006/0.003 kg·m² armature and 0.25/0.15 N·m dry friction
(shoulder/elbow). For each arm the MuJoCo anchor retains all of that arm's
parameters. Only the candidate's mapping is ablated. Both anchors step at
2 ms; PhysX steps at 5 ms unless noted. RMS is over both joints at the 50
control ticks. GPU 0 was quiet for these short probes.

| PhysX path | Stock position RMS, mrad | Stock velocity RMS, mrad/s | Supplemental position RMS, mrad | Supplemental velocity RMS, mrad/s |
| --- | ---: | ---: | ---: | ---: |
| None of the three mappings | 2.511 | 19.933 | 5.905 | 42.077 |
| Armature only | 2.511 | 19.933 | 5.919 | 40.780 |
| Dry friction only | 2.511 | 19.933 | 2.423 | 25.811 |
| Native passive viscous damping only | 1.613 | 7.177 | 2.415 | 25.993 |
| All three, native passive viscous damping | 1.613 | 7.177 | 1.366 | 11.663 |
| Native passive viscous damping at 2 ms | 1.149 | 8.112 | — | — |
| Native passive viscous damping at 1 ms | 1.011 | 8.434 | — | — |
| Separate explicit `-d*qvel` effort at 5 ms | 1.052 | 8.718 | — | — |
| Summed damping in the uncapped position drive at 5 ms | **1.030** | **7.544** | — | — |

The drift regression came from moving damping out of the implicit drive into
PhysX's separate viscous-friction path, not from a duplicate coefficient:
readback showed drive damping 3/6 and separate viscous coefficients 0.20/0.15.
Timestep changes affected the result but did not explain the difference between
paths at the same timestep. For an uncapped position drive with zero target
velocity, the sum of actuator and passive damping is the same force law, so
the adapter now selects that **exact** mapping. With a finite/sampled effort cap,
a velocity target, an explicit actuator, or no drive, damping stays in the
native passive channel: otherwise the servo cap would clip the passive force
or the velocity command would spuriously feed it into the drive. Tests check
uncapped, capped, velocity-target and masked sampled-damping behavior. The
nightly drift checker passes with no regressions or unbaselined observations
against the original, unchanged baseline.

For a manual trace comparison independent of the RPC path:

```sh
"$CPU_ANCHOR_PYTHON" "$pkg/examples/validate.py" --backend mujoco --trace build/mujoco-trace.json
for backend in isaaclab isaaclab-newton; do
    run_isaac "$backend" "$pkg/examples/validate.py" \
        --compare build/mujoco-trace.json "build/$backend-trace.json"
done
```

## Memory and historical performance

[`examples/memory_probe.py`](examples/memory_probe.py) reports process RSS and GPU
memory at build, step, draw, and close. Use an external process resource limit and
monitor device memory through the entire run. Example after selecting a Kit GPU:

```sh
run_isaac isaaclab "$pkg/examples/memory_probe.py" isaaclab 256
# For split-renderer stage/cache scaling: isaaclab 2048 --split-rtx
```

The small-contact configuration is specific to the checked probe, **not** a
recommended default. Too-small GPU capacities can drop contacts. See
[historical measurements](VALIDATION-HISTORY.md) for measured configurations,
tradeoffs, and the original memory ablations.

### Batched cloth on Kit

The 16-environment test runs by default. The 512–2,048-environment cases stay opt-in
because they take tens of seconds per case and peak around 8 GiB GPU memory.
Run each size in a fresh Kit process and check GPU availability before each launch. No soft-limit or PhysX override is needed: the adapter raises the
soft FD limit up to its estimate and sizes the found/lost-pair buffer unless
explicitly overridden with a sufficient value. The 2,048×1 case needs a hard FD
limit of 6,528; the 1,024×3 case needs 9,600. Check `native_options.physics.effective` in each JSON report.

```sh
export UNIENV_ISAAC_CLONE_SCALE=1
for n in 512 1024-three-cloths 2048; do
    run_isaac isaaclab -m pytest -p unienv_sim_conformance -s --backend isaaclab \
      --report "build/kit-cloth-$n.json" "$pkg/tests/test_isaaclab.py::test_deformable_kit_clone_scale[$n]" || exit "$?"
done
```

### Kit rigid clone isolation

Isaac Lab 3.0.0 / Isaac Sim 6.2.0.0, RTX PRO 6000 Blackwell. The
independent re-review compared native environment IDs alone (no group graph)
with USD parsing and one inverted group per clone. Second warm builds:

| Scene | Native replication | USD parsing |
| --- | --- | --- |
| 1,024 rigid boxes | 1.95 s | 2.58 s |
| 512 two-link arms | 1.56 s | 2.25 s |

Peak RSS was 8.0–8.6 GiB across the reviewer runs. Tick time did not
improve. A 40-clone overlap fixture worked in a fresh process with Lab's
per-asset replicator, but lost clone isolation after an RTX stage and
contact world in sequence. With native environment IDs, the stack height
was 0.09000 m and lateral drift was about 6e-8 m. The adapter keeps a
regression for an overlapping batch after that lifecycle.
