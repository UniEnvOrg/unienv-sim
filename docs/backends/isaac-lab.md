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
| Newton | Volume | Exact | Refused | Refused | Native, unified VBD | Refused |
| Newton | Cloth | Exact | Refused | Native, shared scene settings | Native, unified VBD | Refused |
| Newton | Rod | Refused | Refused | Refused | Refused | Refused |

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
- **Newton coupling:** `NewtonCfg(solver_cfg=VBDSolverCfg(...))` integrates the rigid
  links and deformable nodes in the same solver. A rigid-only scene still uses MJWarp.
  Mixed scenes refuse MJWarp overrides and rigid features VBD would ignore (including
  mimic, tendon, loop, armature and joint friction). Passive damping and capped servo
  drives use reported explicit per-tick forces. Newton's public inverse-kinematics
  projection refreshes generalized joint state after the maximal-coordinate solve.
  One-way coupling is not provided by this adapter.
- **Two solvers are not used:** the installed Isaac Lab 3.0.0 has no
  `isaaclab_newton.physics.coupling`. The upstream `release/3.1.0` branch documents
  experimental MJWarp+VBD and pins a different Newton development revision and Warp
  version. Newton 1.6.1 exposes experimental couplers directly, but the Lab 3.0
  config has no public integration point for plugging those in while retaining its
  owning simulation context and asset lifecycle. This adapter uses single-solver VBD
  on 3.0 rather than injecting a solver or requiring an unverified upgrade.
- **Rendering:** the RTX mesh mirror draws the canonical boundary faces directly from
  state, including indexed writes before a physics step. This avoids the native skin's
  deferred update and retains portable visual, entity and class labels. The tested Warp
  tiled camera returned background IDs for the deformable hit, so deformable rendering
  remains undeclared there. Newton's experimental `CableObject` exposes segment poses
  and velocities, requires a single open unwelded curve, and lacks a damping control.
  It cannot satisfy the canonical rod state contract; no rod approximation is applied.

### Calibration and reproducibility

The fitted overrides are reports, not default materials. Cloth uses the MuJoCo
reference; volume uses the Genesis FEM reference. The Newton cloth fit is drape
only because the sag fixture needs pins. Unsupported rods are not calibrated.
The volume reports include two held-out platen loads and two held-out release
heights, with per-channel relative RMSE. The shared 10% application gate still
applies to every channel. No calibration changes the portable material values
or establishes solver equivalence.

| Backend | Cloth fit | Volume fit |
| --- | --- | --- |
| PhysX | [MuJoCo sag and drape](../design/data/isaac-deformables/isaaclab-cloth.json) | [Genesis compression and bounce](../design/data/isaac-deformables/isaaclab-volume.json) |
| Newton VBD | [MuJoCo drape](../design/data/isaac-deformables/isaaclab-newton-cloth.json) | [Genesis compression and bounce](../design/data/isaac-deformables/isaaclab-newton-volume.json) |

Case relative RMSE before → after: PhysX sag **20.64 → 12.27%**, drape
**4.46 → 4.41%**, compression **8.46 → 6.14%**, bounce **37.11 → 27.87%**;
Newton drape **7.41 → 4.51%**, compression **42.66 → 1.26%**, bounce
**8.13 → 9.27%**. The worst held-out volume channel was **62.12%** on PhysX
and **37.60%** on Newton. Neither combined volume fit passes the application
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

Other fit starts and bounds (`initial,low,high`, five optimizer evaluations):

| Fit | Native parameters |
| --- | --- |
| PhysX cloth | `youngs_modulus=20000,1500,100000`, `surface_bend_stiffness=0,0,500000` |
| PhysX volume | `youngs_modulus=20000,3000,80000`, `elasticity_damping=.003,0,.15` |
| Newton volume | `k_mu=8000,1200,32000`, `k_lambda=8000,1200,32000` |
