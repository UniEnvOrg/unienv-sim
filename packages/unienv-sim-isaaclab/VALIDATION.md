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
        --report "build/isaaclab-release-sensors-final-$backend.json"
    # Kit's fast shutdown can replace pytest's process status. Check the report.
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["counts"]); sys.exit(r["exit_code"])' \
        "build/isaaclab-release-sensors-final-$backend.json"
    UNIENV_ISAAC_BACKEND="$backend" run_isaac "$backend" -m pytest "$pkg/tests" -q
    run_isaac "$backend" "$pkg/examples/validate.py" --backend "$backend" --benchmark
    run_isaac "$backend" "$pkg/examples/validate.py" --backend "$backend" --trace "build/$backend-trace.json"
done
```

### Conformance coverage

| Backend | Shared pass | Shared fail | Shared skip | Plugin regressions |
|---|---:|---:|---:|---|
| `isaaclab` | 53 | 0 | 20 | 12 pass, 2 capability skips |
| `isaaclab-newton` | 54 | 0 | 19 | 14 pass |

Both builds pass ranked source and material selection, including verification
of the selected material on rendered pixels, as well as native gripper coupling.
Each backend passed an eight-test focused run with `--graphics-path` explicitly pinned to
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

The shared skips break down as follows:

| Count | Reason |
|---:|---|
| 1 each | Generic extension inventory has no fixture for the declared overrides. EEF and the declared sensor overrides have separate passing tests. |
| 4 each | Sampled joint and drive damping, friction, armature and gains; COM, inertia, control range and effort limits; collider friction; actuator velocity limits. Only `link.mass` and `joint.default_position` are declared sampled paths and both are tested. |
| 1 each | No per-environment lighting edits. Shared runtime edits and rejected partial masks are tested. |
| 2 each | No native debug pass (the portable RGB/depth overlay is tested). |
| 1 each | No Gaussian splats. |
| 1 each | Cross-renderer IDs require a second renderer in the same suite invocation. The separate check passed for both backends against `reference-camera`. |
| 1 each | No internal floating joints; free entity roots are supported. |
| 2 Kit | No portable geometric normals (upstream supplies shading normals), and no internal planar joint under reduced-coordinate PhysX. |
| 2 Warp | No native spot light or textured dome. |
| 7 Kit / 6 Warp | No portable native or derived force/torque, joint torque, or tactile; additionally no portable native range on Kit (its raw ray caster takes a single static USD mesh target). |

RTX and Warp agreed on all tested interior pixels (8,703 entity, link and
visual pixels, and 8,754 class pixels, excluding a one-pixel edge margin).
Lifecycle tests use consecutive worlds for the declared singleton and check
masked seeding of the core sampler; they do not claim native reproducibility.

Both sensor suites pass native and derived IMU, derived range and native IMU
scene replay; Warp also passes the portable native range check. The package
regressions check native wrench and ray-caster objects on both stacks, and
Newton's rays follow a single environment's collider teleport before a step.
Native IMU max specific-force errors were 1.49e-6 (Kit) and 5.19e-6 m/s²
(Newton); max angular-velocity errors were 8.76e-4 and 1.31e-6 rad/s.
The range scene had a max finite distance error of 1.20e-7 m for the derived
implementation on both backends and for native Newton.
The main core's scene composition, materials and hosted-assets/RPC regressions
ran separately under MuJoCo: 27 passed, one optional-backend skip. `MUJOCO_GL=egl`
and `PYOPENGL_PLATFORM=egl` were set before importing CPU MuJoCo for those tests.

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
| 1 | 212 | 5,490 | 4,198 | 750 | 2,735 | 3,182 |
| 64 | 11,516 | 6,194 | 259,903 | 750 | 208,672 | 3,182 |
| 1,024 | 216,981 | 6,324 | 3,412,541 | 910 | 3,584,565 | 3,342 |
| 4,096 | 859,300 | 6,720 | 12,257,787 | 1,486 | 12,139,528 | 3,918 |

Render measures RGB only, one camera per env, including one physics step per
batch, 10 warm-up batches and 25 timed batches. RTX and Warp use different
shading, so these are pipeline rates, not a comparison at equal image quality.
The two registered backends were remeasured with the final linear RTX setup.
The conformance run shared GPU 0 during these timings; they are useful for
ordering and scale, not isolated peak rates. The hybrid timings are from a
separate shared-GPU probe with the same linear RTX setup. The hybrid
is **not registered**: its in-process fused RTX path also produced black
frames in the grey-card lighting test and failed camera/segmentation checks.
Its timings show the throughput of the probe, not verified sensor output. A
separate hosted Kit renderer is the supported way to pair RTX with Newton.
None of the measurements include segmentation conversion. `images/s = batch fps × envs`.

| Envs | Resolution | PhysX / RTX fps | MiB | Newton / Warp fps | MiB | Newton / RTX probe fps | MiB |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 64×64 | 21.40 | 6,328 | 244.62 | 1,294 | 40.54 | 4,030 |
| 16 | 64×64 | 14.90 | 6,320 | 244.51 | 1,300 | 47.20 | 4,035 |
| 64 | 128×96 | 15.15 | 6,630 | 197.88 | 1,412 | 34.42 | 4,338 |
| 16 | 320×240 | 33.53 | 6,887 | 268.89 | 1,476 | 31.13 | 4,813 |
