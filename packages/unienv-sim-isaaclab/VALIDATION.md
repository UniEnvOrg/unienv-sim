# Isaac Lab 3 validation

**Experimental.** Both adapters build and run real GPU scenes, but neither
passes the entire World contract. Results below use RTX PRO 6000 Blackwell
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
        --report "build/isaaclab-verified-$backend.json"
    # Kit's fast shutdown can replace pytest's process status. Check the report.
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["counts"]); sys.exit(r["exit_code"])' \
        "build/isaaclab-verified-$backend.json"
    UNIENV_ISAAC_BACKEND="$backend" run_isaac "$backend" -m pytest "$pkg/tests" -q
    run_isaac "$backend" "$pkg/examples/validate.py" --backend "$backend" --benchmark
    run_isaac "$backend" "$pkg/examples/validate.py" --backend "$backend" --trace "build/$backend-trace.json"
done
```

### Conformance coverage

| Backend | Pass | Fail | Skip |
|---|---:|---:|---:|
| `isaaclab` | 19 | 4 | 15 |
| `isaaclab-newton` | 18 | 4 | 16 |

Both backends passed the three shared EEF tests (action contract, trajectory
tracking, optional L1 replay), split and fused projection tests, depth-tested
debug overlays, ranked lighting, sampled mass with masked rewrites, sampled
initial coordinates and the body-property tests. The package tests add split
and fused cameras mounted to moving bodies and collision isolation with
intentionally overlapping clones (Kit: 5 passed, 1 skipped; Warp: 6 passed).
Two subsequent targeted tests passed in both runtimes: teleporting a fixed
box moved its collision in just one clone, and a fixed-base arm's links and
root followed a masked write and retained the root pose after stepping.
These tests did not cover the static plane or welded multi-link paths.
RTX passed the grey-card and
spot cone tests after neutralizing Kit's implicit ambient light and authoring a
finite UsdLux emitter. Warp passed the distant-light grey-card test; it does not
advertise spot lights or textured domes. RTX's native annotator returns shading
normals; RTX does **not** advertise geometric camera-space normals. Warp's
geometric normals were checked on an angled box and with a rotated camera.

Known World failures in both flavours:

- `test_state_transfer_and_reload_stages` and `test_masked_seed_and_determinism`
  request two live Isaac worlds in the same process. Isaac Lab's
  `SimulationContext` and managers are process-wide. This does not establish
  a determinism guarantee; the adapter declares neither simulator seeding nor
  backend determinism.
- `test_planar_initial_coordinates` and the internal-free part of
  `test_floating_root_and_internal_coordinates`: no portable internal planar
  or free joints. Ordinary floating roots were tested, including Go2.

Skips are explicit capability gates: no tendons, loop closures, parked slots,
per-environment lights, native debug pass, or the sampled drive/COM/inertia/
material/velocity-limit paths beyond the declared overrides. The shared
extension-inventory test has no fixture for enumerated overrides; the EEF
suite exercises the override separately. Single-backend suite invocations
skip its drift tests; the procedure below runs an independent CPU anchor.

## Cold and warm launch

Cumulative seconds from process start, two clones at 64×48, with RGB, optical
axis depth, native segmentation and normals enabled in the **upstream** probe
(not the advertised plugin outputs). Warm reuses caches, not the same process.
Cold launch includes first-use compilation and is not a distribution of times.

| Native physics and renderer | Caches | Launch | Clone/reset | First three frames |
|---|---|---:|---:|---:|
| PhysX + Kit RTX | First launch | 229.61 | — | — |
| PhysX + Kit RTX | Warm | 9.98 | 16.13 | 16.73 |
| Newton + Warp, no Kit | Cold | 2.02 | 65.89 | 96.13 |
| Newton + Warp, no Kit | Warm | 1.93 | 5.66 | 6.94 |
| Newton + Kit RTX (not exposed) | Warm Kit, first hybrid run | 9.59 | 62.02 | 86.19 |

The first Kit run used the wrong post-launch import and did not yield a cold
reset or frames. A later warm run of the checked-in probe yielded
10.63 / 12.60 / 12.95 s for Kit and 1.78 / 5.68 / 7.74 s for Newton.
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
MuJoCo 4.x. Compare traces from separate processes instead of upgrading the
Isaac dependency or sharing a Python interpreter. The benchmark uses the
same seeded scene factory as conformance, identical initial conditions, a
sine position-target trace for the two-link arm (50 samples, 1 s) and a box drop
(30 samples, 0.6 s). Sample period 20 ms. Entries are RMS / max absolute;
root translation and twists use vector norm and quaternion differences are
shortest angles. Static floor and fixed arm root had zero drift.

| Signal | PhysX vs CPU MuJoCo 4.0.1 | Newton vs CPU MuJoCo 4.0.1 |
|---|---:|---:|
| Arm joint position, rad | 0.001030 / 0.002041 | 0.001341 / 0.002439 |
| Arm joint velocity, rad/s | 0.007544 / 0.016931 | 0.012548 / 0.026963 |
| Box translation, m | 0.001405 / 0.004977 | 0.0004107 / 0.001228 |
| Box rotation, rad | 2.090e-6 / 7.472e-6 | 2.694e-7 / 9.965e-7 |
| Box linear velocity, m/s | 0.04784 / 0.22002 | 0.01530 / 0.07888 |
| Box angular velocity, rad/s | 0.002589 / 0.002826 | 7.774e-6 / 2.710e-5 |

```sh
# Use a separate CPU anchor environment with the core + unienv-sim-mujoco installed.
micromamba run -n "$CPU_ANCHOR_ENV" python "$pkg/examples/validate.py" \
    --backend mujoco --trace build/mujoco-trace.json
for backend in isaaclab isaaclab-newton; do
    run_isaac "$backend" "$pkg/examples/validate.py" \
        --compare build/mujoco-trace.json "build/$backend-trace.json"
done
```

## Menagerie robots

MuJoCo Menagerie `526cc497b73413ecd990200b926be9357c6e6b26`; four clones,
`Asset.load` → USD export → build → 24 physics steps → reset rows 1 and 2.
Reset rows matched initial states (absolute tolerance 2e-5) and the other
rows were bitwise unchanged. No actuator policies or visual fidelity assertions
were used in this test.

| Model | Joints / links | PhysX | Newton |
|---|---:|---|---|
| Franka FR3 | 7 / 10 | Pass | Pass |
| Franka Panda, hand removed (upstream `panda_nohand.xml`) | 7 / 10 | Pass | Pass |
| Franka Panda with hand | — | Rejected: tendon coupling | Rejected: tendon coupling |
| Universal Robots UR5e | 6 / 8 | Pass | Pass |
| Universal Robots UR10e | 6 / 8 | Pass | Pass |
| Unitree Go2, floating root | 12 / 13 | Pass | Pass |

```sh
git clone https://github.com/google-deepmind/mujoco_menagerie.git build/menagerie
repo=$PWD/build/menagerie
git -C "$repo" checkout --detach 526cc497b73413ecd990200b926be9357c6e6b26
# The core importer with MuJoCo 3.12 sees bare mesh paths after parsing these
# MJCFs, not the original compiler meshdir. Add aliases in this test clone.
for model in franka_fr3 franka_emika_panda; do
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

| Envs | PhysX env-steps/s | PhysX MiB | Newton env-steps/s | Newton MiB |
|---:|---:|---:|---:|---:|
| 1 | 279 | 5,714 | 4,708 | 750 |
| 64 | 17,660 | 6,354 | 249,179 | 750 |
| 1,024 | 246,201 | 6,740 | 3,412,413 | 910 |
| 4,096 | 858,007 | 7,136 | 13,740,135 | 1,486 |

Render measures RGB only, one camera per env, including one physics step per
batch, 10 warm-up batches and 25 timed batches. RTX and Warp use different
shading, so these are pipeline rates, not a comparison at equal image quality.
The timings preceded the final RTX photometric adjustment and do not include
segmentation conversion. `images/s = batch fps × envs`.

| Envs | Resolution | RTX batch fps | RTX MiB | Warp batch fps | Warp MiB |
|---:|---:|---:|---:|---:|---:|
| 1 | 64×64 | 25.81 | 6,759 | 250.27 | 1,294 |
| 16 | 64×64 | 25.25 | 6,788 | 250.95 | 1,300 |
| 64 | 128×96 | 30.13 | 7,087 | 265.83 | 1,412 |
| 16 | 320×240 | 29.91 | 7,435 | 257.54 | 1,476 |
