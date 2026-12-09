"""P4 B7 acceptance: grasp and move the real task props, without state injection."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from test_robotiq import _library
from unienv_interface.world import CombinedWorldNode
from unienv_sim import Asset, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.assets import AssetIR, Box, CollisionGeom, ContactParams, Inertial, Link
from unienv_sim.conformance.scenes import host
from unienv_sim.errors import UnsupportedError
from unienv_sim.plugins import resolve_component
from unienv_sim.scene import Fixed, PhysicsSpec
from unienv_sim.state import fields as f
from unienv_sim_assets.errors import PackageNotFound
from unienv_sim_collection.embodiments import Embodiment, assemble
from unienv_sim_collection.policies import (
    ActionMap,
    GraspCache,
    GraspSet,
    ObsMap,
    PoseObservation,
    RefPolicy,
    open_joint,
    sweep,
)
from unienv_sim_collection.scenes import TableRecipe, table
from unienv_sim_collection.stage_robotiq import ASSEMBLY, CONTACT_OPTIONS, VERSION
from unienv_sim_collection.state import Leaf, PrivilegedStateNode
from unienv_sim_collection.tasks import OpenArticulatedJointTask, SweepTrashTask

DT = .02


class _Handle:
    """One authored build-time P2 grasp in the named handle or tool frame."""

    def __init__(self, pose, approach, opening, width):
        self.key = repr((pose, approach, opening, width))
        self.grasp = GraspSet(*(np.asarray([v], np.float32) for v in (pose, approach, opening, width, 1.)))

    def candidates(self, asset, scale, gripper, *, entry=None):
        return self.grasp


def _contact(world, name, robot, gripper, entity, bodies=None):
    return resolve_component(world, 'Contact')(world, name, robot.entity, gripper.pads, partner=(entity, bodies))


def _world(backend, *, robots=()):
    drawer = bool(robots)
    settings = {'adapter': {'timestep': .002}}
    if backend == 'mjwarp' and not drawer:
        # Two robots plus table and moving tools overfill the default buffers.
        settings['adapter'].update(nconmax=192, nccdmax=192, njmax=768)
    if backend == 'mjx':
        # Exercise the same loaded contacts without pure-JAX mesh compilation.
        settings['adapter'].update(impl='warp', naconmax=192, njmax=768)
    if backend == 'isaaclab-newton' and not drawer:
        # The default 300 constraint rows overflow on the bimanual scene.
        settings['solver'] = {'nconmax': 192, 'njmax': 768, 'cone': 'elliptic', 'impratio': 10.}
    if drawer and backend in {'mujoco', 'mjwarp', 'mjx'}:
        settings['option'] = CONTACT_OPTIONS
    physics = PhysicsSpec(backends={backend: settings})
    return make_world(SceneSpec(DT, robots=robots, physics=physics), physics=backend, seed=83,
                      num_envs=1, device='cpu' if backend == 'mujoco' else 'cuda:0')


def _servo(entity, group=()):
    return (ObsMap(tcp={'arm': PoseObservation((*group, f'{entity}_tcp'), index=0)}),
            ActionMap({f'{entity}_arm': ('arm',)}, {f'{entity}_gripper': 'arm'}))


def _table(env, asset, gripper, candidate):
    return GraspCache(candidate, gripper).table([asset], xp=env.backend, device=env.device)


def _rollout(env, policy, steps):
    ctx, obs, info = env.reset()
    assert not host(info['success']).any()
    # No new targets: let the same scene settle under its normal reset controls.
    for _ in range(20):
        _, _, _, _, info = env.step({})
        assert not host(info['success']).any()
    ctx, obs, _ = env.reset()
    policy.reset(ctx, obs)
    def advance():
        action = policy.get_action()
        obs, _, _, _, info = env.step(action)
        policy.observe_transition(action, obs, DT)
        return obs, info, policy.status()

    for step in range(steps):
        obs, info, status = advance()
        if host(status['failure']).any():
            break
        if host(status['success']).all():
            # Three extra control ticks at most for the task's independent dwell.
            for _ in range(3):
                if host(info['success']).all():
                    break
                obs, info, status = advance()
                step += 1
            break
    return step + 1, obs, info, status


def _record_rollout(record, info, status):
    def packed(value):
        return {key: packed(item) for key, item in value.items()} if isinstance(value, dict) else host(value).tolist()

    record('policy_status', packed(status))
    record('task_success', packed(info['success']))
    record('no_op_hold_ticks', 20)


@pytest.mark.b7
def test_open_drawer_policy(collection_backend, monkeypatch, record_property):
    monkeypatch.setenv('UNIENV_SIM_ASSETS_LOCAL', str(_library()))
    drawer = Asset.load(Path(__file__).resolve().parents[3] / 'library/fixtures/drawer/drawer.xml')
    joint = next(j for j in drawer.ir.joints if j.name == 'drawer_slide')
    cabinet = RobotSpec('drawer', drawer, base_pose=Pose((.78, 0., .12), (0., 0., 0., 1.)))
    try:
        emb = Embodiment.from_assembled(f'local://{ASSEMBLY}@{VERSION}')
    except PackageNotFound:
        pytest.skip('The staging root does not provide the FR3 × Robotiq package and all its parts')
    gripper = emb.eefs['arm'].gripper
    with closing(_world(collection_backend, robots=[cabinet])) as world:
        robot = emb.attach(world, disable_gravity=True)
        pads = _contact(world, 'drawer_pad', robot, gripper, 'drawer', ('tray',))
        task = OpenArticulatedJointTask(world, robot, 'drawer', joint.name, 'handle',
                                       initial=Fixed(.18), target=Fixed(.45), success_hold=2,
                                       success_terminates=False)
        # Native IK can stall before reaching this side-on pregrasp. The
        # portable solver uses the same canonical limits and live pose.
        controls = robot.nodes(frame='world', observe=('tcp',), solver='portable')
        with make_env(world, [*controls, pads, task], direct_return=False, render_mode=None) as env:
            candidate = _Handle((.010, 0., 0.), (-1., 0., 0.), (0., 0., -1.), .018)
            table = _table(env, drawer, gripper, candidate)
            kwargs = {'gripper': gripper, 'pad_force': ('drawer_pad', 'net_force'),
                          'max_lin': .18, 'max_ang': 1.8, 'pos_tol': .009, 'rot_tol': .13, 'settle': .06, 'timeout': 6.,
                          'grasp_options': {'attempts': 1, 'pregrasp': .075, 'close_seconds': .55}}
            graph = open_joint(joint, (-1., 0., 0.), table, **kwargs)
            with pytest.raises(UnsupportedError, match='straight axis'):
                open_joint(replace(joint, type='revolute'), (-1., 0., 0.), table, **kwargs)
            policy = RefPolicy.from_env(env, graph, *_servo(robot.entity))
            steps, obs, info, status = _rollout(env, policy, 900)
            _record_rollout(record_property, info, status)
            record_property('drawer_steps', steps)
            record_property('drawer_open_fraction', host(obs['task']['open_fraction']).tolist())
            assert host(status['success']).all() and host(info['success']).all(), status


def _prop(name, mass, shapes, com=(0., 0., 0.), friction=1.):
    contact = ContactParams(friction=friction)
    geoms = tuple(CollisionGeom(key, Box(size), Pose(xyz), contact=contact) for key, size, xyz in shapes)
    body = Link('body', Inertial(mass, com=com, inertia=(.00012, .00012, .00012, 0., 0., 0.)), collisions=geoms)
    return Asset(AssetIR(name, 'body', (body,)))


@pytest.mark.b7
def test_bimanual_sweep_policy(collection_backend, monkeypatch, record_property):
    monkeypatch.setenv('UNIENV_SIM_ASSETS_POLICY', 'public-only')
    try:
        parts = tuple(Asset.load(f'local://robots/parts/{part}@0.1.0')
                      for part in ('arms/fr3', 'eefs/franka_hand'))
    except PackageNotFound:
        pytest.skip('Set UNIENV_SIM_ASSETS_LOCAL to the staged public FR3 and Franka Hand parts')
    brush = _prop('brush', .025, (('bristles', (.10, .020, .023), (0., 0., .0115)),
                                 ('stem', (.021, .018, .075), (.018, 0., .058)),
                                 ('grip', (.071, .056, .058), (.018, 0., .109)),
                                 ('keeper', (.071, .074, .012), (.018, 0., .080))),
                  com=(.012, 0., .060), friction=1.55)
    pan = _prop('dustpan', .045, (('floor', (.195, .214, .002), (.098, 0., .001)),
                                 ('left_wall', (.19, .008, .045), (.099, .105, .024)),
                                 ('right_wall', (.19, .008, .045), (.099, -.105, .024)),
                                 ('back_wall', (.010, .215, .039), (.195, 0., .021)),
                                 ('handle', (.083, .027, .027), (.236, 0., .042))), com=(.108, 0., .008))
    paper = _prop('paper', .012, (('crumple', (.026, .024, .042), (0., 0., 0.)),))
    with closing(_world(collection_backend)) as world:
        # Opposite sides of a common tabletop, with the reach volumes
        # overlapping only in the task's work area.
        left = assemble(*parts, name='left').attach(world, disable_gravity=True,
                                                   base_pose=Pose((.02, .30, 0.)))
        right = assemble(*parts, name='right').attach(world, disable_gravity=True,
            base_pose=Pose((.04, -.36, -.06)))
        gl, gr = left.embodiment.eefs['arm'].gripper, right.embodiment.eefs['arm'].gripper
        support = table(world, 'table', TableRecipe((.88, .86, .75)), pose=Pose((.69, 0., -.75)))
        task = SweepTrashTask(world, support, brush=brush, dustpan=pan, paper=[paper], randomize_layout=False,
                              dustpan_tilt_from_y=0., success_hold=2, success_terminates=False)
        tools = {'brush': task.brush, 'pan': task.dustpan, 'paper': task.paper[0]}
        leaves = {k: Leaf(v, f.ROOT_POSE) for k, v in tools.items()}
        leaves['paper_twist'] = Leaf(tools['paper'], f.ROOT_TWIST)
        props = PrivilegedStateNode(world, 'props', leaves)
        bp = _contact(world, 'brush_pad', left, gl, task.brush)
        pp = _contact(world, 'pan_pad', right, gr, task.dustpan)
        world.freeze_scene()
        controls = [CombinedWorldNode(robot.entity, robot.nodes(frame='world', observe=('tcp',)),
                                      direct_return=False, render_mode=None) for robot in (left, right)]
        with make_env(world, [*controls, bp, pp, props, task], direct_return=False, render_mode=None) as env:
            servos = {side: _servo(side, (side,)) for side in ('left', 'right')}
            obs_maps = {side: obs_map for side, (obs_map, _) in servos.items()}
            action_maps = {side: action_map for side, (_, action_map) in servos.items()}
            bs = _table(env, brush, gl, _Handle((.018, 0., .096), (0., 0., -1.), (0., 1., 0.), .056))
            ps = _table(env, pan, gr, _Handle((.236, 0., .036), (0., 0., -1.), (0., 1., 0.), .027))
            # The MJWarp retry moved the paper into the pan; it still timed out in the brush graph.
            stroke = {'press': -.012, 'sweep_speed': .10} if collection_backend == 'mjwarp' else {'press': -.024}
            policy = sweep(env, brush_grasps=bs, pan_grasps=ps, brush_gripper=gl, pan_gripper=gr,
                           obs_maps=obs_maps, action_maps=action_maps, brush=('props', 'brush'), pan=('props', 'pan'),
                           paper=[('props', 'paper')], paper_twists=[('props', 'paper_twist')],
                           brush_pad_force=('brush_pad', 'net_force'), pan_pad_force=('pan_pad', 'net_force'),
                           table_z=0., start_back=.068, past_lip=.075, pan_tilt=.055,
                           brush_grasp_options={'attempts': 1, 'pregrasp': .085, 'close_seconds': .6},
                           pan_grasp_options={'attempts': 1, 'pregrasp': .09, 'timeout': 7.}, **stroke)
            steps, obs, info, status = _rollout(env, policy, 1050)
            _record_rollout(record_property, info, status)
            record_property('sweep_steps', steps)
            record_property('sweep_paper_in_pan', host(info['task']['paper_in_pan']).tolist())
            record_property('sweep_paper_at_rest', host(info['task']['paper_at_rest']).tolist())
            record_property('sweep_paper_xyz', host(obs['props']['paper'])[:, :3].tolist())
            assert host(status['success']).all() and host(info['success']).all(), status
