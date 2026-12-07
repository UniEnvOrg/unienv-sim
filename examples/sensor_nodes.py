"""Read a native IMU and a derived joint effort through portable sensor contracts."""

from _paths import ASSETS
from unienv_sim import RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.nodes import IMUNode, JointTorqueNode

world = make_world(SceneSpec(.02, robots=[RobotSpec("arm", str(ASSETS / "arm.xml"))]), physics="mujoco")
imu = IMUNode(world, "imu", mount=("arm", "base"))
effort = JointTorqueNode(world, "effort", entity="arm", joints="elbow", impl="generic")
env = make_env(world, [imu, effort])
try:
    env.reset()
    obs, *_ = env.step(None)
    print("specific force:", obs["imu"]["specific_force"].round(2))
    print("joint effort shape:", obs["effort"]["effort"].shape)
    print("selection:", {name: row["computed"] for name, row in world.build_report()["sensors"].items()})
finally:
    env.close()
