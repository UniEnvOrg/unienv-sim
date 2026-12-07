# State

A world's state is a **nested dictionary keyed by entity name, then field**, with batched arrays at the leaves:

```text
state = {
    "arm":  {"root_pose": (N, 7), "root_twist": (N, 6),       # world frame, xyz + wxyz
             "joint_pos": (N, nq), "joint_vel": (N, nv),      # canonical joint order
             "actuator_target_pos": (N, A), ...,              # canonical actuator order
             "body_pose": (N, B, 7)},                         # optional
    "cube": {"root_pose": (N, 7), "root_twist": (N, 6)},
}
```

`world.state()` returns it; `world.state_space` is the UniEnv `DictSpace` that describes it, with names, units and frames in each leaf's metadata. `world.write_state(subtree, mask)` writes any subtree.

## Why a nested dictionary

- A scene's state is exactly its entities. Optional fields (`body_pose`, particles) exist only where a backend fills them.
- Partial reads and writes are subtrees: `world.write_state({"cube": {"root_pose": pose}})`.
- UniEnv's spaces, replay buffers, transformations and remote execution already work on nested dictionaries.

The nesting stops at the field. Joints, bodies and actuators are arrays in canonical order with their names in the space metadata, never one key per joint, so state stays batched and fast.

## Fields

The field names are constants in `unienv_sim.state.fields`:

| Field | Shape | Meaning |
| --- | --- | --- |
| `root_pose` | (N, 7) | Root position and wxyz quaternion, world frame |
| `root_twist` | (N, 6) | Root linear and angular velocity, world frame |
| `joint_pos`, `joint_vel` | (N, nq), (N, nv) | Generalized coordinates in canonical joint order |
| `body_pose`, `body_twist` | (N, B, 7), (N, B, 6) | Link poses and twists; **optional** |
| `actuator_target_pos`, `actuator_target_vel`, `actuator_effort` | (N, A) | Commanded targets per actuator, canonical actuator order |
| `controller` | node → (N, J) | Controller internal state, e.g. the IK warm start of an `EEFPoseController`; **optional** |
| `choice`, `active` | (N,) | Active slot choice; per-choice slot entity flag |
| `vertex_pos`, `vertex_vel`, `pos`, `vel`, `active` | | Deformables and particles (declared; no backend fills them on `main`) |

## Generalized coordinates

Joints follow MuJoCo's generalized coordinates. Each joint takes a fixed number of position and velocity coordinates:

| Joint type | q | v |
| --- | --- | --- |
| revolute, continuous, prismatic | 1 | 1 |
| spherical | 4 (wxyz) | 3 (angular velocity, child frame) |
| planar | 3 (x, y, θ) | 3 |
| floating (inside an articulation) | 7 | 6 |
| fixed | 0 | 0 |

The `joint_pos` metadata carries `joint_names` and `joint_slices`, `name -> [q_start, q_len, v_start, v_len]`. A floating base is `root_pose` / `root_twist`, not a joint.

## Levels

| Level | Contents | Crosses backends? |
| --- | --- | --- |
| **L0** kinematic | Root poses and twists, joint positions and velocities, body poses, slot choices, deformable vertices, particles | Yes |
| **L1** actuation | L0 plus actuator targets and controller state | Yes |
| **L2** native | Backend-specific integration buffers, model parameters, adapter and controller state | No, same compiled model and engine versions only |

`select(state, "L0")` and `select(state, "L1")` (in `unienv_sim.state`) return the part of a state at a level, sharing the arrays.

## Native checkpoints

After compiling a local physics world, `world.native_state_space` describes its fixed-size checkpoint leaves.
`world.native_state(mask)` captures only `{"_native": {backend: …}}`, without constructing L0/L1 or
transferring physics arrays to host memory. `world.write_native_state(packet, mask)` restores the packed rows.
`world.state()` then derives L0/L1 when requested. `state(include_native=True)` is a compatibility alias
for returning both trees; prefer the native-only call in a capture loop. An older live-world checkpoint with a
random UUID cannot be read by the new format.

The checkpoint fingerprint covers the native model, compiler/solver options, canonical actuator and slot
layout, per-row parameter schema and engine versions. It excludes the environment count. A compatible
second process may restore a saved batch into another batch size using a destination mask with the same
number of selected rows. The checkpoint carries a `controllers` tree; construct the same controllers and
sensor declarations before building the replay world. Scene files alone do not instantiate task code.
Native field names are backend-specific. Keys containing `/` or `%` are escaped as `%2F` and `%25`
so they remain single components when written to HDF5.

| Backend | Native restore |
| --- | --- |
| MuJoCo, MJWarp, MJX | Bit-identical portable state and tested sensor outputs across processes. A separate contact solve at the integrated pose is **not** the previous substep's contact sample: where necessary the checkpoint retains last-solve inputs and reconstructs kinematics independently. On MJWarp, later resimulation is subject to GPU reduction order. |
| Isaac Lab Newton | Approximate. Saves public Newton `State` / `Control` and runtime model/adapter data. Repositioning to a different clone involves float32 translation. Solver warm starts are unavailable; last-step contact, acceleration and incoming wrench samples are invalid until the next step. |
| Isaac Lab Kit/PhysX | No native checkpoint. Portable L0/L1 is supported but the public tensor view cannot restore the solver's last contact manifold or warm start. |

Renderer-only worlds, reference physics, and hosted physics do not expose L2. Requesting unavailable
native state raises `UnsupportedError` with a `world.native.state` decision. See the
[recording guide](../guides/recording.md#native-only-recording-and-two-pass-rendering) for persistent L2.

### Capture and restore cost

`python scripts/benchmark_native_state.py BACKEND` runs a box/floor contact scene with an actuated arm.
These are median warm end-to-end calls, in microseconds per **batch** (32 environments, three runs of
250 steps; CPU for MuJoCo, RTX PRO 6000 Blackwell Max-Q for the GPU backends). Bytes are per environment
per frame, before storage compression. Timings exclude compilation and I/O. See the [raw samples](../backends/data/native-state.json).

| Backend | Step + `state()` (µs) | Step + `native_state()` (µs) | Native restore + `state()` (µs) | Portable / native bytes |
| --- | ---: | ---: | ---: | ---: |
| mujoco | 833.80 | 2281.23 | 1119.88 | 364 / 2,498 |
| mjwarp | 674.15 | 475.94 | 1233.34 | 364 / 1,493 |
| mjx | 3291.49 | 3419.44 | 5349.01 | 364 / 18,410 |
| isaaclab-newton | 913.79 | 1073.52 | 2095.71 | 196 / 2,557 |

## Masks

Environment selection is a boolean mask of shape `(num_envs,)`, as in UniEnv's masked `reset`. `write_state`, `set_actuator_targets` and `state` take an optional `mask`; values for a mask hold only the selected rows, in env order, and `state(mask=...)` returns only those rows.

## The compatibility rule

A state recorded on backend A can be written to backend B when, ignoring `_native` and optional fields, **every key A's state carries exists in B's `state_space` with the same shape, dtype and semantic metadata** (names, units, frame, rotation, joint slices, actuator names). It is a space comparison, done before anything is written:

```text
check_compatible(source_space, target_space) -> CompatibilityReport(ok, mismatches)
```

Mismatches are reported key by key, never guessed. Optional fields that the target fills but the source lacks are recomputed by the target; for example a backend that does not fill `body_pose` gets link poses from the core's forward kinematics (`world.body_poses(entity)`).

## Example

```python
--8<-- "examples/state_and_compat.py"
```

Output:

```text
arm {'actuator_effort': (3, 2), 'actuator_target_pos': (3, 2), 'actuator_target_vel': (3, 2), 'body_pose': (3, 4, 7), 'joint_pos': (3, 2), 'joint_vel': (3, 2), 'root_pose': (3, 7), 'root_twist': (3, 6)}
('shoulder', 'elbow') SpaceMetadata({'shoulder': [0, 1, 0, 1], 'elbow': [1, 1, 1, 1]}) ('rad', 'rad')
('bend', 'raise')
['body_pose', 'joint_pos', 'joint_vel', 'root_pose', 'root_twist']
[[ 0.    0.15]
 [ 0.4  -0.3 ]
 [ 0.2   0.1 ]]
(2, 2)
reference -> mujoco: True []
mujoco -> reference: True
True
```

The elbow of this arm starts at 0.15 rad, the MJCF joint's reference position. MuJoCo fills `body_pose` (its `body_pose_in_state` capability); the reference backend does not, and the rule ignores the optional field in both directions. [Recording and Replay](../guides/recording.md) uses the same rule to replay a MuJoCo recording on another backend.

Deformable mesh state uses world-space `vertex_pos` and `vertex_vel` of shape `(N, V, 3)`.
Particle systems use `pos` and `vel` of shape `(N, P, 3)` and an `active` mask of shape `(N, P)`.
`P` is the fixed capacity; inactive entries must not be compacted. State compatibility checks the canonical
rest geometry and particle family as well as shapes and dtypes. See [Deformables and particles](../design/index.md#deform).
