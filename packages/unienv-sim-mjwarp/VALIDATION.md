# MuJoCo Warp validation

## Current parity evidence (MuJoCo Warp 4.0.1, RTX 3080)

See the [machine-readable report](../../docs/backends/reports/mjwarp.json) for the
current kit and skip reasons. The benchmark and corpus snapshots below retain
historical measurements from the RTX PRO 6000. The parity kit now includes
live-model checkpoint branching with activations, warm starts and one-row mass
restore; masked same-topology reload; all L1 actuator kinds and all 15 declared
override paths; flex labels and masked BVH refits in fused and split rendering;
and depth-derived camera normals. Core hosted tests exercise fused and split
`raytrace`. Use `CUDA_VISIBLE_DEVICES=1` on the validation host.

**Latest run:** 109 passed, 18 skipped; package tests: 23 passed, including
effective options read from the translated Warp model.

## Historical benchmark setup

Verified on GPU 0, an RTX PRO 6000 Blackwell Max-Q Workstation Edition (95 GiB
listed by Warp), NVIDIA driver 595.99.02, Python 3.12.16, PyTorch 2.14.1+cu130,
NumPy 2.3.5, UniEnv 0.0.1b16, MuJoCo / MuJoCo Warp 4.0.1, and Warp 1.19.0.

## Initial conformance and regression checks

- MJWarp conformance: **21 passed, 2 skipped**, including the two report-only
  CPU drift cases. The shared suite skips native debug rendering (MJWarp uses
  the tested depth-aware overlay) and a grouped probe without shared splat and
  native observation fixtures. The plugin tests exercise those features directly.
- MJWarp-specific tests: **11 passed**, including alternate CUDA streams, native
  zero-copy views and captured reset, per-row mass/inertia with different measured
  accelerations, friction/restitution, native observation parity, masked parking,
  CPU↔CUDA transfer and split rendering, RGB/RGBA textures, skybox, splats and clipping.
- CPU MuJoCo conformance after shared extraction: **21 passed, 2 skipped**.
  Core and CPU backend package tests: **75 passed, 1 skipped, 10 deselected**.
- Built all three wheels (`unienv-sim`, `unienv-sim-mujoco`, `unienv-sim-mjwarp`).

## Drift from CPU MuJoCo

CPU and GPU both use a 2 ms physics step and a 20 ms control interval. Initial
L1 state and actuator targets are identical. RMS and maximum absolute error over
the compared ticks are below; fixed bases and the floor match exactly.

| Scene | Signal | RMS | Max abs. |
|---|---|---:|---:|
| two_link_arm (50 ticks) | Joint angle (rad) | 3.46e-08 | 1.49e-07 |
| two_link_arm (50 ticks) | Joint velocity (rad/s) | 4.7e-07 | 1.85e-06 |
| box_drop (30 ticks) | Translation (m) | 1.92e-07 | 2.29e-07 |
| box_drop (30 ticks) | Rotation (rad) | 3.35e-07 | 1.14e-06 |
| box_drop (30 ticks) | Linear velocity (m/s) | 1.13e-06 | 3.60e-06 |
| box_drop (30 ticks) | Angular velocity (rad/s) | 1.86e-05 | 7.66e-05 |

The current kit uses a portable box for the floor and clears the fixtures'
MuJoCo-specific contact defaults. The largest absolute velocity error occurs
during contact in the box drop; the corresponding pose errors stay below
0.23 µm and 1.2 µrad. These results do not establish bitwise determinism
or long-horizon parity for contact-rich tasks.

## Real assets

Menagerie revision `526cc497b73413ecd990200b926be9357c6e6b26`. All **17/17** cases
passed `Asset.load`, world build and capture, masked reset, and finite state after
10 physics steps on two CUDA worlds. Cases:

- Arms: FR3, Panda, iiwa 14, UR5e.
- Quadrupeds and mobile manipulation: Go2, ANYmal C, Barkour v0, Spot, Spot Arm.
- Hands/grippers: Shadow Hand, Robotiq 2F-85, Allegro.
- Other robots: Crazyflie 2, Skydio X2, Robot Soccer Kit.
- Objects: the authored Panda manipulation box (isolated from `mjx_single_cube.xml`)
  and the RealSense D435i mesh as a fixed scene object.

This measures loading, reset and stepping, not canonical flight-control
transmissions, grasp task success, or usability of every Menagerie scene.

## Performance

Menagerie **Franka FR3**, with a rigid box and floor. Single GPU, fresh process per
row, cached kernels except where noted. Build runs from world construction through
both reload stages, initial state write and device synchronization (excludes
`Asset.load`). Capture is the CPU time spent constructing step, pose refresh,
and reset graphs; on a fresh cache this includes JIT compilation. Rates are
end-to-end wall time after 20 warm-up calls with GPU synchronization before and
after timing. `batch steps/s` counts `world.step()` calls at `dt = 0.002 s`;
`env-steps/s` multiplies this by the batch size. No observations or actions are
read/written in the timed physics loop. VRAM is process-resident MiB reported by
`nvidia-smi`, including CUDA/allocator overhead (552 MiB before creating the world),
not peak live allocation. The workstation is shared; the numbers are observations,
not latency guarantees.

| Envs | Batch steps/s | Env-steps/s | Build s | Capture s | Process VRAM MiB |
|---:|---:|---:|---:|---:|---:|
| 1 | 3,487 | 3,487 | 4.12 | 0.96 | 750 |
| 64 | 2,943 | 188,367 | 4.07 | 1.17 | 750 |
| 1,024 | 2,597 | 2,659,370 | 4.08 | 1.12 | 1,134 |
| 4,096 | 2,130 | 8,726,210 | 4.30 | 0.99 | 2,384 |

An empty Warp cache at 1 env took **84.22 s** to build, of which
**81.09 s** was graph capture/JIT. Cached builds above reuse
compiled kernels but still construct a new graph for each world instance.

Rendering times one fixed camera with **RGB, depth, and segmentation together**
including BVH refit, batched tracing, and device-side output packing. First call
includes allocations, BVH build, graph capture, and JIT on a cache miss. There
is no host readback. The first row compiled a new rendering specialization;
subsequent rows reused it.

| Envs | Resolution | Batch renders/s | Frames/s | First render s | Process VRAM MiB |
|---:|:---|---:|---:|---:|---:|
| 1 | 320×240 | 52.5 | 52 | 5.68 | 752 |
| 64 | 160×120 | 81.4 | 5,210 | 0.27 | 824 |
| 64 | 320×240 | 79.1 | 5,060 | 0.39 | 928 |
| 64 | 640×480 | 60.2 | 3,854 | 0.27 | 1,492 |
| 1,024 | 128×96 | 60.3 | 61,769 | 0.30 | 1,240 |

## Reproduce

From the repository root, with the CUDA extra installed on the host and the
backend entry points installed in the environment:

```bash
export CUDA_VISIBLE_DEVICES=0
export PYTHONPATH="$PWD/packages/unienv-sim/src:$PWD/packages/unienv-sim-mujoco/src:$PWD/packages/unienv-sim-mjwarp/src"
micromamba run -n unienv-sim python -m pytest -p unienv_sim_conformance --pyargs unienv_sim.conformance \
  --backend mjwarp --drift-anchor mujoco --report conformance-mjwarp.json
micromamba run -n unienv-sim python -m pytest packages/unienv-sim-mjwarp/tests

VALIDATE=packages/unienv-sim-mjwarp/tools/validate.py
micromamba run -n unienv-sim python "$VALIDATE" /path/to/mujoco_menagerie \
  --corpus --report corpus-mjwarp.json
for n in 1 64 1024 4096; do
  micromamba run -n unienv-sim python "$VALIDATE" /path/to/mujoco_menagerie \
    --envs "$n" --iterations 2000 --report "physics-$n.json"
done
micromamba run -n unienv-sim python "$VALIDATE" /path/to/mujoco_menagerie \
  --envs 64 --resolution 320 240 --iterations 100 --report render-64-320.json
```

Use a new directory for `WARP_CACHE_PATH` to reproduce the cold measurement.
Set `UNIENV_SIM_DISABLE` only if another installed development plugin is
incompatible with this checkout's core.

## Revalidation after merging main `34e6316`

The MuJoCo-family MjSpec assembly now lives in `unienv_sim_mujoco._scene`,
using the unchanged native `Part` and address-map implementation in
`unienv_sim_mujoco.model`. `unienv-sim-mjwarp` depends on `unienv-sim-mujoco`;
neither simulator is imported during plugin discovery. The newer CPU
native batch, collision-free parking, copy-on-write model properties, and
EGL/Vulkan rendering paths are preserved. MJWarp has one render variant,
so its backend and effective `raytrace` capability tables are identical.

### Upstream limits checked on MuJoCo Warp 4.0.1

- **Splat segmentation:** the native renderer composites splats and supplies
  opacity-cutoff depth, but its segmentation buffer records the rigid geom
  hit and no contributing splat or asset ID. A scene with Gaussian splats
  therefore rejects `seg_*` requests with a camera-specific diagnostic rather
  than returning misleading rigid IDs. RGB/depth in splat scenes and rigid
  segmentation in ordinary scenes continue to work.
- **Native heterogeneous slots / structural reload:** a live `put_model` probe
  accepted per-world `geom_rgba` and `body_mass`, but rejected batching
  `geom_contype`, `geom_conaffinity`, `body_contype`, `body_conaffinity`,
  `geom_type` and `body_parentid`. Alpha affects ray visibility, not contact.
  Rigid geometry types, body topology and collision filters are shared by
  the whole native batch. Replacing a subset's native asset topology would
  require separate native batches and graph/address remapping, not a masked
  `reset_data` call. Same-topology masked reload is supported; replacing a
  compiled reload-mode choice is batch-wide. Park leaves residual contact risk.

### CPU throughput spot check

Ran the CPU package's `benchmarks/batch_and_render.py --physics-only
--sample-seconds 1` with the same supplied Menagerie FR3 before and after the
refactor, with three timed samples per mode (median reported). The baseline
uses files from `34e6316` with the same environment and binaries. The composed
FR3 MjSpec XML matched byte-for-byte, and the step implementation is unchanged.

| Envs | Workers | Main: env-steps/s | Merged: env-steps/s |
|---:|---:|---:|---:|
| 1 | 1 | 70,882 | 69,985 |
| 16 | 1 | 88,906 | 91,371 |
| 256 | 16 | 938,085 | 918,151 |
| 1,024 | 16 | 759,137 | 787,926 |

At 256 envs the merged build is 2.1% below the same-session baseline and 4.6%
below the earlier README figure (962,294 env-steps/s); step plus state read
rose from 958 to 1,039 batch steps/s. This spot check found no material loss of
native batch throughput; the figures are not evidence of precise equivalence
on a shared host.

### Post-merge commands

The CUDA run used GPU 0, the `unienv-sim` environment, and source paths for
all four packages (including the merged Genesis backend, not another
worktree's editable checkout). Clean wheels for core and both MuJoCo plugins
were built from a tracked source snapshot and inspected for package ownership
and dependency metadata.

```bash
export CUDA_VISIBLE_DEVICES=0 MUJOCO_GL=egl
export PYTHONPATH="$PWD/packages/unienv-sim/src:$PWD/packages/unienv-sim-mujoco/src:$PWD/packages/unienv-sim-genesis/src:$PWD/packages/unienv-sim-mjwarp/src"
micromamba run -n unienv-sim python -m pytest \
  packages/unienv-sim/tests packages/unienv-sim-mujoco/tests packages/unienv-sim-mjwarp/tests
micromamba run -n unienv-sim python -m pytest -p unienv_sim_conformance --pyargs unienv_sim.conformance \
  --backend mujoco --report conformance-mujoco.json
micromamba run -n unienv-sim python -m pytest -p unienv_sim_conformance --pyargs unienv_sim.conformance \
  --backend mjwarp --drift-anchor mujoco --report conformance-mjwarp.json
micromamba run -n unienv-sim python -m pytest -p unienv_sim_conformance --pyargs unienv_sim.conformance \
  --backend genesis --report conformance-genesis.json
```

### Post-merge results

| Check | Passed | Skipped | Deselected |
|:---|---:|---:|---:|
| Core, MuJoCo and MJWarp unit tests | 129 | 0 | 10 |
| MuJoCo conformance | 23 | 2 | 0 |
| MJWarp conformance (including two CPU drift cases) | 21 | 4 | 0 |
| Genesis 1.4.6 conformance | 19 | 6 | 0 |

Genesis emitted 12 warnings about ignored backend-specific contact settings;
no Genesis source was changed. The MJWarp/MuJoCo drift metrics were unchanged
from the initial table: the largest pose errors were 1.78×10⁻⁷ m and
9.36×10⁻⁷ rad on the box drop. This round rechecked CPU throughput rather than
repeating the initial full CUDA benchmark matrix.

## Ray-context reuse

On RTX 3080 (8 rows, static RGB/depth/visual-label scene), repeated renders
were bitwise identical and took 0.29 ms versus 2.22 ms on the reference
revision. Cycling five mask sizes took 0.49 ms versus 47.36 ms; power-of-two capacities
reuse four contexts rather than evicting on every call. Rows are still packed
in environment order; tests compare each masked image to the appropriate full
image rows and verify that physics steps invalidate cached transforms.

Physics-only GPU memory (RTX 3080, toy arm, NVML process peak) was unchanged:
360/392/488 MiB at 64/256/1024 environments, about 140 kB per additional row
across that range. Peak host RSS was 1.66–1.69 GB both before and after; fixed
imports/native load dominate that footprint. Ray context changes do not alter
simulator allocator defaults or physics-only buffer capacities.

For a 32-row render workload cycling five masks, sampled process GPU peak
was 318 → 306 MiB and host peak was 1.67 → 1.64 GB. The Torch allocator's
peak live bytes were essentially unchanged (2.58 MB); Warp owns most of the
render context allocation.
