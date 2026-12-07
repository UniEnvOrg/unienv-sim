"""Simulator-free Genesis registration."""
from dataclasses import replace

from unienv_sim.assets import OverridePath as P
from unienv_sim.plugins import BackendSpec, Hosting, PhysicsCapabilities, PhysicsRole, RenderCapabilities, RenderRole

_WORLD = "unienv_sim_genesis.world:GenesisWorld"
PHYSICS = PhysicsCapabilities(slot_modes=frozenset({"park", "reload"}), devices=("cuda", "cpu"), seeding="global", body_pose_in_state=True,
                              loop_closures=True, tendons=True, body_properties_per_env=True,
                              per_env_overrides=frozenset(p.value for p in (
                                  P.LINK_MASS, P.LINK_COM, P.LINK_INERTIA, P.LINK_FRICTION,
                                  P.JOINT_DAMPING, P.JOINT_ARMATURE, P.JOINT_FRICTION, P.JOINT_DEFAULT_POSITION,
                                  P.ACTUATOR_KP, P.ACTUATOR_KD, P.ACTUATOR_EFFORT_LIMIT, P.ACTUATOR_VELOCITY_LIMIT,
                                  P.ACTUATOR_CTRL_RANGE)))
RASTER = RenderCapabilities(renderers=("raster",), devices=("cuda", "cpu"), pbr="full")
BATCH = RenderCapabilities(renderers=("batch",), devices=("cuda",), pbr="base_color")
NYX = RenderCapabilities(renderers=("nyx",), devices=("cuda",), pbr="scalar", env_map_lighting=True, outputs=frozenset({"rgb"}))
BACKEND = BackendSpec(
    "genesis", {name: ">=1,<2" for name in ("World", "Renderer", "Contact", "BodyProperties")},
    physics=PhysicsRole(_WORLD, PHYSICS, ("urdf+glb",), {
        "Contact": "unienv_sim_genesis.components:Contact",
        "BodyProperties": "unienv_sim_genesis.components:BodyProperties",
    }, overrides={"EEFPoseController": "unienv_sim_genesis.controllers:GenesisEEFPoseController"}),
    render=RenderRole(_WORLD, replace(RASTER, renderers=("raster", "batch", "nyx"), env_map_lighting=True,
                                      variants={"raster": RASTER, "batch": BATCH, "nyx": NYX}), ("urdf+glb",)),
    hosting=Hosting(python=">=3.12"), native_handle="genesis.Scene",
)
