# Sensor nodes

Sensor nodes own the observation contract, not the simulator. The composer uses the native override if one is registered; `impl="generic"` forces the derived implementation and `impl="unienv-sim-mujoco"`, for example, requires that distribution's native implementation. A native implementation contributes [native elements](native-elements.md) during construction. The observation space records `computed="native"` or `"derived"` and `world.build_report()["sensors"]` records the chosen configuration. Noise, latency and dropout are separate wrappers, not part of these nodes.

```python
--8<-- "examples/sensor_nodes.py"
```

Output:

```text
specific force: [[0.   0.   9.81]]
joint effort shape: (1, 1)
selection: {'imu': 'native', 'effort': 'derived'}
```

## Contracts

All arrays start with the batch dimension. Mounts name an ordinary rigid `(entity, link)` and an optional local `Pose` (metres and unit **wxyz** quaternion). Axis vectors and local output coordinates refer to the resulting sensor frame. Read dynamic signals after stepping; for example, derived IMU acceleration and derived taxel pressure are NaN until the first control step after reset.

| Node | Output | Definition |
| --- | --- | --- |
| `IMUNode` | `specific_force (N,3)`, `angular_velocity (N,3)`, `orientation (N,4)` | Proper acceleration `a − g` in m/s², right-handed angular velocity in rad/s (both in sensor coordinates), and sensor-to-world orientation in **wxyz**. Stationary upright reads +9.81 m/s² on +Z in Earth's gravity. Derived acceleration differences the mounted point's world velocity across the control interval; native values are the simulator's sampled readings. |
| `ForceTorqueNode` | `wrench (N,6)` | Parent-on-child transmitted wrench across a non-root link's cut. Force `(Fx,Fy,Fz)` in N then moment `(Tx,Ty,Tz)` in N·m, about the sensor origin and expressed in its frame. A supported stationary hanging mass reads upward force. This is not a net contact-force sensor. |
| `JointTorqueNode` | `effort (N,J)` | Total applied actuator effort at the selected scalar joints, in canonical joint order and sign (torque in N·m for hinges, force in N for slides). It excludes separate passive joint damping, armature inertia and external constraints. It reports the load on an actuator holding position, not the torque gravity would induce on an unactuated joint. |
| `JointForceNode` | `force (N,J)` | Solver generalized force, separate from `effort`. Uses the same scalar joint selectors, canonical order, units and axis sign as `JointTorqueNode`. Choose `quantity="smooth"` (default), `"constraint"` or `"projected"` as supported below. |
| `RangeNode` | `range (N,R)` | Distance in metres along each sensor-local ray in caller order, from the sensor origin against collision geometry (not the visual asset and not the mounting link). Directions are normalized. `+inf` denotes a miss or a distance above `max_range`. |
| `TactileNode` | `pressure (N,ny,nx)` | Positive compressive pressure in Pa, defined by the planar taxel grid below. |
| `ClothContactNode` | `force (N,3)`, `normal_load (N,1)` | Resultant world-frame contact force on one rigid link from one cloth, and sum of compressive normal loads (both N). |

### Geometric lidar

Rendered lidar is not offered because the OVRTX setting that keeps cameras isolated across environments makes lidar miss its own targets, while the other setting exposes neighbouring environments.

```python
from unienv_sim.nodes import RangeNode, lidar_directions

rays = lidar_directions(horizontal=(-90, 90), resolution=0.5, elevations=[-8, -2, 0, 5])
scan = RangeNode(world, "lidar", mount=("robot", "base"), directions=rays, max_range=50)
```

`lidar_directions()` returns unit vectors with +X forward, +Z up, and azimuth increasing toward +Y. All angles are in degrees. The default scan is one full circle from −180°, spaced by 0.4°, for each of 16 channels uniformly spanning −15° to +15°. A partial sector includes its upper limit if it lands on a step; a full circle does not repeat its first ray. Set `vertical=(low, high)` and `channels=n` for uniform elevations (one channel uses the midpoint), **or** use `elevations` for explicit angles. All azimuths for the first channel come first, then the second channel, and so on.

In scenes with `park` or `reload` object slots, automatic selection uses the derived raycaster. Each row sees only its active choice; empty slots cannot be hit. Explicit native providers, native slot mode and deformables remain unsupported in this combination. The mount must still be an ordinary rigid object or robot.

### Cloth contact

`ClothContactNode(world, "grip", cloth="towel", mount=("hand", "finger"))`
selects a cloth and a rigid link. Use one node per finger. `normal_load > 0` detects
loaded contact even when opposing forces cancel. This is a whole-link measurement,
not a taxel, proximity estimate or attachment force. Both readings are NaN until
the first physics step after build, reset or a portable state write; no contact
after a solve gives zero. **MuJoCo CPU only**: the adapter filters the last
solved flex–geom contacts and sums their forces. Other backends, including
Genesis PBD and Isaac Lab's coupled Newton solver, raise `UnsupportedError`
rather than reporting unfiltered rigid forces.

### Taxel region

A pad is a surface region of **one link**, not new collision geometry. Its XY plane is centered at its `pose`, with outward normal +Z. Match it to the link's collision surface. `size=(width_x,height_y)` and `shape=(ny,nx)` define uniformly sized taxels; indices increase along the corresponding positive axes from the lower-left corner. For example, a 2 by 2 grid has its positive-X, positive-Y taxel at `[1,1]`. Bounds in X and Y are lower-inclusive and upper-exclusive. A contact point is counted only if it lies within `abs(local_z) <= depth/2` and belongs to that link. Its force **on the link** contributes `max(0, -Fz)` to the unique taxel containing that point. Divide its total compression by taxel area to get pressure. The sum of the loaded taxels times their areas gives the resolved normal load on the pad. Depth only gates point acceptance; it is not material compliance. No shear channel is currently exposed.

### Backend limits

| Backend | IMU | Force/torque | Joint effort | Range | Tactile |
| --- | --- | --- | --- | --- | --- |
| MuJoCo | Native / derived | Native / derived | Native / derived | Native (restricted) / derived | Derived |
| MJWarp | Native / derived | Native / derived | Native / derived | Native (restricted) / derived | Derived |
| MJX | Native / derived | Native / derived | Native / derived | Native (restricted) / derived | Derived (JAX only) |
| Genesis | Native / derived | Derived estimate | Derived | Native (restricted) / derived | Derived |
| Isaac Lab on Newton | Native / derived | Native | Native | Native (restricted) / derived | Derived (MuJoCo contacts) |
| OvPhysX | Native / derived | Native | — | Derived | — |
| Reference (testing) | — | — | — | Derived | — |

MuJoCo-family native rangefinders use ray visibility, not collision masks. They require visible colliders and invisible non-colliders apart from the excluded mounting link. Use a compatible backend-supplied MJCF or force `impl="generic"` with converted or separate visual assets. MJX’s JAX solver additionally requires at least one movable degree of freedom in the scene. Genesis requires a collision-free mounting link and no materials opted into visual ray casting for the native version. Range nodes reject scenes with deformable or particle entities. The derived Warp raycaster uses the asset's rigid collision geometry; curved primitives are tessellated, planes intersected analytically, and convex decompositions are rejected rather than approximated as one shape. Install `unienv-sim[sensors]` when using it outside a simulator environment with Warp and mesh support.

`JointForceNode(world, "load", entity="arm", joints=["elbow"], quantity="smooth")` ports legacy Genesis `joint_torque`. It reads unconstrained generalized force: actuator and passive terms minus the dynamics bias (including gravity). Genesis's public API excludes externally applied forces as well as contacts and constraints; the MuJoCo `qfrc_smooth` term can also include externally applied forces. Legacy `joint_motor_torque` corresponds to `JointTorqueNode`'s separate `effort` output (`get_dofs_control_force` on Genesis). For a stationary gravity-compensated arm, `smooth` is near zero but `effort` still includes the holding torque. Both use N·m for hinges and N for slides.

| Backend | `JointForceNode` quantities |
| --- | --- |
| MuJoCo, MJWarp, MJX | `smooth` (`qfrc_smooth`), `constraint` (`qfrc_constraint`, including contacts and joint limits) |
| Genesis | `smooth` (`get_dofs_force`) |
| Isaac Lab on PhysX, including OvPhysX | `projected` (native DOF-projected joint force; OvPhysX requires GPU feedback) |
| Isaac Lab on Newton | None. `JointTorqueNode` reads applied actuator effort for single native servos, and `ForceTorqueNode` reads incoming articulated-link wrenches. |

Unavailable quantities raise `UnsupportedError`; a valid zero is not used to stand in for missing feedback. A `projected` reading is the component of incoming joint force along the motion axis, not a substitute for `smooth`, `constraint`, or isolated actuator effort. Use `ForceTorqueNode` for a six-axis wrist-style measurement at an uncollapsed articulation cut on Isaac.

Genesis's native `ContactForce` is not a joint-cut wrench. Its native `JointTorque` includes passive effort and armature terms outside this node's contract; the raw `joint_torque` native element exposes shaft effort as a separate measurement, not as a `JointTorqueNode` provider. MuJoCo `touch` and Genesis's model-driven tactile sensors do not implement the projected, disjoint contact bins above; raw native sensors can still be added explicitly for backend-specific nodes. The portable tactile node uses rigid–rigid solver contact positions and forces: `get_contacts` on Genesis, and a native contact sensor with an exact solver-contact fallback for overflow on MuJoCo CPU. It does not model deformation or interpolate force between taxels.

With hosted physics, supported native and derived sensors run on the physics host. The host uses the same selected provider, scene contributions and lifecycle as a local world. At the end of the environment step, all sensor readings travel in the same response as the batched state; reading individual nodes makes no additional calls. The client never receives live handles. Install the selected providers and their dependencies on the physics host.

For recording, save the frozen scene and the build report. `sensor_from_config(world, name, report["sensors"][name])` recreates the node configuration before the new world freezes, resolving the implementation on the new backend. Replaying states alone does not recreate dynamic signals that depend on a solver step or a history window.
