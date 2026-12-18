"""Simulator-free registration, including on an orchestration host."""
from dataclasses import replace
from functools import partial

from unienv_sim.assets.loss_policy import register_transport_rules, register_verbatim_composition
from unienv_sim.assets.runtime_overrides import OverridePath
from unienv_sim.plugins import BackendSpec, Graphics, Hosting, LightingCapabilities, PhysicsCapabilities, PhysicsRole, RenderCapabilities, RenderRole
from unienv_sim.plugins._metadata import installed_version
from unienv_sim.scene.material_channels import BASE_COLOR_CHANNELS

from ._parity import physics_transport

#: Authored PreviewSurface channels that RTX path tracing renders (Kit RTX and Kit-less OVRTX alike).
RTX_CHANNELS = BASE_COLOR_CHANNELS | {"metallic", "roughness", "emissive", "emissive_texture", "alpha_mode",
                                      "opacity_texture", "normal_texture"}

register_transport_rules("isaaclab", "physics", "usd", partial(physics_transport, newton=False))
register_transport_rules("isaaclab-newton", "physics", "usd", partial(physics_transport, newton=True))


def _deformable_rules(rtx):
    canonical = tuple(("deformable", kind, "deformable.state.canonical", "canonical USD simulation mesh and nodal tensor state")
                      for kind in ("cloth", "volume"))
    if rtx:
        return (*canonical, ("deformable", "rod", "deformable.rod.unsupported", "PhysX has no cable asset"),
                ("deformable", "cloth", "deformable.material.membrane", "PhysX surface material"))
    return (*canonical,
            ("deformable", "rod", "deformable.state.cable", "reconstruct segment endpoints; no axial state or twist in portable packet"),
            ("deformable", "rod", "deformable.material.cable", "diameter = 2 × radius; map isotropic E and shear modulus"),
            ("deformable", "volume", "deformable.material.lame", "Newton VBD tetrahedral elasticity"),
            ("deformable", "cloth", "deformable.material.vbd_cloth", "tri_ke/tri_ka membrane and edge_ke bend"))


PYTHON_VERSION = (3, 12)
# Newton 1.6.1's [sim] extra requires the 3.12 patch line for both wheels.
NEWTON_MUJOCO = "~=3.12.0"

_RTX = LightingCapabilities(lights=frozenset({"distant", "point", "spot", "rect", "disk"}),
                            soft_shadows=True, per_env=frozenset({"lights"}), dome=frozenset({"uniform", "texture"}),
                            dome_background_coupled=True, texture_dome_shadows="always")
_WARP = LightingCapabilities(lights=frozenset({"distant"}), shadows=False,
                             per_env=frozenset({"lights", "dome", "background"}),
                             texture_dome_shadows="never")


def _renderers(caps, rtx):
    if rtx:
        return caps
    ovrtx = replace(caps, renderers=("ovrtx",), lighting=replace(_RTX, per_env=frozenset(), maps_exposure=True, uniform_dome_shadows="always",
                                     dome_background_coupled=False, native_dome_background=True),
                    graphics=(Graphics("ovrtx", ("nvidia:rtx",), ("nvidia:rtx",)),),
                    material_channels=RTX_CHANNELS, material_alpha_test=True,
                    depth_normals=True, deformable_surfaces=True, deformable_outputs={kind: caps.outputs for kind in caps.deformable_outputs},
                    splat_outputs=frozenset())
    optix = replace(caps, renderers=("optix",), deformable_surfaces=False, deformable_outputs={},
                    depth_normals=True, splat_outputs=frozenset(), rigid_segmentation_with_splats=False,
                    graphics=(Graphics("optix", ("nvidia:cuda",), ("nvidia:cuda",)),))
    return replace(ovrtx, renderers=("ovrtx", "warp", "optix"),
                   optional_renderer_dependencies={"optix": "warp_optix"},
                   variants={"ovrtx": ovrtx, "warp": caps, "optix": optix})


def _backend(name, world, extra, renderer, lighting, *, validate, prepare):
    factory = f"unienv_sim_isaaclab.world:{world}"
    rtx = renderer == "rtx"
    family = "nvidia:rtx" if rtx else "nvidia:cuda"
    channels = RTX_CHANNELS if rtx else BASE_COLOR_CHANNELS
    kinds = frozenset({"volume", "cloth"} if rtx else {"volume", "cloth", "rod"})
    surface_passes = {"rgb", "depth", "range"}
    seg = {"seg_entity", "seg_link", "seg_visual", "seg_class"}
    if not rtx:
        surface_passes.add("normals")
    if rtx:
        surface_passes.update({"seg_entity", "seg_link", "seg_visual", "seg_class"})
    return BackendSpec(
        name, {"World": ">=1,<2", "Renderer": ">=1,<2", "Contact": ">=1,<2", "BodyProperties": ">=1,<2", "Deformables": ">=1,<2"},
        families=("isaac",), hosting=Hosting(python=f"=={PYTHON_VERSION[0]}.{PYTHON_VERSION[1]}.*", extras=extra),
        physics=PhysicsRole(factory, PhysicsCapabilities(
            mujoco_sidecar=world == "NewtonWorld",
            contact_pairs=world == "NewtonWorld", contact_partner_filter=True, tick_scheduled_targets=world == "NewtonWorld",
            deformables=kinds, deformable_self_collision=kinds, adapter_rules=_deformable_rules(rtx),
            deformable_attachments=kinds,
            deformable_one_way=frozenset() if rtx else frozenset({"volume", "cloth", "rod"}),
            deformable_fixed_attachment_motion=frozenset() if rtx else frozenset({"cloth", "volume"}),
            seeding="none", body_pose_in_state=True, body_properties_per_env=True, slot_modes=frozenset({"park", "reload"}),
            worlds_per_process=1, native_checkpoint=world == "NewtonWorld", tendon_kinds=None, loop_closure_kinds=None,
            actuator_kinds=frozenset({"position", "velocity", "effort"} | ({"pid"} if world == "NewtonWorld" else set())),
            fixed_tendon_features=frozenset({"spring", "damping", "rest_point", "limits", "rest_interval"}),
            mimic_forms=frozenset({"affine_scalar"}),
            derived_sensors=frozenset({"IMU", "Range"} | ({"JointForce"} if rtx else set())),
            joint_force_quantities=frozenset({"projected"} if rtx else ()),
            scene_base_lowering=True,
            unsupported_internal_joints=frozenset({"planar", "floating"} if world == "KitWorld" else ()),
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
        render=RenderRole(factory, _renderers(RenderCapabilities(renderers=(renderer,), deformable_surfaces=True, material_channels=channels,
                          deformable_outputs={kind: frozenset(surface_passes | (seg if kind == "rod" else set()))
                                              for kind in sorted(kinds)},
                          split_deformable_surfaces=rtx, lighting=lighting,
                          splat_outputs=frozenset({"rgb"}) if not rtx else frozenset(),
                          depth_normals=rtx, material_alpha_test=rtx,
                          output_devices=("cuda",), graphics=(Graphics(renderer, (family,), (family,)),),
                          lens_models=frozenset({"none", "equidistant"}),
                          lens_profile="unienv_sim_isaaclab._lens:lens_profile",
                          outputs=frozenset({"rgb", "depth", "range", "normals", "seg_entity", "seg_link", "seg_visual", "seg_class"}),
                          seg_levels=frozenset({"entity", "link", "visual"})), rtx),
                          ("usd",), graphics_setup="unienv_sim_isaaclab._graphics:setup",
                          native_asset_features=frozenset({"mdl_material"} if rtx else ()),
                          lighting_rules="unienv_sim_isaaclab._lighting:rules"),
        verified_with={"isaaclab": "3.0.0", "isaacsim": "6.2.0.0", "warp-lang": "1.17.0"} if rtx else {
            "isaaclab": "==3.1.0", "newton": "==1.9.0", "newton-usd-schemas": "0.9.0",
            "mujoco": "==4.1.0", "mujoco-warp": "==4.1.0", "warp-lang": "==1.20.1", "open3d": "0.20.0",
            "ovrtx": "0.7.0.1794596436", "ovstage": "0.4.0.1794520352",
        } if installed_version("isaaclab") == "3.1.0" else {
            "isaaclab": "==3.0.0", "newton": "==1.6.1", "newton-usd-schemas": "0.8.0",
            "mujoco": NEWTON_MUJOCO, "mujoco-warp": NEWTON_MUJOCO, "warp-lang": "==1.17.0", "open3d": "0.20.0",
            "ovrtx": "0.5.1.385782", "ovstage": "0.2.1.385922",
        },
        native_handle="isaaclab.sim.SimulationContext (stage and physics manager)",
        parity_rule_tables=('unienv_sim_isaaclab._parity:PHYSICS_RULES', 'unienv_sim_isaaclab._parity:RENDER_RULES',
                            'unienv_sim_isaaclab._pid:RULES'),
        native_options_schema=f"unienv_sim_isaaclab:native_options_{name}.json",
        prepare_assets=f"unienv_sim_isaaclab._runtime:{prepare}",
        report_sections="unienv_sim_isaaclab._report:report_sections",
    )


KIT = _backend("isaaclab", "KitWorld", "kit", "rtx", _RTX,
               validate="kit_scene", prepare="prepare_kit_assets")
NEWTON = _backend("isaaclab-newton", "NewtonWorld", "newton", "warp", _WARP,
                  validate="newton_scene", prepare="prepare_newton_assets")


OVPHYSX = replace(
    KIT, name="ovphysx", hosting=replace(KIT.hosting, extras="ovphysx"),
    physics=replace(KIT.physics, world="unienv_sim_isaaclab.world:OvPhysxWorld",
                    validate_scene="unienv_sim_isaaclab._validate:ovphysx_scene"),
    render=replace(KIT.render, renderer="unienv_sim_isaaclab.world:OvPhysxWorld",
                   capabilities=replace(NEWTON.render.capabilities.for_variant("ovrtx"),
                                        deformable_outputs={kind: NEWTON.render.capabilities.outputs
                                                            for kind in ("cloth", "volume")}),
                   native_asset_features=frozenset()),
    verified_with={"isaaclab": "3.0.0", "ovphysx": "0.6.4.72118723", "ovrtx": "0.5.1.385782",
                   "ovstage": "0.2.1.385922", "warp-lang": "1.17.0"},
    native_options_schema="unienv_sim_isaaclab:native_options_ovphysx.json",
    prepare_assets="unienv_sim_isaaclab._runtime:prepare_ovphysx_assets",
)
register_transport_rules("ovphysx", "physics", "usd", partial(physics_transport, newton=False))

for _backend in ("isaaclab", "isaaclab-newton", "ovphysx"):
    register_verbatim_composition(_backend, "physics", "usd", allow_converted=True)
