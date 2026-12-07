"""Lightweight declarations for plugin discovery."""

from dataclasses import replace

from unienv_sim.assets._loss_policy import register_native_asset_rules
from unienv_sim.world._build_report import register_deformable_rule, register_slot_rule
from unienv_sim.world.lighting import register_exposure_mapping
from unienv_sim.plugins import BackendSpec, PhysicsCapabilities, PhysicsRole, RenderCapabilities, RenderRole

from unienv_sim.scene.material_channels import BASE_COLOR_CHANNELS, SCALAR_CHANNELS
from unienv_sim.world.capabilities import LightingCapabilities
from unienv_sim.world.segmentation import SEG_OUTPUTS

from ._graphics import GL_PATHS, FILAMENT_PATHS
from ._override_spec import PER_ENV_OVERRIDES

_GL_LIGHTING = LightingCapabilities(max_lights=7, shadow_lights=frozenset({"distant", "spot"}), background=frozenset({"color", "texture"}),
                                   per_env=frozenset({"lights", "dome", "background"}))
_FILAMENT_LIGHTING = replace(_GL_LIGHTING, max_lights=4, shadow_lights=None, texture_dome_shadows="never", dome=frozenset({"uniform", "texture"}))

_WORLD = "unienv_sim_mujoco.world:MujocoWorld"
_RENDER = RenderCapabilities(renderers=("gl", "filament"), output_devices=("cpu",), batched=True, material_channels=BASE_COLOR_CHANNELS,
                             outputs=frozenset({"rgb", "depth", "rgb_debug", "normals"}) | SEG_OUTPUTS,
                             seg_levels=frozenset({"entity", "link", "visual"}),
                             debug_draw_separate_pass=True, deformable_surfaces=True, backdrop_mesh=True, lighting=_GL_LIGHTING)
_SENSORS = ("IMU", "ForceTorque", "JointTorque", "Range")


register_exposure_mapping("mujoco.gl", "mujoco.filament")
register_deformable_rule("mujoco", "rod", "deformable.rod.axial",
                         "native point flex bending with near-inextensible axial constraints")

register_native_asset_rules("mujoco", "physics", "mjcf", ("inline_mesh", "joint_passive_force", "explicit_contact_pair"))
register_slot_rule("mujoco", "park", "slot.park.filtered", "Freeze inactive choices with row-local collision filtering.")

BACKEND = BackendSpec(
    "mujoco", {kind: ">=1,<2" for kind in ("World", "Renderer", "VisualMaterials", "Contact", "BodyProperties", "Deformables")},
    physics=PhysicsRole(
        _WORLD,
        PhysicsCapabilities(actuator_kinds=frozenset({"position", "velocity", "effort"}),
                            tendon_kinds=frozenset({"fixed"}), loop_closure_kinds=frozenset({"point", "weld"}),
                            native_checkpoint=True, masked_reload=True, derived_sensors=frozenset((*_SENSORS, "Tactile")),
                            deformables=frozenset({"rod", "cloth", "volume"}),
                            deformable_attachments=frozenset({"rod", "cloth", "volume"}),
                            deformable_self_collision=frozenset({"cloth"}), slot_modes=frozenset({"park", "reload"}), devices=("cpu",), parallel_envs="batched", seeding="none",
                            deterministic="bitwise", body_pose_in_state=True,
                            per_env_collision_toggle=True, body_properties_per_env=True, per_env_overrides=PER_ENV_OVERRIDES, loop_closures=True, tendons=True),
        ("mjcf",),
        components={"Contact": "unienv_sim_mujoco.components:Contact",
                    "BodyProperties": "unienv_sim_mujoco.components:BodyProperties",
                    "Deformables": "unienv_sim.components.contracts:Deformables"},
        hosted_components=frozenset({"Contact", "BodyProperties"}),
        host_nodes={"solver_time": "unienv_sim_mujoco.host_nodes:SolverTime"},
        overrides={kind: f"unienv_sim_mujoco.sensors:{kind}" for kind in _SENSORS},
    ),
    render=RenderRole(
        _WORLD,
        replace(_RENDER, variants={"gl": replace(_RENDER, renderers=("gl",), graphics=GL_PATHS, classic_material=True),
                                   "filament": replace(_RENDER, renderers=("filament",), lighting=_FILAMENT_LIGHTING, graphics=FILAMENT_PATHS,
                                                       material_channels=SCALAR_CHANNELS | {"normal_texture", "metallic_roughness_texture",
                                                                                             "occlusion_texture", "emissive", "emissive_texture"})}),
        ("mjcf",), components={"VisualMaterials": "unienv_sim_mujoco.visual_materials:VisualMaterials"},
        graphics_setup="unienv_sim_mujoco._graphics:setup",
    ),
    native_options_schema="unienv_sim_mujoco:native_options_mujoco.json",
    families=("mujoco",), native_handle="MjSpec before compilation; (MjModel, tuple[MjData, ...]) afterwards",
    verified_with={"mujoco": "4.0.1"},
)
