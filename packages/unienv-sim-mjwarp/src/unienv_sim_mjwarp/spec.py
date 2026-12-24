"""Lightweight declarations for plugin discovery."""

from dataclasses import replace

from unienv_sim.assets.loss_policy import register_verbatim_asset, register_verbatim_composition
from unienv_sim.plugins import (
    BackendSpec,
    Graphics,
    LightingCapabilities,
    PhysicsCapabilities,
    PhysicsRole,
    RenderCapabilities,
    RenderRole,
)
from unienv_sim.scene.material_channels import BASE_COLOR_CHANNELS
from unienv_sim.scene.parity import ParityRule, ParityRules
from unienv_sim.world.segmentation import SEG_OUTPUTS
from unienv_sim_mujoco.family_spec import PER_ENV_OVERRIDES

_SENSORS = ("IMU", "ForceTorque", "JointTorque", "Range")


SPLAT_RULES = ParityRules("output", (
    ParityRule("output.mjwarp.splat.dc", "splats.spherical_harmonics", "approximated", "render DC color only"),
))



RESTITUTION_RULES = ParityRules("physics.mjwarp", (
    ParityRule("physics.mjwarp.restitution.elliptic", "physics.restitution", "mapped", "solve direct solref"),
    ParityRule("physics.mjwarp.restitution.pyramidal", "physics.restitution", "approximated",
               "solve direct solref with the pyramidal cone"),
))


PID_RULES = ParityRules("physics.mjwarp.pid", (
    ParityRule("physics.mjwarp.pid.native", "actuator.pid", "mapped",
               "native no-slew builtin PID, early activation and integral bounds"),
))


SPATIAL_TENDON_RULES = ParityRules("physics.mjwarp", (
    ParityRule("physics.mjwarp.spatial_tendon.unsupported", "tendon.spatial", "refused", "reject"),
))


register_verbatim_asset("mjwarp", "physics", "mjcf")
register_verbatim_composition("mjwarp", "physics", "mjcf")


def _renderers():
    raytrace = RenderCapabilities(renderers=("raytrace",), cubemap_faces=True, output_devices=("cuda",), batched=True,
                               graphics=(Graphics("warp", ("nvidia:cuda",), ("nvidia:cuda",)),),
                               material_channels=BASE_COLOR_CHANNELS, classic_material=True, classic_reflectance=False,
                               base_color_emission=True, linear_baked_base_color=True, resolve_authored_materials=True,
                               preserve_native_material_formats=frozenset({"mjcf"}), outputs=frozenset({"rgb", "depth", "normals"}) | SEG_OUTPUTS,
                               seg_levels=frozenset({"entity", "link", "visual"}),
                               lighting=LightingCapabilities(maps_exposure=True, background=frozenset({"color", "texture"}),
                                   per_env=frozenset({"lights", "dome"})), splat_outputs=frozenset({"rgb", "depth", "normals"}),
                               rigid_segmentation_with_splats=False, backdrop_mesh=True, backdrop_splats=frozenset({".ply"}), deformable_surfaces=True, depth_normals=True)
    # 4.1 OptiX supports smooth triangle and tetrahedral flex surfaces, not 1-D flexes.
    optix = replace(raytrace, renderers=("optix",), cubemap_faces=False, splat_outputs=frozenset(), backdrop_splats=frozenset(),
                    graphics=(Graphics("optix", ("nvidia:cuda",), ("nvidia:cuda",)),),
                    deformable_outputs={kind: raytrace.outputs for kind in ("cloth", "volume")})
    return replace(raytrace, renderers=("raytrace", "optix"), optional_renderer_dependencies={"optix": "warp_optix"},
                   variants={"raytrace": raytrace, "optix": optix})


BACKEND = BackendSpec(
    "mjwarp", {kind: ">=1,<2" for kind in ("World", "Renderer", "VisualMaterials", "Contact", "BodyProperties", "SurfaceVelocity", "Suction", "Deformables")},
    physics=PhysicsRole(
        "unienv_sim_mjwarp.world:MjWarpWorld",
        PhysicsCapabilities(coupling_active=True, contact_pairs=True, contact_partner_filter=True, tick_scheduled_targets=True,
                            tick_interpolated_targets=True,
                            actuator_kinds=frozenset({"position", "velocity", "effort", "pid"}),
                            tendon_kinds=frozenset({"fixed"}), loop_closure_kinds=frozenset({"point", "weld"}),
                            adapter_rules=(
                                ("deformable", "rod", "deformable.rod.axial",
                                            "native flex bending; near-inextensible by default, or calibrated edge equality for explicit EA"),
                                ("slot", "park", "slot.park.filtered", "per-row geom margin plus spatial separation"),
                            ),
                            native_checkpoint=True, masked_reload=True, derived_sensors=frozenset((*_SENSORS, "Tactile", "JointForce")),
                            joint_force_quantities=frozenset({"smooth", "constraint"}),
                            deformables=frozenset({"rod", "cloth", "volume"}),
                            deformable_attachments=frozenset({"rod", "cloth", "volume"}),
                            deformable_self_collision=frozenset({"cloth"}), slot_modes=frozenset({"park", "native", "reload"}), devices=("cuda",), parallel_envs="batched", seeding="none", deterministic="none",
                            body_pose_in_state=True, mujoco_sidecar=True,
                            body_properties_per_env=True, per_env_collision_toggle=True, per_env_overrides=PER_ENV_OVERRIDES),
        ("mjcf",),
        select_capabilities="unienv_sim_mjwarp.spec:select_capabilities",
        validate_scene="unienv_sim_mjwarp._pid:validate_scene",
        components={"Contact": "unienv_sim_mjwarp.components:Contact",
                    "BodyProperties": "unienv_sim_mjwarp.components:BodyProperties",
                    "SurfaceVelocity": "unienv_sim_mjwarp.components:SurfaceVelocity",
                    "Suction": "unienv_sim_mjwarp.suction:Suction",
                    "Deformables": "unienv_sim.components.contracts:Deformables"},
        overrides={**{kind: f"unienv_sim_mjwarp.nodes:{kind}" for kind in ("LinkPose", "JointState")},
                   **{kind: f"unienv_sim_mujoco.sensors:{kind}" for kind in _SENSORS}},
    ),
    render=RenderRole(
        "unienv_sim_mjwarp.world:MjWarpWorld",
        _renderers(),
        ("mjcf",), components={"VisualMaterials": "unienv_sim_mjwarp.render:VisualMaterials"},
        graphics_setup="unienv_sim.plugins.torch_cuda:configure_cuda_graphics",
    ),
    families=("mujoco",),
    parity_rule_tables=('unienv_sim_mjwarp.spec:SPLAT_RULES', 'unienv_sim_mjwarp.spec:RESTITUTION_RULES',
                        'unienv_sim_mjwarp.spec:SPATIAL_TENDON_RULES', 'unienv_sim_mjwarp.spec:PID_RULES',
                        'unienv_sim_mjwarp._pid:physics_speed.rules'),
    native_options_schema="unienv_sim_mjwarp:native_options_mjwarp.json",
    native_handle="MjSpec before compilation; (mujoco_warp.Model, mujoco_warp.Data) afterwards",
    verified_with={"mujoco": ">=4.1.0,<4.3", "mujoco-warp": ">=4.1.0,<4.3", "warp-lang": ">=1.19.0,<1.21",
                   "warp-optix": ">=0.3.2,<0.3.4"},
)


def select_capabilities(base, options):
    """Expose repeatability only when deterministic Warp kernels are selected."""
    enabled = options.get('deterministic', False)
    if type(enabled) is not bool:
        raise ValueError('mjwarp: deterministic must be a boolean')
    return replace(base, deterministic='per_process') if enabled else base
