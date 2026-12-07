"""Small, deterministic obstacle-avoidance fixture shared with the planner benchmark."""
from unienv_sim import Asset, ObjectSpec, Pose, RobotSpec, SceneSpec
from unienv_sim.assets.ir import (
    Actuator,
    AssetIR,
    Box,
    CollisionGeom,
    Frame,
    Inertial,
    Joint,
    JointLimits,
    Link,
    Sphere,
)


def planning_case():
    inertia = Inertial(1., inertia=(.01, .01, .01, 0., 0., 0.))
    limits = JointLimits(-.6, .6, effort=1000., planning_velocity=2.)
    robot = Asset(AssetIR(
        "cart", "base", (Link("base", collisions=(CollisionGeom("base_c", Sphere(.035), Pose((0., 0., -.2))),)),
                         Link("x", inertia), Link("tool", inertia, collisions=(CollisionGeom("tip", Sphere(.055)),))),
        (Joint("slide_x", "prismatic", "base", "x", axis=(1., 0., 0.), limits=limits),
         Joint("slide_y", "prismatic", "x", "tool", axis=(0., 1., 0.), limits=limits)),
        frames=(Frame("tcp", "tool", Pose((0., 0., .028))),),
        actuators=tuple(Actuator(a, j, "position", kp=3800., kd=95.)
                        for a, j in (("x-drive", "slide_x"), ("y-drive", "slide_y"))),
    ))
    block = Asset(AssetIR("block", "block", (Link("block", collisions=(CollisionGeom("block", Box((.14, .16, .22))),)),)))
    return SceneSpec(.02, robots=[RobotSpec("robot", robot, base_pose=Pose((0., 0., .5)),
                                          initial_joint_positions={"slide_x": -.42})],
                     objects=[ObjectSpec("block", block, fixed=True, pose=Pose((0., 0., .5)))])
