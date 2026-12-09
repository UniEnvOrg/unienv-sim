"""Pick up the red cube and place it at the opposite tabletop goal."""

from _robot import FR3_ROBOTIQ, make_demo, mounted, snapshot, world
from _rollout import run_cli
from _tabletop import CUBE, MOTION, grasps, tabletop
from unienv_sim.scene import PlanarPose
from unienv_sim_collection.policies import Obs, pick_place
from unienv_sim_collection.tasks import ObjectRelocateTask

STEPS = 800


def build(*, backend='mujoco', seed=83, num_envs=1, directory=None, preview=False, robot_ref=FR3_ROBOTIQ):
    sim = world(backend, seed, num_envs, preview)
    try:
        robot = mounted(sim, robot_ref)
        _, cube, obj = tabletop(sim)
        goal = PlanarPose((.48, .13, .020), (.008, .012), heading=0., yaw=0.)
        task = ObjectRelocateTask(sim, robot, CUBE, goal, observe_contact=True, success_hold=3, success_terminates=False)
        gripper = robot.embodiment.eefs['arm'].gripper

        def graph(env):
            provider, options = grasps(env, cube, gripper)
            return pick_place(('object', 'pose'), provider, gripper=gripper, goal=Obs(('task', 'goal')),
                              grasp_options={**options, 'pad_force': ('task', 'pad_force')}, **MOTION)

        return make_demo(sim, robot, [obj, task], graph, name='pickplace_fr3_robotiq', directory=directory)
    except Exception:
        sim.close()
        raise


if __name__ == '__main__':
    run_cli(build, steps=STEPS, snapshot=snapshot, description=__doc__,
            extra=(('--robot-ref', FR3_ROBOTIQ, 'Public assembled FR3 × Robotiq package ref'),))
