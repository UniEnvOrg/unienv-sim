"""Simulator-free registration, including on an orchestration host."""
from unienv_sim.assets.runtime_overrides import OverridePath
from unienv_sim.plugins import BackendSpec, Graphics, Hosting, LightingCapabilities, PhysicsCapabilities, PhysicsRole, RenderCapabilities, RenderRole


_RTX = LightingCapabilities(lights=frozenset({"distant", "point", "spot", "rect", "disk"}),
                            soft_shadows=True, dome=frozenset({"uniform", "texture"}),
                            dome_background_coupled=True, texture_dome_shadows="always")
_WARP = LightingCapabilities(lights=frozenset({"distant"}), shadows=False,
                             texture_dome_shadows="never")


def _backend(name, world, extra, renderer, pbr, lighting):
    factory = f"unienv_sim_isaaclab.world:{world}"
    family = "nvidia:rtx" if renderer == "rtx" else "nvidia:cuda"
    return BackendSpec(
        name, {"World": ">=1,<2", "Renderer": ">=1,<2", "Contact": ">=1,<2", "BodyProperties": ">=1,<2"},
        families=("isaac",), hosting=Hosting(python="==3.12.*", extras=extra),
        physics=PhysicsRole(factory, PhysicsCapabilities(
            seeding="none", body_properties_per_env=True, slot_modes=frozenset({"park", "reload"}),
            worlds_per_process=1, tendons=True, loop_closures=True,
            derived_sensors=frozenset({"IMU", "Range"}),
            unsupported_internal_joints=frozenset({"planar", "floating"} if world == "KitWorld" else {"floating"}),
            per_env_overrides=frozenset({OverridePath.LINK_MASS, OverridePath.JOINT_DEFAULT_POSITION}),
        ), ("usd",), {
            "Contact": "unienv_sim_isaaclab.components:Contact",
            "BodyProperties": "unienv_sim_isaaclab.components:BodyProperties",
        }, overrides={
            "IMU": "unienv_sim_isaaclab.sensors:IMU",
            **({"Range": "unienv_sim_isaaclab.sensors:NewtonRange"} if renderer == "warp" else {}),
            "EEFPoseController": "unienv_sim_isaaclab.controllers:IsaacEEFPoseController",
        }),
        # RTX's Replicator annotator exposes shading normals, not the
        # geometric camera-space normals required by the portable contract.
        render=RenderRole(factory, RenderCapabilities(renderers=(renderer,), pbr=pbr, lighting=lighting,
                          output_devices=("cuda",), graphics=(Graphics(renderer, (family,), (family,)),),
                          outputs=frozenset({"rgb", "depth", "seg_entity", "seg_link", "seg_visual", "seg_class"}
                                           | ({"normals"} if renderer == "warp" else set())),
                          seg_levels=frozenset({"entity", "link", "visual"})),
                          ("usd",), graphics_setup="unienv_sim.world.graphics:configure_cuda_graphics"),
        verified_with={"isaaclab": "3.0.0", "isaacsim": "6.2.0.0"} if renderer == "rtx" else {
            "isaaclab": "3.0.0", "newton": "1.6.1", "mujoco": "3.12.0",
            "mujoco-warp": "3.12.0", "warp-lang": "1.17.0",
        },
        native_handle="isaaclab.sim.SimulationContext (stage and physics manager)",
        native_options_schema=f"unienv_sim_isaaclab:native_options_{name}.json",
        prepare_assets=f"unienv_sim_isaaclab._runtime:prepare_{extra}_assets",
    )


KIT = _backend("isaaclab", "KitWorld", "kit", "rtx", "base_color", _RTX)
NEWTON = _backend("isaaclab-newton", "NewtonWorld", "newton", "warp", "base_color", _WARP)
