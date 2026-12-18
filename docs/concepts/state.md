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
| `coupling_active` | (N, C) bool | One activation flag per IR joint coupling, in IR order (local MuJoCo and MJWarp) |
| `body_pose`, `body_twist` | (N, B, 7), (N, B, 6) | Link poses and twists; **optional** |
| `actuator_target_pos`, `actuator_target_vel`, `actuator_effort` | (N, A) | Commanded targets per actuator, canonical actuator order |
| `controller` | node → (N, J) | Controller internal state, e.g. the IK warm start of an `EEFPoseController`; **optional** |
| `choice`, `active` | (N,) | Active slot choice; per-choice slot entity flag |
| `vertex_pos`, `vertex_vel`, `pos`, `vel`, `active` | | Deformables and particles (declared; no backend fills them on `main`) |

## Runtime joint couplings

For an entity with `AssetIR.couplings` on local CPU MuJoCo or standalone
MJWarp, use the **follower joint name** to toggle one equality for the next
physics solve. No joint coordinates are changed. Given a boolean environment
mask, pass one boolean per selected lane, in increasing row order:

```python
engaged = world.coupling_active("jar", "lid_lift", mask=mask)
world.set_coupling_active("jar", "lid_lift", engaged & keep_engaged, mask=mask)
```

Reads return an owned vector on the world's backend. Omit `mask` for all
lanes. `world.state()[entity]["coupling_active"]` carries the whole table;
its column names are the followers. `write_state`, recordings (including
L0), native checkpoints and MJWarp sidecar sync preserve the flags. Reset
re-engages the selected lanes. These controls are local-only and limited to
IR joint equalities, not welds or arbitrary native constraints. Other physics
backends raise `UnsupportedError` rather than silently ignoring the switch.

When transferring canonical state into a backend without this field,
`check_compatible` allows the missing key. The target writer drops all-True
flags but raises `UnsupportedError` before applying a packet with any False
flag. `StateReplay` and `write_record_state` interpret a missing field in
older recordings as all True. In contrast, `write_state` is a partial write:
omitting the field leaves the current coupling state untouched.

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
| **L0** kinematic | Root poses and twists, joint positions and velocities, coupling flags, body poses, slot choices, deformable vertices, particles | Yes |
| **L1** actuation | L0 plus actuator targets and controller state | Yes |
| **L2** native | Backend-specific integration buffers, model parameters, adapter and controller state | No; use the same scene and backend |

`select(state, "L0")` and `select(state, "L1")` (in `unienv_sim.state`) return the part of a state at a level, sharing the arrays.

## Native checkpoints

After compiling a local physics world, `world.native_state_space` describes its fixed-size checkpoint leaves.
`world.native_state(mask)` captures only `{"_native": {backend: …}}`, without constructing L0/L1 or
transferring physics arrays to host memory. `world.write_native_state(packet, mask)` restores the packed rows.
`world.state()` then derives L0/L1 when requested. `state(include_native=True)` is a compatibility alias
for returning both trees; prefer the native-only call in a capture loop. Older native packets with extra
identity leaves do not match this array schema.

Native state is loaded as-is. The caller is responsible for rebuilding the same scene and backend,
including the solver options, assets, sensors and controllers. The loader does not compare scene or model
identity, engine versions, or physics values. Loading a packet into a different scene with the same
array schema can succeed and gives undefined physics, not an error.

The loader checks the packet's keys, array shapes and dtypes before writing. MuJoCo and MJWarp
also check slot choice indices when the packet supplies them on the host. Device contents are not
validated. Restore only trusted snapshots, not hand-edited or untrusted native packets. Packet errors
raise `NativeStateMismatch`, with a `reason` and `path` for diagnosis. Portable writes and actuator
commands likewise expect valid numeric inputs; the device path does not check finite values or validate
that a quaternion is nonzero. Fixed-root twist and reload topology
fields can be echoed in snapshots, but they do not change a fixed velocity or reload choice. For
row-addressable backends the destination may have a different batch size if the mask selects the
same number of rows. Genesis exposes a single indivisible record with `whole_batch: true` and
`batch_size` metadata; its arrays must fit the destination batch. Omit `mask` on native calls to Genesis.
See the table for backend capability limits. Keys containing `/` or `%` are escaped as `%2F` and `%25` for HDF5 path components.

| Backend | Native restore |
| --- | --- |
| MuJoCo, MJWarp | Bit-identical portable state and tested sensor outputs across processes. The checkpoint retains last-solve inputs and reconstructs kinematics independently. Later MJWarp resimulation is subject to GPU reduction order. |
| MJX | Bit-identical L0/L1 restore across processes. Tested sensors and continuation were bitwise at the same batch width. A changed width can change floating-point reductions (1.9×10⁻¹⁵ N immediate contact residual, up to 9.4×10⁻⁴ rad/s next-step joint-speed residual in the independent probe). |
| Genesis | Exact for the tested rigid, slot-free, same-version, same-device, same-width batch. Packets must include per-solver input-staleness flags; 1.5.0 packets cannot be loaded. Separate CPU and CUDA processes reproduced L0/L1, controller state, native IMU and rigid net-force/point observations at restore and for eight further steps. Managed IMU, Range and opt-in ContactForce snapshots bridge the upstream sensor cache reset; raw native element handles and arbitrary node/renderer histories are not rewound. `Scene.reset(state, envs_idx)` can restore selected rigid integration state, but drops the last contact solve; masked L2 writes remain unavailable. |
| Isaac Lab Newton | **Approximated.** Records actual MJWarp warm starts and managed net contact/IMU samples on the verified rigid route. Fresh equal-origin restores matched L0/L1 and observations bitwise in the tested fixtures; continuation can vary at impact. A translated restore rounds on the destination float32 grid (for example 7.17×10⁻⁸ m immediately); the reviewer measured up to **1.8 mm** position error, **0.08 m/s** twist error and **15 m/s²** IMU error after a subsequent impact. These are measured residuals, not universal bounds. |
| Isaac Lab Kit / PhysX | **Refused.** The installed tensor API has no supported restart for hidden state, unlike the Newton route that retains actual solver warm-start memory. The public L0/L1 probe matched within 2×10⁻⁷; that path intentionally invalidates last-contact observations until the next solve. RepX export does not restore a live tensor solver. |

Renderer-only worlds, reference physics, and hosted physics do not expose L2. Requesting unavailable
native state raises `UnsupportedError` with a `world.native.state` decision. See the
[recording guide](../guides/recording.md#native-only-recording-and-two-pass-rendering) for persistent L2.

### Capture and restore cost

`python scripts/benchmark_native_state.py BACKEND` runs a box/floor contact scene with an actuated arm.
These are median warm end-to-end calls, in microseconds per **batch** (32 environments, three runs of
250 steps; CPU for MuJoCo, RTX PRO 6000 Blackwell Max-Q for the GPU backends). Bytes are per environment
per frame, before storage compression. Timings exclude compilation and I/O. The historical restore column preserves the original paired measurements before validation was simplified. Current-path spot checks below use a separate run.
See the [raw samples](../backends/data/native-state.json).

| Backend | Step + `native_state()`, before → after (µs) | Step + `state()`, after (µs) | Native restore + `state()`, historical (µs) | Portable B | Native B, before → after |
| --- | ---: | ---: | ---: | ---: | ---: |
| mujoco (default Contact) | 2,281.23 → 2,293.22 | 828.42 | 1,257.87 | 364 | 2,498 → 2,418 |
| mujoco (dense Contact opt-in) | 2,281.23 → 412.94 | 953.99 | 1,247.53 | 364 | 2,498 → 2,082 |
| mjwarp | 475.94 → 470.12 | 647.17 | 1,227.72 | 364 | 1,493 → 1,493 |
| mjx | 3,419.44 → 2,797.73 | 3,132.41 | 3,946.25 | 364 | 18,410 → 3,670 |
| isaaclab-newton | 1,073.52 → 1,538.35 | 914.93 | 2,248.05 | 196 | 2,557 → 2,658 |
| genesis (CPU, 1.4.6 → 1.5.0) | 3,215.32 → 6,885.33 | 1,711.45 | 9,399.68 | 364 | 13,496.44 → 12,561.56 |
| genesis (CUDA, 1.4.6 → 1.5.0) | 3,491.41 → 8,444.53 | 1,854.22 | 11,864.52 | 364 | 13,496.44 → 12,561.56 |

On MuJoCo CPU the old capture cost came mainly from Python copying each row's ragged contact arena and
calling `mj_contactForce` for each solved contact. Ordinary rigid `Contact` components can opt into the public dense `netforce` sensor at build (`native_force=True`). The
default still uses the lazy ragged reducer and adds no dense sensor to `step()`. Slots, flex and late-bound
components also use the ragged reducer. Fast MuJoCo L2 capture depends on the explicit opt-in.
MJWarp's benchmark already used integration state and a dense contact reduction;
its byte count is unchanged in this fixture. The new codec avoids copying empty buffers and does not include
derived motion/wrench inputs unless a declared sensor needs them. MJX now stores the integration fields
and the last-solve inputs used by observations, not the full `Data` PyTree. Restore runs a device-side
forward pass, then overlays the saved last solve without changing the integration history.

Genesis's table entries above are historical measurements before the 1.5 fused adapter capture.
On 1.5 the native boundary API saves only STATE (28 of the 153 rigid arrays in this fixture).
The adapter now pairs it with batched copies of the live INFO and DERIVED arrays, so it retains
runtime mass/inertia and the last solve without changing the full scene restore path. In a paired
32-row microbenchmark with a live mass edit, scene capture fell from **7.52 to 1.60 ms on CUDA**
and **5.36 to 0.48 ms on CPU**; every array was byte-identical. The new CUDA end-to-end medians
were **2.77 ms** step + native capture, **2.55 ms** step + portable state, and **13.47 ms** restore +
portable state. The earlier **8.44 ms** step + native capture was a separate run on the same fixture.
No restore speedup is claimed. The full batch packet is about **402 kB** before compression;
bytes per environment is an amortized value.

On the current MuJoCo-family path, the same benchmark measured `write_native_state()` + `state()` at
**1.23 ms** (MuJoCo CPU, default Contact), **1.33 ms** (dense Contact), **1.24 ms** (MJWarp CUDA) and
**6.17 ms** (MJX CUDA). The latter GPU measurements were on a shared machine; MJWarp ran on an RTX 3080.
Do not read these as speedup ratios against the historical table. In a separate controlled review isolating
`write_native_state()` without `state()`, the fastest MJWarp round fell from **2.44 ms** to **0.55 ms**,
and MJX fell from **10.60 ms** to **5.04 ms** after removing the semantic checks.

**Why restore costs more.** A 200-iteration Python profile of repeated restores of the same 32-row packet
using the earlier validation path showed that the difference is not all forward physics. MuJoCo CPU spent about 0.31 ms per restore in native
`Batch.forward`, 0.23 ms in packet validation (including schema traversal), and then performed the same
portable FK as an ordinary state read. MJWarp spent about 0.48 ms in the earlier validation path, 0.21 ms in per-leaf writes and 0.20 ms assembling the layout/views. The queued pose refresh
is needed, but its Python launch overhead was only about 0.04 ms. Caching the schema/views and batching
copies could reduce the overhead; array schema/index checks and derived transform refreshes remain. Profile intervals are instrumented and are not directly comparable with the benchmark table.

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

MuJoCo (CPU), MJWarp, MJX, and the Isaac Lab adapters (Newton, Kit and OvPhysX)
include `body_pose` for ordinary rigid bodies and articulations. Isaac copies
Lab's public link poses into the snapshot in canonical link order, relative to
the environment origin, with wxyz quaternions. A saved snapshot does not follow
later writes. As with other derived fields, `write_state` ignores supplied poses
for individual links; edit `root_pose` and `joint_pos` instead.

Native float32 poses need not be bit-identical to portable forward kinematics
(FK). For example, on a dual Marvin + Shadow rig, the maximum measured Newton
component differences were about 0.7 µm in position and 8.4 × 10⁻⁷ in quaternion
coordinates. These are measurements, not error bounds. When `body_pose` is
absent (e.g. an Isaac weld collapsed into a single body), `LinkPoseNode` uses
only the requested FK paths. Generic nodes for one entity share that computation
for the same snapshot within an environment step. `world.body_poses(entity, state)`
still returns the full table for the supplied snapshot.

Deformable mesh state uses world-space `vertex_pos` and `vertex_vel` of shape `(N, V, 3)`.
Particle systems use `pos` and `vel` of shape `(N, P, 3)` and an `active` mask of shape `(N, P)`.
`P` is the fixed capacity; inactive entries must not be compacted. State compatibility checks the canonical
rest geometry and particle family as well as shapes and dtypes. See [Deformables and particles](../design/index.md#deform).
