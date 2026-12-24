"""MJX capabilities, discoverable without importing JAX or MuJoCo."""
from dataclasses import replace

from unienv_sim.assets.loss_policy import register_verbatim_asset, register_verbatim_composition
from unienv_sim.plugins import BackendSpec, Hosting, PhysicsCapabilities, PhysicsRole
from unienv_sim.scene.parity import ParityRule, ParityRules
from unienv_sim.world._speed_limits import UnsupportedPhysicalSpeed
from unienv_sim_mujoco.family_spec import PER_ENV_OVERRIDES

_NATIVE_SENSORS = ("IMU", "ForceTorque", "JointTorque", "Range")

register_verbatim_asset("mjx", "physics", "mjcf")
register_verbatim_composition("mjx", "physics", "mjcf")

RESTITUTION_RULES = ParityRules("physics.mjx", (
    ParityRule("physics.mjx.restitution.mapped", "physics.restitution", "mapped", "solve direct solref"),
    ParityRule("physics.mjx.restitution.pyramidal", "physics.restitution", "approximated",
               "solve direct solref with the pyramidal cone on Warp or JAX float32"),
))

MODEL_RULES = ParityRules("physics.mjx", (
    ParityRule("physics.mjx.model.unsupported", "physics.model", "refused",
               "The selected MJX implementation cannot lower this model"),
))

JOINT_SPRING_RULES = ParityRules("physics.mjx", (
    ParityRule("physics.mjx.joint_spring.nonlinear", "joint.spring", "refused",
               "MJX-JAX does not evaluate nonlinear joint stiffness; use MJX-Warp or MuJoCo"),
))

physics_speed = UnsupportedPhysicalSpeed("mjx")

BACKEND = BackendSpec(
    "mjx", {kind: ">=1,<2" for kind in ("World", "Contact", "BodyProperties", "SurfaceVelocity", "Deformables")},
    physics=PhysicsRole(
        "unienv_sim_mjx.world:MjxWorld",
        PhysicsCapabilities(contact_partner_filter=True, tick_scheduled_targets=True,
                            actuator_kinds=frozenset({"position", "velocity", "effort"}),
                            tendon_kinds=frozenset({"fixed"}), loop_closure_kinds=frozenset({"point", "weld"}),
                            native_checkpoint=True, derived_sensors=frozenset((*_NATIVE_SENSORS, "Tactile", "JointForce")),
                            joint_force_quantities=frozenset({"smooth", "constraint"}), devices=("cpu", "cuda"), slot_modes=frozenset({"reload"}),
                            masked_reload=True, body_pose_in_state=True,
                            body_properties_per_env=True, per_env_overrides=PER_ENV_OVERRIDES,
                            seeding="none", deterministic="per_process"),
        ("mjcf",), world_type="funcworld",
        select_capabilities="unienv_sim_mjx.spec:select_capabilities",
        validate_scene="unienv_sim_mjx.spec:physics_speed.validate_scene",
        overrides={kind: f"unienv_sim_mujoco.sensors:{kind}" for kind in _NATIVE_SENSORS},
        components={**{kind: f"unienv_sim_mjx.components:{kind}" for kind in ("Contact", "BodyProperties", "SurfaceVelocity")},
                    "Deformables": "unienv_sim.components.contracts:Deformables"},
    ),
    families=("mujoco",), hosting=Hosting(python=">=3.11"),
    native_options_schema="unienv_sim_mjx:native_options_mjx.json",
    parity_rule_tables=("unienv_sim_mjx.spec:RESTITUTION_RULES", "unienv_sim_mjx.spec:JOINT_SPRING_RULES",
                        "unienv_sim_mjx.spec:MODEL_RULES", "unienv_sim_mjx.spec:physics_speed.rules"),
    native_handle="MjSpec before compilation; (mjx.Model, MjxState) afterwards",
    verified_with={"mujoco": ">=4.1.0,<4.3", "mujoco-mjx": ">=4.1.0,<4.3", "jax": ">=0.12.1,<=0.12.2"},
)


def select_capabilities(base, options):
    """Describe the active implementation, not the union of incompatible features."""
    if options.get('impl') != 'warp':
        return base
    return replace(base, devices=('cuda',), native_checkpoint=False, deterministic='none',
                   derived_sensors=base.derived_sensors - {'Tactile'},
                   deformables=frozenset({'rod', 'cloth', 'volume'}),
                   deformable_attachments=frozenset({'rod', 'cloth', 'volume'}),
                   deformable_self_collision=frozenset({'cloth'}),
                   adapter_rules=(*base.adapter_rules, ('deformable', 'rod', 'deformable.rod.axial',
                                  'native flex bending with near-inextensible or calibrated axial constraints')))
