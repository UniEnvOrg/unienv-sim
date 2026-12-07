# MuJoCo parity validation

The [machine-readable report](../../docs/backends/reports/mujoco.json) records the
conformance cases, graphics paths and result for each capability. Use the package
suite for batch-engine, model, asset and renderer regressions.

**Latest run:** 113 passed, 17 skipped; package tests: 31 passed, including
local and hosted native option checks. EGL selected
RTX 3080 with `CUDA_VISIBLE_DEVICES=1`. Vulkan passed on the default NVIDIA device and on Mesa lavapipe; the separate
two-live-world GPU probe explicitly selected the RTX 3080.

```sh
python -m pytest -p unienv_sim_conformance --pyargs unienv_sim.conformance \
  --backend mujoco --report /tmp/mujoco.json
python -m pytest packages/unienv-sim-mujoco/tests
```

- Physics: persistent batched `MjData` with row-local fields expanded as needed;
  same-topology masked reload; exact same-live-model checkpoints tested against
  a filtered actuator, multiple branch steps and a masked restore after edits
  to mass and inertia. Sleeping, plugin memory and untracked native model edits
  are not checkpointed.
- Portable controls: separate position, velocity and generalized-effort
  targets, including saturated drives and more than one drive on a joint.
  Fixed tendons and point/weld loop closures have independent kit probes.
- Render: compiled EGL and Vulkan projection, near/far clipping, masked material
  RGBA edits, shadowed/unshadowed cards, HDR reduction and per-row light capacity.
  Filament texture tests vary one layer at a time: base color, normal, packed
  metallic/roughness, occlusion and emission. Geometric normals are reconstructed
  from depth, not taken from appearance shaders. OSMesa uses the public MuJoCo context, requires libOSMesa, and passed projection and multi-viewport rebuild checks with Mesa 25.1.7 in a fresh process.
- Rod, cloth and volume state/attachment tests cover point flexes. Only cloth
  self-collision is claimed. The split proxy path does not make physics state
  native to the renderer.

See [README.md](README.md) for historical throughput and asset corpus results.

## Batch performance regression check

Menagerie FR3 plus small box with `mass=Uniform(.2, .5)`, host RSS measured in
fresh processes. Reference: `eb2e9e6`; peak is `/usr/bin/time -v`, while build
increment subtracts the post-import, pre-build RSS. No GPU memory is used by
these physics-only runs.

| Environments | Build RSS increment before → after | Peak host RSS before → after | Initial build before → after |
| ---: | ---: | ---: | ---: |
| 64 | 3.61 → 0.41 GB | 4.44 → 1.23 GB | 3.37 → 0.73 s |
| 256 | 13.33 → 0.54 GB | 14.14 → 1.36 GB | 11.81 → 0.58 s |
| 1024 | not rerun → 1.09 GB | not rerun → 1.90 GB | not rerun → 0.51 s |

The incremental cost between 64 and 256 rows is **50.59 → 0.70 MB/env**;
256–1024 rows on the new path cost **0.71 MB/env**. The old 1024-row trial
would exceed the current 24 GB budget. At 1024 rows, the audit's earlier
reset timing was 1.235 s; the expanded-field path took 26.4 ms. The same
probe's canonical joint-position write took 25.6 → 2.28 ms. At 4096 rows the
completed pre-budget-change probes measured 10.53 → 0.83 ms for uncached
canonical state and 50.5 → 6.87 ms for the canonical joint-position write.

`native_snapshot(row)` keeps batching; legacy mutable `native` access warns
before switching to per-row stepping. Both preserve row-local overrides.
Classic GL retains the EGL context across full rebuilds and shares one scene
and framebuffer across camera sizes on EGL. It still recreates the model's
GPU mesh/texture resources after a rebuild. Filament alternates two live
worlds using separate engine leases; EGL/Filament behavior is validated
separately from the CPU memory measurements.

On RTX 3080 at 320×240, two warm full reload + render timings on the same
FR3 scene improved from 502/695 to 389/312 ms. The steady RGB-only frame was
1.13 → 1.55 ms in the initial probe. The follow-up holds the EGL context
for the entire render call, removing the per-frame rebind (20.83 ms for 16
RGB rows on RTX 3080). The Python input path for a 256×6×256 RGB skybox
fell from 63.3 to 1.58 ms using the public bytes setter. The 640×480 CPU normals stencil
(synthetic sloped depth with a segmentation boundary) took 74.8 → 17.6 ms.

The default worker count (4 → 8 at 64 rows, 16 → 64 at 1024) measured
0.300 → 0.184 ms and 1.020 → 0.975 ms respectively for FR3 stepping. Legacy
mutable `native` mode continues to have Python per-row costs; it is opt-in
via the warned accessor, not the route for bulk throughput.

Review follow-up: switching 16 FR3 environments with one edited row to legacy
`native` added about 13 MiB RSS rather than the reviewed 727 MiB. Identical
expanded rows share an effective model and masked edits copy on write. The
legacy Python pool remains capped at one worker per 16 rows (up to 16); the
64-row arm compatibility probe measured 0.65 ms/step, versus 1.91 ms with
the raised native Batch thread count also applied to the Python pool.
