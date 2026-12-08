"""B7 acceptance for end-of-step tabletop task signals."""
from contextlib import closing
import json

import numpy as np
import pytest

from unienv_sim import Pose, SceneSpec, make_env, make_world
from unienv_sim.conformance.scenes import host
from unienv_sim.scene import Fixed, PhysicsSpec
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose
from unienv_sim_collection.embodiments import assemble
from unienv_sim_collection.objects import ObjectSet
from unienv_sim_collection.scenes import table
from unienv_sim_collection.tasks import ObjectRelocateTask, ReachTask


def _world(backend):
    # The held-block fixture can exceed MJWarp's default constraint capacity.
    opts = {"mjwarp": {"adapter": {"njmax": 256}}} if backend == "mjwarp" else {}
    spec = SceneSpec(.02, physics=PhysicsSpec(gravity=(0., 0., 0.), backends=opts))
    return make_world(spec, physics=backend, num_envs=2,
                      device=None if backend == "mujoco" else "cuda:0", seed=3705)


def _step(env, success):
    _, reward, ended, truncated, info = env.step(None)
    np.testing.assert_array_equal(host(info["success"]), success)
    np.testing.assert_array_equal(host(ended), success)
    return host(reward), host(truncated)


def _pose(row):
    return Pose(tuple(row[:3]), tuple(row[3:]))


@pytest.mark.b7
def test_reach_task(collection_backend, fr3_parts, record_property):
    emb = assemble(fr3_parts['arm'], fr3_parts['eef'])
    ir = emb.asset.ir
    joints = [joint.name for joint in ir.movable_joints]
    home = np.array([ir.keyframes['home'][name] for name in joints])
    target_q = home.copy()
    target_q[0] = .3
    frame = next(frame for frame in ir.frames if frame.name == emb.frames['arm'])
    parent = next(i for i, link in enumerate(ir.links) if link.name == frame.link)
    root = np.array([[0., 0., 0., 1., 0., 0., 0.]])
    target = compose_pose(body_poses_from_joints(ir, root, target_q[None])[:, parent],
                          np.array((*frame.origin.position, *frame.origin.quat)))[0]

    with closing(_world(collection_backend)) as world:
        robot = emb.attach(world)
        task = ReachTask(world, robot, Fixed(_pose(target)), rot_tol=.1, success_hold=2, max_episode_steps=2)
        with make_env(world, [task], render_mode=None) as env:
            _, obs, _ = env.reset()
            np.testing.assert_allclose(host(obs['params']['target']), [target, target], atol=1e-6)
            reward, truncated = _step(env, [False, False])
            assert np.all(reward < -.1) and not truncated.any()
            _, truncated = _step(env, [False, False])
            assert truncated.all()  # no stationary success at the wrong pose

            env.reset()
            q = np.broadcast_to(target_q, (2, len(joints))).copy()
            q[1, 6] += .5  # rotates at the wrist while leaving TCP position unchanged
            actuators = [joints.index(a.joint) for a in ir.actuators]
            world.write_state({robot.entity: {f.JOINT_POS: q, f.ACTUATOR_TARGET_POS: q[:, actuators]}})
            _step(env, [False, False])
            reward, _ = _step(env, [True, False])
            assert abs(reward[0]) < .02 and reward[1] < -.3
            record_property('reach_reward', reward.tolist())


def _box_catalogue(root, monkeypatch):
    part = root / 'objects' / 'fixture' / 'block'
    part.mkdir(parents=True)
    monkeypatch.setenv('UNIENV_SIM_ASSETS_LOCAL', str(root))
    monkeypatch.setenv('UNIENV_SIM_ASSETS_POLICY', 'public-only')
    monkeypatch.setenv('HF_HUB_OFFLINE', '1')
    (part / 'package.json').write_text(json.dumps({'id': 'objects/fixture/block', 'version': '1.0.0',
        'licenses': {'**': 'MIT'}, 'metadata': {'obb': [[0, 0, 0], [.025, .03, .03], [1, 0, 0, 0]]}}))
    (part / 'manifest.json').write_text('{"sources":{"*":"block.urdf"}}')
    (part / 'block.urdf').write_text('''<robot name="block"><link name="block">
        <inertial><mass value="0.1"/><inertia ixx="0.000015" ixy="0" ixz="0" iyy="0.000013" iyz="0" izz="0.000013"/></inertial>
        <visual><geometry><box size=".025 .03 .03"/></geometry></visual>
        <collision><geometry><box size=".025 .03 .03"/></geometry></collision></link></robot>''')
    return ObjectSet.from_catalog('fixture')


@pytest.mark.b7
def test_object_relocate_task(collection_backend, fr3_parts, tmp_path, monkeypatch, record_property):
    emb = assemble(fr3_parts['arm'], fr3_parts['eef'])
    objects = _box_catalogue(tmp_path, monkeypatch)
    with closing(_world(collection_backend)) as world:
        support = table(world, 'table', pose=Pose((.6, 1., 0.)))
        z = support.top.pose.position[2] + support.top.height + .015
        # FR3 home TCP plus a short offset toward the hand: centered between
        # the authored pad boxes. The block starts well away on the table.
        goal = Pose((.5545, 0., .5216))
        start = Pose((.4, 1., z))
        initial_distance = np.linalg.norm(np.subtract(start.position, goal.position))
        world.scene.add_object(objects.spec(0, 'block', pose=start))
        robot = emb.attach(world)
        task = ObjectRelocateTask(world, robot, 'block', Fixed(goal), success_hold=2, max_episode_steps=3)
        with make_env(world, [task], render_mode=None) as env:
            _, obs, _ = env.reset()
            np.testing.assert_array_equal(host(obs['goal']), host(obs['params']['goal']))
            for _ in range(3):
                reward, truncated = _step(env, [False, False])
                np.testing.assert_allclose(reward, [-initial_distance] * 2, atol=1e-4)
            assert truncated.all()  # holding still away from the goal cannot succeed

            env.reset()
            poses = np.broadcast_to((*goal.position, *goal.quat), (2, 7)).copy()
            # Keep the moving row inside the placement tolerance for both ticks.
            velocity = np.array([[0., 0., 0., 0., 0., 0.], [.2, 0., 0., 0., 0., 0.]])
            world.write_state({'block': {f.ROOT_POSE: poses, f.ROOT_TWIST: velocity}})
            _step(env, [False, False])
            reward, _ = _step(env, [True, False])
            assert abs(reward[0]) < .002 and -.03 < reward[1] < -.003
            record_property('relocate_reward', reward.tolist())

            env.reset()
            ir = emb.asset.ir
            names = [joint.name for joint in ir.movable_joints]
            closed = emb.eefs['arm'].gripper.joints
            q = np.array([[ir.keyframes['home'][name] for name in names]] * 2)
            q[1, [names.index(name) for name in closed]] = .008
            ctrl = q[:, [names.index(a.joint) for a in ir.actuators]]
            world.write_state({robot.entity: {f.JOINT_POS: q, f.ACTUATOR_TARGET_POS: ctrl},
                               'block': {f.ROOT_POSE: poses, f.ROOT_TWIST: np.zeros_like(velocity)}})
            _step(env, [False, False])
            reward, _ = _step(env, [True, False])
            # The held row is still within the goal and at rest. Only its
            # pad contact blocks success, but that contact earns the bonus.
            state = world.state()['block']
            distance = np.linalg.norm(host(state[f.ROOT_POSE])[:, :3] - goal.position, axis=1)
            twist = host(state[f.ROOT_TWIST])
            assert np.all(distance < .03) and np.linalg.norm(twist[1, :3]) < .02
            assert np.linalg.norm(twist[1, 3:]) < .1
            np.testing.assert_allclose(reward + distance, [0., .05], atol=1e-5)
            record_property('release_reward', reward.tolist())
