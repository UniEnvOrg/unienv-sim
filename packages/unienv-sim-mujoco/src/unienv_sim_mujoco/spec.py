"""Lightweight declarations for plugin discovery."""

from unienv_sim.plugins import BackendSpec, PhysicsCapabilities, PhysicsRole, RenderCapabilities, RenderRole

_WORLD = "unienv_sim_mujoco.world:MujocoWorld"
BACKEND = BackendSpec(
    "mujoco", {kind: ">=1,<2" for kind in ("World", "Renderer", "Contact", "BodyProperties")},
    physics=PhysicsRole(
        _WORLD,
        PhysicsCapabilities(devices=("cpu",), parallel_envs="batched", seeding="none",
                            deterministic="bitwise", body_pose_in_state=True,
                            per_env_collision_toggle=True, body_properties_per_env=True, loop_closures=True, tendons=True),
        ("mjcf",),
        components={kind: f"unienv_sim_mujoco.components:{kind}" for kind in ("Contact", "BodyProperties")},
    ),
    render=RenderRole(
        _WORLD,
        RenderCapabilities(renderers=("gl", "filament"), devices=("cpu",), batched=True, pbr="base_color",
                           outputs=frozenset({"rgb", "depth", "seg", "rgb_debug", "normals"}),
                           debug_draw_separate_pass=True, env_map_lighting=True, env_map_renderers=("filament",)),
        ("mjcf",),
    ),
    families=("mujoco",), native_handle="MjSpec before compilation; (MjModel, tuple[MjData, ...]) afterwards",
)
