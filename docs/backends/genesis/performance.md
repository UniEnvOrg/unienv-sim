# Genesis: startup and performance

Kernel caching, startup cost and measured throughput for the [Genesis backend](../genesis.md).

## Kernel cache and startup

The first build for a new kernel configuration can take minutes. Genesis's `Scene.build()` allocates the solver and resets it, executes a first simulation step to compile the solver kernels, then prepares the visualizer. Both the build/reset phase and the first step can trigger JIT work. This is separate from loading the asset and exporting or parsing its URDF.

- Preserve the **Quadrants** offline cache (`$XDG_CACHE_HOME/quadrants/qdcache`, normally `~/.cache/quadrants/qdcache`). For short-lived containers, mount a writable persistent directory and set `QD_OFFLINE_CACHE_FILE_PATH` **before** Genesis starts. `GS_CACHE_FILE_PATH` controls Genesis's asset caches, not this compiler cache.
- Let the warm-up process exit normally so Quadrants saves its compiled kernels. To warm a deployment, build, reset, and take a step in representative scenes using the same Genesis/Quadrants installation, GPU architecture, solver options, and batch regime. Include the actual renderer and controller if their first-call latency matters. Genesis does not expose a scene-independent compile-all operation. There is no implicit warm-up on plugin import.
- Prefer Genesis's default dynamic array mode (`GS_ENABLE_NDARRAY=1`). Exact scene dimensions are often runtime values, but solver options and native dispatch thresholds (notably one vs multiple CUDA environments) can still select different kernels. UniEnv Sim preserves per-env property and fixed-root writes instead of disabling them to match native defaults. Changing the UniEnv Sim world seed does not change the Quadrants compile seed.
- Keep different compiler configurations in separate cache directories if they evict one another. Genesis configures Quadrants 1.6.0 to cap its compiled-kernel cache at about 2 GiB. Operators who can accommodate an unbounded-by-size cache may set `QD_OFFLINE_CACHE_CLEANING_POLICY=version` (version cleanup only); the backend leaves the eviction policy unchanged.
- An interrupted process can leave `kernel_compilation_manager/qdcache.lock`, blocking subsequent disk cache use. Before it initializes Genesis, the backend recovers that empty lock if it is more than ten minutes old. It does not touch fresh locks or compiled files. Set `UNIENV_GENESIS_KEEP_KERNEL_CACHE_LOCKS=1` to opt out, for example on a slow or shared filesystem where an old lock could still be live.

- **Madrona** uses a separate CUDA binary cache (`$XDG_CACHE_HOME/unienv_sim/genesis-madrona`, normally `~/.cache/unienv_sim/genesis-madrona`). UniEnv Sim keys it by Madrona and CUDA versions, CUDA compute capability, and multiprocessor count. It does not read the upstream shared `~/.cache/madrona` binaries, which can abort the process if they were built for a different GPU. The first batch render build on each GPU configuration recompiles the Madrona kernels.

To measure kernel startup without clearing any shared cache, use `import_time.py` with the compiler-cache mode. Close other GPU workloads, and prepare the model's asset and export caches before running the pairs. Each native/UniEnv pair starts with a private empty compiler and driver cache and uses that same cache on its warm run, in a new process. JSON includes the timings of Genesis's build phases and Quadrants's disk-hit and compilation log counts.

```bash
CUDA_VISIBLE_DEVICES=0 python packages/unienv-sim/benchmarks/import_time.py model.xml \
    --genesis-kernel-pairs startup/logs --out startup/results.jsonl
```

### Historical startup benchmark: RTX 3080, Genesis 1.4.6

Seconds for `Scene.build()` plus first reset, excluding Python import,
asset/IR parsing and entity assembly. Genesis 1.4.6 / Quadrants 1.4.0,
`QD_RANDOM_SEED=0`, one CUDA env, no cameras or viewer. All runs were serial on
this GPU, one sample per mode, on a shared Xeon Gold 6154 host. These are historical 1.4.6 measurements, not startup estimates for the supported release. Menagerie
revision `526cc49`. Native means
Genesis's direct Menagerie MJCF path; UniEnv uses the canonical IR/URDF route
and its usual runtime options, not an identical compiled native scene.

| Menagerie asset | Native cold | Native warm | UniEnv cold | UniEnv warm | Warm disk hits native / UniEnv |
| --- | ---: | ---: | ---: | ---: | ---: |
| FR3 | 137.33 | 5.64 | 183.94 | 3.72 | 28 / 29 |
| Panda with hand | 94.72 | 4.01 | 103.43 | 3.97 | 29 / 30 |
| G1 | 85.97 | 4.82 | 97.18 | 4.52 | 28 / 29 |
| Apollo | 32.58 | 2.20 | 33.23 | 2.81 | 25 / 26 |

All cold runs missed the disk cache and compiled 25–30 kernels; all warm runs
hit the same number of kernels and compiled **zero**. Genesis's own "Compiling
simulation kernels" phase was 21.22–135.35 s cold versus 1.02–3.95 s warm;
reset/allocation inside the build can also launch kernels. A warm disk hit
avoids recompiling but not loading modules, allocating solver state, or
running the first step. On this sm_86 GPU, Genesis falls back to a host loop
for CUDA graph conditional nodes. Panda's pair was repeated after correcting
an editable-install path mismatch; the coherent rerun is shown. See the
[per-phase timing and cache counts](../data/genesis-startup-3080.json).

## Measurements

`packages/unienv-sim-genesis/examples/benchmark_fr3.py` loads the Menagerie FR3 through `Asset.load`, adds a box, checks a packed L0 / L1 state round trip and masked writes, and drives a 0.18 rad position target through `ActuatorTargetNode`. On an RTX PRO 6000 at 320×240 (Nyx at 2 samples per pixel), all nine configurations returned semantic segmentation labels and tracked the commanded joint to 0.00545 rad maximum error after 0.36 s.

| Renderer | Envs | Cached compile (s) | Reset incl. build and first frame (s) | Masked RGB (ms) | Process VRAM (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Raster | 1 | 3.13 | 9.38 | 4.3 | 2258 |
| Raster | 8 | 3.06 | 8.83 | 9.6 | 2276 |
| Raster | 64 | 3.05 | 9.48 | 61.8 | 2556 |
| Batch | 1 | 4.16 | 9.91 | 3.4 | 6864 |
| Batch | 8 | 4.50 | 10.35 | 3.7 | 6943 |
| Batch | 64 | 4.21 | 10.06 | 5.4 | 7475 |
| Nyx + raster | 1 | 3.84 | 10.08 | 3.4 | 2311 |
| Nyx + raster | 8 | 3.92 | 10.04 | 9.5 | 2350 |
| Nyx + raster | 64 | 3.75 | 10.10 | 59.4 | 2644 |

Masked camera passes at 320×240 (median ms):

| Pass | 1 env | 8 envs | 64 envs |
| --- | ---: | ---: | ---: |
| OpenGL (raster) RGB | 6.56 | 11.17 | 56.35 |
| Madrona (batch) RGB | 2.46 | 2.85 | 4.68 |
| OpenGL RGB + depth + segmentation | 10.49 | 29.45 | 219.95 |
| Madrona RGB + depth + segmentation | 2.97 | 4.46 | 5.27 |

`examples/benchmark_grippers.py` drives the same portable gripper assets with the same physical command ramp on Genesis and MuJoCo, without external contacts: the Panda fingers' mutual mismatch stayed below 11.6 µm with 16.0 µm RMS / 34.8 µm maximum drift between the backends; the Robotiq 2F-85 driver joints stayed within 0.325 mrad, with 2.43 mrad RMS / 9.17 mrad maximum drift.

For the FR3 table: VRAM is sampled per process after the rollout (physics, rendering and runtime; not peak or renderer-only). Masked RGB requests the even-numbered environments. Cold FR3 compiles took two to three minutes. Madrona's ray-tracing mode was not used: the installed wheel has no BVH kernel for this GPU, while its raster mode works.

```bash
CUDA_VISIBLE_DEVICES=0 python packages/unienv-sim-genesis/examples/benchmark_fr3.py --renderer nyx --envs 8
```

### Million-Gaussian Nyx benchmark

`examples/benchmark_splats.py` generates a deterministic binary 3DGS PLY with
1,000,000 Gaussians and renders one 320×240 camera at 2 samples/pixel, denoising
off. Timings cover all environments, including GPU synchronization (15 samples
after three warm-up frames); VRAM is per-process device memory after rendering,
not peak. Empty and cloud runs are separate processes on an RTX PRO 6000.

| Envs | Cloud frame median / p95 (ms) | Empty median (ms) | Process VRAM empty → cloud (MiB) |
| ---: | ---: | ---: | ---: |
| 1 | 3.63 / 4.59 | 5.76 | 1702 → 1886 |
| 8 | 16.83 / 17.20 | 5.29 | 1723 → 1907 |
| 64 | 96.41 / 103.01 | 22.81 | 1781 → 1965 |

The cloud added 184 MiB in each run; frame time grows with the number of views,
not by replicating the asset in every environment. Load was 24.01, 16.92 and
16.01 s for 1, 8 and 64 environments respectively (includes the scene build,
not file generation; timings are sensitive to cache state).

### Segmentation lookup cost

Median microseconds for **one** visual-to-link gather on an RTX PRO 6000 Blackwell Max-Q (CUDA event time). Each case
uses the renderer's warmed `int32` frame, 10 warm-ups and 60 samples in a
separate benchmark process. The measurement excludes native rendering, ID
packing/readback, transfers and lookup-table creation; it is not frame latency.

| Renderer | 1 env, 320×240 | 1 env, 640×480 | 64 envs, 320×240 | 64 envs, 640×480 |
| --- | ---: | ---: | ---: | ---: |
| `genesis.batch` | 38.0 | 40.3 | 41.6 | 96.6 |
| `genesis.raster` | 41.1 | 39.7 | 35.7 | 87.7 |

Nyx supplies no segmentation. Madrona uses Genesis's native palette when its
cameras select one level; a mixed-level batch shares one render and maps the
native geom hits directly to each camera's requested IDs.

To reproduce from the repository root (in the simulator environment):

```bash
CUDA_VISIBLE_DEVICES=0 MUJOCO_GL=egl python scripts/benchmark_segmentation.py genesis.batch
```


### Runtime edits and batch memory

No supported Genesis series has a public way to update batch lights after build or reach the live Madrona adapter. UniEnv Sim coalesces edits and rebuilds Madrona only when a batch frame is requested, using the same architecture-scoped kernel cache as the initial build. On an RTX 3080 with Genesis 1.4.6, five rebuilds took 1.17–1.69 s each and raised process VRAM from 5,359 to 5,835 MiB (about 96 MiB per rebuild; Torch's allocator stayed flat). With Genesis 1.5.1 on an RTX PRO 6000, the same five rebuilds took 1.84–2.40 s each and raised process VRAM from 6,700 to 7,180 MiB, again with no change in the Torch allocator. Reproduce with `packages/unienv-sim-genesis/examples/benchmark_madrona_rebuild.py`. UniEnv Sim warns once at eight successful rebuilds per renderer. Monitor process VRAM and restart the renderer host before it runs low.

A batch draw that needs to rebuild lighting raises `GraphicsUnavailable` if a Genesis EGL raster renderer is already live in the same process: Madrona teardown would invalidate that raster context (`EGL_BAD_CONTEXT`). Raster-only draws still work. Keep batch lighting static or use separate simulator host processes.

In a separate feasibility probe, re-calling the public gs-madrona adapter `init` on a live adapter with the same light count took 3.4–4.5 ms per edit, with no observed VRAM growth across eight edits. An existing raster context stayed usable in a mixed-renderer probe. Both probes reached the adapter through a private Genesis handle; UniEnv Sim does not use that path. A public Genesis light-update method or a public adapter handle would let the backend avoid teardown.

Nyx refreshes visual state after a portable pose write or reset, even without stepping. Fixed-count shared light edits use `NyxCameraSensor.set_light` without rebuilding its interop buffers. On our 64- and 1024-environment RGB benchmark, Nyx 0.2.1 cost about 11% more per capture than 0.1.12; both use one native draw for the batch.

Raster's OpenGL readback still draws the configured batch and decodes segmentation on the host. UniEnv Sim uploads only the requested rows for sparse camera outputs, but this does not reduce drawing or decode cost. Nyx particle reconstruction still runs on the CPU. See the [upstream limitation register](../support-matrix.md#genesis) for the interfaces that would remove these costs.

The default PBD and SPH hash tables are sized from per-row particle capacity and capped by the old 0.32 m grid. The resulting cell counts, cell size, slots per environment, and whether the grid was automatic or explicit are in the world build report under `genesis_hash_grids`. Hashing wraps across cells and native distance checks still determine physical neighbours. An explicit `options={"pbd": {"hash_grid_res": (...)}}` or equivalent `sph` option still takes precedence. The compiler, simulation state, and renderer allocate memory independently. On a shared GPU, size the scene and batch from **process** memory, not just `torch.cuda.max_memory_allocated()`: that counter does not include the engine's hash buffers, Madrona, or Nyx allocations.

For one 25-vertex PBD cloth per environment on an RTX 3080, comparing the old 0.32 m default with the capacity-sized grid (79,507 → 729 slots per environment):

| Environments | Step before → after (ms) | Peak host RSS before → after (MiB) | Sampled process VRAM before → after (MiB) |
| ---: | ---: | ---: | ---: |
| 64 | 1.70 → 0.32 | 1726 → 1794 | 591 → 559 |
| 256 | 7.95 → 0.33 | 1767 → 1771 | 719 → 559 |
| 1024 | 34.05 → 0.70 | 1727 → 1785 | 1201 → 593 |

Host peaks include interpreter and native imports. Device peaks were sampled using `nvidia-smi`; the two native 32-bit slot fields alone went from 636,056 to 5,832 bytes per environment, excluding fixed overhead and particle fields. No motion was observed in the zero-gravity rest probe with either grid. Reproduce with `packages/unienv-sim-genesis/examples/benchmark_cloth_grid.py` (run each batch size in a fresh process, with and without `--legacy-grid`). Contact-rich cloth is not asserted to be bitwise identical between grids; use the cloth conformance and calibration fixtures for physical checks.
