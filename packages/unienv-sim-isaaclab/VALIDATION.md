# Isaac Lab 3 validation

See [the support matrix](https://unienvorg.github.io/unienv-sim/dev/backends/support-matrix/) for published
conformance coverage and [README.md](README.md) for runtime setup. Do not
install the MuJoCo 4.x anchor into any Isaac interpreter.

## Reproduce the full suites

Run from the checkout root. Set absolute interpreter paths (`OVPHYSX_PYTHON`,
`NEWTON_PYTHON`, `CPU_ANCHOR_PYTHON`) and select appropriate physical devices
as `OVPHYSX_GPU` and `NEWTON_GPU`. Run one GPU process at a time.
Use the same checkout on `PYTHONPATH`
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
        ovphysx)
            export CUDA_VISIBLE_DEVICES="${OVPHYSX_GPU:?Select an OvPhysX GPU}"
            python="${OVPHYSX_PYTHON:?Absolute path to OvPhysX Python}" ;;
        isaaclab-newton)
            export CUDA_VISIBLE_DEVICES="${NEWTON_GPU:?Select a Newton GPU}"
            python="${NEWTON_PYTHON:?Absolute path to Newton Python}" ;;
        *) return 2 ;;
    esac
    "$python" -u "$@"
)
for backend in ovphysx isaaclab-newton; do
    run_isaac "$backend" -m pytest -p unienv_sim_conformance \
        packages/unienv-sim/src/unienv_sim/conformance "$pkg/tests" --backend "$backend" \
        --drift-anchor mujoco --anchor-subprocess --anchor-python "$CPU_ANCHOR_PYTHON" \
        --report "build/$backend.json"
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["counts"]); sys.exit(r["exit_code"])' \
        "build/$backend.json" || exit "$?"
done
```

The [nightly](../../docs/guides/running-conformance.md#refreshing-the-reports-on-this-site)
also supports interpreter configuration and GPU admission. The committed
[Newton](../../docs/backends/reports/isaaclab-newton.json) report is a snapshot,
not a requirement for count-for-count parity. The matrix uses versioned capability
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

## Drift reference

The drift probe uses a sinusoidal position target for the two-link arm (1 s)
and a box drop (0.6 s), with samples every 20 ms. Reported metrics are RMS and
maximum absolute values; translation and twist errors use vector norms, and
quaternion differences use shortest angles. The nightly gates against
[`baselines/drift.json`](../../baselines/drift.json).

For a manual trace comparison independent of the RPC path:

```sh
"$CPU_ANCHOR_PYTHON" "$pkg/examples/validate.py" --backend mujoco --trace build/mujoco-trace.json
for backend in ovphysx isaaclab-newton; do
    run_isaac "$backend" "$pkg/examples/validate.py" --backend "$backend" --trace "build/$backend-trace.json"
    run_isaac "$backend" "$pkg/examples/validate.py" \
        --compare build/mujoco-trace.json "build/$backend-trace.json"
done
```

## Memory and historical performance

[`examples/memory_probe.py`](examples/memory_probe.py) reports process RSS and GPU
memory at build, step, draw, and close. Use an external process resource limit and
monitor device memory through the entire run. Example after selecting a GPU:

```sh
run_isaac ovphysx "$pkg/examples/memory_probe.py" ovphysx 256
```

See the [historical measurements](VALIDATION-HISTORY.md) for measured configurations,
tradeoffs, and the original memory ablations.
