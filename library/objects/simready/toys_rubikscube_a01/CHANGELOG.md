# Changelog

## 0.2.0

Cubie collider hulls eroded 0.5 mm to remove authored rest interpenetration.
Each unit-normal face plane was shifted inward before intersecting the
halfspaces and recomputing the hull. All 351 rest-pose collider pairs now
have positive clearance (minimum 0.683901 mm). Keep the original core,
contact filtering, masses, visuals and joint frames. All 26 cubie joints
use held friction with formula damping.

The Euclidean Hausdorff distance between each original and eroded hull
ranges from 0.584319 to 0.646413 mm. Edges and corners move farther than
the face-normal offset.

| Cubie | Hull | Hausdorff (mm) |
|---|---|---:|
| 01 | `hull_19` | 0.628340 |
| 02 | `hull_23` | 0.631055 |
| 03 | `hull_18` | 0.617555 |
| 04 | `hull_13` | 0.636660 |
| 05 | `hull_09` | 0.627668 |
| 06 | `hull_06` | 0.633040 |
| 07 | `hull_08` | 0.635399 |
| 08 | `hull_10` | 0.633169 |
| 09 | `hull_04` | 0.620434 |
| 10 | `hull_00` | 0.621789 |
| 11 | `hull_22` | 0.584319 |
| 12 | `hull_21` | 0.604463 |
| 13 | `hull_15` | 0.646413 |
| 14 | `hull_20` | 0.617005 |
| 15 | `hull_14` | 0.593420 |
| 16 | `hull_11` | 0.617248 |
| 17 | `hull_07` | 0.627557 |
| 18 | `hull_01` | 0.628146 |
| 19 | `hull_25` | 0.623913 |
| 20 | `hull_03` | 0.619540 |
| 21 | `hull_17` | 0.628682 |
| 22 | `hull_26` | 0.629553 |
| 23 | `hull_12` | 0.629116 |
| 24 | `hull_05` | 0.630196 |
| 25 | `hull_02` | 0.623812 |
| 26 | `hull_24` | 0.633405 |

Use the default 2 ms MuJoCo physics step. In the free-base floor trial all 26
joints held at 2 ms (maximum drift 0.02672 rad). Forcing 5 ms destabilized
contact: joint `cube_23` reached 876,665 rad/s at 75 ms, with a QACC warning
and simulator reset. This larger MuJoCo step is not supported. Both 2 ms and
5 ms passed in OvPhysX (maximum drift 0.01906 and 0.00358 rad respectively).
