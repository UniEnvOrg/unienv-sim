"""Lightweight declarations for plugin discovery."""

from dataclasses import replace

from unienv_sim.plugins import BackendSpec, PhysicsCapabilities, PhysicsRole, RenderCapabilities, RenderRole

from ._override_spec import PER_ENV_OVERRIDES

_WORLD = "unienv_sim_mujoco.world:MujocoWorld"
_RENDER = RenderCapabilities(renderers=("gl", "filament"), devices=("cpu",), batched=True, pbr="base_color",
                             outputs=frozenset({"rgb", "depth", "seg", "rgb_debug", "normals"}),
                             debug_draw_separate_pass=True, env_map_lighting=True)
BACKEND = BackendSpec(
    "mujoco", {kind: ">=1,<2" for kind in ("World", "Renderer", "Contact", "BodyProperties")},
    physics=PhysicsRole(
        _WORLD,
        PhysicsCapabilities(slot_modes=frozenset({"park", "reload"}), devices=("cpu",), parallel_envs="batched", seeding="none",
                            deterministic="bitwise", body_pose_in_state=True,
                            per_env_collision_toggle=True, body_properties_per_env=True, per_env_overrides=PER_ENV_OVERRIDES, loop_closures=True, tendons=True),
        ("mjcf",),
        components={kind: f"unienv_sim_mujoco.components:{kind}" for kind in ("Contact", "BodyProperties")},
    ),
    render=RenderRole(
        _WORLD,
        replace(_RENDER, variants={"gl": replace(_RENDER, renderers=("gl",), env_map_lighting=False),
                                   "filament": replace(_RENDER, renderers=("filament",))}),
        ("mjcf",),
    ),
    families=("mujoco",), native_handle="MjSpec before compilation; (MjModel, tuple[MjData, ...]) afterwards",
)
