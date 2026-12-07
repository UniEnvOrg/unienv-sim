# UniEnv Sim — Isaac Lab 3

Two **experimental** backends in the `isaac` asset-source family. Both are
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
                        outputs={"rgb": None, "depth": None, "seg": None})],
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
state are PyTorch CUDA tensors. Both renderers expose `rgb`, `depth` and the
current link-level `seg` output, with stable scene labels independent of native
annotator IDs. Only Warp advertises `normals`: RTX returns shading normals,
not the geometric camera-space normals required by the contract.

The adapter uses the role-specific core USD export or a supplied Z-up,
metre-scale USD override. Supply overrides with `Asset.load({"*": canonical,
"isaac:physics": physics_usd, "isaac:render": render_usd})`. The USD default
prim must contain the named canonical body/visual hierarchy; supply body/joint
maps for a different naming convention. `Asset.load` checks source agreement
before dispatching to the plugin. The core USD importer can add a synthetic
world root, which means some raw stages will not pass strict comparison with
an equivalent URDF or MJCF. Review those diagnostics rather than treating
arbitrary USD stages as portable robot or object assets.
The adapter keeps separate mapping tables for canonical and native
joint/body names. Scalar joints and floating roots use SI coordinates;
angular USD drive gains are written per degree and native target writes use
radians. The EEF override uses Isaac Lab's differential IK math over the
canonical chain without perturbing native physics for intermediate IK
iterations. Set `solver="portable"` to opt out of the override.

## Limits

- One live Isaac Lab scene per process, even between worlds of the same
  backend. Close it before creating another. The two flavours use different
  processes. Core remote hosting is not implemented in the composer. Newton
  physics + Kit RTX was probed upstream, but is not exposed as a UniEnv backend.
- `reload` slots are supported for choices sharing one canonical state layout.
  Native/parked slots, slots with a separate renderer, partial topology reload,
  internal free/planar joints, coupled tendons, loop closures, deformables and
  particles are not supported.
  L2 native snapshots and simulator-internal seeding are not advertised.
- `Contact` reports net world-frame forces; `BodyProperties` operates on
  native rigid bodies. Mass edits scale inertia, except where a separate
  static inertia override explicitly takes precedence. Sampled overrides are
  limited to `link.mass` and `joint.default_position`; not all native USD
  or runtime properties have a portable mapping. Body-level coefficient reads
  average the bound shapes when the authored values differ.
- The lighting plan is shared across the batch. RTX maps to UsdLux lights and
  uses a shared photographic calibration, not a radiometric guarantee. Warp
  uses native albedo, depth and normal rays with a calibrated Lambertian RGB
  pass; it does not claim cast shadows, local lights, or environment-texture
  illumination. The core reports substitutions when selecting a lighting rig.
- See [VALIDATION.md](VALIDATION.md) for known conformance failures. The tested
  outputs and rates are not a claim that every Isaac Lab asset or feature works.
