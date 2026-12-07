# Isaac Lab 3

For native settings, see the generated [PhysX / Kit](native-options/isaaclab.md) and [Newton](native-options/isaaclab-newton.md) option reference. The Newton adapter requires `solver.update_data_interval=1` so indexed state writes take effect on the next step. Leave `solver.disable_sensors=false` when using a native IMU or joint wrench; both need quantities computed by the solver.

`unienv-sim-isaaclab` registers two stateful, CUDA-batched backends. They
share the portable scene and state contracts but use different runtimes:

| Physics backend | Native solver | Default renderer | Runtime |
| --- | --- | --- | --- |
| `isaaclab` | PhysX | `isaaclab.rtx` | Isaac Sim / Omniverse Kit |
| `isaaclab-newton` | Newton with MuJoCo Warp (rigid-only) or unified VBD (deformable scenes) | `isaaclab-newton.warp` | Kit-less |

Install Isaac Lab 3 in its own Python 3.12 environment. The Kit wheel and
its dependency resolver options differ from the kit-less install; see the
package's README for commands, NVIDIA's EULA setting and pinned versions.

The [support matrix](support-matrix.md) is the source for capability and
verification status. Use [remote hosting](../guides/remote-hosting.md) when
pairing RTX with a physics runtime that cannot share the Kit process.

The package's [validation guide](https://github.com/UniEnvOrg/unienv-sim/blob/main/packages/unienv-sim-isaaclab/VALIDATION.md)
shows how to reproduce the checks with a separate CPU MuJoCo drift anchor.


## Deformables

Both backends import the cached canonical cloth triangles and volume tetrahedra, and
transfer `(N, V, 3)` position and velocity in portable world coordinates. Isaac Lab's
clones use translated native origins; these do not enter state. Kit verifies native
simulation, collision and rest data against the authored mesh. Unexpected topology is
refused, not silently re-tetrahedralized or compacted. This says nothing about matching
dynamics across solvers.

| Backend | Representation | State | Attachments | Self-collision | Two-way rigid contact | Rendering |
| --- | --- | --- | --- | --- | --- | --- |
| PhysX | Volume | Exact | Native, fixed bind pose | Refused | Native | Exact, RTX state mirror |
| PhysX | Cloth | Exact | Native, fixed bind pose | Refused | Native | Exact, RTX state mirror |
| PhysX | Rod | Refused | Refused | Refused | Refused | Refused |
| Newton | Volume | Exact | Refused | Refused | Approximated, lagged proxy | Mapped RGB/depth; IDs refused |
| Newton | Cloth | Exact | Refused | Native, shared scene settings | Approximated, lagged proxy | Mapped RGB/depth; IDs refused |
| Newton | Rod | Approximated | Approximated, fixed end clamp | Refused | Approximated, lagged proxy | Mapped RGB/depth; IDs refused |

- **PhysX:** explicit vertex IDs bind to an exposed rigid/robot link at its authored offset.
  Driven links follow the constraint; a fixed single-body mount stays at its bind pose.
  A root-pose write that moves that fixed mount is refused. The GPU rigid-body tensor
  view cannot set a kinematic target, and a tensor teleport alone did not move the pin.
  Mount, initial joints and deformable pose must determine one fixed bind configuration.
  Self-collision is not advertised: the paired nearby-layer cloth probe did not separate.
  Native PhysX replication does not copy these deformables; cloned USD plus explicit
  cross-environment collision filtering is used in mixed batches instead.
- **Materials:** PhysX volume uses Young's modulus and Poisson's ratio directly. PhysX
  cloth maps isotropic integrated membrane stiffness through thickness; independent
  stretch/shear combinations that cannot be represented are refused. Newton volume
  maps E/ν to Lamé moduli; Newton cloth maps areal density and substitutes triangle
  elastic/area terms and an edge bending term. The latter is an approximation, not an
  equivalent constitutive law. A Newton scene must share rigid-contact friction and,
  if cloth self-contact is enabled, the self-contact flag and radius.
- **Newton coupling:** Isaac Lab 3.0 ships experimental-public `CouplerProxyCfg` in
  `isaaclab_contrib.coupling`. In a mixed scene, MJWarp owns rigid bodies and retains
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
  Reads average the two adjacent segment endpoints at interior vertices, and
  writes reconstruct fixed-length segment poses and linear/angular velocities.
  Axial state and twist are not conserved; the rest centerline and vertex IDs
  are unchanged. Young's modulus and its isotropic shear modulus map to the
  elastic settings, but the requested damping is not exposed or applied.
  A single attachment of both vertices of an end segment to a fixed mount can
  be approximated by a post-step clamp without mount reaction. Single-vertex
  pins and moving mounts are refused. Cable self-contact cannot be selected
  independently of capsule collision: the BuildReport records that nonadjacent
  capsules may contact even when portable self-collision was not requested.
  Explicit cable friction also sets the scene's default shape friction, so may
  affect rigid shapes without an authored material. Installed PhysX has
  no `CableObject` implementation, and the upstream cable lift is Newton-only.
- **Rendering:** RTX draws the portable boundary directly from state and
  supports labels. Kit-less Warp passes fused, masked RGB and depth with live
  cloth, volume and cable geometry. It uses the same renderer family as the
  upstream `MultiBackendRendererCfg`. Soft triangle hits have a single synthetic
  ID rather than a shape-index/prim identity, so the semantic remapper cannot
  identify the individual deformable. The adapter refuses segmentation on Warp
  deformable scenes, along with split deformable rendering and unverified passes.
  It does not disable Warp segmentation for rigid-only scenes.

### Upstream checks at Isaac Lab 3.0.0

The [3.0.0 release notes](https://github.com/isaac-sim/IsaacLab/releases/tag/v3.0.0)
list VBD, rigid/deformable coupling, Warp cameras and cable examples. The versioned
[deformables and cables](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/deformables.html)
concept and [deformable object how-to](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/how-to/run_deformable_object.html)
cover the asset paths. The installed `isaaclab_physx.assets` has no cable asset,
matching the concept table. PhysX cloth/volume support in the docs does not establish
self-contact: the installed API accepts its setting but the isolation probe measured
no difference on Isaac Sim 6.2.0.0. The fixed mount test separately showed the
installed public GPU rigid-body view cannot write kinematic targets.

The versioned [cable collision](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/deformables.html#cable-collision)
and [cable limitations](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/deformables.html#cable-limitations)
sections describe non-adjacent segment contact, position-only ball pins, and no cable
damping controls. The installed `CableCfg`/`CableObjectCfg` do not expose a switch
that separates cable self-contact from rigid contact; the portable adapter does not
advertise independent cable self-contact control. The installed `CableObject`
validates an unwelded articulation with exactly N−2 cable joints for N vertices.
The adapter's post-step clamp is not the native USD ball-pin path. The
[VBD guide](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/how-to/solver_tuning_vbd.html#newton-vbd-proxy-coupling)
and [coupled solvers concept](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/coupled_solvers.html)
locate `isaaclab_contrib.coupling` and state the contact-sensor restriction, which
is also implemented by the installed coupling manager. The adapter does not use
experimental ADMM attachments or expose a general inter-solver attachment.

The versioned [renderers concept and examples](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/renderers.html)
and [camera output guide](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/concepts/sensors/camera.html)
list Warp segmentation in general, not per-deformable identity. The installed
Newton 1.6.1 ray tracer broadcasts one synthetic triangle hit ID for soft meshes;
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
reference; volume uses the Genesis FEM reference. The Newton cloth fit is drape
only because the sag fixture needs pins. The Newton rod cantilever uses MuJoCo.
The volume reports include two held-out platen loads and two held-out release
heights, with per-channel relative RMSE. The shared 10% application gate still
applies to every channel. No calibration changes the portable material values
or establishes solver equivalence.

| Backend | Cloth fit | Volume fit |
| --- | --- | --- |
| PhysX | [MuJoCo sag and drape](../design/data/isaac-deformables/isaaclab-cloth.json) | [Genesis compression and bounce](../design/data/isaac-deformables/isaaclab-volume.json) |
| Newton proxy | [MuJoCo drape](../design/data/isaac-deformables/isaaclab-newton-cloth.json) | [Genesis compression and bounce](../design/data/isaac-deformables/isaaclab-newton-volume.json) |

Case relative RMSE before → after: PhysX sag **20.64 → 12.27%**, drape
**4.46 → 4.41%**, compression **8.46 → 6.14%**, bounce **37.11 → 27.87%**;
Newton drape **5.23 → 4.55%**, compression **47.58 → 10.02%**, bounce
**7.03 → 9.38%**. The Newton rod cantilever fit was **76.14 → 46.74%**, above the application gate.
The worst held-out volume channel was **62.12%** on PhysX
and **32.32%** on Newton. Neither combined volume fit passes the application
gate, and the Newton fit trades some bounce accuracy for compression.

Run the CLI with the candidate's interpreter and, when the reference simulator
is installed separately, `--reference-python` pointing at that interpreter.
For example, with the two paths set by the caller:

```sh
"$NEWTON_PYTHON" scripts/calibrate_deformables.py isaaclab-newton cloth_drape \
  --device cuda:0 --reference-device cpu --reference-python "$MUJOCO_PYTHON" \
  --parameter tri_ke=32,2,2000 --parameter edge_ke=0,0,.2 \
  --evaluations 5 --report /tmp/isaaclab-newton-cloth.json
```

Other fit starts and bounds (`initial,low,high`, five optimizer evaluations except rod: eight):

| Fit | Native parameters |
| --- | --- |
| PhysX cloth | `youngs_modulus=20000,1500,100000`, `surface_bend_stiffness=0,0,500000` |
| PhysX volume | `youngs_modulus=20000,3000,80000`, `elasticity_damping=.003,0,.15` |
| Newton volume | `k_mu=8000,1200,32000`, `k_lambda=8000,1200,32000` |
| Newton rod | `stretch_stiffness=20000,1000,1000000`, `bend_stiffness=20000,100,1000000`; [MuJoCo cantilever report](../design/data/isaac-deformables/isaaclab-newton-rod.json) |
