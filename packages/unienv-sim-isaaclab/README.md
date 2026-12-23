# UniEnv Sim — Isaac Lab 3

Two backends in the `isaac` asset-source family are
registered by one lightweight plugin; loading the spec does not load Torch,
USD, Newton, or OvPhysX.

| Backend | Physics | Camera variant |
|---|---|---|
| `ovphysx` | OvPhysX, CUDA | `ovphysx.ovrtx` |
| `isaaclab-newton` | Isaac Lab Newton, CUDA, MuJoCo Warp solver | `isaaclab-newton.ovrtx` (default), `isaaclab-newton.warp`, or experimental `isaaclab-newton.optix` |

## Install into dedicated environments

Linux x86-64, Python 3.12, CUDA-capable NVIDIA driver and GPU.
Do not install these stacks into an existing UniEnv environment. Follow the
[Isaac Lab 3 wheel instructions][lab-install].
Isaac Lab 3.0.0 pins `newton[sim]==1.6.1`
and `warp-lang==1.17.0`. Newton requires both `mujoco~=3.12.0` and
`mujoco-warp~=3.12.0`. Keep the standalone MuJoCo 4.x stack in a separate
environment: its geometry and contact APIs are incompatible with this solver.

The experimental `[optix]` extra requires **another** environment with Isaac Lab
3.1.0 and Newton 1.9.0, not the 3.0.0 environments below. See the
[OptiX setup](../../docs/backends/isaac-lab.md#experimental-isaaclab-newtonoptix).

From the unienv-sim checkout root:

```sh
# Path to a dedicated Python 3.12 interpreter.
: "${NEWTON_PYTHON:?Absolute path to Newton Python}"
"$NEWTON_PYTHON" -m pip install uv==0.13.13
"$NEWTON_PYTHON" -m pip install -e 'packages/unienv-sim[hdr,mesh]' pytest
"$NEWTON_PYTHON" -m pip install --no-deps -e packages/unienv-sim-isaaclab

"$NEWTON_PYTHON" -m uv pip install --python "$NEWTON_PYTHON" -e 'packages/unienv-sim-isaaclab[newton]' \
  --index https://pypi.nvidia.com --torch-backend cu130 --index-strategy unsafe-best-match

# For a dedicated Warp-only installation, use [newton-warp] instead of [newton]
# and select renderer="warp" when creating the world.
```

The `[newton]` extra uses Isaac Lab's `[ovrtx]` extra, which pins
`ovrtx==0.5.1.385782` and `ovstage==0.2.1.385922`. The OVRTX wheel is served by
NVIDIA's index (`https://pypi.nvidia.com`). The NVIDIA Software License Agreement
and Product Specific Terms for Omniverse apply to both wheels; see the `LICENSE`
files packaged with them. `ovphysx` is not needed and is not pulled in by this
extra. OVRTX needs a supported RTX GPU and [driver][ovrtx-driver].
Warp is an explicit selection, not a fallback.
For `physics="ovphysx"`, use the `[ovphysx]` extra in the install command
above instead of `[newton]`; Isaac Lab also pins `ovphysx==0.6.4.72118723`.
The same NVIDIA licences and index apply. OVRTX is the fused renderer for
OvPhysX; the Warp ray tracer belongs to the Newton backend.

On OvPhysX, native `ARTICULATION_LINK_POSE` can lag a nonzero home joint configuration until the first step; read `world.body_poses(entity)` instead for the current poses from forward kinematics.

The fused Newton OVRTX path can keep a render-only native USD mesh when a
single body's nonidentity source pose caused its normal transport to be
rebased. It references the mesh and tested shading graphs under the existing
canonical rigid actor, without re-posing the actor or changing the colliders.
The initial scope is a fixed, unscaled, unarticulated object with one visible
mesh, static metre/Z-up transforms, direct material/subset bindings and a
complete hash-pinned local dependency closure. Segmentation, alternate
representations, unsupported shaders, and nonmatching source ownership do not
use this path. The loaded stage must prove the same transform and bindings;
otherwise it cannot produce a native-aligned still receipt. No source file is
rewritten.

Validated package versions: Python 3.12.16, Isaac Lab 3.0.0,
Newton 1.6.1, Torch 2.11.0+cu130,
Torchvision 0.26.0+cu130, Warp 1.17.0, MuJoCo/MuJoCo Warp 3.12.0. The
standalone CPU drift reference uses MuJoCo 4.0.1 in a separate process. Do not
install `unienv-sim[conformance]` into the Isaac environments: that extra
requires MuJoCo 4.x and would replace the upstream solver dependency. Pytest
plus the locally installed core provides the same test entry point.

[lab-install]: https://isaac-sim.github.io/IsaacLab/v3.0.0/source/isaaclab/installation.html

## Use

```python
from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec, make_world

scene = SceneSpec(
    .02,
    objects=[ObjectSpec("object", "object.urdf", pose=Pose((0, 0, 1.0)))],
    cameras=[CameraSpec("policy", (128, 96), Intrinsics(96, 96, 63.5, 47.5),
                        outputs={"rgb": None, "depth": None, "seg_visual": None})],
)
world = make_world(scene, physics="isaaclab-newton", num_envs=64)
try:
    world.reload(seed=42)
    world.reload_stage2()
    world.after_reload()
    world.step()
    frames = world.render_pipeline.render(["policy"])["policy"]
finally:
    world.close()
```

Use `physics="ovphysx"` for PhysX with OVRTX. Omit the
cameras for physics-only worlds. Native access is
`world.native` (`SimulationContext`, including `.stage` and `.physics_manager`)
and `world.native_assets` (the Isaac Lab asset handles). The default physics
step is at most 5 ms and divides the scene's control step. Shared options
include `timestep` (seconds) and `env_spacing` (metres; default 4).
OvPhysX also accepts `convex_contact_offset_floor` (metres; default 0, disabled)
for free rigid bodies with only convex hulls or supported primitives enabled
and no authored contact offsets. The floor affects contact generation,
not rest distance. Calibrated camera depth is along the optical axis; misses
are `+inf`. Camera output and state are PyTorch CUDA tensors. The verified
graphics paths are `ovrtx` on
`nvidia:rtx` and `warp` on `nvidia:cuda`; CPU Warp is not supported by this
plugin.
Metadata reports the renderer's drawing path separately from tensor placement;
OVRTX and Warp expose `rgb`, `depth`,
`seg_entity`, `seg_link`, `seg_visual`, and `seg_class`. IDs are assigned by the
core and do not depend on renderer IDs. Inspect `world.asset_report()` for
the selected material alternatives and any dropped channels.

The adapter uses the role-specific core USD export or a supplied Z-up,
metre-scale USD override. Supply overrides with `Asset.load({"*": canonical,
"isaac:physics": physics_usd, "isaac:render": render_usd})`. The USD default
prim must contain the named canonical body/visual hierarchy; supply body/joint
maps for a different naming convention. `Asset.load` checks source agreement
before dispatching to the plugin. The core USD importer can add a synthetic
world root, which means some raw stages will not pass strict comparison with
an equivalent URDF or MJCF. Review those diagnostics rather than treating
arbitrary USD stages as portable robot or object assets.

For Newton, core USD loads and conversions register the Newton
schemas automatically. If you use `pxr` directly or updated an editable
checkout, see [USD initialization and plugin metadata](../../docs/backends/isaac-lab.md#newton-usd-assets-before-world-creation).

The adapter keeps separate mapping tables for canonical and native
joint/body names. Scalar joints and floating roots use SI coordinates;
angular USD drive gains are written per degree and native target writes use
radians. The EEF controller defaults to bounded portable IK. Opt into Isaac
Lab's differential IK with `solver="native"`. It solves over the canonical
chain without perturbing native physics but can stall at joint limits. The
action metadata identifies the solver used.

Dynamic rigid objects without articulation must have one canonical mobile link.
Multiple welded links are refused with `physics.isaac.dynamic_weld.unsupported`.
For a single loose MJCF body, author `<freejoint/>` on that body; for an object
that should be stationary, use `ObjectSpec(fixed=True)`. If it has an inner
free joint in an otherwise anchored scene, remove or weld that joint as well.

## Sensors and native scene elements

Add sensor nodes and `NativeElement`s before the scene freezes. Both backends
provide native and derived `IMUNode` and derived `RangeNode`. Newton
also provides a native `RangeNode` when the mounting body has no collision
geometry to exclude. Set `impl="generic"` for the derived range implementation
on a colliding mount or when you need the same range method on both backends.

For backend-specific readings, register a recordable element and read the
native Isaac Lab sensor after the world is built:

```python
from unienv_sim import NativeElement

world.scene.add_native_element(NativeElement(
    "imu_raw", f"{world.backend_name}:physics", "sensor",
    {"type": "imu", "mount": ["robot", "base_link"]},
))
# After initialization:
imu = world.native_element("imu_raw")
```

`type` also accepts `contact_force`, `joint_wrench`, and `range`. A joint
wrench handle exposes the articulation's incoming joint wrenches and its
native `body_names`; it needs a non-root child of an articulation. Range
requires unit `directions` and a positive `max_range`. OvPhysX needs
an explicit `mesh_prim_path`, whereas Newton queries its scene BVH.
The IMU and range accept optional `position` and `quat` offsets in the link
frame (`wxyz`). These are process-local handles, recreated on full reload.
Both stacks provide `ForceTorqueNode` for a non-root articulated cut. It
expresses the incoming parent-on-child wrench about the sensor origin and in
the sensor frame. Collapsed welds are refused. Newton provides a native
`JointTorqueNode` for implicit servos, from the solver’s `qfrc_actuator`;
explicit efforts use a different native channel. PhysX joint torque and tactile
are not declared.

## Capabilities and validation

The [generated support matrix](https://unienvorg.github.io/unienv-sim/dev/backends/support-matrix/)
is the capability and conformance reference. See [VALIDATION.md](VALIDATION.md)
for reproducing the suite, drift method, and memory probes.

Both runtimes have one live context per process.
For Newton, keep solver state synchronized at each step, and leave
solver sensors enabled for native IMU and joint-wrench observations.

[ovrtx-driver]: https://nvidia-omniverse.github.io/ovrtx/0.5.1/driver_requirements.html
