# Genesis Phase 5 measurements

Genesis 1.4.6, Quadrants 1.4.0, CPU reference traces unless stated otherwise.
These are fixed laboratory fixtures, not claims of cross-solver equivalence.
The linked JSON files include all 24 samples per trace
(0.05–1.20 s), fitted parameters, residuals and hardware timing data.

## Calibration

| Fixture | Measured result at 1.20 s | Trace |
| --- | --- | --- |
| Compression, tetrahedral FEM | −3.26 mm thickness change (the fixture reports positive compression) | [Volume compression](data/genesis-deformables/volume_compression.json) |
| Bounce, tetrahedral FEM | Centre height 129.90 mm; vertical extent 140.49 mm | [Volume bounce](data/genesis-deformables/volume_bounce.json) |
| Dam break, SPH at fixture's 9 mm radius | −2.54 mm front displacement; particles are too sparse to form a representative liquid column | [As-authored dam break](data/genesis-deformables/dam_break.json) |
| Dam break, same points at 30 mm radius | SPH +0.820 m; PBD +0.796 m; MPM +1.514 m | [SPH](data/genesis-deformables/dam-break-dense-sph.json), [PBD](data/genesis-deformables/dam-break-dense-pbd.json), [MPM](data/genesis-deformables/dam-break-dense-mpm.json) |
| Angle of repose, MPM Sand | 0.054 rad (3.1°) | [Granular trace](data/genesis-deformables/angle_of_repose.json) |

The 30 mm sweeps deliberately change the material input; they do not replace
the canonical fixture or validate its parameters. MPM in the shared fixtures
used a 1.67 ms substep, above the native 0.83 ms advisory at 24 cells/m; the
MPM traces are smoke results, not converged references. With a 20 mm radius and three internal substeps (0.56 ms), the granular
fixture settles at 0.062 rad (3.6°); the [refined trace](data/genesis-deformables/granular-refined.json)
still does not establish a material angle of repose. Other backends do not
declare particle simulation, so there is no cross-backend particle fit yet.

Relative RMSE from the shared fitting framework (lower is better):

| Candidate → reference | First case, baseline → fitted | Second case, baseline → fitted | Parameters |
| --- | ---: | ---: | --- |
| Genesis PBD → MuJoCo (cloth) | Sag: 28.50% → 28.49% | Drape: 26.60% → 26.39% | [Compliance](data/genesis-deformables/fit-genesis.json) |
| MuJoCo CPU → Genesis FEM (volume) | Compression: 133.19% → 119.20% | Bounce: 33.11% → 31.60% | [Young's modulus, damping](data/genesis-deformables/fit-mujoco.json) |
| MJWarp → Genesis FEM (volume) | Compression: 119.90% → 113.69% | Bounce: 35.21% → 35.47% | [Young's modulus, damping](data/genesis-deformables/fit-mjwarp.json) |

The fits are opt-in results, not backend defaults. FEM contact differs enough
that adjusting stiffness and damping alone does not closely match compression.
The joint MJWarp fit slightly worsens bounce while improving compression.

To reproduce, call `unienv_sim.conformance.deformable_cases.trace` with each
`material_for(case)` (use `device="cpu"` for the reference). For example:

```bash
CUDA_VISIBLE_DEVICES='' micromamba run -n unienv-sim python scripts/calibrate_deformables.py \
  mujoco volume_compression volume_bounce --reference genesis \
  --parameter young=20000,10000,70000 --parameter damping=.003,.0005,.05 \
  --evaluations 10 --report /tmp/volume-fit.json
```

## Batched throughput

RTX 3080; zero gravity, no rigid bodies, renderer or CPU copies. Times are
medians of three synchronized runs, 150 steps for cloth and 75 for each other
fixture. Each cell is **step / step plus fresh canonical state**, in ms.

| Fixture | 1 env | 64 envs | 1024 envs |
| --- | ---: | ---: | ---: |
| [PBD cloth (25 vertices)](data/genesis-deformables/perf.json) | 0.322 / 1.143 | 1.350 / 2.347 | 33.636 / 35.037 |
| [FEM volume (8 vertices)](data/genesis-deformables/perf-volume.json) | 0.272 / 0.462 | 0.279 / 0.570 | 0.270 / 0.461 |
| [SPH liquid (64 slots)](data/genesis-deformables/perf-liquid.json) | 0.234 / 1.453 | 0.232 / 1.614 | 0.590 / 1.648 |
| [MPM sand (64 slots, 11³ grid)](data/genesis-deformables/perf-granular.json) | 0.383 / 1.558 | 0.389 / 1.657 | 0.391 / 1.687 |

These tiny free-motion scenes measure batching overhead, not throughput for
contact-rich cloth, fluids, or a large MPM domain.

```bash
micromamba run -n unienv-sim python scripts/benchmark_deformables.py \
  --backend genesis --fixture cloth --batch 1 64 1024 --steps 150 --repetitions 3 \
  --report /tmp/genesis-soft-perf.json
```
