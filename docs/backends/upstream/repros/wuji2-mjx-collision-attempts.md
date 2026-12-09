# Wuji Hand 2.2 MJX collision experiments

## Current release candidate (2026-12-09)

The user approved an administrative `gave_up` for **MJX only** on
`robots/assembled/fr3__wuji2@0.1.0` at
`sha256:f2677e0ed05081ee187ff5d703b55d3ac01895f7c3f93d4b23459efe206af664`.
This is the assembly of published FR3 0.1.1 (`b32addac…`) and Wuji2 right
0.1.0 (`02a3993b…`), not either standalone Wuji2 hand or the earlier assembly.
There is no MJX pass or native result behind this row. It does not change the
package, its geometry, the solver, or parity tolerances.

| Canonical FR3 × Wuji2 diagnostic | Sampled host RSS peak | Elapsed | Outcome |
|---|---:|---:|---|
| Stock before the audit fix (`920b738d`) | 23.545 GB | 861.482 s | RSS guard in `jit(position_rows)` |
| Eager rest-state audit (`10d98a5a`) | 5.961 GB | 2200.216 s | Diagnostic time box after reaching the drive probe |
| Bounded rest-state audit (`5c67005e`) | 18.069 GB | 1700.260 s | Audit finished; time box in XLA `jit(_advance)` |
| Merged bounded audit, stock 3600 s deadline (`b7191daa`) | 23.614 GB | 1829.817 s | RSS guard in XLA `jit(_advance)`, before the first native step |

The [earlier audit-trial logs](wuji2-mjx-audit-trial-logs.json) are separate
from the final merged run. The merged audit uses independent blocks of at
most eight mesh pairs. It completed without pruning contacts or changing
dynamics. In the final run,
`_advance` tracing took 156.322 s and peaked at 11.884 GB; MLIR lowering took
29.233 s and peaked at 12.715 GB. XLA compile rose from about 13.0 GB to
23.614 GB. The stop was a sampled crossing of the **23.5 GB guard**, not an
observed crossing of the **24 GB user cap** or the 3600 s deadline. See the
[compile-log excerpt, sampled RSS timeline, and full-log hashes](wuji2-mjx-advance-log.json).

Supply the [raw administrative row](wuji2-mjx-give-up-row.json) to stock verify:

```sh
unienv-sim-assets verify "$STAGING" --backends all \
  --disposition-row docs/backends/upstream/repros/wuji2-mjx-give-up-row.json
```

The row itself carries the reason and attempts. Verify skips MJX for the
exact package and runs the other six backends normally. Publish checks the
bound raw row again. This is not a workaround for an empty runner report or
an unreviewed `resource_budget` interruption.

## Earlier collision-shape experiments

The [historical triage record](wuji2-mjx-collision-attempts.yaml) includes exact
alias hashes for the older package. The [standalone MJX repro](mjx-mesh-pair-compile.md)
(original investigation `e26daf0c`) isolates host XLA compilation of mesh-pair
collision groups from UniEnv, the solver, and allocated contact-array sizes.

Measurements are serial cold CPU runs (MuJoCo/MJX 4.1.0, JAX 0.12.1), seed 0,
four configurations, `XLA_PYTHON_CLIENT_PREALLOCATE=false`, persistent JAX
compilation cache disabled. RSS is the stock process tree’s observed peak;
the monitor stopped workers at a 22.5 GB trigger below the 23.5 GB budget.
All assembly trials kept the same 549 eligible collider pairs and authored
exclusions. The candidate sources were selected only by `mjx:physics` in
scratch packages; every other physics or render consumer kept vendor meshes.

| FR3 × Wuji2 remedy | Mesh–mesh groups / all groups | Host peak | Wall time | Result |
|---|---:|---:|---:|---|
| Vendor meshes, unchanged | 549 / 549 | 22.62 GB | 615 s | Guard stopped cold step; no row |
| One box or capsule per hand collider | not counted | 3.52 GB | 85 s | Stepped; 27/27 actuator checks and selected-geometry checks passed. Rejected: up to 25.63 mm sampled shape error |
| Mixed primitives and vendor hulls, 5 mm and 15% fit cutoffs | 156 / 197 | 22.53 GB | 455 s | Guard stopped; no row |
| Same mixed fit, share only byte-identical, identically configured mesh assets | 96 / 129 | 22.55 GB | 279 s | Guard stopped; empty `reports` |

For the mixed trial without aliases, both individual hands finished, with
20/20 actuator checks each and passing readback of the selected geometry.
Their observed peaks were 17.65 GB (left) and 17.55 GB (right).
With aliases, the left finished at 17.36 GB / 261 s (57 groups, 36
mesh–mesh), and the right at 14.62 GB / 191 s (39 groups, 22 mesh–mesh).
Both again passed 20/20 actuator checks and the native readback against the
selected geometry. The stock evaluator classifies these experimental hand
rows `passed_with_approximation`; it emits no assembly row.

A few-piece box/capsule union was not run as an acceptance candidate. The
current build-time parity comparison only has single-convex-shape distance
evidence, not signed distance to a union of pieces. Fitting such a union
would require separate geometry validation before it could be accepted.
No G7 rule, collision filtering, or simulator adapter was changed for these
experiments.

## Reproduce the profiles

In a staged hand tree with the exact locked meshes, generate the experimental
MJCF and evidence JSON in a scratch directory:

```sh
side=right  # or left
python scripts/fit_wuji2_mjx.py "$TREE/wuji2_${side}.xml" \
    "wuji2_${side}_mjx.xml" mjx-fit.json --preset aliased
```

`--preset primitive` emits all fits even when they exceed the cutoff; `mixed`
keeps the hull on those links, and `aliased` additionally shares exact mesh
references on retained hulls. The emitted JSON records sizes, positions,
quaternions, per-link max/mean errors, rejected fit errors, and SHA-256 values
for both mesh references in any alias. Use the repo’s staging tools to add the
output as an authored `mjx:physics` source (`strict = false`, generated
variant provenance) only in a throwaway copy. Pin the scratch assembly to the
resulting staged right hand; keep the FR3 part and mount recipe unchanged.
The measured aliased scratch digests are `4f5999b35886` (left), `48c375314faf`
(right) and `206d3613da1d` (pair), not the active library locks.

Use an external RSS supervisor, then run for each staged manifest:

```sh
CUDA_VISIBLE_DEVICES='' JAX_PLATFORMS=cpu JAX_ENABLE_COMPILATION_CACHE=false \
    XLA_PYTHON_CLIENT_PREALLOCATE=false taskset -c 0-7 python -m unienv_sim \
    assets parity "$MANIFEST" --backends mjx --workers 1 --device cpu \
    --seed 0 --samples 4 --timeout 850 --out mjx.json
```

## Mixed fit readback

Each side kept 11 vendor colliders and used primitives for 16. The signed
hull-distance error below uses the same seed-0 sample distribution as G7:
48 points in the combined AABB and up to 48 vertices from each hull. The
primitive is selected only if the maximum sampled error is at most **5 mm
and 15% of the hull’s largest local AABB extent**. These are sampled errors,
not a bound on clearance at every point or a guarantee of grasp equivalence.

On retained vendor colliders, the variant aliases two left-hand references
and four right-hand references. The locked STL SHA-256s and all MJCF mesh
attributes match within each alias. Compiling the same sources with and
without aliasing gave identical collider positions, quaternions, types,
dimensions, mesh vertex arrays, masks and exclusion signatures.

| Link | Left shape | Left max / mean (mm) | Right shape | Right max / mean (mm) |
|---|---|---:|---|---:|
| `mount` | vendor hull | 0.00 / 0.00 | vendor hull | 0.00 / 0.00 |
| `wrist` | vendor hull | 0.00 / 0.00 | vendor hull | 0.00 / 0.00 |
| `thumb_proximal` | vendor hull | 0.00 / 0.00 | box | 3.58 / 0.98 |
| `thumb_proximal_abd` | capsule | 1.91 / 0.76 | capsule | 1.92 / 0.76 |
| `thumb_middle` | capsule | 1.57 / 0.64 | capsule | 1.52 / 0.64 |
| `thumb_distal` | vendor hull | 0.00 / 0.00 | vendor hull | 0.00 / 0.00 |
| `thumb_tip_sensor_frame` | capsule | 3.49 / 1.14 | capsule | 3.65 / 0.96 |
| `index_proximal` | capsule | 2.67 / 1.19 | box | 3.52 / 0.95 |
| `index_proximal_abd` | capsule | 1.51 / 0.76 | capsule | 1.38 / 0.72 |
| `index_middle` | box | 2.60 / 0.73 | box | 2.57 / 0.76 |
| `index_distal` | vendor hull | 0.00 / 0.00 | vendor hull | 0.00 / 0.00 |
| `index_tip_sensor_frame` | vendor hull | 0.00 / 0.00 | vendor hull | 0.00 / 0.00 |
| `middle_proximal` | capsule | 2.66 / 1.19 | box | 3.52 / 0.95 |
| `middle_proximal_abd` | capsule | 1.50 / 0.74 | capsule | 1.38 / 0.71 |
| `middle_middle` | box | 2.60 / 0.73 | box | 2.57 / 0.76 |
| `middle_distal` | vendor hull | 0.00 / 0.00 | vendor hull | 0.00 / 0.00 |
| `middle_tip_sensor_frame` | vendor hull | 0.00 / 0.00 | vendor hull | 0.00 / 0.00 |
| `ring_proximal` | capsule | 2.54 / 1.19 | box | 3.52 / 0.95 |
| `ring_proximal_abd` | capsule | 1.35 / 0.72 | capsule | 1.38 / 0.71 |
| `ring_middle` | box | 2.60 / 0.73 | box | 2.57 / 0.76 |
| `ring_distal` | vendor hull | 0.00 / 0.00 | vendor hull | 0.00 / 0.00 |
| `ring_tip_sensor_frame` | vendor hull | 0.00 / 0.00 | vendor hull | 0.00 / 0.00 |
| `pinky_proximal` | capsule | 2.53 / 1.16 | box | 3.68 / 0.87 |
| `pinky_proximal_abd` | capsule | 1.47 / 0.75 | capsule | 1.41 / 0.75 |
| `pinky_middle` | box | 2.47 / 0.73 | box | 2.55 / 0.77 |
| `pinky_distal` | capsule | 4.61 / 1.48 | vendor hull | 0.00 / 0.00 |
| `pinky_tip_sensor_frame` | vendor hull | 0.00 / 0.00 | vendor hull | 0.00 / 0.00 |

The assembly did not fit the resource budget at this fit quality. Do not
install the experimental source automatically or count a hand-only result as
assembly evidence. Revisit after upstream can group compatible mesh-pair
kernels, or after a separately validated lower-complexity collision variant
becomes available.
