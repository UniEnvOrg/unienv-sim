"""Lightweight declarations for plugin discovery."""

from dataclasses import replace

from unienv_sim.assets.loss_policy import register_transport_rules, register_verbatim_asset, register_verbatim_composition
from unienv_sim.plugins import BackendSpec, PhysicsCapabilities, PhysicsRole, RenderCapabilities, RenderRole

from unienv_sim.scene.material_channels import BASE_COLOR_CHANNELS, SCALAR_CHANNELS
from unienv_sim.plugins import LightingCapabilities
from unienv_sim.world.segmentation import SEG_OUTPUTS

from ._graphics import GL_PATHS, FILAMENT_PATHS
from ._validate import transport
from .family_spec import PER_ENV_OVERRIDES

_GL_LIGHTING = LightingCapabilities(maps_exposure=True, max_lights=7, shadow_lights=frozenset({"distant", "spot"}), background=frozenset({"color", "texture"}),
                                   per_env=frozenset({"lights", "dome", "background"}))
_FILAMENT_LIGHTING = replace(_GL_LIGHTING, max_lights=4, shadow_lights=None, soft_shadows=True,
                             soft_shadow_lights=None, texture_dome_shadows="toggle",
                             dome=frozenset({"uniform", "texture"}),
                             screen_space_dome_shadows=frozenset({"uniform", "texture"}))

_WORLD = "unienv_sim_mujoco.world:MujocoWorld"
_RENDER = RenderCapabilities(renderers=("gl", "filament"), cubemap_faces=True, output_devices=("cpu",), batched=True, material_channels=BASE_COLOR_CHANNELS | {"alpha_mode"},
                             outputs=frozenset({"rgb", "depth", "rgb_debug", "normals"}) | SEG_OUTPUTS,
                             seg_levels=frozenset({"entity", "link", "visual"}),
                             debug_draw_separate_pass=True, deformable_surfaces=True, backdrop_mesh=True, lighting=_GL_LIGHTING)
_SENSORS = ("IMU", "ForceTorque", "JointTorque", "Range")



register_transport_rules("mujoco", "physics", "mjcf", transport)
register_verbatim_asset("mujoco", "physics", "mjcf")
register_verbatim_composition("mujoco", "physics", "mjcf")

BACKEND = BackendSpec(
    "mujoco", {kind: ">=1,<2" for kind in ("World", "Renderer", "VisualMaterials", "Contact", "BodyProperties", "SurfaceVelocity", "Suction", "Deformables")},
    physics=PhysicsRole(
        _WORLD,
        PhysicsCapabilities(coupling_active=True, contact_pairs=True, contact_partner_filter=True, tick_scheduled_targets=True,
                            tick_interpolated_targets=True,
                            actuator_kinds=frozenset({"position", "velocity", "effort", "pid"}),
                            tendon_kinds=frozenset({"fixed"}), loop_closure_kinds=frozenset({"point", "weld"}),
                            adapter_rules=(
                                ("deformable", "rod", "deformable.rod.axial",
                                            "native flex bending; near-inextensible by default, or calibrated edge equality for explicit EA"),
                                ("slot", "park", "slot.park.filtered",
                                            "Freeze inactive choices with row-local collision filtering."),
                            ),
                            native_checkpoint=True, masked_reload=True, derived_sensors=frozenset((*_SENSORS, "Tactile", "JointForce", "ClothContact")),
                            joint_force_quantities=frozenset({"smooth", "constraint"}),
                            deformables=frozenset({"rod", "cloth", "volume"}),
                            deformable_attachments=frozenset({"rod", "cloth", "volume"}),
                            deformable_self_collision=frozenset({"cloth"}), slot_modes=frozenset({"park", "reload"}), devices=("cpu",), parallel_envs="batched", seeding="none",
                            deterministic="bitwise", body_pose_in_state=True,
                            per_env_collision_toggle=True, body_properties_per_env=True, per_env_overrides=PER_ENV_OVERRIDES),
        ("mjcf",),
        components={"Contact": "unienv_sim_mujoco.components:Contact",
                    "SurfaceVelocity": "unienv_sim_mujoco.surface:SurfaceVelocity",
                    "Suction": "unienv_sim_mujoco.suction:Suction",
                    "BodyProperties": "unienv_sim_mujoco.components:BodyProperties",
                    "Deformables": "unienv_sim.components.contracts:Deformables"},
        hosted_components=frozenset({"Contact", "BodyProperties"}),
        host_nodes={"solver_time": "unienv_sim_mujoco.host_nodes:SolverTime"},
        overrides={kind: f"unienv_sim_mujoco.sensors:{kind}" for kind in _SENSORS},
        validate_scene="unienv_sim_mujoco._validate:validate_scene",
    ),
    render=RenderRole(
        _WORLD,
        replace(_RENDER, variants={"gl": replace(_RENDER, renderers=("gl",), graphics=GL_PATHS,
                                                 cloth_material_routes=frozenset({"fused", "split"}),
                                                 classic_material=True, classic_pbr_factors=True),
                                   "filament": replace(_RENDER, renderers=("filament",), lighting=_FILAMENT_LIGHTING, graphics=FILAMENT_PATHS,
                                                       material_channels=SCALAR_CHANNELS | {"alpha_mode", "normal_texture", "metallic_roughness_texture",
                                                                                             "occlusion_texture", "emissive", "emissive_texture"})}),
        ("mjcf",), components={"VisualMaterials": "unienv_sim_mujoco.visual_materials:VisualMaterials"},
        graphics_setup="unienv_sim_mujoco._graphics:setup",
    ),
    native_options_schema="unienv_sim_mujoco:native_options_mujoco.json",
    parity_rule_tables=("unienv_sim_mujoco._validate:rules",),
    families=("mujoco",), native_handle="MjSpec before compilation; (MjModel, tuple[MjData, ...]) afterwards",
    verified_with={"mujoco": ">=4.1.0,<4.3"},
)
