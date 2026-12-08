# Genesis deformable measurements

Genesis 1.4.6, Quadrants 1.4.0, CPU reference traces unless stated otherwise.
These are fixed laboratory fixtures, not claims of cross-solver equivalence.
Volume v2 uses the same canonical tetrahedra and 0.5 ms solver step on
Genesis FEM, MuJoCo 4.0.1 CPU and MJWarp 4.0.1 CUDA (RTX PRO 6000). Each
observable is scored by RMSE divided by the RMS of its reference trace.

## Rod cantilever against MuJoCo

The portable fixture has a 0.24 m centreline, seven keypoints, a 9 mm
radius and the first two keys clamped (0.20 m free). Genesis tetrahedralizes
an area-preserving square sweep; MuJoCo uses one-dimensional flex. Genesis
reports barycentric section centres. A 160° centreline write rotates the
sections and passes a signed-volume check on every tetrahedron.

**Static.** CPU, `nu=0.25`, damping 0.05, gravity only; drops in mm.
The small-deflection comparison uses the sweep's square-section second
moment, `I = (sqrt(pi) r)^4 / 12`. The stiffer case is the better analytic
comparison because its deflection is small relative to the free length.

| Nominal E | Euler–Bernoulli | MuJoCo | Genesis, unfitted | Genesis `E = 0.12 × nominal` | Genesis `E = 0.075 × nominal` |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 MPa | 83.27 | 100.99 | 9.96 | 74.77 | 105.66 |
| 10 MPa | 8.33 | 13.14 | 1.01 | 8.39 | 13.38 |

For this fixture, unfitted Genesis is **8.3–8.4× too stiff** relative to the
analytic beam. The independent sweep across seven geometries measured
**3.8×–22.8×**, changing with slenderness and keypoint count. On this one
fixture, fitting `E × 0.075` to MuJoCo leaves **4.62%** and **1.86%**
static tip-drop error at the two moduli; it is not derived from the section
geometry or a general material conversion. The factor tuned to the analytic high-E point is instead
about **0.12**. Use an explicit `material.overrides["genesis"]["E"]` when
calibrating this quasi-static fixture; do not apply either factor globally.
The 10 MPa static CLI fit gives **763815 Pa** (factor 0.07638), reducing
relative RMSE from **92.35%** to **0.00294%** on its own plateau. It reached
the evaluation cap; this number is an in-sample residual, not validation.

**Dynamic.** At 24 times over 0.05–1.20 s, nominal `E=20000` Pa gives
**70.16%** tip-displacement RMSE relative to the RMS of the MuJoCo trace.
Fitting `E` gives **16831.19 Pa** and **68.02%** RMSE (33 evaluations).
This fit and the static correction do not transfer across regimes; neither
is applied automatically. A separate 0.20 s conformance check verifies visible
bending and limited axial stretch. Raw reports: [static](../backends/data/genesis-rod-static.json)
and [dynamic](../backends/data/genesis-rod-dynamic.json).

**Genesis 1.5.0 recheck, CPU.** On the same static fixture the nominal 10 MPa
run has **92.37%** relative RMSE (1.002 mm mean tip drop; MuJoCo: 13.140 mm).
Using 763815 Pa, the static fit from 1.4.6 unchanged, gives **0.43%**
(13.085 mm). On the separate dynamic fixture, the nominal 20000 Pa run gives
**69.99%** relative RMSE; the unchanged 1.4.6 dynamic fit of 16831.19 Pa gives
**67.84%**. These are fixture-specific comparisons, not new fits or defaults.
The rod remains approximated.

```sh
python scripts/calibrate_deformables.py genesis rod_cantilever --reference mujoco \
  --device cpu --reference-device cpu --parameter E=20000,1000,200000 \
  --evaluations 16 --report /tmp/genesis-rod-dynamic.json
python scripts/calibrate_deformables.py genesis rod_cantilever_static --reference mujoco \
  --device cpu --reference-device cpu --parameter E=10000000,500000,10000000 \
  --evaluations 7 --report /tmp/genesis-rod-static.json
```

## Volume calibration v2

### Compression: a single load is not a constitutive fit

The original fixture dropped an unconstrained six-DOF platen and treated the
specimen's vertical peak-to-peak extent as thickness. At 0.5 ms, during
0.55–0.75 s the Genesis platen averaged 14.6° of tilt and 96.5 mm of lateral
motion (MuJoCo: 0.55°, 0.64 mm). Its reported extent was 122.51 mm even though
its mean end-face spacing contracted from 120 to 108.23 mm. Halving the timestep
did not remove the discrepancy. The old 113–133% errors are not a useful measure
of uniaxial elasticity.

The new platen moves only along a vertical slide, loads by its weight, and is
damped at the guide. We now measure the mean spacing between the authored end
faces over 0.90–1.20 s, rather than the most extreme vertices. An elastic
no-contact probe at 0.1% prescribed strain agrees to 0.35% in nodal force norm
(hydrostatic 0.79649 vs 0.79921 N, deviatoric 0.23181 vs 0.23181 N, axial
0.34772 vs 0.34766 N). The hydrostatic difference grows to 3.44% at 1% strain
and 18.0% at 5%; matching linearized moduli isn't a match of finite-strain laws.

Genesis's legacy FEM/rigid coupler applies an SDF-based correction to closing
vertex velocities with a 2 mm exponential influence length and a reaction on
the platen. MuJoCo places a collision shell around the flex and solves a
compliant normal contact constraint (`solref` / `solimp`, mixed with the rigid
geom). A bulk stiffness change cannot remove the force-dependent discrepancy
at both contact interfaces. This is also why assigning a flex contact
coefficient is separate from setting Young's modulus or Rayleigh damping.

| Platen (kg) | Genesis mean compression | MuJoCo error: authored → fit | MJWarp error: authored → transferred fit |
| --- | ---: | ---: | ---: |
| 0.25 (held out) | 5.03 mm | 27.46% → 38.86% | 27.07% → 39.40% |
| 0.75 (fit) | 9.04 mm | 47.49% → 0.23% | 47.21% → 0.44% |
| 1.50 (held out) | 15.09 mm | 57.80% → 20.19% | 57.62% → 19.97% |

Only Young's modulus (20 kPa → 10.28 kPa) was fitted to the nominal load.
[MuJoCo traces](data/genesis-deformables/compression-mujoco-v2.json) ·
[MJWarp traces](data/genesis-deformables/compression-mjwarp-v2.json).
A separate modulus sweep with the authored contact parameters found disjoint
MuJoCo Young's-modulus windows for ±10% of **mean compression**: 13.07–16.06,
9.29–11.48, and 7.24–9.02 kPa, respectively. A material-only E override thus
cannot pass all three loads even if transient errors are ignored. A bounded
[MuJoCo fit to all three loads](data/genesis-deformables/compression-mujoco-multi-v2.json),
allowing E, Poisson ratio, shell radius, and both contact coefficients to vary,
still left **23.36%, 10.18%, 26.76%** error. This is evidence about this fixture
and parameterization, not a proof that no contact model could match it.
Compression remains a measured **approximation**, not a transferable material
override.

### Bounce: independent contact fits transfer to nearby drop heights

The new observable window uses 145 samples from 15 ms before ballistic impact
through 345 ms afterward, at 400 Hz. Optimizing the mean vertex height
(centroid) and vertical extent independently prevents the common free fall or
one large-scale channel from dominating the fit. Only the 0.35 m release was
fitted. Both backends fit E, shell radius, Rayleigh damping, and the flex's
contact time constant and damping ratio; the opposing floor is unchanged.

| Candidate | Release height | Centroid error: authored → fit | Extent error: authored → fit |
| --- | ---: | ---: | ---: |
| MuJoCo | 0.25 m (held out) | 26.68% → 2.32% | 6.50% → 3.73% |
| MuJoCo | 0.35 m (fit) | 27.01% → 1.30% | 8.20% → 4.78% |
| MuJoCo | 0.45 m (held out) | 27.70% → 3.07% | 10.17% → 6.32% |
| MJWarp | 0.25 m (held out) | 38.37% → 2.31% | 8.19% → 3.27% |
| MJWarp | 0.35 m (fit) | 39.56% → 1.14% | 8.39% → 4.15% |
| MJWarp | 0.45 m (held out) | 41.87% → 1.16% | 10.25% → 5.53% |

[MuJoCo traces and parameters](data/genesis-deformables/bounce-mujoco-v2.json) ·
[MJWarp traces, parameters and three replays per height](data/genesis-deformables/bounce-mjwarp-v2.json).
Worst channel over the MJWarp replays was 5.55%. Directly reusing the CPU fit
on MJWarp gave 12.04–19.11% centroid error, so do not share the coefficients
across the two backends. These fits cover one ball, floor, and timestep;
report them on the **approximated** rung even within the 10% gate.

The CLI accepts native devices and computes both held-out conditions after
fitting. Its baseline is the optimizer's *initial* parameter vector; the
laboratory tables above use the *authored* material with no overrides. The
JSON reports include the optimizer bounds and start used in these runs.
`CalibrationResult.apply()` checks each fitted and held-out channel against
10% by default. Reproduce the bounce fit in the environment where you installed MuJoCo:

```bash
python scripts/calibrate_deformables.py \
  mujoco volume_bounce --device cpu --reference-device cpu \
  --parameter young=20470,15000,26000 --parameter radius=.0072,.001,.016 \
  --parameter damping=.00017,0,.004 --parameter contact_time_constant=.014,.001,.04 \
  --parameter contact_damping_ratio=1.30,.4,2.4 --evaluations 25 --report /tmp/bounce-fit.json
```

### Particle references and earlier measurements

The [authored SPH dam-break fixture](data/genesis-deformables/dam-break-sph-v2.json)
now uses a 30 mm particle radius. Its 256 stratified particles are spaced
roughly 50–60 mm apart; the old 9 mm radius left them outside useful SPH
neighbour support. Keeping those exact positions, the 95th-percentile front
advance at 1.2 s is **0.820 m** (old case: −0.0025 m).
The dense-radius [PBD](data/genesis-deformables/dam-break-dense-pbd.json) and
[MPM](data/genesis-deformables/dam-break-dense-mpm.json) sweeps gave 0.796 m and
1.514 m. MPM in those sweeps used a 1.67 ms substep, above the native 0.83 ms
advisory at 24 cells/m; those are smoke traces, not converged liquid references.
No other backend advertises particles, so there is no cross-backend fit.

- MPM Sand: [angle of repose](data/genesis-deformables/angle_of_repose.json)
  0.054 rad (3.1°); the [refined trace](data/genesis-deformables/granular-refined.json)
  (20 mm radius, 0.56 ms substep) gave 0.062 rad (3.6°). Neither establishes a
  material angle of repose.
- [Genesis PBD → MuJoCo cloth](data/genesis-deformables/fit-genesis.json): sag
  28.50% → 28.49%, drape 26.60% → 26.39%; not a usable fit at the 10% threshold.
- The v1 [MuJoCo volume fit](data/genesis-deformables/fit-mujoco.json) and
  [MJWarp volume fit](data/genesis-deformables/fit-mjwarp.json) are retained for
  provenance only; their tests, timestep and observables differ from v2.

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
contact-rich cloth, fluids, or a large MPM domain. Run this in the environment
where you installed Genesis.

```bash
python scripts/benchmark_deformables.py \
  --backend genesis --fixture cloth --batch 1 64 1024 --steps 150 --repetitions 3 \
  --report /tmp/genesis-soft-perf.json
```
