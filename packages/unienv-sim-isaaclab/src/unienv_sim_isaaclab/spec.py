"""Simulator-free registration, including on an orchestration host."""
from functools import partial

from unienv_sim.assets.loss_policy import register_transport_rules
from unienv_sim.assets.runtime_overrides import OverridePath
from unienv_sim.plugins import BackendSpec, Graphics, Hosting, LightingCapabilities, PhysicsCapabilities, PhysicsRole, RenderCapabilities, RenderRole
from unienv_sim.scene.material_channels import BASE_COLOR_CHANNELS

from unienv_sim.world._build_report import register_deformable_rule

from ._parity import physics_transport

register_transport_rules("isaaclab", "physics", "usd", partial(physics_transport, newton=False))
register_transport_rules("isaaclab-newton", "physics", "usd", partial(physics_transport, newton=True))


for backend in ("isaaclab", "isaaclab-newton"):
    for kind in ("cloth", "volume"):
        register_deformable_rule(backend, kind, "deformable.state.canonical", "canonical USD simulation mesh and nodal tensor state")

register_deformable_rule("isaaclab-newton", "rod", "deformable.state.cable",
                         "reconstruct segment endpoints; no axial state or twist in portable packet")
register_deformable_rule("isaaclab-newton", "rod", "deformable.material.cable",
                         "diameter = 2 × radius; map isotropic E and shear modulus to segment material")
register_deformable_rule("isaaclab", "rod", "deformable.rod.unsupported", "PhysX has no cable asset")
register_deformable_rule("isaaclab", "cloth", "deformable.material.membrane", "PhysX surface material")
register_deformable_rule("isaaclab-newton", "volume", "deformable.material.lame", "Newton VBD tetrahedral elasticity")
register_deformable_rule("isaaclab-newton", "cloth", "deformable.material.vbd_cloth", "tri_ke/tri_ka membrane and edge_ke bend")


PYTHON_VERSION = (3, 12)

_RTX = LightingCapabilities(lights=frozenset({"distant", "point", "spot", "rect", "disk"}),
                            soft_shadows=True, dome=frozenset({"uniform", "texture"}),
                            dome_background_coupled=True, texture_dome_shadows="always")
_WARP = LightingCapabilities(lights=frozenset({"distant"}), shadows=False,
                             per_env=frozenset({"lights", "dome", "background"}),
                             texture_dome_shadows="never")


def _backend(name, world, extra, renderer, lighting, *, validate, prepare):
    factory = f"unienv_sim_isaaclab.world:{world}"
    rtx = renderer == "rtx"
    family = "nvidia:rtx" if rtx else "nvidia:cuda"
    channels = BASE_COLOR_CHANNELS | ({"metallic", "roughness", "emissive", "emissive_texture"} if rtx else set())
    kinds = frozenset({"volume", "cloth"} if rtx else {"volume", "cloth", "rod"})
    surface_passes = {"rgb", "depth"}
    seg = {"seg_entity", "seg_link", "seg_visual", "seg_class"}
    if not rtx:
        surface_passes.add("normals")
    if rtx:
        surface_passes.update({"seg_entity", "seg_link", "seg_visual", "seg_class"})
    return BackendSpec(
        name, {"World": ">=1,<2", "Renderer": ">=1,<2", "Contact": ">=1,<2", "BodyProperties": ">=1,<2", "Deformables": ">=1,<2"},
        families=("isaac",), hosting=Hosting(python=f"=={PYTHON_VERSION[0]}.{PYTHON_VERSION[1]}.*", extras=extra),
        physics=PhysicsRole(factory, PhysicsCapabilities(
            deformables=kinds, deformable_self_collision=kinds,
            deformable_attachments=kinds,
            deformable_one_way=frozenset() if rtx else frozenset({"volume", "cloth", "rod"}),
            deformable_fixed_attachment_motion=frozenset() if rtx else frozenset({"cloth", "volume"}),
            seeding="none", body_properties_per_env=True, slot_modes=frozenset({"park", "reload"}),
            worlds_per_process=1, tendon_kinds=None, loop_closure_kinds=None,
            actuator_kinds=frozenset({"position", "velocity", "effort"}),
            fixed_tendon_features=frozenset({"spring", "damping", "rest_point"}
                                           | ({"limits", "rest_interval"} if renderer == "warp" else set())),
            mimic_forms=frozenset({"affine_scalar"}),
            derived_sensors=frozenset({"IMU", "Range"}),
            unsupported_internal_joints=frozenset({"planar", "floating"} if world == "KitWorld" else {"floating"}),
            per_env_overrides=frozenset({OverridePath.LINK_MASS, OverridePath.LINK_COM, OverridePath.LINK_INERTIA,
                                         OverridePath.JOINT_DEFAULT_POSITION, OverridePath.JOINT_ARMATURE,
                                         OverridePath.JOINT_FRICTION, OverridePath.JOINT_DAMPING,
                                         OverridePath.ACTUATOR_KP, OverridePath.ACTUATOR_KD,
                                         OverridePath.ACTUATOR_EFFORT_LIMIT, OverridePath.ACTUATOR_CTRL_RANGE}),
        ), ("usd",), {
            "Deformables": "unienv_sim.components.contracts:Deformables",
            "Contact": "unienv_sim_isaaclab.components:Contact",
            "BodyProperties": "unienv_sim_isaaclab.components:BodyProperties",
        }, overrides={
            "IMU": "unienv_sim_isaaclab.sensors:IMU",
            "ForceTorque": "unienv_sim_isaaclab.sensors:ForceTorque",
            **({"Range": "unienv_sim_isaaclab.sensors:NewtonRange",
                "JointTorque": "unienv_sim_isaaclab.sensors:NewtonJointTorque"} if renderer == "warp" else {}),
            "EEFPoseController": "unienv_sim_isaaclab.controllers:IsaacEEFPoseController",
        }, validate_scene=f"unienv_sim_isaaclab._validate:{validate}"),
        # RTX's Replicator annotator exposes shading normals, not the
        # geometric camera-space normals required by the portable contract.
        render=RenderRole(factory, RenderCapabilities(renderers=(renderer,), deformable_surfaces=True, material_channels=channels,
                          deformable_outputs={kind: frozenset(surface_passes | (seg if kind == "rod" else set()))
                                              for kind in sorted(kinds)},
                          split_deformable_surfaces=rtx, lighting=lighting,
                          splat_outputs=frozenset({"rgb"}) if not rtx else frozenset(),
                          output_devices=("cuda",), graphics=(Graphics(renderer, (family,), (family,)),),
                          outputs=frozenset({"rgb", "depth", "seg_entity", "seg_link", "seg_visual", "seg_class"}
                                           | ({"normals"} if renderer == "warp" else set())),
                          seg_levels=frozenset({"entity", "link", "visual"})),
                          ("usd",), graphics_setup="unienv_sim.plugins.torch_cuda:configure_cuda_graphics",
                          native_asset_features=frozenset({"mdl_material"} if rtx else ())),
        verified_with={"isaaclab": "3.0.0", "isaacsim": "6.2.0.0", "warp-lang": "1.17.0"} if rtx else {
            "isaaclab": "3.0.0", "newton": "1.6.1", "newton-usd-schemas": "0.8.0", "mujoco": "3.12.0",
            "mujoco-warp": "3.12.0", "warp-lang": "1.17.0", "open3d": "0.20.0",
        },
        native_handle="isaaclab.sim.SimulationContext (stage and physics manager)",
        parity_rule_tables=('unienv_sim_isaaclab._parity:PHYSICS_RULES', 'unienv_sim_isaaclab._parity:RENDER_RULES'),
        native_options_schema=f"unienv_sim_isaaclab:native_options_{name}.json",
        prepare_assets=f"unienv_sim_isaaclab._runtime:{prepare}",
        report_sections="unienv_sim_isaaclab._report:report_sections",
    )


KIT = _backend("isaaclab", "KitWorld", "kit", "rtx", _RTX,
               validate="kit_scene", prepare="prepare_kit_assets")
NEWTON = _backend("isaaclab-newton", "NewtonWorld", "newton", "warp", _WARP,
                  validate="newton_scene", prepare="prepare_newton_assets")
