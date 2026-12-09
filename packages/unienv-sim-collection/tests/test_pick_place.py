"""P3 acceptance: one reference program and two fixed seeds on each B7 runtime."""

import json
import os
from contextlib import closing
from dataclasses import replace

import numpy as np
import pytest
from test_grasps import _assert_async_cuda
from test_robotiq import _library
from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec, make_env, make_world
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Link
from unienv_sim.scene import Fixed, PhysicsSpec
from unienv_sim.state import fields as f
from unienv_sim_collection.embodiments import Embodiment, assemble
from unienv_sim_collection.objects import ObjectSet
from unienv_sim_collection.policies import (
    ActionMap,
    GeometryGraspProvider,
    GraspCache,
    Obs,
    ObsMap,
    PoseObservation,
    ReachScorer,
    RefPolicy,
    pick_place,
    tabletop_filter,
)
from unienv_sim_collection.stage_robotiq import ASSEMBLY, CONTACT_OPTIONS, VERSION
from unienv_sim_collection.state import Leaf, PrivilegedStateNode
from unienv_sim_collection.tasks import ObjectRelocateTask

DT = .02
SEEDS = (0, 1)
START = ((.49, -.10, .02), (.51, -.06, .02))
GOAL = (.48, .13, .02)
STEPS = 800


def _objects(root, monkeypatch):
    # Publish only this tiny fixture (not legacy robot meshes) in the S2 catalogue.
    monkeypatch.setenv('UNIENV_SIM_ASSETS_LOCAL', str(root))
    monkeypatch.setenv('UNIENV_SIM_ASSETS_POLICY', 'public-only')
    monkeypatch.setenv('HF_HUB_OFFLINE', '1')
    package = root / 'objects' / 'fixture' / 'cube'
    package.mkdir(parents=True)
    (package / 'package.json').write_text(json.dumps({
        'id': 'objects/fixture/cube', 'version': '0.1.0', 'licenses': {'**': 'MIT'},
        'metadata': {'graspable': True, 'obb': [[0, 0, 0], [.04, .04, .04], [1, 0, 0, 0]]}}))
    (package / 'manifest.json').write_text('{"sources":{"*":"cube.urdf"}}')
    (package / 'cube.urdf').write_text('''<robot name="cube"><link name="cube">
       <inertial><mass value=".064"/><inertia ixx=".0000170666667" ixy="0" ixz="0"
         iyy=".0000170666667" iyz="0" izz=".0000170666667"/></inertial>
       <collision><geometry><box size=".04 .04 .04"/></geometry></collision>
       <visual><geometry><box size=".04 .04 .04"/></geometry></visual></link></robot>''')
    return ObjectSet.from_catalog('fixture')


def _embodiment(variant, backend, request, root, monkeypatch):
    if variant == 'franka_hand':
        parts = request.getfixturevalue('fr3_parts')
        return assemble(parts['arm'], parts['eef'])
    workspace = _library()
    # Keep both the E2 assembly and the S2 object catalogue visible after build.
    monkeypatch.setenv('UNIENV_SIM_ASSETS_LOCAL', os.pathsep.join((str(root), str(workspace))))
    # Both the staged Menagerie robot and the fixture cube are public.
    monkeypatch.setenv('UNIENV_SIM_ASSETS_POLICY', 'public-only')
    if backend in {'isaaclab', 'isaaclab-newton', 'ovphysx'}:
        from unienv_sim_isaaclab._runtime import (
            prepare_kit_assets,
            prepare_newton_assets,
            prepare_ovphysx_assets,
        )

        if backend == 'isaaclab':
            prepare_kit_assets(device='cuda:0')
        else:
            prepare_newton_assets()
            if backend == 'ovphysx':
                prepare_ovphysx_assets()
    asset = Asset.load(f'local://{ASSEMBLY}@{VERSION}')
    if backend == 'ovphysx':
        # The cloned rigid route refuses nested collision groups in supplied
        # USD. Generate this same recipe from its canonical portable rules.
        asset = Asset.compose(replace(asset.composition, sources={}), name=asset.ir.name)
    return Embodiment.from_assembled(asset)


@pytest.mark.b7
@pytest.mark.parametrize('variant', ['franka_hand', 'robotiq_2f85'])
def test_pick_place(collection_backend, variant, request, tmp_path, monkeypatch, record_property):
    backend = collection_backend
    objects = _objects(tmp_path, monkeypatch)
    emb = _embodiment(variant, backend, request, tmp_path, monkeypatch)
    gripper = emb.eefs['arm'].gripper
    table = Asset(AssetIR('table', 'base', (Link('base', collisions=(CollisionGeom('top', Box((.65, .65, .05))),)),)))
    # Use the native Warp MJX implementation for the full contact model; the
    # pure-JAX compiler can take many minutes with these collision meshes.
    # E2 verifies the closed-chain gripper with Newton at a 2 ms step.
    # Its default broadphase capacity overflowed during the loaded transfer.
    newton = {'adapter': {'timestep': .002}}
    if variant == 'robotiq_2f85':
        newton['solver'] = {'nconmax': 96, 'cone': 'elliptic', 'impratio': 10.}
    contact = {'option': CONTACT_OPTIONS} if variant == 'robotiq_2f85' else {}
    physics = PhysicsSpec(backends={'mujoco': contact, 'mjwarp': {'adapter': {'njmax': 256}, **contact},
                                    'mjx': {'adapter': {'impl': os.environ.get('UNIENV_SIM_P3_MJX_IMPL', 'warp')}},
                                    'isaaclab-newton': newton})
    scene = SceneSpec(DT, objects=[ObjectSpec('table', table, Pose((.55, 0, -.025)), fixed=True),
                                   objects.spec(0, 'cube', pose=Pose(START[0]))], physics=physics)
    with closing(make_world(scene, physics=backend, num_envs=len(SEEDS), seed=SEEDS[0],
                            device=None if backend == 'mujoco' else 'cuda:0')) as world:
        robot = emb.attach(world, disable_gravity=True)
        task = ObjectRelocateTask(world, robot, 'cube', Fixed(Pose(GOAL)), observe_contact=True,
                                  success_hold=3, max_episode_steps=STEPS, success_terminates=False)
        priv = PrivilegedStateNode(world, leaves={'object': Leaf('cube', f.ROOT_POSE),
                                                'base': Leaf('robot', f.ROOT_POSE),
                                                'q': Leaf('robot', f.JOINT_POS)})
        with make_env(world, [*robot.nodes(frame='world', home_joint_speed=1.6, observe=('tcp',)), priv, task],
                      direct_return=False, render_mode=None) as env:
            # Paired legacy and portable cases use authored start poses, not version-specific RNG streams.
            env.reset()
            world.write_state({'cube': {f.ROOT_POSE: np.array([(*p, 1., 0., 0., 0.) for p in START], np.float32)}})
            obs = env.node.get_observation()
            xp = env.backend
            provider = GraspCache(GeometryGraspProvider(), gripper).table(objects, xp=xp, device=env.device)
            reach = ReachScorer.from_embodiment(emb, xp=xp, device=env.device)
            graph = pick_place(('priv', 'object'), provider, gripper=gripper, goal=Obs(('task', 'goal')),
                               max_lin=.25, max_ang=2., pos_tol=.01, rot_tol=.12, settle=.04, timeout=6.,
                               grasp_options=dict(pad_force=('task', 'pad_force'), reach=reach,
                                                  joint_pos=('priv', 'q'), retry_home=True,
                                                  filter=tabletop_filter(gripper, table_z=0., prefer_top_down=True)))
            policy = RefPolicy.from_env(env, graph,
                                       ObsMap(tcp={'arm': PoseObservation('robot_tcp', index=0)},
                                              base={'arm': ('priv', 'base')}),
                                       ActionMap({'robot_arm': ('arm',)}, {'robot_gripper': 'arm'}))
            policy.reset(None, obs)
            # Verify the ordinary UniEnv packed reset observation and exact retention of the unselected row.
            mask = xp.asarray([False, True], dtype=xp.bool, device=env.device)
            before = {k: xp.to_numpy(v)[0].copy() for k, v in policy.state.items()}
            ctx, packed, _ = env.reset(mask=mask)
            policy.reset(ctx, packed, mask=[False, True])
            for field, old_row in before.items():
                np.testing.assert_array_equal(xp.to_numpy(policy.state[field])[0], old_row)
            # Restore the paired seed-1 placement after the reset probe.
            world.write_state({'cube': {f.ROOT_POSE: np.array([(*START[1], 1., 0., 0., 0.)], np.float32)}},
                              mask=[False, True])
            policy.reset(None, env.node.get_observation(), mask=[False, True])
            opened = xp.full((2, 1), gripper.open, dtype=xp.float32, device=env.device)
            lift = next(i for i, p in enumerate(graph.phases) if p.name == 'lift')
            home_phase = next(i for i, p in enumerate(graph.phases) if p.name == 'retry_home')
            home = env.action_space['robot_arm'].metadata['home_joints']
            joint_slices = env.observation_space['priv']['q'].metadata['joint_slices']
            home_columns = [joint_slices[name][0] for name in home]
            record = []
            for miss_row in (None, 0, 1):
                if miss_row is not None:
                    miss_mask = xp.asarray([miss_row == 0, miss_row == 1], dtype=xp.bool, device=env.device)
                    env.reset()
                    world.write_state({'cube': {f.ROOT_POSE: np.array([(*p, 1., 0., 0., 0.) for p in START], np.float32)}})
                    policy.reset(None, env.node.get_observation())
                was_grasped = np.zeros(2, dtype=bool)
                success = np.zeros(2, dtype=bool)
                left_home = [None, None]
                prior_home = np.zeros(2, dtype=bool)
                entered_home = np.zeros(2, dtype=bool)
                for step in range(STEPS):
                    # Scope sync-debug to the reusable policy, not upstream simulators or evidence reads.
                    with _assert_async_cuda(policy.state['tcp'], lambda *_: None):
                        action = policy.get_action()
                    if miss_row is not None:
                        # Hold the chosen row open until its first attempt fails.
                        first = (policy.state['retry'] == 0) & miss_mask
                        action['robot_gripper'] = xp.where(first[:, None], opened, action['robot_gripper'])
                    obs, _, _, _, info = env.step(action)
                    with _assert_async_cuda(policy.state['tcp'], lambda *_: None):
                        policy.observe_transition(action, obs, DT)
                    status = policy.status()
                    phases = xp.to_numpy(status['phase'])
                    now_home = phases == home_phase
                    entered_home |= now_home
                    for row in np.flatnonzero(prior_home & ~now_home & ~xp.to_numpy(status['failure'])):
                        left_home[row] = xp.to_numpy(obs['priv']['q'])[row, home_columns].tolist()
                    prior_home = now_home
                    was_grasped |= phases == lift
                    success |= xp.to_numpy(info['success'])
                    if xp.to_numpy(status['success'] | status['failure']).all():
                        break
                record.append({'steps': step + 1, 'grasped': was_grasped.tolist(), 'placed': success.tolist(),
                               'graph_completed': xp.to_numpy(status['success']).tolist(),
                               'retry': xp.to_numpy(status['retry']).tolist(),
                               'final_xyz': xp.to_numpy(obs['priv']['object'])[:, :3].tolist(), 'miss_seed': miss_row,
                               'entered_home': entered_home.tolist(), 'measured_home_joints': left_home})
            record_property('rollouts', record)
            if str(xp.device(policy.state['tcp'])).startswith('cuda:') and type(policy.state['tcp']).__module__ == 'torch':
                record_property('torch_cuda_sync_debug', 'pass')
            print(json.dumps(record), flush=True)
            assert all(record[0]['grasped']) and all(record[0]['placed']), record
            assert all(record[0]['graph_completed']), record
            assert not any(record[0]['entered_home']), record
            for row, rollout in enumerate(record[1:]):
                assert rollout['retry'][row] >= 1 and rollout['grasped'][row] and rollout['placed'][row], record
                assert rollout['graph_completed'][row] and rollout['measured_home_joints'][row] is not None, record
                assert rollout['entered_home'] == [row == 0, row == 1], record
                np.testing.assert_allclose(rollout['measured_home_joints'][row], list(home.values()), atol=.03, rtol=0)
