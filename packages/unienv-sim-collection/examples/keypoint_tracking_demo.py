"""Track rigid points on three sliding boxes; record the commands, not pose writes."""

from _robot import ROUTES, sample_asset
from _rollout import Demo, recorder, run_cli
from unienv_sim import (
    CameraSpec,
    Intrinsics,
    Pose,
    RobotSpec,
    SceneSpec,
    make_env,
    make_world,
)
from unienv_sim.nodes import ActuatorTargetNode
from unienv_sim.scene import PhysicsSpec
from unienv_sim.state import fields as f
from unienv_sim.state.arrays import to_numpy
from unienv_sim_collection.sensors.keypoints import KeypointTrackerNode
from unienv_sim_collection.state import Leaf
from unienv_sim_collection.tasks import Task, TaskSignals

CAMERA = 'camera'
BOXES = ('target', 'upper', 'lower')
TARGET = .29
STEPS = 100


class TrackTask(Task):
    """The requested box must reach its endpoint with visible surface samples."""
    after_reload_priorities = frozenset({-101})
    after_reset_priorities = frozenset({-101})

    def __init__(self, world, tracker):
        super().__init__(world, success_hold=2)
        self.tracker = tracker

    def leaves(self):
        return {'slide': Leaf('target', f.JOINT_POS, ('slide',))}

    def evaluate(self, state):
        xp = self.backend
        error = xp.abs(state['slide'][:, 0] - TARGET)
        visible = xp.sum(self.tracker.get_observation()['visibility'], axis=1)
        return TaskSignals(-error, xp.zeros_like(error, dtype=xp.default_boolean_dtype),
                           (error < .015) & (visible >= 6), {'visible_target_points': visible})


class Targets:
    """Send the same absolute target to each box's canonical position drive."""

    def __init__(self, env):
        self.action = {name: env.backend.full(env.action_space[name].shape, target,
                                             dtype=env.action_space[name].dtype, device=env.device)
                       for name, target in zip((f'{box}_drive' for box in BOXES), (TARGET, -.18, .14), strict=True)}

    def reset(self, context, obs):
        pass

    def get_action(self):
        return self.action

    def observe_transition(self, action, observation, dt):
        pass


def build(*, backend='mujoco', seed=83, num_envs=1, directory=None, preview=False):
    asset = sample_asset('rail_boxes')
    starts = ((-.2, 0., 2.), (.38, -.43, 2.3), (-.40, .46, 2.15))
    robots = [RobotSpec(name, asset, base_pose=Pose(pos)) for name, pos in zip(BOXES, starts, strict=True)]
    keys = ('rgb', 'depth', 'seg_link') if preview else ('depth', 'seg_link')
    camera = CameraSpec(CAMERA, (160, 120), Intrinsics(110., 110., 80., 60.), outputs=dict.fromkeys(keys, ROUTES[backend]))
    adapter = {'timestep': .002}
    if backend == 'mjwarp':
        adapter['deterministic'] = True
    physics = PhysicsSpec(gravity=(0., 0., 0.), backends={backend: {'adapter': adapter}})
    world = make_world(SceneSpec(.02, robots=robots, cameras=[camera], physics=physics), physics=backend,
                       num_envs=num_envs, seed=seed, device='cpu' if backend == 'mujoco' else 'cuda:0',
                       render_options={'mujoco': {'device': 'cpu'}} if backend in {'mujoco', 'mjx'} else None)
    try:
        drives = [ActuatorTargetNode(world, f'{name}_drive', name, ('slide',)) for name in BOXES]
        tolerance = .06 if backend in {'isaaclab', 'ovphysx'} else .02
        trackers = [KeypointTrackerNode(world, f'{name}_points', CAMERA, entities=(name,), max_points=12,
                                        depth_tolerance=tolerance) for name in BOXES]
        task = TrackTask(world, trackers[0])
        record = recorder(world, directory, 'keypoint_tracking_demo', observations=tuple(t.name for t in trackers))
        nodes = [*drives, *trackers, task, *([record] if record else [])]
        env = make_env(world, nodes, direct_return=False, render_mode=None)
        return Demo(env, Targets, record)
    except Exception:
        world.close()
        raise


def snapshot(path, env, _driver, observation, _action):
    import numpy as np
    from PIL import Image, ImageDraw

    rgb = env.world.render_pipeline.render((CAMERA,))[CAMERA]['rgb']
    frame = Image.fromarray(to_numpy(rgb[0])).copy()
    draw = ImageDraw.Draw(frame)
    for name in BOXES:
        track = observation[f'{name}_points']
        xy = env.backend.to_numpy(track['points_2d'])[0]
        visible = env.backend.to_numpy(track['visibility'])[0]
        for (x, y), seen in zip(xy, visible, strict=True):
            if np.isfinite((x, y)).all() and 0 <= x < frame.width and 0 <= y < frame.height and (x or y):
                draw.ellipse((x - 2, y - 2, x + 2, y + 2), fill='#36ee66' if seen else '#ec3333')
    frame.save(path)


if __name__ == '__main__':
    run_cli(build, steps=STEPS, snapshot=snapshot, description=__doc__)
