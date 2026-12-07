"""MJX capabilities, discoverable without importing JAX or MuJoCo."""
from unienv_sim.plugins import BackendSpec, Hosting, PhysicsCapabilities, PhysicsRole
from unienv_sim_mujoco._override_spec import PER_ENV_OVERRIDES

BACKEND = BackendSpec(
    "mjx", {kind: ">=1,<2" for kind in ("World", "Contact", "BodyProperties")},
    physics=PhysicsRole(
        "unienv_sim_mjx.world:MjxWorld",
        PhysicsCapabilities(devices=("cpu", "cuda"), slot_modes=frozenset({"reload"}),
                            masked_reload=True, body_pose_in_state=True, loop_closures=True,
                            tendons=True, body_properties_per_env=True, per_env_overrides=PER_ENV_OVERRIDES,
                            seeding="none", deterministic="per_process"),
        ("mjcf",), world_type="funcworld",
        components={kind: f"unienv_sim_mjx.components:{kind}" for kind in ("Contact", "BodyProperties")},
    ),
    families=("mujoco",), hosting=Hosting(python=">=3.11"),
    native_handle="MjSpec before compilation; (mjx.Model, MjxState) afterwards",
)
