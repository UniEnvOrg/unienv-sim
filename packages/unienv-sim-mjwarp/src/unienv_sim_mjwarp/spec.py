"""Lightweight declarations for plugin discovery."""

from unienv_sim.assets._loss_policy import register_verbatim_asset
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
from unienv_sim.world._build_report import register_deformable_rule, register_slot_rule
from unienv_sim.world.lighting import register_exposure_mapping
from unienv_sim.world.segmentation import SEG_OUTPUTS
from unienv_sim_mujoco.family_spec import PER_ENV_OVERRIDES

_SENSORS = ("IMU", "ForceTorque", "JointTorque", "Range")


SPLAT_RULES = ParityRules("output", (
    ParityRule("output.mjwarp.splat.dc", "splats.spherical_harmonics", "approximated", "render DC color only"),
))


register_exposure_mapping("mjwarp.raytrace")
register_deformable_rule("mjwarp", "rod", "deformable.rod.axial",
                         "native point flex bending with near-inextensible axial constraints")

register_verbatim_asset("mjwarp", "physics", "mjcf")
register_slot_rule("mjwarp", "park", "slot.park", "Shared colliders leave residual collision risk despite spatial separation.")

BACKEND = BackendSpec(
    "mjwarp", {kind: ">=1,<2" for kind in ("World", "Renderer", "VisualMaterials", "Contact", "BodyProperties", "Deformables")},
    physics=PhysicsRole(
        "unienv_sim_mjwarp.world:MjWarpWorld",
        PhysicsCapabilities(actuator_kinds=frozenset({"position", "velocity", "effort"}),
                            tendon_kinds=frozenset({"fixed"}), loop_closure_kinds=frozenset({"point", "weld"}),
                            native_checkpoint=True, masked_reload=True, derived_sensors=frozenset((*_SENSORS, "Tactile")),
                            deformables=frozenset({"rod", "cloth", "volume"}),
                            deformable_attachments=frozenset({"rod", "cloth", "volume"}),
                            deformable_self_collision=frozenset({"cloth"}), slot_modes=frozenset({"park", "reload"}), devices=("cuda",), parallel_envs="batched", seeding="none", deterministic="none",
                            body_pose_in_state=True, loop_closures=True, tendons=True,
                            body_properties_per_env=True, per_env_overrides=PER_ENV_OVERRIDES),
        ("mjcf",),
        components={"Contact": "unienv_sim_mjwarp.components:Contact",
                    "BodyProperties": "unienv_sim_mjwarp.components:BodyProperties",
                    "Deformables": "unienv_sim.components.contracts:Deformables"},
        overrides={**{kind: f"unienv_sim_mjwarp.nodes:{kind}" for kind in ("LinkPose", "JointState")},
                   **{kind: f"unienv_sim_mujoco.sensors:{kind}" for kind in _SENSORS}},
    ),
    render=RenderRole(
        "unienv_sim_mjwarp.world:MjWarpWorld",
        RenderCapabilities(renderers=("raytrace",), output_devices=("cuda",), batched=True,
                           graphics=(Graphics("warp", ("nvidia:cuda",), ("nvidia:cuda",)),),
                           material_channels=BASE_COLOR_CHANNELS, outputs=frozenset({"rgb", "depth", "normals"}) | SEG_OUTPUTS,
                           seg_levels=frozenset({"entity", "link", "visual"}),
                           lighting=LightingCapabilities(background=frozenset({"color", "texture"}),
                               per_env=frozenset({"lights", "dome"})), splats=True, splat_outputs=frozenset({"rgb", "depth", "normals"}),
                           rigid_segmentation_with_splats=False, backdrop_mesh=True, backdrop_splats=frozenset({".ply"}), deformable_surfaces=True, depth_normals=True),
        ("mjcf",), components={"VisualMaterials": "unienv_sim_mjwarp.render:VisualMaterials"},
        graphics_setup="unienv_sim.world.graphics:configure_cuda_graphics",
    ),
    families=("mujoco",),
    native_options_schema="unienv_sim_mjwarp:native_options_mjwarp.json",
    native_handle="MjSpec before compilation; (mujoco_warp.Model, mujoco_warp.Data) afterwards",
    verified_with={"mujoco": "4.0.1", "mujoco-warp": "4.0.1", "warp-lang": "1.19.0"},
)
