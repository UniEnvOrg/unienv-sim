# Isaac Lab

`unienv-sim-isaaclab` registers two stateful, CUDA-batched backends. They
share the portable scene and state contracts but use different runtimes:

| Physics backend | Native solver | Default renderer | Runtime |
| --- | --- | --- | --- |
| `ovphysx` | OvPhysX | `ovphysx.ovrtx` | Standalone |
| `isaaclab-newton` | Newton with MuJoCo Warp (rigid-only) or MJWarp + experimental VBD proxy (mixed scenes) | `isaaclab-newton.ovrtx` | Standalone; Warp and OptiX are opt-in |

Install Isaac Lab 3.1 in its own Python 3.12 environment. See the
package's README for commands, licences and pinned versions.

The [support matrix](support-matrix.md) is the source for capability and
verification status. Use [remote hosting](../guides/remote-hosting.md) when
pairing OVRTX with a physics runtime that needs its own interpreter.

The package's [validation guide](https://github.com/UniEnvOrg/unienv-sim/blob/main/packages/unienv-sim-isaaclab/VALIDATION.md)
shows how to reproduce the checks with a separate CPU MuJoCo drift anchor.

For native settings, see the generated [Newton](native-options/isaaclab-newton.md) and [OvPhysX](native-options/ovphysx.md) option reference. Leave `solver.disable_sensors=false` when using a native IMU or joint wrench; both need quantities computed by the solver.

## Topics

The details are on four pages. Each entry links to its section.

<div class="us-topics" markdown>

**[Newton physics](isaac-lab/newton.md)**

- <span id="newton-usd-assets-before-world-creation"></span>[Newton: USD assets before world creation](isaac-lab/newton.md#newton-usd-assets-before-world-creation)
- <span id="box-contacts-on-newton"></span>[Box contacts on Newton](isaac-lab/newton.md#box-contacts-on-newton)
- <span id="dense-newton-rigid-scenes"></span>[Dense Newton rigid scenes](isaac-lab/newton.md#dense-newton-rigid-scenes)
- <span id="newton-control-intervals"></span>[Newton control intervals](isaac-lab/newton.md#newton-control-intervals)
- <span id="collisions-between-fixed-bodies"></span>[Collisions between fixed bodies](isaac-lab/newton.md#collisions-between-fixed-bodies)
- <span id="convex-support-and-collider-parameters"></span>[Convex support and collider parameters](isaac-lab/newton.md#convex-support-and-collider-parameters)
- <span id="cause-of-the-kettle-support-losses"></span><span id="effect-of-matching-mujoco-joint-stops"></span><span id="lit-room-layouts-release2026-12-1371"></span><span id="newton-timestep-limitation-for-small-props"></span>[Newton timestep limitation for small props](isaac-lab/newton.md#newton-timestep-limitation-for-small-props)
- <span id="pressure-on-a-rigid-link"></span>[Pressure on a rigid link](isaac-lab/newton.md#pressure-on-a-rigid-link)
- <span id="opt-in-newton-contact-generation"></span>[Opt-in Newton contact generation](isaac-lab/newton.md#opt-in-newton-contact-generation)
- <span id="contact-capacity-and-first-step-diagnostics"></span>[Contact capacity and first-step diagnostics](isaac-lab/newton.md#contact-capacity-and-first-step-diagnostics)
- <span id="newton-cpu-mujoco-queries-and-previews"></span>[Newton: CPU MuJoCo queries and previews](isaac-lab/newton.md#newton-cpu-mujoco-queries-and-previews)
- <span id="preview-limitations"></span>[Preview limitations](isaac-lab/newton.md#preview-limitations)
- <span id="newton-warp-parity"></span>[Newton / Warp parity](isaac-lab/newton.md#newton-warp-parity)

**[OvPhysX physics](isaac-lab/ovphysx.md)**

- [OvPhysX](isaac-lab/ovphysx.md#ovphysx)
- <span id="physx-contact-distance-for-loose-convex-props"></span>[PhysX: contact distance for loose convex props](isaac-lab/ovphysx.md#physx-contact-distance-for-loose-convex-props)
- <span id="passive-park-slots-on-ovphysx"></span>[Passive park slots on OvPhysX](isaac-lab/ovphysx.md#passive-park-slots-on-ovphysx)

**[Rendering](isaac-lab/rendering.md)**

- <span id="ovrtx-051-partition-bounds"></span><span id="ovrtx-partition-bounds"></span><span id="ovrtx-ray-offset"></span><span id="choose-a-newton-renderer"></span>[Choose a Newton renderer](isaac-lab/rendering.md#choose-a-newton-renderer)
- <span id="gaussian-splats-on-newton-warp"></span>[Gaussian splats on Newton Warp](isaac-lab/rendering.md#gaussian-splats-on-newton-warp)
- <span id="newton-renderer-comparison"></span><span id="isaaclab-newtonoptix"></span>[`isaaclab-newton.optix`](isaac-lab/rendering.md#isaaclab-newtonoptix)
- <span id="fisheye-cameras"></span>[Fisheye cameras](isaac-lab/rendering.md#fisheye-cameras)
- <span id="ovrtx-rgb-on-rtx-3080"></span>[OVRTX RGB on RTX 3080](isaac-lab/rendering.md#ovrtx-rgb-on-rtx-3080)

**[Deformables](isaac-lab/deformables.md)**

- <span id="deformables"></span>[Deformables](isaac-lab/deformables.md#deformables)
- <span id="split-ovrtx-cloth"></span>[Split OVRTX cloth](isaac-lab/deformables.md#split-ovrtx-cloth)
- <span id="upstream-checks-at-isaac-lab-310"></span>[Upstream checks at Isaac Lab 3.1.0](isaac-lab/deformables.md#upstream-checks-at-isaac-lab-310)
- <span id="authored-isaac-lab-tasks"></span>[Authored Isaac Lab tasks](isaac-lab/deformables.md#authored-isaac-lab-tasks)
- <span id="calibration-and-reproducibility"></span>[Calibration and reproducibility](isaac-lab/deformables.md#calibration-and-reproducibility)

</div>

## Massless fixed links in PhysX

A rigid body can represent a massless frame in the canonical model, such as
Dex3's `g_palm` TCP or an empty hand wrapper. If that body owns no collider
and has no authored `MassAPI`, the shared Isaac stage builder gives it
0.001 kg of mass and
1e-6 kg·m² of diagonal inertia, the same floor used by the floating-6DoF rails.
This prevents OvPhysX from assigning its 1 kg and 0.004 kg·m² defaults.
The same rule runs on Newton. It applies on the working stage, before cloning,
after welding, for generated and referenced USD alike. Bodies with colliders
retain native inertia computation, including collider mass and density.

The loaded audit checks native mass and the largest absolute principal moment
against the floor only for the frames selected by this rule. It reports unavailable readback as a coverage gap, not a
pass. This check does not verify cooked PhysX collision geometry or filters.

<!-- generated sharp bits -->
