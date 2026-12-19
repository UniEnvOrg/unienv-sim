# Unitree R1-A7-D

Use `r1d()` for a stationary robot with two swappable hands. The chassis is
welded to the floor. **The recipe is the free-lift robot; `r1d()` locks the
lift and wheels by default.** A lock sets the initial position as well as
holding it; you don't have to send a lift action every step.

```python
from unienv_sim_collection.embodiments import r1d

robot = r1d(lift_height=.375)             # Dex3-1 on both sides
bare = r1d(None, None, lift_height=.375)  # both TCPs at the flanges
one = r1d(left=None, right="dex3_right", lock_lift=False)
```

`left` and `right` also accept EEF package selectors, paths or `Asset`s. The
part `robots/parts/arms/unitree_r1_a7_d@0.1.2` and the recipe
`robots/assembled/unitree_r1_a7_d__dex3@0.2.0` both start at lift zero, with
full lift travel and continuous wheel and caster joints. Neither models a
free chassis. `lock_wheels=False` is unsupported in the factory.

Both wrists use the Dex3-1 0.2.0 part drives directly. Command joint positions
in radians. The torque limits are provisional (±0.86 N·m at the thumb base,
±0.49 N·m elsewhere). For legacy mounted gains pin the `0.1.2` assembly.

## Placement and reach

`base` is at the floor, +X forward, +Z up. The MJCF root `world`, `base` and
the added massless `base_footprint` coincide. The OEM `base_link` is 155 mm
above them. Its shell starts about 35 mm above the floor; the *wheels* meet
the floor. Don't lower the chassis to make the fixed-base origin check pass.
The pelvis is at `(0.05922, 0, 0.315 + lift_height)` m in base coordinates.

Use `r1d_workstation()` as the room program's workstation, **without a
stand**. The station base XY is the chassis datum, but base **Z** gives the
pelvis height. For an automatically chosen lift, given a generated station
`ws` and an unbuilt `world`:

```python
from unienv_sim import Pose
from unienv_sim_collection.embodiments import r1d, r1d_workstation

lift = ws.base.z - ws.floor_z - .315
robot = r1d(lift_height=lift)
base = Pose((*ws.base.pose.position[:2], ws.floor_z), ws.base.pose.quat)
handle = robot.attach(world, base_pose=base)
nodes = handle.nodes(action="joint")
```

Auto mode covers surfaces 0.65–1.02 m high (lift 0.275–0.645 m).
With `r1d_workstation(lift=h)` **pass the same `h` to `r1d(lift_height=h)`**.
It accepts furniture within 1 cm of `0.375 + h` m subject to base travel;
dedicated and fallback tables use that height exactly, overriding
`table_height_range` even outside the usual furniture range. The chassis
footprint spans X −302.6 to +227.3 mm and Y ±242.1 mm. The 250 mm setback
leaves 22.7 mm to the edge.

The reserved 0.95 × 0.55 m work area is **not** all reachable. With waist
zero, bare flanges reached 409 of 836 cells, up to about 0.30 m past the
edge (left 277, right 275, overlap 143). This was a 25 mm grid 100 mm above
the worktop, within 10 mm and 60° of straight down, with tabletop clearance
but no self-collision filtering. Allowing waist yaw raised the union to 496
cells; the reservation uses waist zero. For one-arm tasks park the idle arm
at `R1D_PARK["left"]` or `R1D_PARK["right"]` in controller order, in radians.
This is a collision-free endpoint for the tested robot, **not a path** or
the spawn pose. Both elbow angles moved by +1.12 rad to clear the chassis:
at lift zero the old right park put the Tetheria thumb about 43 mm and the
Wuji right index about 9.3 mm into the base. The factory and recipe still
start at `home`. Plan the transition with the actual hands and obstacles:
straight joint interpolation from home takes the **bare** left/right arms
about 32/53 mm into the worktop. Symmetric reaches can also bring the two
Dex3 thumbs into contact.

## Frames and tools

`flange_left` and `flange_right` are on the corresponding
`{side}_wrist_yaw_link`. The origin is **the OEM Dex1 attachment point**:
`(48.5, −3, 20)` mm left, `(48.5, +3, 20)` mm right. Flange +Z points out
along wrist +X, +X along wrist +Z, +Y along wrist −Y. Both rotations are
`(0, 1/√2, 0, 1/√2)` in wxyz. The clocking is a UniEnv convention, not a
vendor datum. `a50_assumed` applies the FR3 seat and adapter rules in
`assemble()`; it does **not** assert an ISO bolt pattern or physical fit.

The following default seats cleared their own arm at home, with a neutral
wrist, and over 200 sampled A7 reach poses per side, open and closed:

- `dex3_left`, `dex3_right`, `leap_v2_adv_right`, `robotiq_2f85`
- `shadow_hand_left`, `shadow_hand_right`, `sharpa_wave_left`, `sharpa_wave_right`
- `tetheria_aero_hand_open_left`, `tetheria_aero_hand_open_right`
- `wuji2_left`, `wuji2_right`, `wuji2_cover_left`, `wuji2_cover_right`,
  `wuji2_glove_left`, `wuji2_glove_right`

At simultaneous wrist limits a hand may still hit the forearm. These
contacts remain live. Check the planned motion, not just the seat.

`r1d()` and `assemble()` reject these default pairings:

- `franka_hand`: up to 12.44 mm of visual overlap with wrist yaw and live
  contacts with wrist pitch.
- `shadow_dexee` and `shadow_dexee_pd`: 3.46 mm of visual overlap between
  hand base and wrist yaw; even the best sampled clocking leaves 1.57 mm.
- `allegro_right`, `aloha_gripper`, `leap_v1_right`, `umi_gripper`: require
  an A50 adapter not provided by R1-D.

For a custom mount, an explicit `eef_poses` entry in `assemble()` bypasses
seat defaults for that side. The caller must model any adapter and check
clearance.

The R1-specific Dex3-1 seat takes precedence over the FR3 rule. The housing
origin sits on the flange origin and the housing axes match the wrist axes:
zero seat translation and the inverse flange rotation (the same quaternion
up to sign). This pose is **derived from mating-face geometry and G1/R1
precedent; not a published Unitree transform; to be checked against the
delivered robot**. Copying the G1 translation would intersect the wrist.
The terminal vertices within 0.5 mm of maximum X span 47.69–48.07 mm. Their
centroids `(47.883, −2.737, 20.090)` and `(47.883, +2.746, 20.147)` mm would
put the palm about 0.19 mm into the dome. The OEM datum gives a 0.43 mm
axial gap and no triangle-edge crossings on either side.

## Head cameras

`head_camera_left` and `head_camera_right` are provisional frames only, not
sensors. They use the left OpenCV orientation and X/Z of the RobotSkills
[model_estimate](https://github.com/unitreerobotics/unitree_robotskills/blob/f0f3f2eaa9eca4c6fd1eb5389512f521babda6fe/skills/r1d-chess/config/head_camera_calibration.json)
(Apache-2.0) and assumed Y ±30 mm. No fisheye, camera randomization, Dex1
wrist cameras or A5 variant are included.

Set **`near=0.04` m** on cameras mounted at either eye, including the
fallback camera for episode replay. For example, given an existing
`CameraSpec` named `camera` and the `RobotSpec` named `spec` returned by
`r1d().robot_spec()`:

```python
from dataclasses import replace

eye = next(f for f in spec.asset.ir.frames if f.name == "head_camera_left")
camera = replace(camera, mount=(spec.name, eye.link), pose=eye.origin, near=0.04)
```

The dark visor sits in front of both optical centres. With a 640 × 360
pinhole camera at about 267 px focal length, rays to the visor travel up
to 16 mm even though the hits are less than 10 mm forward along the optical
axis. With the default 10 mm near plane, MuJoCo GL clips the visor by
optical depth, but OVRTX can still hit it on oblique rays. The result is a
dark crescent with infinite depth and background labels. The 40 mm setting
clears the visor without moving the camera or changing the robot. Objects
closer than the near plane will not be visible; recheck clearance if you
change the mount or field of view.

## Commands and hardware coordinates

With the default entity name, the arm actions are `robot_left_arm` and
`robot_right_arm`. Each controls seven joints or its TCP via IK. The two
Dex3 hands use `robot_left_hand` and `robot_right_hand` separately. Confirm
per-side firmware finger order on hardware. The shared waist is **not**
part of either IK solve. `robot_torso` (waist yaw) and `robot_head` (pitch,
yaw) are absolute joint position groups, initially holding home.

`lift_height` is total extension in metres above the mechanical stop,
0–0.840. With `lock_lift=False`, `robot_lift` takes **one stage position**
0–0.420 m, not total extension: to target 0.60 m send 0.30. A coupled body
group broadcasts this scalar to both drives at up to 0.04 m/s per stage.
The stage2 = stage1 equality remains as a consistency constraint. If using
the packaged actuators directly, command the same position to both.

SDK slot 12 uses `height_mm = q × 0.003820 × 1000`. Hardware zero is 5 mm
above the mechanical stop: `lift_height = height_mm / 1000 + 0.005`.
Check against the simulation range before commanding: the last 5 mm of the
hardware software range (0–840 mm) exceed the simulation limit.

`R1D_SLOTS` is the sparse [R1-A-D joint guide](https://doc-cdn.unitree.com/37/1708/en/37_1708_en)
map, not an index into simulation state. Slots 2–11 and 14 are unused;
31–34 are for Dex1/Dex2-5, not Dex3. Angles below are radians, velocities
rad/s, efforts N·m (slides: m, m/s, N). Speeds are controller metadata,
not physical clamps. The arm reference speed for `rate_cap=True` is 0.4 rad/s.

| SDK slot L / R | Joint | Sim position range | Speed | Effort cap |
|---|---|---|---:|---:|
| 0 / 1 | wheel | continuous | 27.9 | 31.7 |
| 12 | lift, each stage | 0 to 0.420 | 0.04 | 3000 |
| 13 | waist yaw | ±0.6109 | 18.8 | 60 |
| 15 / 22 | shoulder pitch | −3.1416 to 2.0944 | 18.8 | 60 |
| 16 / 23 | shoulder roll | L −0.22689 to 2.4784; R −2.47849 to 0.2268 | 18.8 | 60 |
| 17 / 24 | shoulder yaw | ±1.9199 | 33.4 | 33 |
| 18 / 25 | elbow | −0.97564 to 2.1852 | 33.4 | 33 |
| 19 / 26 | wrist roll | ±1.9199 | 33.4 | 33 |
| 20 / 27 | wrist pitch | ±0.5236 | 37.7 | 10 |
| 21 / 28 | wrist yaw | ±1.5708 | 37.7 | 10 |
| 29 | head pitch | ±0.62832 | 33.4 | 33 |
| 30 | head yaw | ±2.0071 | 11 | 0.86 |

The stricter source wins: the URDF waist permits ±2.618, the SDK wrist roll
and pitch permit ±2.0944 and ±0.7854, wrist yaw agrees. We treat the URDF
right pitch upper 0.5326 as a typo for 0.5236. URDF slides allow 0.425 m.

## Simulation model

`scripts/prepare_r1d.py` converts the pinned BSD-3-Clause
[Unitree URDF](https://github.com/unitreerobotics/unitree_ros/blob/31d9427f0958d30d824a3a2b79603bf1c0b80fd0/robots/r1d_description/r1d.urdf)
to MJCF, removing both Dex1 subtrees (0.570772 kg each). Bare mass is
39.780 kg. The original inertias and collision meshes remain.

In **0.1.2**, visual triangles are grouped by finish, with colour masks on
the shoulder and elbow inserts and joint bands. The dark head visor covers
the camera locations; the camera frames are unchanged. The chest indicator
is not emissive. The lift model lacks the product's outer shrouds.

Home elbows are −0.8 rad to clear the worktop; other body joints start at
zero except for the chosen lift. Gains, damping and home are simulation
choices, not firmware settings.

The lift travels 0–840 mm. Two position drives (kp/kv 1200000/12000 each)
receive the same stage-coordinate command, with a 1:1 joint equality
(default solref 0.02 1). On both the bare arm pair and the Dex3 assembly,
peak inter-stage lag was 0.051 mm in a 3 s MuJoCo slew at 0.04 m/s per
stage (2 ms step, sampled at 100 Hz).

Locks use narrow limits (target ±0.0001 m or rad) and position holds for
stages and wheels; the locked second stage uses kp/kv 500000/4000.
All eight passive caster joints have stops and damping only. These are
approximate mechanical locks, not hard welds; the chassis itself is fixed.

## Excluded convex-hull contacts

Depth is maximum penetration at the zero pose, measured at seven lift heights.

| First link | Second link | Depth (mm) | Reason |
| --- | --- | ---: | --- |
| `base_link` | `Left_Wheel_link` | 65.28 | chassis hull fills wheel well |
| `base_link` | `Right_Wheel_link` | 65.28 | chassis hull fills wheel well |
| `base_link` | `front_left_caster_Yaw_link` | 35.30 | chassis hull fills wheel well |
| `base_link` | `front_left_caster_Roll_link` | 29.92 | chassis hull fills wheel well |
| `base_link` | `front_right_caster_Yaw_link` | 35.30 | chassis hull fills wheel well |
| `base_link` | `front_right_caster_Roll_link` | 29.92 | chassis hull fills wheel well |
| `base_link` | `rear_left_caster_Yaw_link` | 35.30 | chassis hull fills wheel well |
| `base_link` | `rear_left_caster_Roll_link` | 29.91 | chassis hull fills wheel well |
| `base_link` | `rear_right_caster_Yaw_link` | 35.30 | chassis hull fills wheel well |
| `base_link` | `rear_right_caster_Roll_link` | 29.92 | chassis hull fills wheel well |
| `lift_mount_link` | `lift_stage1_link` | 51.80 | nested lift slide inside mount hull |
| `left_wrist_roll_link` | `left_wrist_yaw_link` | 32.53 | nested wrist inside fork hull |
| `right_wrist_roll_link` | `right_wrist_yaw_link` | 32.54 | nested wrist inside fork hull |
