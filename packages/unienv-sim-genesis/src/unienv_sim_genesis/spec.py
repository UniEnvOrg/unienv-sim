"""Simulator-free Genesis registration."""
from dataclasses import replace
from importlib.metadata import PackageNotFoundError, version

from unienv_sim.assets import OverridePath as P
from unienv_sim.assets.loss_policy import register_transport_rules
from unienv_sim.plugins import BackendSpec, Graphics, Hosting, PhysicsCapabilities, PhysicsRole, RenderCapabilities, RenderRole

from unienv_sim.plugins.upstream import satisfies
from unienv_sim.scene.material_channels import BASE_COLOR_CHANNELS, SCALAR_CHANNELS
from unienv_sim.world.capabilities import LightingCapabilities
from unienv_sim.world.segmentation import SEG_OUTPUTS

from ._asset_parity import physics_transport

register_transport_rules("genesis", "physics", "urdf+glb", physics_transport)

_WORLD = "unienv_sim_genesis.world:GenesisWorld"
PHYSICS = PhysicsCapabilities(contact_partner_filter=True, derived_sensors=frozenset({"IMU", "ForceTorque", "JointTorque", "JointForce", "Range", "Tactile"}),
                              joint_force_quantities=frozenset({"smooth"}),
                              slot_modes=frozenset({"park", "reload"}), devices=("cuda", "cpu"), seeding="global", deterministic="per_process", body_pose_in_state=True,
                              native_batch_checkpoint=True,
                              deformables=frozenset({"cloth", "volume", "rod"}),
                              particles=frozenset({"liquid", "granular", "snow", "elastoplastic"}),
                              deformable_self_collision=frozenset({"cloth", "volume"}),
                              deformable_attachments=frozenset({"cloth", "volume", "rod", "particles"}),
                              loop_closure_kinds=frozenset({"point", "weld"}), tendon_kinds=None, body_properties_per_env=True,
                              actuator_kinds=frozenset({"position", "velocity", "effort"}),
                              adapter_rules=(("deformable", "rod", "deformable.rod.beam",
                                              "Square sections preserve area; barycentric centreline. Static stiffness was 3.8x–22.8x the Euler–Bernoulli reference across seven geometries, depending on slenderness and keypoint count; no universal modulus factor"),),
                              per_env_overrides=frozenset(p.value for p in (
                                  P.LINK_MASS, P.LINK_COM, P.LINK_INERTIA, P.LINK_FRICTION, P.GEOM_FRICTION,
                                  P.JOINT_DAMPING, P.JOINT_ARMATURE, P.JOINT_FRICTION, P.JOINT_DEFAULT_POSITION,
                                  P.ACTUATOR_KP, P.ACTUATOR_KD, P.ACTUATOR_EFFORT_LIMIT, P.ACTUATOR_VELOCITY_LIMIT,
                                  P.ACTUATOR_CTRL_RANGE)))
RASTER = RenderCapabilities(renderers=("raster",), resolve_authored_materials=True, backdrop_mesh=True, output_devices=("cuda", "cpu"), material_channels=SCALAR_CHANNELS | {"metallic_roughness_texture", "normal_texture", "occlusion_texture", "emissive", "emissive_texture"},
    deformable_surfaces=True, particle_surfaces=True,
    graphics=(Graphics("opengl-egl", ("gpu:opengl",), ("gpu:opengl",)), Graphics("opengl-osmesa", ("cpu",))),
    debug_draw_separate_pass=True,
    outputs=frozenset({"rgb", "rgb_debug", "depth", "normals"}) | SEG_OUTPUTS, seg_levels=frozenset({"entity", "link", "visual"}),
    lighting=LightingCapabilities(maps_exposure=True, lights=frozenset({"distant", "point"}), max_lights=4, shadow_lights=frozenset({"distant"}),
                                  shared_shadow_switch=True, uniform_dome_shadows="never"))
BATCH = RenderCapabilities(renderers=("batch",), resolve_authored_materials=True, backdrop_mesh=True, output_devices=("cuda",), material_channels=BASE_COLOR_CHANNELS,
    graphics=(Graphics("madrona", ("nvidia:cuda",), ("nvidia:cuda",)),),
    outputs=frozenset({"rgb", "depth", "normals"}) | SEG_OUTPUTS, seg_levels=frozenset({"entity", "link", "visual"}),
    lighting=LightingCapabilities(maps_exposure=True, dome=frozenset(), background=frozenset(), spot_profile="cutoff"))

_VERIFIED = {
    "genesis-world": ">=1.7,<1.8", "quadrants": ">=1.6,<1.7", "gs-madrona": "0.0.10",
    "gs-nyx-plugin": "0.2.1", "gs-nyx": "0.2.1",
}


def nyx_layout_matches(engine, plugin, sdk):
    return (satisfies(engine, _VERIFIED["genesis-world"]) and plugin == _VERIFIED["gs-nyx-plugin"]
            and sdk == _VERIFIED["gs-nyx"])


def _nyx_optics():
    try:
        if nyx_layout_matches(version("genesis-world"), version("gs-nyx-plugin"), version("gs-nyx")):
            return frozenset({"exposure", "focus"})
    except PackageNotFoundError:
        pass
    return frozenset()


# ROCm PyTorch uses the same `cuda` array device as NVIDIA PyTorch.
NYX = RenderCapabilities(renderers=("nyx",), render_only=True, resolve_authored_materials=True, backdrop_mesh=True, output_devices=("cuda",), material_channels=SCALAR_CHANNELS,
    graphics=(Graphics("vulkan", ("nvidia:cuda", "amd:hip"), ("nvidia:cuda",)),), outputs=frozenset({"rgb"}), splat_outputs=None, backdrop_splats=frozenset({".ply", ".spz"}),
    deformable_surfaces=True, particle_surfaces=True,
    camera_optics=_nyx_optics(),
    lighting=LightingCapabilities(dome=frozenset({"uniform", "texture"}), background=frozenset(),
                                  dome_background_coupled=True, per_env=frozenset({"dome"}), texture_dome_shadows="always",
                                  uniform_dome_shadows="always", spot_profile="inner_outer"))

BACKEND = BackendSpec(
    "genesis", {name: ">=1,<2" for name in ("World", "Renderer", "Contact", "BodyProperties", "Deformables", "Particles")},
    physics=PhysicsRole(_WORLD, PHYSICS, ("urdf+glb",), {
        "Deformables": "unienv_sim.components.contracts:Deformables",
        "Particles": "unienv_sim.components.contracts:Particles",
        "Contact": "unienv_sim_genesis.components:Contact",
        "BodyProperties": "unienv_sim_genesis.components:BodyProperties",
    }, overrides={"EEFPoseController": "unienv_sim_genesis.controllers:GenesisEEFPoseController",
                  "IMU": "unienv_sim_genesis.sensors:IMU", "Range": "unienv_sim_genesis.sensors:Range"},
        validate_scene="unienv_sim_genesis._asset_parity:validate_scene",
        eef_solver_ir="unienv_sim_genesis._native.couplings:eef_solver_ir"),
    render=RenderRole(_WORLD, replace(RASTER, renderers=("raster", "batch", "nyx"), debug_draw_separate_pass=False,
                                      optional_renderer_dependencies={"batch": "gs_madrona", "nyx": "gs_nyx_plugin"},
                                      outputs=RASTER.outputs - {"rgb_debug"}, variants={"raster": RASTER, "batch": BATCH, "nyx": NYX}), ("urdf+glb",),
                      graphics_setup="unienv_sim_genesis._graphics:setup"),
    parity_rule_tables=('unienv_sim_genesis._asset_parity:PHYSICS_ADAPTER_RULES',
                        'unienv_sim_genesis._asset_parity:physics_speed.rules'),
    native_options_schema="unienv_sim_genesis:native_options_genesis.json",
    hosting=Hosting(python=">=3.12"), native_handle="genesis.Scene",
    verified_with=_VERIFIED,
)
