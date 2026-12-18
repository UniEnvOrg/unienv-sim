# Workstation keep-outs

Use a keep-out to reserve space for a fixed obstacle **when choosing a park**.
It does not add an object to a room or to your simulation. Add the physical
fixture to your rig separately. For example, to use the UCMA camera rail:

```python
from unienv_sim_collection.embodiments import xarm7_workstation
from unienv_sim_procgen.workstation import check_dual_eefs, ucma_zed_rail

check_dual_eefs('xarm7', 'franka_hand', 'franka_hand')
fixture = ucma_zed_rail('xarm7')
spec = xarm7_workstation(dual=True, keep_out=fixture)
for mount in spec.mounts:
    print(mount.name, mount.park_q)  # controller order, radians
report = spec.report()
print(report['reach']['left']['keep_out'][0]['intersecting_cells'])
```

The arm factories are `ur5e_workstation`, `xarm7_workstation`,
`iiwa14_workstation` and `gen3_workstation`. Single stations, including
`marvin_ccs_696_workstation`, record and report the fixture but have no
idle-arm park. Marvin has a recorded reservation, not an IK grid; its
`reach` is `None`. Marvin has no dual option.

## Describing a fixture

Pass a tuple of `KeepOut` values. Coordinates are in metres, in the single
arm's base frame or the pair frame midway between the columns at mount
height. +X points towards the table and +Z up. Use finite tuples and unit
quaternions in **wxyz** order (identity by default).

```python
from unienv_sim import Pose
from unienv_sim_procgen.workstation import Box, Capsule, Cylinder, PartKeepOut

volumes = (
    Box(center=(0., 0., 1.4), half=(.04, .9, .02)),
    Cylinder(center=(0., 0., 1.), radius=.012, half_length=.36),
    Capsule(center=(-.7, 0., .9), radius=.015, half_length=.12),
    PartKeepOut('robots/parts/cameras/zed_2i@0.1.1', Pose((0., 0., .64))),
)
```

`half` gives half extents. Axial solids point along local Z; `half_length`
excludes a capsule's hemispheres. `PartKeepOut` uses the package's collision
shapes, not its visual mesh, at the supplied datum. Pin immutable refs. A
fixture is part of the spec digest, including its order, shape tags and pose.
The default `keep_out=()` is omitted from the digest and leaves parks and
reservations unchanged. Use `WorkstationSpec.from_dict` to read serialized
specs; it restores the supplied parks without a search. Use the **factory**
when changing a fixture, not `dataclasses.replace` on a baked spec.

## What the search checks

Install `unienv-sim-procgen[workstation]` for CPU MuJoCo and SciPy. The first
non-empty dual call resolves the arm, fixture parts and compatible tools
(including noncommercial LEAP where applicable); allow several minutes.
The resolver cache stores one park pair for the full compatible tool set,
not one pair per EEF. Under `$UNIENV_SIM_CACHE/workstation/`, `aliases/`
maps the pinned parts, seats, stand, input spec and search revision to
`v3/<physics digest>/<spec digest>.json`. Floating selectors (including the
Gen3 adapter) use a concrete cached ref when available. On an alias miss,
the search compares non-visual IR, including collision mesh bytes, part
interfaces, actual adapter and tool attachments, and fixture parts. A
visual-only arm, adapter or tool release can reuse the result. Changing a
fixture ref still changes the spec digest, even if the part looks identical.

Matching v2 records can be promoted without changing the originals. If a
dependency is unavailable but the arm and spec have an exact v2 hit, the
factory warns that tool changes are unchecked and returns that result
without promoting it. Otherwise missing packages still need to be resolved.
An unsuccessful search raises `ValueError` with a candidate and its limiting
clearance rather than returning the shipped park.

The search starts at the shipped parks, maximizes the minimum bare-arm
reach clearance to the parked arm, then tries to shorten travel within
5 mm of that score. It checks the home-to-park joint interpolation with the
opposite arm at home (21 samples during search, 601 for acceptance, including
both ends). It also checks the two park endpoints together. Park **one**
idle arm from home before reaching; this is not a synchronized motion plan.

- Bare links must clear every keep-out, station body and opposite arm by
  **10 mm**. Pairs involving an EEF need **5 mm**. The mounting interface
  is intentional: the own-column and base check starts at J2. The worktop's
  `min_free` area must be clear at park, not throughout the move.
- One park pair covers the bare arms and all allowed same-EEF pairs in
  `EEF_SEATS`, both open and both closed. Open uses the assembly home. There
  is no common grasp keyframe: closed uses finger flexion limits with neutral
  spread, closed parallel jaws or the 2F-85 driven linkage posture. This does
  **not** certify mixed tools, other hand shapes, payloads or dynamic tracking.
- Swept reservations for furniture include the bare-arm park paths with
  50 mm padding. They may expand but never shrink. Reach cells that clash
  with a fixture remain in the sweep. Always check actual task trajectories.

## Reading the report

`spec.report()` reports the stored configuration. To try a fixture without
changing the spec, call `spec.report(keep_out=volumes)`. `keep_out=()` uses
the shipped configuration. The CLI writes JSON to stdout:

```sh
python -m unienv_sim_procgen.workstation report ur5e --dual --ucma
python -m unienv_sim_procgen.workstation report gen3 --keep-out fixture.json
```

`fixture.json` is an array of rows as in `asdict(spec)['keep_out']`, e.g.
`[{"kind":"box","center":[0,0,1.4],"half":[0.04,0.9,0.02]}]`.

`reach` is keyed by `left` and `right` (`arm` for a single). Each entry
counts reachable flange targets and compares the bare-arm sweep to each
`keep_out` in order, and to the other arm at `other_home` and `other_park`
for a dual. `home_m` and `minimum_m` are signed gaps in metres. `cells`
lists cells below 10 mm; `intersecting_cells` lists gaps ≤ 0. Each test
includes home, five intermediate samples and the IK endpoint. Zero-based
`[ix, iy]` denotes `(setback + .025*(ix + .5), .025*(iy - 18.5), .1)`
on the 22 × 38 grid. The task layer can skip these cells or plan a detour.

## UCMA ZED 2i rail

`ucma_zed_rail(station)` returns the `zed_2i@0.1.1` housing (three package
collision boxes), a vertical rod (radius .012, length .72306) and an
unrotated .08 × 1.8 × .04 rail. Y is zero. The camera datum quaternion is
`(.939693, 0, .342020, 0)`. Positions in the pair frame:

| Station | Housing X | Rod X | Rail X |
| --- | ---: | ---: | ---: |
| `ur5e` | .19628 | .18428 | .15077 |
| `xarm7`, `iiwa14` | .02128 | .00928 | −.02423 |
| `gen3` | .09628 | .08428 | .05077 |
| **Z for all** | .64351 | 1.00504 | 1.38657 |

## Home conflicts

A station doesn't mount the arms. Call `check_dual_eefs(station, left, right)`
with the family and EEF names in your mounting code. It raises for entries in
`DUAL_HOME_CONFLICTS`; absence is not a safety certificate. On dual `xarm7`,
two open `leap_v2_adv_right@0.1.0` hands intersect by **4.31 mm** before any
park motion or fixture is added. At the `ufactory_xarm7@0.1.2` packaged home
`(0, -.247, 0, .909, 0, 1.15644, 0)`, the left `g_4_finger_frame` and right
`g_thumb_with_motor_base` have signed distance −.0043143 m. This pair is
excluded from the park envelope. A custom home or seat needs independent
validation of both home and paths.
