# Isaac Lab: deformables

Cloth, volumes and rods on Newton and OvPhysX: what each supports, how it renders and how it was calibrated. See the [Isaac Lab overview](../isaac-lab.md) for installation.

## Deformables

Both backends import the cached canonical cloth triangles and volume tetrahedra, and
transfer `(N, V, 3)` position and velocity in portable world coordinates. Isaac Lab's
clones use translated native origins; these do not enter state. OvPhysX verifies native
simulation, collision and rest data against the authored mesh. Unexpected topology is
refused, not silently re-tetrahedralized or compacted. This says nothing about matching
dynamics across solvers.

| Backend | Representation | State | Attachments | Self-collision | Two-way rigid contact | Rendering |
| --- | --- | --- | --- | --- | --- | --- |
| OvPhysX | Volume | Exact | Native, fixed bind pose | Approximated, gap-limited | Native | Approximated fused OVRTX RGB/depth/IDs and depth-derived normals (visibility) |
| OvPhysX | Cloth | Exact | Native, fixed bind pose | Native, rest-neighbour filter | Native | Approximated fused OVRTX RGB/depth/IDs and depth-derived normals (visibility) |
| OvPhysX | Rod | Refused | Refused | Refused | Refused | Refused |
| Newton | Volume | Exact | Mapped fixed targets; approximated driven pins | Native, shared scene settings | Approximated, lagged proxy | Approximated OVRTX RGB/depth/IDs and depth-derived normals (visibility). Warp RGB/depth/normals, IDs refused |
| Newton | Cloth | Exact | Mapped fixed targets; approximated driven pins | Native, shared scene settings | Approximated, lagged proxy | Approximated OVRTX RGB/depth/IDs and depth-derived normals (visibility). Warp RGB/depth/normals, IDs refused |
| Newton | Rod | Approximated | Native position pins on fixed mounts | Native, per cable | Approximated, lagged proxy | Mapped RGB/depth/normals/IDs |

- **OvPhysX:** explicit vertex IDs bind to an exposed rigid/robot link at its authored offset.
  Driven links follow the constraint; a fixed single-body mount stays at its bind pose.
  A root-pose write that moves that fixed mount is refused.
  Mount, initial joints and deformable pose must determine one fixed bind configuration.
  Self-collision uses the native PhysX rest-neighbour filter. The rest offset is the
  requested radius (2 mm by default with self-collision enabled); the filter and
  contact offsets are twice the radius.
  Volume self-contact is gap-limited; see the [OvPhysX probe](ovphysx.md#ovphysx).
- **Materials:** PhysX volume uses Young's modulus and Poisson's ratio directly. PhysX
  cloth maps isotropic integrated membrane stiffness through thickness; independent
  stretch/shear combinations that cannot be represented are refused. Newton volume
  maps E/ν to Lamé moduli; Newton cloth maps areal density and substitutes triangle
  elastic/area terms and an edge bending term. The latter is an approximation, not an
  equivalent constitutive law. A Newton scene must share rigid-contact friction and,
  if nodal self-contact is enabled, the self-contact flag and radius.
  For cloth with explicit `contact_thickness`, Newton uses half the value for
  rigid-contact particle radius but **all** of it for VBD self-contact distance.
  Isaac Lab 3.1 exposes that distance as `particle_self_contact_radius`; its
  detection query margin is twice that distance. A legacy `radius` instead
  supplies both radii unchanged. Do not mix the modes in a self-contact scene.
  PhysX uses half the explicit thickness for its collision rest offset.
- **Newton coupling:** Isaac Lab 3.1 ships experimental-public `CouplerProxyCfg` in
  `isaaclab_newton.physics.coupling`. In a mixed scene, MJWarp owns rigid bodies and retains
  its normal solver options; VBD owns cloth and volume particles or the cable
  segments. There is no implicit switch of rigid objects to VBD. The proxy moves
  from MJWarp to VBD; `two_way` gives lagged, under-relaxed force feedback (0.15),
  not a simultaneous or symmetric solve. `one_way` sets feedback to zero. A scene
  with proxies has one shared mode, and coupled contact sensors are refused.
  The VBD entry follows the authored Franka tasks with 10 iterations and two
  substeps for cloth/volume or four for cable. Shared contact friction does not
  provide a separate friction pair for each deformable. Fast/high-impulse contact
  can be unstable with explicit feedback. The small-gripper probe needed a 1 ms
  tick; larger ticks rebounded rather than sustaining a squeeze. At 1 ms the late
  mean block width was 136.4 mm versus 140.0 mm unloaded, and mean summed finger
  travel was 40.6 mm versus 81.6 mm unloaded. With one-way coupling, both loaded
  and unloaded travel were 81.6 mm.
- **Newton cable:** `CableObjectCfg` requires one standalone, open unwelded curve.
  Reads average adjacent segment endpoints at unpinned interior vertices and use
  the incoming segment endpoint at a pinned interior vertex, as the Newton
  importer does. Writes reconstruct fixed-length segment poses and
  linear/angular velocities. Axial state and twist are not conserved; the rest centerline and vertex IDs
  are unchanged. Young's modulus and its isotropic shear modulus map to the
  elastic settings. Lab's 3.1.0 `CableMaterialCfg` has no damping fields; the
  Newton USD schema 0.9.0 exposes them, and the adapter applies the requested
  damping to stretch, shear, bend and twist. Fixed mounts use Newton's
  `PhysicsAttachment` import. A single hard endpoint pin is **refused** in Lab
  3.1: an endpoint ball joint breaks `CableObject`'s required free-root
  topology. Pin an interior vertex or clamp the first or last two vertices.
  The clamp fixes the end direction as well as its position, unlike a hinge.
  In a 120-tick probe the interior pin drifted at most 4.28 µm and the
  two-vertex clamp 5.74 µm.
  Articulated and moving cable mounts remain refused because the importer has
  no verified reaction path through the MJWarp/VBD proxy. Set `self_collision=True`
  to enable nonadjacent capsule contact. Disabling self-contact (the default)
  does not disable contact with rigid bodies.
  Explicit cable friction also sets the scene's default shape friction, so may
  affect rigid shapes without an authored material. Installed PhysX has
  no `CableObject` implementation, and the upstream cable lift is Newton-only.
- **Newton nodal pins:** cloth and volume use Lab's `write_nodal_kinematic_target_to_sim_index`
  and `write_data_to_sim`. A stationary target is mapped, not exact: under load,
  the fixed-pin probe drifted up to 1.3 mm vertically, and after a larger drive
  the pin wandered up to 2.3 mm even after the mount stopped.
  Moving targets follow the link pose read at the start of each outer tick, without
  a pin reaction force. Both cloth and volume pins followed a 35 mm driven
  articulation slide within 0.07 mm. An abrupt 40 mm masked root teleport
  reached the translated target within 10 mm; this is not an exact moving weld.
  These targets do not replace a two-way attachment solver.
- **Rendering:** Fused OVRTX draws live Newton USD geometry with RGB, metric depth and
  labels for cloth, volume and rods; normals are approximated from depth.
  The USD Preview Surface retains the authored cloth and volume colour.
  Fused Warp draws RGB, metric depth and normals for cloth, volume and rods;
  Warp draws authored colours but drops deformable opacity. With culling
  off, Warp sees both sides of a sheet but keeps the winding normal on back
  hits. With a single overhead light and no dome, a flipped patch stayed at
  0.40 m depth but went from grey (181) to black (0). The fused Warp camera
  uses Newton's solver triangles, not an independently authored USD skin.
  Duplicating those triangles would change physics. Use OVRTX for two-sided
  cloth lighting: its USD surface has `doubleSided` enabled and the same
  flip changed the median colour by only one RGB level. Native rod
  capsules carry RGB colour and segmentation through their authored label prims.
  Cloth and volume hits have a
  single synthetic triangle ID, so they cannot expose per-object segmentation.
  Split Newton Warp rendering does not support deformables. Split OVRTX supports
  [cloth only](#split-ovrtx-cloth).
  Last checked on Isaac Lab 3.0.0 with fused OVRTX 0.5.1: sharply curved cloth can lose triangles in
  RGB, depth and IDs even with USD `doubleSided` set. The same
  probe saw 20,915 OVRTX hits and 56,223 Warp hits. The closed volume sometimes
  returned a deeper face. This is independent of flat versus smooth shading;
  use Warp for two-sided cloth depth where labels are not required. The OVRTX
  build report marks cloth and volume visibility approximated for RGB, depth,
  IDs and derived normals.

  Fused OVRTX defaults to native smooth shading on cloth and volume. The render
  mesh uses the USD Catmull–Clark scheme with an explicit refinement level of
  zero: RTX interpolates shading normals, but does not subdivide the triangles.
  No adapter-computed normals are uploaded. To see the individual facets, set
  `render_options={"isaaclab-newton": {"deformable_shading": "flat"}}`.
  Both modes preserve the renderer's depth and labels, and `"smooth"` requests
  the default explicitly.
  Newton Warp accepts `"flat"` and refuses `"smooth"`: its soft-triangle ray path
  has no live vertex-normal input. Rod capsules retain their analytic normals.

### Split OVRTX cloth

`ovphysx.ovrtx` and `isaaclab-newton.ovrtx` can render canonical cloth packets
without stepping a solver, including [recorded MJWarp episodes](../../guides/recording.md).
Each cloth has two single-sided meshes of opposite winding per environment,
sharing the entity colour or [ClothGrid visual material](../../concepts/scene-description.md#deformables)
plus its segmentation ID. Each update uploads world-space
vertices and area-weighted vertex normals synchronously. The meshes are outside
Lab's cloned scene to keep different deformations from sharing a clipping bound.
A cloth-only mirror uses an empty `_unienv_clone_anchor` for Lab's camera clone
transforms. It has no geometry or label.

Every frame must supply `vertex_pos` in canonical order. This route refuses
`deformable_shading="flat"` (`output.isaac.deformable_ovrtx_flat`); leave it
unset or use `"smooth"`. Split volume and rod surfaces still raise
`output.deformables.unsupported`.

### Upstream checks at Isaac Lab 3.1.0

The [3.1.0 release notes](https://github.com/isaac-sim/IsaacLab/releases/tag/v3.1.0)
list VBD, rigid/deformable coupling, Warp cameras and cable examples. The versioned
[deformables and cables](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/deformables.html)
concept and [deformable object how-to](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/how-to/run_deformable_object.html)
cover the asset paths.

The versioned [cable collision](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/deformables.html#cable-collision)
and [cable limitations](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/deformables.html#cable-limitations)
sections describe non-adjacent segment contact, position-only ball pins, and no Lab cable
material damping fields. `NewtonCurvesDeformableMaterialAPI` in Newton USD Schemas
0.9.0 and Newton 1.9.0 cable material import supply the damping mapping. The adapter sets
`newton:selfCollisionEnabled` on `BasisCurves` before Newton imports the stage;
Lab's `CableCfg` does not expose this per-curve switch. The installed `CableObject`
validates an unwelded articulation with exactly N−2 cable joints for N vertices.
Multiple pinned positions are not equivalent to a native end fitting. The
[VBD guide](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/how-to/solver_tuning_vbd.html#newton-vbd-proxy-coupling)
and [coupled solvers concept](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/coupled_solvers.html)
locate `isaaclab_newton.physics.coupling` and state the contact-sensor restriction, which
is also implemented by the installed coupling manager. The adapter does not use
experimental ADMM attachments or expose a general inter-solver attachment.

The versioned [renderers concept and examples](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/renderers.html)
and [camera output guide](https://isaac-sim.github.io/IsaacLab/v3.1.0/source/concepts/sensors/camera.html)
list Warp segmentation in general, not per-deformable identity. The installed
Newton 1.9.0 ray tracer broadcasts one synthetic triangle hit ID for soft meshes;
the installed Lab Warp semantic mapper marks synthetic hits unlabelled. This
agrees with the RGB/depth hit and missing-ID probes. The installed cable geometry
provider and deformable simulation data use the physics clone plan; the adapter
has no independent Warp bridge for deformable vertices on a split route.

### Authored Isaac Lab tasks

The installed `isaaclab_tasks` registers `Isaac-Lift-{Soft,Cloth,Cable}-Franka`
and each `-Camera` variant. The separate MPM particle tasks in contrib are
`IsaacContrib-Franka-Pour` and `IsaacContrib-UR10-Particle-Push` (outside this
adapter's scope). The installed `isaaclab_tasks_experimental` contains no
registered deformable or particle task.

Run `scripts/smoke_isaac_deformables.py` with the Newton interpreter and Lab's
optional tetrahedralization dependencies to compare the three camera tasks
with portable rebuilds. The smoke comparison uses the same Franka USD, timestep,
material presets and number of ticks, and reports centroid displacement rather
than assuming matching meshes, resets, commands or pixels. In a three-action
run the centroid displacement differed by 27.53 mm (soft), 18.87 mm (cloth) and
5.91 mm (cable); all six runs stepped and produced nonconstant RGB.

### Calibration and reproducibility

The fitted overrides are reports, not default materials. Cloth uses the MuJoCo
reference; volume uses the Genesis FEM reference. Newton cloth now includes the pinned sag fixture. The Newton rod cantilever also uses MuJoCo.
The volume reports include two held-out platen loads and two held-out release
heights, with per-channel relative RMSE. The shared 10% application gate still
applies to every channel. No calibration changes the portable material values
or establishes solver equivalence.

| Backend | Cloth fit | Volume fit |
| --- | --- | --- |
| Newton proxy | [MuJoCo sag and drape](../../design/data/isaac-deformables/isaaclab-newton-cloth.json) | [Genesis compression and bounce](../../design/data/isaac-deformables/isaaclab-newton-volume.json) |

Case relative RMSE before → after:
Newton sag **27.74 → 5.08%**, drape **4.97 → 5.37%**, compression
**47.58 → 10.02%**, bounce **7.03 → 9.38%**, and rod cantilever
**72.17 → 59.06%**. The Newton cloth and rod fits did not converge within the
budget. The cloth case channels are below 10%, but the fit trades a little drape
accuracy for sag. The rod remains above the application gate.
The worst held-out volume channel was **32.32%** on Newton.
The volume fit does not pass the application
gate, and the Newton fit trades some bounce accuracy for compression.

Run the CLI with the candidate's interpreter and, when the reference simulator
is installed separately, `--reference-python` pointing at that interpreter.
For example, with the two paths set by the caller:

```sh
"$NEWTON_PYTHON" scripts/calibrate_deformables.py isaaclab-newton cloth_sag cloth_drape \
  --device cuda:0 --reference-device cpu --reference-python "$MUJOCO_PYTHON" \
  --parameter tri_ke=32,2,2000 --parameter edge_ke=0,0,.2 \
  --evaluations 5 --report /tmp/isaaclab-newton-cloth.json
```

Other fit starts and bounds (`initial,low,high`, five optimizer evaluations except rod: eight):

| Fit | Native parameters |
| --- | --- |
| Newton volume | `k_mu=8000,1200,32000`, `k_lambda=8000,1200,32000` |
| Newton rod | `stretch_stiffness=20000,1000,1000000`, `bend_stiffness=20000,100,1000000`; [MuJoCo cantilever report](../../design/data/isaac-deformables/isaaclab-newton-rod.json) |
