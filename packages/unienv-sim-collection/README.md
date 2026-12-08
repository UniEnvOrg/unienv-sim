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
