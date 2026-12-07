"""Simulator-free Genesis registration."""
from dataclasses import replace

from unienv_sim.assets import OverridePath as P
from unienv_sim.plugins import BackendSpec, Hosting, PhysicsCapabilities, PhysicsRole, RenderCapabilities, RenderRole

from unienv_sim.scene.material_channels import BASE_COLOR_CHANNELS, SCALAR_CHANNELS
from unienv_sim.world.capabilities import LightingCapabilities
from unienv_sim.world.segmentation import SEG_OUTPUTS

_WORLD = "unienv_sim_genesis.world:GenesisWorld"
PHYSICS = PhysicsCapabilities(slot_modes=frozenset({"park", "reload"}), devices=("cuda", "cpu"), seeding="global", body_pose_in_state=True,
                              loop_closures=True, tendons=True, body_properties_per_env=True,
                              per_env_overrides=frozenset(p.value for p in (
                                  P.LINK_MASS, P.LINK_COM, P.LINK_INERTIA, P.LINK_FRICTION,
                                  P.JOINT_DAMPING, P.JOINT_ARMATURE, P.JOINT_FRICTION, P.JOINT_DEFAULT_POSITION,
                                  P.ACTUATOR_KP, P.ACTUATOR_KD, P.ACTUATOR_EFFORT_LIMIT, P.ACTUATOR_VELOCITY_LIMIT,
                                  P.ACTUATOR_CTRL_RANGE)))
RASTER = RenderCapabilities(renderers=("raster",), devices=("cuda", "cpu"), material_channels=SCALAR_CHANNELS | {"metallic_roughness_texture", "normal_texture",
                                                                       "occlusion_texture", "emissive", "emissive_texture"},
    outputs=frozenset({"rgb", "depth"}) | SEG_OUTPUTS, seg_levels=frozenset({"entity", "link", "visual"}),
    lighting=LightingCapabilities(lights=frozenset({"distant", "point"}), max_lights=4, shadows=False))
BATCH = RenderCapabilities(renderers=("batch",), devices=("cuda",), material_channels=BASE_COLOR_CHANNELS,
    outputs=frozenset({"rgb", "depth"}) | SEG_OUTPUTS, seg_levels=frozenset({"entity", "link", "visual"}),
    lighting=LightingCapabilities(dome=frozenset(), background=frozenset()))
NYX = RenderCapabilities(renderers=("nyx",), devices=("cuda",), material_channels=SCALAR_CHANNELS, outputs=frozenset({"rgb"}), splats=True,
    lighting=LightingCapabilities(dome=frozenset({"uniform", "texture"}), background=frozenset(),
                                  dome_background_coupled=True, texture_dome_shadows="always"))
BACKEND = BackendSpec(
    "genesis", {name: ">=1,<2" for name in ("World", "Renderer", "Contact", "BodyProperties")},
    physics=PhysicsRole(_WORLD, PHYSICS, ("urdf+glb",), {
        "Contact": "unienv_sim_genesis.components:Contact",
        "BodyProperties": "unienv_sim_genesis.components:BodyProperties",
    }, overrides={"EEFPoseController": "unienv_sim_genesis.controllers:GenesisEEFPoseController"}),
    render=RenderRole(_WORLD, replace(RASTER, renderers=("raster", "batch", "nyx"),
                                      variants={"raster": RASTER, "batch": BATCH, "nyx": NYX}), ("urdf+glb",)),
    hosting=Hosting(python=">=3.12"), native_handle="genesis.Scene",
)
