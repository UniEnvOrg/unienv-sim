# MJX-JAX cold compilation of mesh pairs

**Affected row:** `robots/assembled/fr3__wuji2@0.1.0`,
`sha256:fd1a6f6557456a6c9c4601ad762f1f343521c3b8c39f22aa27704b6244b5a7be`.
**Diagnosis:** upstream MJX-JAX collision graph/host XLA compilation cost.
**G7 status:** incomplete (`resource_budget`), not a collision or actuator pass.
**Upstream reference:** the standalone [`mjx-mesh-pair-compile.py`](mjx-mesh-pair-compile.py)
repro and MuJoCo MJX 4.1.0 [`collision_driver.py`](https://github.com/google-deepmind/mujoco/blob/4.1.0/mjx/mujoco/mjx/_src/collision_driver.py)
(`_geom_groups` and `collision`). No upstream issue was filed.

## Reproduce without UniEnv or asset downloads

In the MuJoCo/MJX 4.1.0, JAX 0.12.1 environment on Linux, run the following
serially. The script starts a fresh CPU-only worker with the persistent JAX
cache and GPU preallocation disabled. Its monitor samples RSS every 0.1 s;
the 22.5 GB trigger leaves headroom below the 23.5 GB investigation ceiling.
A return code of 124 means the supervisor stopped the attempt.

```sh
r=docs/backends/upstream/repros/mjx-mesh-pair-compile.py
for n in 8 16; do
    taskset -c 0-7 python "$r" --hulls "$n"
done
taskset -c 0-7 python "$r" --hulls 34 --shared
```

The synthetic bodies have identical convex hulls and contact masks. Only the
mesh IDs differ: with independent IDs the number of collision groups is
`N(N−1)/2`; `--shared` retains the exact same physical shape and eligible pairs
but puts them in one group. Measured on one CPU run per row:

| Hulls | Mesh ID policy | Eligible pairs | Groups | Peak RSS | Wall time |
|---:|---|---:|---:|---:|---:|
| 8 | Separate | 28 | 28 | 1.35 GB | 25.61 s |
| 16 | Separate | 120 | 120 | 4.15 GB | 114.08 s |
| 34 | Shared | 561 | 1 | 1.33 GB | 9.64 s |

The script compiles only `mjx.collision`, not the solver,
and uses no UniEnv code. `--model /path/to/model.mjb` repeats it on a local
MuJoCo model; `--step` instead compiles a full step.

## Exact assembly and controls

| Attempt | Groups / slots | Peak host RSS | Result |
|---|---:|---:|---|
| Original stock parity on CUDA, core `b081d347` | 549 / 2,196 | 23.52 GB (22,972,368 KiB); 1,172 MiB device | Guard stopped at 1,123.5 s. No measured row. |
| Exact parity on CPU, core `4492ad83` | 549 / 2,196 | 22.62 GB | Guard stopped at 614.84 s during first step's compilation. No measured row. |
| Plain `mjx.collision` on exact composed MJB, no UniEnv or solver | 549 / 2,196 | 22.64 GB | Guard stopped at 357.57 s; XLA optimization/code generation did not return. |
| Plain `mjx.step`, same allocation, collision function bypassed (diagnostic only) | 549 / 2,196 | 1.32 GB | Compiled and ran in 13.46 s. Not a parity result. |
| Plain `mjx.step`, substituting boxes (diagnostic only) | 1 / 2,196 | 1.26 GB | Same 549 eligible pairs; compiled and ran in 13.38 s. Not a geometry-preserving variant. |

The locked assembly has 35 colliders. All 549 eligible pairs are mesh–mesh:
315 hand–hand, 213 arm–hand and 21 arm–arm. The native model has no eligible
moving direct parent–child pair. The native parent-weld filter would drop
11 additional authored pairs; turning it on would change the contact set
and still leave 538 mesh pairs. The complete MJX JAX model and data arrays total
4.03 MB and 1.51 MB respectively, including the 8,818 × 27 constraint
Jacobian. Initial state and readback finish before the spike. On CPU the
first step traced for 159.9 s and converted to MLIR for another 36.4 s.
The sudden rise from about 8.8 to 22.6 GB happened later, before XLA
compilation completed or the executable ran. Lower runtime contact capacity
or XLA GPU preallocation would not remove those specialized kernels.

MJX 4.1.0 specializes on ordered `(geom types, mesh IDs, condim)`, not on
hull dimensions. Padding hulls to an equal vertex/face count while preserving
separate mesh IDs does not reduce the number of groups. Comparing exact
MJX-cooked arrays (`vert`, `face`, face normals, edges, and edge face
normals) finds 25 distinct buffers across 35 active IDs. Reusing identical
IDs could reduce 549 ordered groups to **288** while retaining the 549
eligible pairs, not collapse them into a few buckets. That was a read-only
count, not a validated export, compile, or parity result. `max_geom_pairs`
limits entries within each group; it cannot help when groups have one entry.
`max_contact_points` caps results after the narrowphase has already generated
them. Do not remove eligible pairs, replace hulls globally, or weaken G7 to
admit an interruption. Retest if upstream groups across IDs, or test a
separately authored and measured collision variant. MJX-Warp is an explicit
alternative implementation, not a passing MJX-JAX replacement row.

Follow-up: [guarded Wuji2 collision variants](wuji2-mjx-collision-attempts.md)
reduced the number of collision groups while preserving exclusions. The
variants that met the sampled fit cutoffs still reached the RSS guard on the
assembly; the upstream triage disposition is `gave_up`.
