# Collection examples

Run these from a checkout with `unienv-sim-collection[assets,grasps,keypoints]`,
`unienv-sim[hdf5]` and a simulator plugin installed. MuJoCo is the default;
its camera examples use software Vulkan (Mesa lavapipe), so they don't need a
GPU. Each example writes one local episode. With `--verify`, it also tests
same-seed resets and a one-row reset in a moving two-environment batch, then
runs the recorded actions in two fresh one-row environments and compares the
state, reward and success traces. A third replay sends no new targets and must
never succeed. The native engine state is not used as a shortcut for replay.

```sh
cd packages/unienv-sim-collection/examples
python cluttered_table_fr3_robotiq.py /tmp/clutter-episode --verify
python pickplace_fr3_robotiq.py /tmp/pick-place-episode --verify
python room_open_drawer_fr3.py /tmp/drawer-episode --verify
python keypoint_tracking_demo.py /tmp/keypoints-episode --verify
```

| Example | What success measures |
|---|---|
| `cluttered_table_fr3_robotiq.py` | The cube clears the table while both pads on the Robotiq still grip it; the distractors are sampled by `Clutter`. |
| `pickplace_fr3_robotiq.py` | The robot places and releases the cube at a sampled target and the cube comes to rest. |
| `room_open_drawer_fr3.py` | The measured drawer opening crosses the task target; the controller pulls the handle along the prismatic axis. |
| `keypoint_tracking_demo.py` | At least six tracked surface points on the target box are visible when its slide reaches the commanded endpoint. All three boxes move through ordinary actuator actions. |

Robot examples default to the public DROID-clocked `fr3__robotiq_2f85@0.3.1`
(`sha256:961a2d064b122300c93ee280c054668515f8f3084db922cbea3aa8bb977daa4f`),
with FR3 `0.2.0` and Robotiq `0.3.0` at the authored open home. `Embodiment.from_assembled`
transforms `frame.approach` and `frame.open` from the hand's mount into the
exported TCP frame. `--robot-ref` accepts another public package ref with the
same interfaces, including a `local://` ref from a staged tree.

For the room demo, stage the [public S5 pilot](../../../library/layouts/README.md)
with its pinned shell and drawer dependencies available to the asset resolver.
Set `UNIENV_SIM_ASSETS_LOCAL` to the staged local library root, or give its
resolved layout ref via `--room-ref`. The demo rotates the room and raises the
cabinet on a small plinth to give the gripper a clear side-on approach. The
policy ranks both jaw directions at horizontal and downward inclinations
around the cylindrical handle, accounting for panel clearance and pregrasp
IK joint limits. The pull still follows the measured drawer slide axis.
No RoboCasa, Tianji or other non-commercial assets are used.

`--snapshot /tmp/frame.png` writes an optional diagnostic: the robot examples
project depth-tested goal, command, measured TCP and selected-grasp axes when
available; the keypoint demo marks visible and occluded samples. Rendering a
snapshot is separate from recording actions. For keypoints, the numerical
observations are included in the episode even when no image is requested.

Licences and attribution for package parts and the example's analytic assets
are stored in the recording's build report (`assets_provenance`). To inspect
that recording's licence evidence:

```sh
unienv-sim-assets licenses /tmp/pick-place-episode/env-0-*
```

The B7 acceptance uses the same example builders and verification function:
`pytest tests/test_examples.py --collection-backend=mujoco` from the collection
root. It runs offline. Cache the release packages first, and stage the room
pilot, or set `UNIENV_SIM_X1_ROBOT_REF` and `UNIENV_SIM_X1_ROOM_REF` to their
staged public refs. The three robot demos skip if their packages aren't
available offline. The analytic keypoint example requires no asset download.

## Towel fold benchmark

Unlike the recording demos, this benchmark uses only procedural geometry,
Pillow and the selected simulator. From this directory, run each command in
its corresponding plugin environment:

```sh
python benchmark_towel_fold.py mujoco --envs 2 --out results
python benchmark_towel_fold.py isaaclab-newton --envs 2 --out results
python benchmark_towel_fold.py genesis --envs 2 --out results
```

`towel_scene()` builds an unpinned towel and two floating jaws; `drive(world, t)`
writes only the jaw poses and twists before each physics step. `TowelFoldTask`
scores the settled cloth, not contact with the gripper. Each `results/<backend>/`
contains `metrics.json` (one row per environment) and four camera frames for
row zero. The Newton run uses OVRTX for two-sided cloth lighting. Pass
`--newton-renderer warp` to run without OVRTX; Warp retains flat triangle
normals even on the towel’s back, so the folded layer may look dark.
See [metrics and comparison](../../../docs/design/index.md#towel-fold).
