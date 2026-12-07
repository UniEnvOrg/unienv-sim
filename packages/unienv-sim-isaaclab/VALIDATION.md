# Isaac Lab 3 validation

The scenes and limits below were measured on RTX PRO 6000 Blackwell
(97,887 MiB reported by NVML), Linux, NVIDIA 595.99.02 and
`CUDA_VISIBLE_DEVICES=0`. The RTX 3080 was not tested. See [README.md](README.md)
for pinned packages and installation. Standalone environment sizes were 26 GiB
(Kit) and 7.7 GiB (Newton), measured separately; `du` across both trees counts
common hardlinks only once. Kit was run under `OMNI_KIT_ACCEPT_EULA=YES`, the
documented non-interactive EULA setting. Warp does not need it.

## Reproduction

Run from the repository root. `UNIENV_SRC` must be a UniEnv checkout including
`CombinedWorldNode.promote_keys`, or omit `PYTHONPATH` if using such a release.
Use a separate process per backend and do not collect GPU timings concurrently.

```sh
export CUDA_VISIBLE_DEVICES=0 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PYTHONPATH="${UNIENV_SRC:-$PWD/../UniEnvPy}${PYTHONPATH:+:$PYTHONPATH}"
mkdir -p build
# Point this at Python with the CPU MuJoCo plugin and simulator installed.
: "${CPU_ANCHOR_PYTHON:?Set to the Python interpreter in the MuJoCo 4.x environment}"
pkg=packages/unienv-sim-isaaclab
run_isaac() (
    backend=$1; shift
    case "$backend" in
        isaaclab)
            export OMNI_KIT_ACCEPT_EULA=YES   # only if you accept the EULA
            export XDG_CACHE_HOME="$PWD/build/isaac-kit-cache"
            export WARP_CACHE_PATH="$PWD/build/isaac-kit-warp-cache"
            env_name=unienv-sim-isaac ;;
        isaaclab-newton)
            export WARP_CACHE_PATH="$PWD/build/isaac-newton-warp-cache"
            env_name=unienv-sim-newton ;;
        *) return 2 ;;
    esac
    micromamba run -n "$env_name" python -u "$@"
)
for backend in isaaclab isaaclab-newton; do
    run_isaac "$backend" -m pytest -p unienv_sim.conformance.pytest_plugin \
        --pyargs unienv_sim.conformance --backend "$backend" \
        --drift-anchor mujoco --anchor-subprocess --anchor-python "$CPU_ANCHOR_PYTHON" \
        --report "build/isaaclab-release-current-$backend.json"
    # Kit's fast shutdown can replace pytest's process status. Check the report.
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["counts"]); sys.exit(r["exit_code"])' \
        "build/isaaclab-release-current-$backend.json"
    UNIENV_ISAAC_BACKEND="$backend" run_isaac "$backend" -m pytest "$pkg/tests" -q
    run_isaac "$backend" "$pkg/examples/validate.py" --backend "$backend" --benchmark
    run_isaac "$backend" "$pkg/examples/validate.py" --backend "$backend" --trace "build/$backend-trace.json"
done
```

### Conformance coverage

| Backend | Shared pass | Shared fail | Shared skip | Plugin regressions |
|---|---:|---:|---:|---|
| `isaaclab` | 48 | 0 | 13 | 11 pass, 2 capability skips |
| `isaaclab-newton` | 48 | 0 | 13 | 13 pass |

Both builds pass ranked-source resolution and native gripper coupling in the
same process. A pre-graphics full Kit run passed 49 tests with 13 skips; the
current graphics-path interface groups its formerly separate fused and split
projection checks into one pytest item. Each backend passed an eight-test
focused run with `--graphics-path` explicitly pinned to
`isaaclab.rtx/rtx/nvidia:rtx` or `isaaclab-newton.warp/warp/nvidia:cuda`.
The JSON reports contain each test's result and skip reason. The package's
own regressions additionally check native fixed-plane/weld collision after masked
teleport, segmentation and depth immediately after a masked slot switch,
cloned-environment collision isolation, camera mounts and native Newton planar
link poses. The shared tests check the opt-in render-state persistence and
pixel changes after runtime edits: camera extrinsics, distant-light photometry
and dome tint. RTX uses linear tone mapping and disables temporal AA so an
old camera frame is not blended into a new observation. Doubling distant
illuminance (450 to 900 lux) gave RTX linear brightness ratios of 1.997 and
1.990 in the two clones, both for fused and split rendering.

The single-backend runs skip cross-renderer ID comparison. Separate runs of
`test_segmentation_agrees_across_renderers` with `--backend reference-camera`
passed for both backends. RTX and Warp also agreed on every interior pixel of
the shared scene when captured in separate processes (8,703 entity, link and
visual pixels; 8,754 class pixels, with a one-pixel edge margin). Drift runs
against the CPU MuJoCo process described below. Other declared gates include
no native debug pass (the RGB/depth overlay is tested), no splats, no per-env
lighting, no RTX geometric normals, no Warp spot light or textured dome, no
PhysX internal planar and no internal free joints. Sampled COM/inertia,
friction and actuator limits are not declared; `link.mass` and
`joint.default_position` are tested. The extension-inventory test has no
fixture for the native EEF override; the three shared EEF tests exercise it.
Lifecycle tests run consecutive worlds for the declared singleton and check
masked seeding of the core sampler; they do not claim native reproducibility.

## Cold and warm launch

Cumulative seconds from process start, two clones at 64×48, with RGB, optical
axis depth, native segmentation and normals enabled in the **upstream** probe
(not the advertised plugin outputs). Warm reuses caches, not the same process.
Cold launch includes first-use compilation and is not a distribution of times.

| Native physics and renderer | Caches | Launch | Clone/reset | First three frames |
|---|---|---:|---:|---:|
| PhysX + Kit RTX | First launch | 229.61 | — | — |
| PhysX + Kit RTX | Fresh XDG and Warp caches; installed Kit caches retained | 8.48 | 11.61 | 23.10 |
| PhysX + Kit RTX | Same caches, next process | 12.03 | 15.51 | 16.06 |
| Newton + Warp, no Kit | Cold | 2.02 | 65.89 | 96.13 |
| Newton + Warp, no Kit | Warm | 1.93 | 5.66 | 6.94 |
| Newton + Kit RTX (probe only) | Warm Kit, first hybrid run | 9.59 | 62.02 | 86.19 |

The first Kit run ended after launch due to a post-launch import error, so
there is no reset or frame time for a completely fresh install. The repeat
isolated `XDG_CACHE_HOME` and `WARP_CACHE_PATH` without touching Kit's
installation caches. First frames were slower on the fresh-cache run even
though the measured launch itself was faster. Another warm run of the probe
yielded 10.63 / 12.60 / 12.95 s for Kit and 1.78 / 5.68 / 7.74 s for Newton.
Reproduction: run the following twice on a fresh install or
with isolated caches (`XDG_CACHE_HOME`, `WARP_CACHE_PATH`, and separately Kit's
user/cache directories; do not remove shared caches). No other Kit process
should be running in the selected environment.

```sh
run_isaac isaaclab "$pkg/examples/probe_runtime.py" isaacsim_physx rtx
run_isaac isaaclab-newton "$pkg/examples/probe_runtime.py" newton_mjwarp warp
run_isaac isaaclab "$pkg/examples/probe_runtime.py" newton_mjwarp rtx
```

## CPU MuJoCo drift

Isaac Lab 3 uses MuJoCo 3.12 for its packaged GPU solver; the CPU plugin uses
MuJoCo 4.x. The conformance kit runs the anchor in the CPU interpreter via
`--anchor-python`, so no packages need replacing. The drift test uses a
sine position-target trace for the two-link arm (50 samples, 1 s) and a box drop
(30 samples, 0.6 s) from identical initial states. Sample period 20 ms. Entries
are RMS / max absolute;
root translation and twists use vector norm and quaternion differences are
shortest angles. Static floor and fixed arm root had zero drift.

| Signal | PhysX vs CPU MuJoCo 4.0.1 | Newton vs CPU MuJoCo 4.0.1 |
|---|---:|---:|
| Arm joint position, rad | 0.001030 / 0.002041 | 0.001341 / 0.002439 |
| Arm joint velocity, rad/s | 0.007544 / 0.016931 | 0.012548 / 0.026963 |
| Box translation, m | 0.001405 / 0.004977 | 0.0004107 / 0.001228 |
| Box rotation, rad | 1.963e-6 / 8.287e-6 | 2.775e-7 / 1.022e-6 |
| Box linear velocity, m/s | 0.04784 / 0.22002 | 0.01530 / 0.07888 |
| Box angular velocity, rad/s | 0.002605 / 0.002812 | 7.871e-6 / 2.769e-5 |

For a manual trace comparison independent of the RPC path:

```sh
"$CPU_ANCHOR_PYTHON" "$pkg/examples/validate.py" --backend mujoco --trace build/mujoco-trace.json
for backend in isaaclab isaaclab-newton; do
    run_isaac "$backend" "$pkg/examples/validate.py" \
        --compare build/mujoco-trace.json "build/$backend-trace.json"
done
```

## Hosted RTX pairing

MuJoCo 4.0.1 and kit-less Newton both passed a split-render smoke test with the
Kit host: two clones, three physics steps, depth and visual IDs for only row 1,
then a runtime camera move changed that row's pixels. Install only the plugin
declaration (no Isaac dependencies) in the CPU task environment, or put the
source and entry-point metadata on `PYTHONPATH`. Use the same core revision in
both processes. Run with `OMNI_KIT_ACCEPT_EULA=YES` only if you accept the EULA:

```sh
"$CPU_ANCHOR_PYTHON" "$pkg/examples/hosted_rtx.py" --kit-python "$KIT_PYTHON"
run_isaac isaaclab-newton "$pkg/examples/hosted_rtx.py" \
    --physics isaaclab-newton --kit-python "$KIT_PYTHON"
```

## Menagerie robots

MuJoCo Menagerie `526cc497b73413ecd990200b926be9357c6e6b26`; four clones,
`Asset.load` → USD export → build → 24 physics steps → reset rows 1 and 2.
Reset rows matched initial states (absolute tolerance 2e-5) and the other
rows were bitwise unchanged. No actuator policies or visual fidelity assertions
were used in this test.

| Model | Joints / links | PhysX | Newton / Warp | Newton / RTX probe |
|---|---:|---|---|---|
| Franka FR3 | 7 / 10 | Pass | Pass | Pass |
| Franka Panda, hand removed (upstream `panda_nohand.xml`) | 7 / 10 | Pass | Pass | Pass |
| Franka Panda with hand | 9 / 12 | Pass | Pass | Pass |
| Universal Robots UR5e | 6 / 8 | Pass | Pass | Pass |
| Universal Robots UR10e | 6 / 8 | Pass | Pass | Pass |
| Unitree Go2, floating root | 12 / 13 | Pass | Pass | Pass |
| Robotiq 2F-85 | 8 / 15 | Pass | Pass | Pass |
| Robotiq 2F-85 v4 | 6 / 12 | Pass | Pass | Pass |

```sh
git clone https://github.com/google-deepmind/mujoco_menagerie.git build/menagerie
repo=$PWD/build/menagerie
git -C "$repo" checkout --detach 526cc497b73413ecd990200b926be9357c6e6b26
# The core importer with MuJoCo 3.12 sees bare mesh paths after parsing these
# MJCFs, not the original compiler meshdir. Add aliases in this test clone.
for model in franka_fr3 franka_emika_panda robotiq_2f85 robotiq_2f85_v4; do
    (cd "$repo/$model" && for mesh in assets/*; do ln -s "$mesh" "${mesh##*/}"; done)
done
for backend in isaaclab isaaclab-newton; do
    run_isaac "$backend" "$pkg/examples/validate.py" --backend "$backend" --menagerie "$repo"
done
```

## Throughput and VRAM

Two-link articulated arm. Physics timings exclude state reads, target writes,
build and warm-up. Each timed configuration runs 200 native physics steps
(5 ms simulated time per step) after 25 warm-up steps, with CUDA synchronization
at timing boundaries. Environment-steps/s is batch steps/s times the number of
clones. Results are single runs on a shared GPU, not peak values or scaling
guarantees. NVML values are per-process resident MiB at the end of the sample
(not peak, incremental, or isolated power-of-two allocation sizes); the same
process runs the configurations in order and can retain allocations.

| Envs | PhysX env-steps/s | PhysX MiB | Newton (kit-less) env-steps/s | MiB | Newton (Kit) probe env-steps/s | MiB |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 279 | 5,714 | 4,708 | 750 | 2,735 | 3,182 |
| 64 | 17,660 | 6,354 | 249,179 | 750 | 208,672 | 3,182 |
| 1,024 | 246,201 | 6,740 | 3,412,413 | 910 | 3,584,565 | 3,342 |
| 4,096 | 858,007 | 7,136 | 13,740,135 | 1,486 | 12,139,528 | 3,918 |

Render measures RGB only, one camera per env, including one physics step per
batch, 10 warm-up batches and 25 timed batches. RTX and Warp use different
shading, so these are pipeline rates, not a comparison at equal image quality.
PhysX/RTX and Newton/Warp timings are from the first measurement round,
before the final RTX photometric adjustment. The hybrid measurements use the
linear RTX setup. Other jobs shared GPU 0 during the hybrid run. The hybrid
is **not registered**: its in-process fused RTX path also produced black
frames in the grey-card lighting test and failed camera/segmentation checks.
Its timings show the throughput of the probe, not verified sensor output. A
separate hosted Kit renderer is the supported way to pair RTX with Newton.
None of the measurements include segmentation conversion. `images/s = batch fps × envs`.

| Envs | Resolution | PhysX / RTX fps | MiB | Newton / Warp fps | MiB | Newton / RTX probe fps | MiB |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 64×64 | 25.81 | 6,759 | 250.27 | 1,294 | 40.54 | 4,030 |
| 16 | 64×64 | 25.25 | 6,788 | 250.95 | 1,300 | 47.20 | 4,035 |
| 64 | 128×96 | 30.13 | 7,087 | 265.83 | 1,412 | 34.42 | 4,338 |
| 16 | 320×240 | 29.91 | 7,435 | 257.54 | 1,476 | 31.13 | 4,813 |
