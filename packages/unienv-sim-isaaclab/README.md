# UniEnv Sim — Isaac Lab 3

Two backends in the `isaac` asset-source family, spanning the Kit and kit-less runtimes. They are
registered by one lightweight plugin; loading the spec does not load Torch,
USD, Newton, or Kit.

| Backend | Physics | Camera variant | Runtime |
|---|---|---|---|
| `isaaclab` | Isaac Sim PhysX, CUDA | `isaaclab.rtx` | Omniverse Kit, Isaac Sim 6.2 |
| `isaaclab-newton` | Isaac Lab Newton, CUDA, MuJoCo Warp solver | `isaaclab-newton.warp` | No Kit; uses Newton's Warp ray tracer |

## Install into dedicated environments

Linux x86-64, Python 3.12, CUDA-capable NVIDIA driver and GPU. Kit additionally
requires a supported Vulkan/RTX device and the [Isaac Sim EULA][sim-install].
Do not install these stacks into an existing UniEnv environment. Follow the
[Isaac Lab 3 wheel instructions][lab-install]; in particular the Kit extra
needs NVIDIA's resolver overrides. Isaac Lab pins Newton and MuJoCo Warp;
do not upgrade those dependencies independently.

From the unienv-sim checkout root:

```sh
micromamba create -y -n unienv-sim-newton -c conda-forge python=3.12 pip
micromamba create -y -n unienv-sim-isaac -c conda-forge python=3.12 pip
micromamba run -n unienv-sim-newton python -m pip install uv==0.13.13
micromamba run -n unienv-sim-isaac python -m pip install uv==0.13.13

micromamba run -n unienv-sim-newton uv pip install 'isaaclab==3.0.0' \
  --index https://pypi.nvidia.com --torch-backend cu130 --index-strategy unsafe-best-match

# Set this only if you accept the NVIDIA Isaac Sim EULA. No EULA is needed for Newton + Warp.
export OMNI_KIT_ACCEPT_EULA=YES
micromamba run -n unienv-sim-isaac uv pip install 'isaaclab[isaacsim]==3.0.0' \
  --overrides https://raw.githubusercontent.com/isaac-sim/IsaacLab/v3.0.0/tools/wheel_builder/uv-overrides.txt \
  --extra-index-url https://pypi.nvidia.com --torch-backend cu130 --index-strategy unsafe-best-match

for env in unienv-sim-newton unienv-sim-isaac; do
  micromamba run -n "$env" python -m pip install -e 'packages/unienv-sim[mesh]' pytest
  micromamba run -n "$env" python -m pip install --no-deps -e packages/unienv-sim-isaaclab
  # Use UniEnv 8750d09 or newer (CombinedWorldNode.promote_keys). If needed,
  # point PYTHONPATH at that UniEnv checkout; the released 1.0.2 wheel predates it.
done
export CUDA_VISIBLE_DEVICES=0
```

Validated package versions: Python 3.12.16, Isaac Lab 3.0.0, Isaac Sim
6.2.0.0 (Kit environment only), Newton 1.6.1, Torch 2.11.0+cu130,
Torchvision 0.26.0+cu130, Warp 1.17.0, MuJoCo/MuJoCo Warp 3.12.0. The
standalone CPU drift reference uses MuJoCo 4.0.1 in a separate process. Do not
install `unienv-sim[conformance]` into the Isaac environments: that extra
requires MuJoCo 4.x and would replace the upstream solver dependency. Pytest
plus the locally installed core provides the same test entry point.

[lab-install]: https://isaac-sim.github.io/IsaacLab/v3.0.0/source/isaaclab/installation.html
[sim-install]: https://docs.isaacsim.omniverse.nvidia.com/6.2.0/installation/install_python.html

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

Use `physics="isaaclab"` in the Kit environment for PhysX and RTX. Omit the
cameras for physics-only worlds. Native access is
`world.native` (`SimulationContext`, including `.stage` and `.physics_manager`)
and `world.native_assets` (the Isaac Lab asset handles). The default physics
step is at most 5 ms and divides the scene's control step. Supported options
are `timestep` (seconds) and `env_spacing` (metres; default 4). Calibrated
camera depth is along the optical axis; misses are `+inf`. Camera output and
state are PyTorch CUDA tensors. The verified graphics paths are `rtx` on
`nvidia:rtx` and `warp` on `nvidia:cuda`; CPU Warp is not supported by this
plugin. Pin the RTX path with
`render_options={"isaaclab": {"graphics": "rtx", "device": "nvidia:rtx"}}`.
Metadata reports the renderer's drawing path separately from tensor placement;
Kit's Vulkan ordinal is not assumed to equal its CUDA ordinal. Both renderers expose `rgb`, `depth`,
`seg_entity`, `seg_link`, `seg_visual`, and `seg_class`. IDs are assigned by the
core and do not depend on renderer IDs. Kit's semantic predicate is global to
its render pipeline, so RTX asks for the finest level used by any camera in the
world; Warp asks for each camera's own level. Only Warp advertises `normals`:
RTX returns shading normals, not the geometric camera-space normals required
by the contract. Both variants declare base-color materials for ranked material
selection, not a full portable PBR pipeline. Inspect `world.asset_report()` for
the selected material alternatives and any dropped channels.

The adapter uses the role-specific core USD export or a supplied Z-up,
metre-scale USD override. Supply overrides with `Asset.load({"*": canonical,
"isaac:physics": physics_usd, "isaac:render": render_usd})`. The USD default
prim must contain the named canonical body/visual hierarchy; supply body/joint
maps for a different naming convention. `Asset.load` checks source agreement
before dispatching to the plugin. The core USD importer can add a synthetic
world root, which means some raw stages will not pass strict comparison with
an equivalent URDF or MJCF. Review those diagnostics rather than treating
arbitrary USD stages as portable robot or object assets. For local Kit, start
`unienv_sim_isaaclab._runtime.prepare_kit_assets()` **before** any caller-owned
`Asset.load` on a USD file, so Kit's USD libraries load first. The composer
does this automatically before resolving ranked sources for a local Kit role.
Use a hosted Kit renderer or world if the task process already imported a
standalone USD distribution. Do not set this up in the CPU task interpreter.
The adapter keeps separate mapping tables for canonical and native
joint/body names. Scalar joints and floating roots use SI coordinates;
angular USD drive gains are written per degree and native target writes use
radians. The EEF override uses Isaac Lab's differential IK math over the
canonical chain without perturbing native physics for intermediate IK
iterations. Set `solver="portable"` to opt out of the override.

## Sensors and native scene elements

Add sensor nodes and `NativeElement`s before the scene freezes. Both backends
provide native and derived `IMUNode` and derived `RangeNode`. Kit-less Newton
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
requires unit `directions` and a positive `max_range`; Kit additionally needs
an explicit static `mesh_prim_path`, whereas Newton queries its scene BVH.
The IMU and range accept optional `position` and `quat` offsets in the link
frame (`wxyz`). These are process-local handles, recreated on full reload.
Both stacks provide `ForceTorqueNode` for a non-root articulated cut. It
expresses the incoming parent-on-child wrench about the sensor origin and in
the sensor frame. Collapsed welds are refused. Newton provides a native
`JointTorqueNode` for implicit servos, from the solver’s `qfrc_actuator`;
explicit efforts use a different native channel. PhysX joint torque and tactile
are not declared.

## Split physics and hosted Isaac RTX

In the CPU MuJoCo task process, make the Isaac plugin declaration available
without its simulator extra. Run Kit in its dedicated environment:

```python
from unienv_sim import HostConfig, make_world

world = make_world(scene, physics="mujoco", render="isaaclab",
                   render_host=HostConfig(env="unienv-sim-isaac", startup_timeout=450),
                   num_envs=2)
```

The host inherits `CUDA_VISIBLE_DEVICES` and the documented Kit EULA setting.
The long startup timeout leaves room for first-launch Kit compilation. The
interpreters must use the same UniEnv Sim source revision. Render cameras and
runtime render-state controls work across the process boundary; native handles
stay in the host. This also works with kit-less Newton (`physics="isaaclab-newton"`).
See the project's remote hosting guide for transport and asset-sharing requirements.

## Limits

- One live Isaac Lab scene per process; close it before creating another. Use
  different processes for Kit versus kit-less and for two live Isaac worlds.
  A non-Isaac physics backend can pair locally with a split Isaac renderer if
  their dependencies are compatible; a single Kit process is not a way to
  compose two independent Isaac backends. The in-process Newton+Kit probe
  did not pass fused RTX lighting conformance and is not registered. To pair
  Newton physics and RTX today, run the Kit renderer in a separate host.
- Object slots support `park` (masked switching; all choices instantiated) and
  `reload` (one choice per batch, selected at rebuild), including heterogeneous
  canonical layouts. Parked geometry is moved outside the working area and
  retains its portable state; native collision deactivation is not advertised.
  Isaac's heterogeneous cloning builds a fixed clone plan and has no verified
  masked prototype swap. Partial topology reload is not supported.
- Teleportable fixed supports include planes and welded links. Newton uses a
  finite 10 cm slab with its top face at the authored plane and the extent from
  `Plane.size`; per-link body properties and forces of a collapsed weld are
  not separable. Contact sensing on slots is not available. Positive uniform
  scale on core-exported objects preserves density (mass ×s³, inertia ×s⁵),
  and changing it requires rebuild. Anisotropic / per-env and verbatim USD
  scaling are rejected.
- PhysX cannot expose the translational axes of internal D6 joints in reduced
  coordinates. Newton binds internal planar joints; it does not expose
  internal floating joints with the portable quaternion and child-frame
  angular velocity. Both stacks map scalar armature and absolute joint friction,
  support affine scalar mimic and point/weld loop closures, and implement fixed
  tendon springs and damping. Newton additionally supports fixed-tendon limits
  and rest intervals. PhysX refuses those tendon forms and requires connected
  tendon axes. Newton/MJWarp refuses nonzero restitution and physical joint
  speed caps before build (actuator target clamps are separate). Deformables,
  particles, L2 native snapshots and solver seeding are not advertised.
- `Contact` reports net world-frame forces; `BodyProperties` operates on
  native rigid bodies. Mass edits scale inertia, except where a separate
  inertia override explicitly takes precedence. Sampled overrides include
  `link.mass`, `link.com`, `link.inertia`, `joint.default_position`, `joint.armature`,
  `joint.friction`, `joint.damping`, `actuator.kp`, `actuator.kd`, `actuator.effort_limit`,
  and `actuator.ctrl_range`. Sampled gains use explicit portable servo efforts
  rather than rebuilding gain-dependent native drive topology. Body-level coefficient reads
  average the bound shapes when the authored values differ.
- Cameras support masked runtime pose writes. Warp supports row-local lights,
  dome and background; RTX lights are shared and reject row-local edits. RTX
  maps to UsdLux using a photographic calibration, not a radiometric guarantee.
  RTX preserves native USD material bindings, including inherited MDL, and
  supports preview-surface base color, scalar metallic/roughness and emissive. Warp
  uses native albedo, depth and normal rays with a calibrated Lambertian RGB
  pass; it does not claim cast shadows, local lights, or environment-texture
  illumination. The core reports substitutions when selecting a lighting rig.
- Newton Warp renders degree-zero Gaussian splats from a 3DGS PLY or a
  metres/Z-up USD Gaussian field, with build-time per-row placement. High-order
  harmonics are refused rather than silently discarded. Only RGB is exposed for
  that render path: route depth, normals, or segmentation to a separate
  rigid-only renderer. The PLY conversion is stored in the shared asset cache.
  RTX/NuRec is not exposed.
- See [VALIDATION.md](VALIDATION.md) for known conformance failures. The tested
  outputs and rates are not a claim that every Isaac Lab asset or feature works.
