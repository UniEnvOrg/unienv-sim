# UniEnv Sim Collection

Portable reference policies built on UniEnv's `FuncPolicy` and the XBArray compute interface.
A policy does not call the simulator or controller: it reads observed poses and returns an action
in the space's advertised controller convention.

```python
from unienv_sim_collection.policies import ObsMap, RefPolicy, goto

# Batched env with an EEF Box action and a world-frame TCP observation at "tcp".
policy = RefPolicy.from_env(env, goto((.4, 0, .3, 1, 0, 0, 0), max_lin=.15), ObsMap(tcp={"arm": "tcp"}))
context, obs, _ = env.reset()
policy.reset(context, obs)
for _ in range(250):  # or use the task's rollout horizon
    action = policy.get_action()
    obs, *_ = env.step(action)
    policy.observe_transition(action, obs, .02)  # pass the environment's actual control interval
```

Use `RefFuncPolicy.from_env` for explicit, JIT-compatible state. A policy needs full batches even
on a masked reset. `Graph.then` chains successful exits; `via=` rewires one phase, and `embed()`
namespaces reusable graphs. `Fn` and `Check` read observations and state, and must be pure and defined
on the full batch (even inactive rows). `Carry` stores the grasp transform at entry and follows a
world pose, observation, callback, or reset-initialized slot for the destination. Pose commands
are in world coordinates, xyz + wxyz. A base-frame action needs a world-frame base-pose observation;
`PoseObservation` also accepts the position/orientation pair emitted by `LinkPoseNode`.

A motion phase controls one TCP and holds all other TCPs at their last commands. Motion terminals
hold the last pose command. `repeat()` takes an entire action (broadcast across rows or already
batched). A repeat-only program keeps emitting its last action after success. When a motion graph
leaves a raw repeat, it resumes from the measured pose and gripper positions. Wrap independent
programs as `RefPolicy(Combined({"left": left, "right": right}))` to emit disjoint action keys.

For an optional diagnostic, pass `camera_pose`, `intrinsics=(fx, fy, cx, cy)`, and metric
`depth` to `RefPolicy.visualize_action(rgb, obs, action, ...)`. It projects the active target
and commanded TCP axes onto the frame without reading the simulator. This is not part of rollout.

## Tracking verification

Run `python -m pytest packages/unienv-sim-collection/tests` with the collection, MuJoCo, Torch CPU
and JAX CPU installed. The tracking test needs no downloaded robot assets by default. To use the
Menagerie FR3, pass `--fr3 /path/to/franka_fr3/fr3.xml`. In a backend's own environment, select
it with `--collection-backend=<name>` and run `test_goto.py` directly, in a fresh process. Kit
can mistake short pytest flags such as `-m` for Kit options; select the test file, not a marker.

## Tabletop scenes

```python
from unienv_sim import SceneSpec, make_world
from unienv_sim_collection.scenes import TabletopRecipe, hdri_lighting

world = make_world(SceneSpec(0.02), physics="mujoco")
recipe = TabletopRecipe(lighting=hdri_lighting(["/path/to/studio.hdr"], intensity=350, rotation=0))
handles = recipe.build(world, outputs={"rgb": "mujoco.filament", "depth": "mujoco.filament"})
spawn = handles.table.top.inset(0.1).pose_dist(z=0.04)
# Use spawn as ObjectSpec.pose before freezing the scene. Use
# handles.table.edge_pose("south", 0.1) for a robot base facing inwards.
```

The table is a fixed compound of five boxes, with each leg on its own named
welded link so Nyx can address it. Its pose is at the centre of its base;
`TableHandle.top` is the tabletop surface. Region extents and insets are local to the
upright rectangle; position and relative yaw are continuous, independent samples.
The plane is flat at z=0 with a 12 m × 12 m authored extent. Backends choose
the collision realization (Newton uses a thin kinematic box under the surface).
Pass an embodiment and/or authored `ObjectSpec`s to the recipe to place them before the
cameras are contributed. Catalog-based clutter and tasks are separate build stages.

A ZED calibration selects `zed_mini`, `zed2i_wide` or `zed2i_narrow` and `HD2K`,
`HD1080`, `HD720` (default), or `WVGA`. A mounted camera pose is link-local and uses
OpenCV axes. Near/far clips are legacy rendering limits, not hardware depth masking.
`goal_marker(world, source, owner="goal")` draws only to a subscribed viewer or
`rgb_debug`; call it after enabling the debug output. It does not add a collider.

HDRIs use local `.hdr`/lat-long paths until the asset-package resolver is available.
The same sampled texture and rotation supply both the light and the visible dome.
Use a fixed rotation when a shared renderer sky is required. On Kit RTX with multiple
clones, a light-sampled dome cannot be combined with analytic lights that vary across
clones; keep those analytic lights uniform, or remove the sampled dome. Renders may
use the backend's recorded lighting fallbacks; identical geometry is not a promise of
pixel or illumination equality.

Run the S1 acceptance with `python -m pytest packages/unienv-sim-collection/tests/test_scenes.py
--collection-backend=<name>` in that runtime's interpreter. It creates a small HDRI if
none is supplied. Pass `--scene-hdri=/path/to/studio.hdr --scene-frames=/path/to/output`
for RGB/depth evidence and optionally `--scene-renderer=genesis.nyx` (Nyx RGB with raster
metric depth and IDs) or `--scene-renderer=blender.cycles` (split rendering).
