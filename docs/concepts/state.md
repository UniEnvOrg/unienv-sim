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
layout, per-row parameter schema and engine versions. It excludes the environment count, seed and runtime poses.
Geometry that is baked into the model, such as a flex rest placement, remains part of its identity.
MuJoCo and MJX include the compiled model options; MJWarp also includes its contact, CCD and Jacobian
capacities. Genesis fingerprints compiled solver options independently of the indivisible batch layout.
Newton fingerprints configured solver options and exposed per-world constraint capacities. A compatible
second process can restore a saved batch. On row-addressable backends the destination can have another
batch size if the mask selects the same number of rows. Genesis exposes a single indivisible record
with `whole_batch: true` and `batch_size` metadata; the fingerprint is independent of batch size,
but the payload cannot be resized or masked. The checkpoint carries a `controllers` tree; construct the same controllers and
sensor declarations before building the replay world. Scene files alone do not instantiate task code.
Controller and solved-sensor layouts are validated separately from the compiled-model fingerprint. Mismatched
packets or invalid integration/model values raise `NativeStateMismatch` before any write. Its `reason` and
`path` distinguish model, layout, format, schema and value errors. Observation leaves can retain documented
NaN or infinity sentinels. Native field names are backend-specific. Keys containing `/` or `%` are escaped as `%2F` and `%25`
so they remain single components when written to HDF5.

| Backend | Native restore |
| --- | --- |
| MuJoCo, MJWarp | Bit-identical portable state and tested sensor outputs across processes. The checkpoint retains last-solve inputs and reconstructs kinematics independently. Later MJWarp resimulation is subject to GPU reduction order. |
| MJX | Bit-identical L0/L1 restore across processes. Tested sensors and continuation were bitwise at the same batch width. A changed width can change floating-point reductions (1.9×10⁻¹⁵ N immediate contact residual, up to 9.4×10⁻⁴ rad/s next-step joint-speed residual in the independent probe). |
| Genesis 1.4.6 | Exact for the tested rigid, slot-free, same-device, same-width batch. Separate CPU and CUDA processes reproduced L0/L1, controller state, native IMU and rigid net-force/point observations at restore and for eight further steps. Managed IMU, Range and opt-in ContactForce snapshots bridge the upstream sensor cache reset; raw native element handles and arbitrary node/renderer histories are not rewound. |
| Isaac Lab Newton | **Approximated.** Records actual MJWarp warm starts and managed net contact/IMU samples on the verified rigid route. Fresh equal-origin restores matched L0/L1 and observations bitwise in the tested fixtures; continuation can vary at impact. A translated restore rounds on the destination float32 grid (for example 7.17×10⁻⁸ m immediately); the reviewer measured up to **1.8 mm** position error, **0.08 m/s** twist error and **15 m/s²** IMU error after a subsequent impact. These are measured residuals, not universal bounds. |
| Isaac Lab Kit / PhysX | **Refused.** The installed tensor API has no supported restart for hidden state, unlike the Newton route that retains actual solver warm-start memory. The public L0/L1 probe matched within 2×10⁻⁷; that path intentionally invalidates last-contact observations until the next solve. RepX export does not restore a live tensor solver. |

Renderer-only worlds, reference physics, and hosted physics do not expose L2. Requesting unavailable
native state raises `UnsupportedError` with a `world.native.state` decision. See the
[recording guide](../guides/recording.md#native-only-recording-and-two-pass-rendering) for persistent L2.

### Capture and restore cost

`python scripts/benchmark_native_state.py BACKEND` runs a box/floor contact scene with an actuated arm.
These are median warm end-to-end calls, in microseconds per **batch** (32 environments, three runs of
250 steps; CPU for MuJoCo, RTX PRO 6000 Blackwell Max-Q for the GPU backends). Bytes are per environment
per frame, before storage compression. Timings exclude compilation and I/O. See the [raw samples](../backends/data/native-state.json).

| Backend | Step + `native_state()`, before → after (µs) | Step + `state()`, after (µs) | Native restore + `state()`, after (µs) | Portable B | Native B, before → after |
| --- | ---: | ---: | ---: | ---: | ---: |
| mujoco (default Contact) | 2,281.23 → 2,293.22 | 828.42 | 1,257.87 | 364 | 2,498 → 2,418 |
| mujoco (dense Contact opt-in) | 2,281.23 → 412.94 | 953.99 | 1,247.53 | 364 | 2,498 → 2,082 |
| mjwarp | 475.94 → 470.12 | 647.17 | 1,227.72 | 364 | 1,493 → 1,493 |
| mjx | 3,419.44 → 2,797.73 | 3,132.41 | 3,946.25 | 364 | 18,410 → 3,670 |
| isaaclab-newton | 1,073.52 → 1,538.35 | 914.93 | 2,248.05 | 196 | 2,557 → 2,658 |
| genesis (CPU) | 6,381.54 → 3,215.32 | 2,012.46 | 12,012.18 | 364 | 13,496 → 13,496 |
| genesis (CUDA) | 10,720.24 → 3,491.41 | 1,854.07 | 11,267.25 | 364 | 13,496 → 13,496 |

On MuJoCo CPU the old capture cost came mainly from Python copying each row's ragged contact arena and
calling `mj_contactForce` for each solved contact. Ordinary rigid `Contact` components can opt into the public dense `netforce` sensor at build (`native_force=True`). The
default still uses the lazy ragged reducer and adds no dense sensor to `step()`. Slots, flex and late-bound
components also use the ragged reducer. Fast MuJoCo L2 capture depends on the explicit opt-in.
MJWarp's benchmark already used integration state and a dense contact reduction;
its byte count is unchanged in this fixture. The new codec avoids copying empty buffers and does not include
derived motion/wrench inputs unless a declared sensor needs them. MJX now stores the integration fields
and the last-solve inputs used by observations, not the full `Data` PyTree. Restore runs a device-side
forward pass, then overlays the saved last solve without changing the integration history. Genesis 1.4.6
uses the fused upstream boundary read for eligible rigid batches, but keeps the entire upstream layout,
including solver workspace. Capture is about 2× faster on CPU and 3× on CUDA than the unfused path in
this fixture, and still slower than portable state. Its 431,886-byte packet is indivisible: bytes per
environment is an amortized value. Restore still uses the scene-level API that restores solver flags and
refreshes sensor/recorder lifecycle, not a bare boundary tensor load. The CPU restore measurement also
includes the new packet validation and is slower than before; the faster capture does not speed up restore.

**Why restore costs more.** A 200-iteration Python profile of repeated restores of the same 32-row packet
showed that the difference is not all forward physics. MuJoCo CPU spent about 0.31 ms per restore in native
`Batch.forward`, 0.23 ms in packet validation (including schema traversal), and then performed the same
portable FK as an ordinary state read. MJWarp spent about 0.48 ms in validation (including the identity
check), 0.21 ms in per-leaf writes and 0.20 ms assembling the layout/views. The queued pose refresh
is needed, but its Python launch overhead was only about 0.04 ms. Caching the schema/views and batching
copies could reduce the overhead; validation of a foreign packet and refreshing the derived transforms
are still required. Profile intervals are instrumented and are not directly comparable with the benchmark table.

### Snapshot ablation

The conformance fixture can also measure the effect of zeroing one checkpoint field at a time without
changing the schema. Run it once in `capture` mode and then in `ablate` mode (both use two environments);
replace `BACKEND` with `mujoco`, `mjwarp` or `mjx`:

```sh
python -m unienv_sim.conformance._native_state_process capture BACKEND /tmp/native-sample.npz
python -m unienv_sim.conformance._native_state_process ablate BACKEND /tmp/native-sample.npz
```

Position, velocity, control, and mocap affect either the immediate L0/L1 result or its continuation.
The filtered-actuator conformance branch separately checks nonzero activation memory. On the MJX
fixture the unchanged two-row control was bit-identical through the next step. Zeroing `qacc_warmstart`
changed next-step joint speed by 1.79×10⁻⁷ rad/s. Zeroing `efc_force` changed the contact force by
24.30 N and tactile pressure by 151.88 Pa; zeroing `sensordata` changed specific force by 9.72 m/s².
Several Newton–Euler inputs changed the wrench. `xipos` and `xmat` did not affect this fixture's wrench:
the installed reader consumes them for external body forces and equality constraints respectively. Zero-width fields and fields not exercised by a given fixture (for example applied world
wrenches and user data) are not evidence for deleting a nonempty integration field. GPU resimulation
and a change in compiled batch width are separate from bitwise comparisons of the restored frame.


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
