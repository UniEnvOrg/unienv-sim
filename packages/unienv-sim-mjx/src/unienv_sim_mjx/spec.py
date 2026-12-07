"""MJX capabilities, discoverable without importing JAX or MuJoCo."""
from unienv_sim.assets._loss_policy import register_native_asset_rules
from unienv_sim.plugins import BackendSpec, Hosting, PhysicsCapabilities, PhysicsRole
from unienv_sim_mujoco._override_spec import PER_ENV_OVERRIDES

_NATIVE_SENSORS = ("IMU", "ForceTorque", "JointTorque", "Range")

register_native_asset_rules("mjx", "physics", "mjcf", ("inline_mesh", "joint_passive_force"))

BACKEND = BackendSpec(
    "mjx", {kind: ">=1,<2" for kind in ("World", "Contact", "BodyProperties")},
    physics=PhysicsRole(
        "unienv_sim_mjx.world:MjxWorld",
        PhysicsCapabilities(actuator_kinds=frozenset({"position", "velocity", "effort"}),
                            tendon_kinds=frozenset({"fixed"}), loop_closure_kinds=frozenset({"point", "weld"}),
                            native_checkpoint=True, derived_sensors=frozenset((*_NATIVE_SENSORS, "Tactile")), devices=("cpu", "cuda"), slot_modes=frozenset({"reload"}),
                            masked_reload=True, body_pose_in_state=True, loop_closures=True,
                            tendons=True, body_properties_per_env=True, per_env_overrides=PER_ENV_OVERRIDES,
                            seeding="none", deterministic="per_process"),
        ("mjcf",), world_type="funcworld",
        overrides={kind: f"unienv_sim_mujoco.sensors:{kind}" for kind in _NATIVE_SENSORS},
        components={kind: f"unienv_sim_mjx.components:{kind}" for kind in ("Contact", "BodyProperties")},
    ),
    families=("mujoco",), hosting=Hosting(python=">=3.11"),
    native_options_schema="unienv_sim_mjx:native_options_mjx.json",
    native_handle="MjSpec before compilation; (mjx.Model, MjxState) afterwards",
    verified_with={"mujoco": "4.0.1", "mujoco-mjx": "4.0.1", "jax": "0.12.0.1"},
)
