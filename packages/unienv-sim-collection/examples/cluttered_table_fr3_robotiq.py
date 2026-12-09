"""Find, grasp and lift the red cube without using the reset-time distractors."""

from _robot import ASSETS, FR3_ROBOTIQ, make_demo, mounted, snapshot, world
from _rollout import run_cli
from _tabletop import CUBE, MOTION, grasps, tabletop
from unienv_sim import Pose
from unienv_sim.plugins import resolve_component
from unienv_sim.scene import Choice
from unienv_sim.state import fields as f
from unienv_sim_collection.objects import ObjectEntry, ObjectSet
from unienv_sim_collection.policies import CaptureSlots, Graph, MoveTo, Slot, grasp
from unienv_sim_collection.scenes import Clutter, Region
from unienv_sim_collection.state import Leaf
from unienv_sim_collection.tasks import Task, TaskSignals

STEPS = 650
LIFT = .15


class LiftTask(Task):
    """Read the cube and opposing pad contacts; neither approach nor lift alone succeeds."""

    after_reload_priorities = frozenset({-101})  # partner contact binds before this task reads it

    def __init__(self, world, pads):
        super().__init__(world, success_hold=3, success_terminates=False)
        self.pads = pads

    def leaves(self):
        return {'cube': Leaf(CUBE, f.ROOT_POSE)}

    def evaluate(self, state):
        xp = self.backend
        height = state['cube'][:, 2]
        force = self.pads.get_observation()['net_force']
        holding = xp.all(xp.sum(force * force, axis=-1) > .15**2, axis=-1)
        success = (height >= .12) & holding
        return TaskSignals(height, xp.zeros_like(success), success)


def build(*, backend='mujoco', seed=83, num_envs=1, directory=None, preview=False, robot_ref=FR3_ROBOTIQ):
    sim = world(backend, seed, num_envs, preview)
    try:
        robot = mounted(sim, robot_ref)
        _, cube, obj = tabletop(sim)
        # Sample real, loose rigid distractors on both flanks of the grasp corridor.
        # The original analytic shape bounds are centred on each asset's root.
        pool = ObjectSet(tuple(ObjectEntry(name, str(ASSETS / name), obb=((0., 0., 0.), size, (1., 0., 0., 0.)))
                               for name, size in (('short_box', (.054, .07, .04)), ('tall_box', (.044, .044, .086)))))
        shelves = (Region(Pose((.57, .21, 0.)), (.33, .22)), Region(Pose((.57, -.27, 0.)), (.35, .16)))
        clutter = Clutter(sim, 'clutter', pool, shelves, slots=3, count=Choice((2, 3)), unique=False)
        gripper = robot.embodiment.eefs['arm'].gripper
        pads = resolve_component(sim, 'Contact')(sim, 'cube_pad', robot.entity, gripper.pads, partner=(CUBE, None))
        task = LiftTask(sim, pads)

        def graph(env):
            provider, options = grasps(env, cube, gripper)
            acquire = grasp(('object', 'pose'), provider, gripper=gripper, pad_force=('cube_pad', 'net_force'),
                            **options, **MOTION)

            def capture(xp, obs, _):
                tcp = obs[f'{robot.entity}_tcp']
                pose = xp.concat((tcp['position'][:, 0], tcp['orientation'][:, 0]), axis=-1)
                dz = xp.asarray((0., 0., LIFT, 0., 0., 0., 0.), dtype=pose.dtype, device=xp.device(pose))
                return (pose + dz)[:, None, :]

            lift = MoveTo('lift', Slot('lift_target'), gripper=gripper.close, **MOTION,
                          capture=CaptureSlots(('lift_target',), capture))
            return acquire.then(Graph((lift,)))

        return make_demo(sim, robot, [clutter, obj, pads, task], graph,
                         name='cluttered_table_fr3_robotiq', directory=directory, slots={'lift_target': ('object', 'pose')})
    except Exception:
        sim.close()
        raise


if __name__ == '__main__':
    run_cli(build, steps=STEPS, snapshot=snapshot, description=__doc__,
            extra=(('--robot-ref', FR3_ROBOTIQ, 'Public assembled FR3 × Robotiq package ref'),))
