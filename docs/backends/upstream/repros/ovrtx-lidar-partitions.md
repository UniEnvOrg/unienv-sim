# Tiled OVRTX lidar and scene partitions

Run each command in a separate process on a supported RTX GPU with Isaac Lab
3.1.0, OvPhysX 0.8.1 and OVRTX 0.7.0. The script uses no UniEnv imports.

```sh
python docs/backends/upstream/repros/ovrtx-lidar-partitions.py all
python docs/backends/upstream/repros/ovrtx-lidar-partitions.py isolated
```

Each row has a box 1 m in front of its sensor. The forward ray should hit
that box and the backward ray should miss. The four rows are 4 m apart and
the range is 40 m. Both runs fail the final assertion on these versions:

| `showAllPartitionsByDefault` | Forward hits | Backward hits |
| --- | --- | --- |
| `true` (Lab default) | 4 at 1 m | 2 at 2.8 m, in another row |
| `false` (camera isolation) | 0 | 0 |

The script authors the partition token on the source lidar before cloning.
The detached renderer reports the partition primvars on the four environment
roots, but not the tokens on the lidar prims. A separate control explicitly
created the four matching tokens in the renderer with `PrimMode.CREATE_NEW`.
All four lidar prims then appeared in the attribute query, but with the
setting off they still missed every target.
