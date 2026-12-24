"""Simulator-free registration, including on an orchestration host."""
from dataclasses import replace
from functools import partial

from unienv_sim.assets.loss_policy import register_transport_rules, register_verbatim_composition
from unienv_sim.assets.runtime_overrides import OverridePath
from unienv_sim.plugins import BackendSpec, Graphics, Hosting, LightingCapabilities, PhysicsCapabilities, PhysicsRole, RenderCapabilities, RenderRole
from unienv_sim.scene.material_channels import BASE_COLOR_CHANNELS

from ._parity import physics_transport

#: Authored PreviewSurface channels that OVRTX renders.
RTX_CHANNELS = BASE_COLOR_CHANNELS | {"metallic", "roughness", "emissive", "emissive_texture", "alpha_mode",
                                      "opacity_texture", "normal_texture"}

register_transport_rules("ovphysx", "physics", "usd", partial(physics_transport, newton=False))
register_transport_rules("isaaclab-newton", "physics", "usd", partial(physics_transport, newton=True))


def _deformable_rules(physx):
    canonical = tuple(("deformable", kind, "deformable.state.canonical", "canonical USD simulation mesh and nodal tensor state")
                      for kind in ("cloth", "volume"))
    if physx:
        return (*canonical, ("deformable", "rod", "deformable.rod.unsupported", "PhysX has no cable asset"),
                ("deformable", "cloth", "deformable.material.membrane", "PhysX surface material"))
    return (*canonical,
            ("deformable", "rod", "deformable.state.cable", "reconstruct segment endpoints; no axial state or twist in portable packet"),
            ("deformable", "rod", "deformable.material.cable", "diameter = 2 × radius; map isotropic E and shear modulus"),
            ("deformable", "volume", "deformable.material.lame", "Newton VBD tetrahedral elasticity"),
            ("deformable", "cloth", "deformable.material.vbd_cloth", "tri_ke/tri_ka membrane and edge_ke bend"))


PYTHON_VERSION = (3, 12)
# Newton 1.9's [sim] extra requires the 4.1 patch line for both wheels.
NEWTON_MUJOCO = "~=4.1.0"

_RTX = LightingCapabilities(lights=frozenset({"distant", "point", "spot", "rect", "disk"}),
                            soft_shadows=True, per_env=frozenset({"lights"}), dome=frozenset({"uniform", "texture"}),
                            dome_background_coupled=True, texture_dome_shadows="always")
_WARP = LightingCapabilities(lights=frozenset({"distant"}), shadows=False,
                             per_env=frozenset({"lights", "dome", "background"}),
                             texture_dome_shadows="never")


def _renderers(caps, physx):
    ovrtx = replace(caps, renderers=("ovrtx",), backdrop_mesh=True, lighting=replace(_RTX, maps_exposure=True, uniform_dome_shadows="always",
                                     dome_background_coupled=False, native_dome_background=True),
                    graphics=(Graphics("ovrtx", ("nvidia:rtx",), ("nvidia:rtx",)),),
                    material_channels=RTX_CHANNELS, material_alpha_test=True,
                    depth_normals=True, deformable_surfaces=True, deformable_outputs={kind: caps.outputs for kind in caps.deformable_outputs},
                    split_deformable_surfaces=True, split_deformable_kinds=frozenset({"cloth"}),
                    cloth_material_routes=frozenset({"split"}),
                    splat_outputs=frozenset())
    if physx:
        return ovrtx
    optix = replace(caps, renderers=("optix",), deformable_surfaces=False, deformable_outputs={},
                    depth_normals=True, splat_outputs=frozenset(), rigid_segmentation_with_splats=False,
                    graphics=(Graphics("optix", ("nvidia:cuda",), ("nvidia:cuda",)),))
    return replace(ovrtx, renderers=("ovrtx", "warp", "optix"),
                   optional_renderer_dependencies={"optix": "warp_optix"},
                   variants={"ovrtx": ovrtx, "warp": caps, "optix": optix})


def select_capabilities(base, options):
    """Pressure requires the native MJWarp contact stream."""
    solver = options.get("solver", {})
    if (options.get("newton_contact_pipeline") == "newton" or not solver.get("use_mujoco_contacts", True)
            or solver.get("disable_contacts") or solver.get("use_mujoco_cpu")):
        return replace(base, derived_sensors=base.derived_sensors - {"Tactile"})
    return base


def _backend(name, world, extra, *, validate, prepare):
    factory = f"unienv_sim_isaaclab.world:{world}"
    physx = name == "ovphysx"
    kinds = frozenset({"volume", "cloth"} if physx else {"volume", "cloth", "rod"})
    surface_passes = {"rgb", "depth", "range", "normals"}
    seg = {"seg_entity", "seg_link", "seg_visual", "seg_class"}
    return BackendSpec(
        name, {"World": ">=1,<2", "Renderer": ">=1,<2", "Contact": ">=1,<2", "BodyProperties": ">=1,<2", "Deformables": ">=1,<2",
               **({} if physx else {"SurfaceVelocity": ">=1,<2", "Suction": ">=1,<2"})},
        families=("isaac",), hosting=Hosting(python=f"=={PYTHON_VERSION[0]}.{PYTHON_VERSION[1]}.*", extras=extra),
        physics=PhysicsRole(factory, PhysicsCapabilities(
            mujoco_sidecar=not physx,
            contact_pairs=not physx, contact_partner_filter=True, tick_scheduled_targets=not physx,
            tick_interpolated_targets=not physx,
            deformables=kinds, deformable_self_collision=kinds, adapter_rules=_deformable_rules(physx),
            deformable_attachments=kinds,
            deformable_one_way=frozenset() if physx else frozenset({"volume", "cloth", "rod"}),
            deformable_fixed_attachment_motion=frozenset() if physx else frozenset({"cloth", "volume"}),
            seeding="none", body_pose_in_state=True, body_properties_per_env=True, slot_modes=frozenset({"park", "reload"}),
            worlds_per_process=1, native_checkpoint=not physx, tendon_kinds=None, loop_closure_kinds=None,
            actuator_kinds=frozenset({"position", "velocity", "effort"} | ({"pid"} if not physx else set())),
            fixed_tendon_features=frozenset({"spring", "damping", "rest_point", "limits", "rest_interval"}),
            mimic_forms=frozenset({"affine_scalar"}),
            derived_sensors=frozenset({"IMU", "Range"} | ({"JointForce"} if physx else {"Tactile"})),
            joint_force_quantities=frozenset({"projected"} if physx else ()),
            scene_base_lowering=True,
            unsupported_internal_joints=frozenset({"planar", "floating"} if physx else ()),
            per_env_overrides=frozenset({OverridePath.LINK_MASS, OverridePath.LINK_COM, OverridePath.LINK_INERTIA,
                                         OverridePath.JOINT_DEFAULT_POSITION, OverridePath.JOINT_ARMATURE,
                                         OverridePath.JOINT_FRICTION, OverridePath.JOINT_DAMPING,
                                         OverridePath.ACTUATOR_KP, OverridePath.ACTUATOR_KD,
                                         OverridePath.ACTUATOR_EFFORT_LIMIT, OverridePath.ACTUATOR_CTRL_RANGE}),
        ), ("usd",), {
            "Deformables": "unienv_sim.components.contracts:Deformables",
            "Contact": "unienv_sim_isaaclab.components:Contact",
            "BodyProperties": "unienv_sim_isaaclab.components:BodyProperties",
            **({} if physx else {"SurfaceVelocity": "unienv_sim_isaaclab.components:SurfaceVelocity",
                                 "Suction": "unienv_sim_isaaclab._suction:Suction"}),
        }, overrides={
            "IMU": "unienv_sim_isaaclab.sensors:IMU",
            "ForceTorque": "unienv_sim_isaaclab.sensors:ForceTorque",
            **({"Range": "unienv_sim_isaaclab.sensors:NewtonRange",
                "JointTorque": "unienv_sim_isaaclab.sensors:NewtonJointTorque"} if not physx else {}),
            "EEFPoseController": "unienv_sim_isaaclab.controllers:IsaacEEFPoseController",
        }, validate_scene=f"unienv_sim_isaaclab._validate:{validate}",
        select_capabilities=None if physx else "unienv_sim_isaaclab.spec:select_capabilities"),
        render=RenderRole(factory, _renderers(RenderCapabilities(renderers=("warp",), deformable_surfaces=True,
                          material_channels=BASE_COLOR_CHANNELS,
                          deformable_outputs={kind: frozenset(surface_passes | (seg if kind == "rod" else set()))
                                              for kind in sorted(kinds)},
                          split_deformable_surfaces=False, lighting=_WARP,
                          splat_outputs=frozenset({"rgb"}),
                          output_devices=("cuda",), graphics=(Graphics("warp", ("nvidia:cuda",), ("nvidia:cuda",)),),
                          lens_models=frozenset({"none", "equidistant"}),
                          lens_profile="unienv_sim_isaaclab._lens:lens_profile",
                          outputs=frozenset({"rgb", "depth", "range", "normals", "seg_entity", "seg_link", "seg_visual", "seg_class"}),
                          seg_levels=frozenset({"entity", "link", "visual"})), physx),
                          ("usd",), graphics_setup="unienv_sim_isaaclab._graphics:setup"),
        verified_with={
            "isaaclab": ">=3.1,<3.2", "ovphysx": "0.8.1.45833638316", "ovrtx": "0.7.0.1794596436",
            "ovstage": "0.4.0.1794520352", "warp-lang": "1.20.1",
        } if physx else {
            "isaaclab": "==3.1.0", "newton": "==1.9.0", "newton-usd-schemas": "0.9.0",
            "mujoco": NEWTON_MUJOCO, "mujoco-warp": NEWTON_MUJOCO, "warp-lang": "==1.20.1",
            "warp-optix": "==0.3.3", "open3d": "0.20.0",
            "ovrtx": "0.7.0.1794596436", "ovstage": "0.4.0.1794520352",
        },
        native_handle="isaaclab.sim.SimulationContext (stage and physics manager)",
        parity_rule_tables=('unienv_sim_isaaclab._parity:PHYSICS_RULES', 'unienv_sim_isaaclab._parity:RENDER_RULES',
                            'unienv_sim_isaaclab._pid:RULES'),
        native_options_schema=f"unienv_sim_isaaclab:native_options_{name}.json",
        prepare_assets=f"unienv_sim_isaaclab._runtime:{prepare}",
        report_sections="unienv_sim_isaaclab._report:report_sections",
    )


NEWTON = _backend("isaaclab-newton", "NewtonWorld", "newton",
                  validate="newton_scene", prepare="prepare_newton_assets")
OVPHYSX = _backend("ovphysx", "OvPhysxWorld", "ovphysx",
                   validate="ovphysx_scene", prepare="prepare_ovphysx_assets")

for backend in (NEWTON, OVPHYSX):
    register_verbatim_composition(backend.name, "physics", "usd", allow_converted=True)
