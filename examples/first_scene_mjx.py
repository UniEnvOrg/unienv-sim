"""Use the same MJX scene with generic UniEnv nodes and with a jitted JAX rollout."""
# Let the MJX runtime establish its allocation default before JAX is imported.
from unienv_sim_mjx.nodes import FuncActuatorTargetNode, FuncJointStateNode

import jax
import jax.numpy as jnp

from _paths import ASSETS
from unienv_sim import Asset, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode
from unienv_sim_mjx.cache import configure_compilation_cache

configure_compilation_cache()
scene = SceneSpec(.02, robots=[RobotSpec("arm", Asset.load(ASSETS / "arm.xml"))])
world = make_world(scene, physics="mjx", num_envs=3, seed=4)
env = make_env(world, [JointStateNode(world, "joints", "arm"),
                       ActuatorTargetNode(world, "targets", "arm")])
try:
    _, obs, _ = env.reset()
    print("Stateful joint positions:", obs["joint_position"].shape)
    target = jnp.broadcast_to(jnp.array([.2, .5], dtype=jnp.float32), (3, 2))
    env.step(target)

    physics = world.func_world
    action = FuncActuatorTargetNode(physics, "targets", "arm")
    joints = FuncJointStateNode(physics, "joints", "arm")

    @jax.jit
    def roll(state, controls, mask):
        def tick(s, u):
            s, _ = physics.step(action.apply(s, u))
            return s, joints.get_observation(s)["joint_position"]

        last, q = jax.lax.scan(tick, state, controls)
        return physics.reset(last, mask=mask), q

    first = physics.initial()
    mask = jnp.array([True, False, True])
    final, trajectory = roll(first, jnp.broadcast_to(target, (32, *target.shape)), mask)
    q = joints.get_observation(final)["joint_position"]
    original = joints.get_observation(first)["joint_position"]
    print("Jitted trajectory:", trajectory.shape)
    ok = jnp.allclose(q[mask], original[mask]) & jnp.allclose(q[~mask], trajectory[-1, ~mask])
    print("Masked reset retained unselected rows:", bool(ok))
finally:
    env.close()
