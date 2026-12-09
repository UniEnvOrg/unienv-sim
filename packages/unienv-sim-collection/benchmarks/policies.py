"""Run the portable reference-policy microbenchmark in one backend interpreter."""
from __future__ import annotations

import argparse
from pathlib import Path

from _measure import (
    ASSET,
    BACKENDS,
    CUBE_MASS,
    CUBE_SIZE,
    DT,
    GOAL,
    START,
    TABLE_POS,
    TABLE_SIZE,
    TRAVEL,
    cells,
    counters,
    identity,
    kernel_sync,
    measure,
    options,
    write_json,
)

ROOT = Path(__file__).resolve().parents[3]


def prepared_asset(ref, backend, device):
    from dataclasses import replace

    from unienv_sim import Asset

    if backend.startswith('isaaclab') or backend == 'ovphysx':
        from unienv_sim_isaaclab._runtime import (
            prepare_kit_assets,
            prepare_newton_assets,
            prepare_ovphysx_assets,
        )

        if backend == 'isaaclab':
            prepare_kit_assets(device=device)
        else:
            prepare_newton_assets()
            if backend == 'ovphysx':
                prepare_ovphysx_assets(device=device)
    asset = Asset.load(ref)
    if backend == 'ovphysx' and asset.composition.sources:
        # Same portable realization as P3: the clone adapter cannot load the
        # nested collision groups in the supplied native USD.
        asset = Asset.compose(replace(asset.composition, sources={}), name=asset.ir.name)
    return asset


def box(name, size, mass=None):
    from unienv_sim import Asset
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Link

    inertia = None if mass is None else Inertial(mass, inertia=(mass * size[0]**2 / 6,) * 3 + (0.,) * 3)
    return Asset(AssetIR(name, 'base', (Link('base', inertia, collisions=(CollisionGeom(name, Box(size)),)),)))


class Handle:
    key = 'authored-drawer-handle-p4'

    def candidates(self, asset, scale, gripper, *, entry=None):
        import numpy as np
        from unienv_sim_collection.policies import GraspSet

        return GraspSet(*(np.asarray([v], np.float32) for v in ((.010, 0., 0.), (-1., 0., 0.),
                                                               (0., 0., -1.), .018, 1.)))


def run(args, count):
    from contextlib import ExitStack

    from unienv_sim import (
        Asset,
        ObjectSpec,
        Pose,
        RobotSpec,
        SceneSpec,
        make_env,
        make_world,
    )
    from unienv_sim.plugins import resolve_component
    from unienv_sim.scene import Fixed, PhysicsSpec
    from unienv_sim.state import fields
    from unienv_sim_collection.embodiments import Embodiment
    from unienv_sim_collection.policies import (
        ActionMap,
        Fn,
        GeometryGraspProvider,
        GraspCache,
        Obs,
        ObsMap,
        PoseObservation,
        RefPolicy,
        goto,
        open_joint,
        pick_place,
        tabletop_filter,
    )
    from unienv_sim_collection.stage_robotiq import CONTACT_OPTIONS
    from unienv_sim_collection.state import Leaf, PrivilegedStateNode
    from unienv_sim_collection.tasks import ObjectRelocateTask, OpenArticulatedJointTask

    asset = prepared_asset(args.asset, args.backend, args.device)
    emb = Embodiment.from_assembled(asset)
    gripper = emb.eefs['arm'].gripper
    objects, robots = [], []
    if args.policy == 'pickplace':
        cube = box('cube', (CUBE_SIZE,) * 3, mass=CUBE_MASS)
        objects = [ObjectSpec('table', box('table', TABLE_SIZE), Pose(TABLE_POS), fixed=True),
                   ObjectSpec('cube', cube, Pose(START))]
    if args.policy == 'open_joint':
        drawer = Asset.load(ROOT / 'library/fixtures/drawer/drawer.xml')
        joint = next(j for j in drawer.ir.joints if j.name == 'drawer_slide')
        robots = [RobotSpec('drawer', drawer, base_pose=Pose((.78, 0., .12), (0., 0., 0., 1.)))]
    settings = {'adapter': {'timestep': .002}}
    if args.backend in {'mujoco', 'mjwarp', 'mjx'}:
        settings['option'] = CONTACT_OPTIONS
    if args.backend == 'mjwarp':
        settings['adapter']['njmax'] = 256
    if args.backend == 'mjx':
        settings['adapter']['impl'] = 'jax' if args.device == 'cpu' else 'warp'
    if args.backend == 'isaaclab-newton':
        settings['solver'] = {'nconmax': 96, 'cone': 'elliptic', 'impratio': 10.}
    scene = SceneSpec(DT, objects=objects, robots=robots, physics=PhysicsSpec(backends={args.backend: settings}))
    with ExitStack() as stack:
        world = make_world(scene, physics=args.backend, num_envs=count, device=args.device, seed=args.seed, render=False)
        stack.callback(world.close)
        robot = emb.attach(world, disable_gravity=True)
        controls = robot.nodes(frame='world', observe=('tcp',), solver='portable')
        nodes = list(controls)
        if args.policy == 'pickplace':
            nodes.extend([PrivilegedStateNode(world, leaves={'object': Leaf('cube', fields.ROOT_POSE)}),
                          ObjectRelocateTask(world, robot, 'cube', Fixed(Pose(GOAL)), observe_contact=True,
                                             max_episode_steps=args.steps + args.warmup + 1, success_terminates=False)])
        elif args.policy == 'open_joint':
            nodes.extend([resolve_component(world, 'Contact')(world, 'drawer_pad', robot.entity, gripper.pads,
                                                             partner=('drawer', ('tray',))),
                          OpenArticulatedJointTask(world, robot, 'drawer', joint.name, 'handle', initial=Fixed(.18),
                                                   target=Fixed(.45), success_hold=2, success_terminates=False)])
        env = stack.enter_context(make_env(world, nodes, direct_return=False, render_mode=None))
        xp = env.backend
        if args.policy == 'goto':
            offset = xp.asarray([TRAVEL, 0., 0., 0., 0., 0., 0.], dtype=xp.float32, device=env.device)
            graph = goto(Fn(lambda xp, obs, state: state['entry'][:, 0] + offset),
                         max_lin=.15, max_ang=2., pos_tol=.004, rot_tol=.04, settle=.04, timeout=6.)
        elif args.policy == 'pickplace':
            table = GraspCache(GeometryGraspProvider(), gripper).table([cube], xp=xp, device=env.device)
            graph = pick_place(('priv', 'object'), table, gripper=gripper, goal=Obs(('task', 'goal')),
                               max_lin=.25, max_ang=2., pos_tol=.01, rot_tol=.12, settle=.04, timeout=6.,
                               grasp_options={'pad_force': ('task', 'pad_force'),
                                              'filter': tabletop_filter(gripper, table_z=0., prefer_top_down=True)})
        else:
            table = GraspCache(Handle(), gripper).table([drawer], xp=xp, device=env.device)
            graph = open_joint(joint, (-1., 0., 0.), table, gripper=gripper, pad_force=('drawer_pad', 'net_force'),
                               max_lin=.18, max_ang=1.8, pos_tol=.009, rot_tol=.13, settle=.06, timeout=6.,
                               grasp_options={'attempts': 1, 'pregrasp': .075, 'close_seconds': .55})
        policy = RefPolicy.from_env(env, graph, ObsMap(tcp={'arm': PoseObservation('robot_tcp', index=0)}),
                                    ActionMap({'robot_arm': ('arm',)}, {'robot_gripper': 'arm'}))

        def reset(mode):
            ctx, obs, _ = env.reset(seed=args.seed)
            policy.reset(ctx, obs, seed=args.seed)

            def step():
                nonlocal obs
                action = policy.get_action()
                result = None
                if mode == 'env_policy':
                    result = env.step(action)
                    obs = result[0]
                policy.observe_transition(action, obs, DT)
                return action, obs, result

            def status():
                return {key: int(xp.to_numpy(policy.status()[key]).sum()) for key in ('success', 'failure', 'timeout')}

            return step, status

        if args.backend == 'mjx':
            import jax

            def sync(outputs):
                # An action or env output need not be a dependency of either state.
                jax.block_until_ready((world.world_state, policy.state, outputs))
        else:
            sync = kernel_sync(args.device)
        modes = measure(reset, sync, lambda: counters(args.device), args)
        timestep = getattr(world, 'world_subtimestep', world.world_timestep)
        controller = env.action_space['robot_arm'].metadata.get('solver')
    return {'stack': 'current', 'backend': args.backend, 'device': args.device, 'envs': count, 'policy': args.policy,
            'status': 'measured', 'asset': args.asset, 'asset_hash': asset.ir.content_hash(), 'physics': settings,
            'physics_substep_s': timestep, 'controller_solver': controller,
            'versions': identity(('unienv-sim', 'unienv-sim-collection', 'unienv', 'mujoco', 'mujoco-mjx',
                                  'mujoco-warp', 'jax', 'warp-lang', 'torch', 'genesis-world', 'isaaclab',
                                  'isaacsim', 'newton', 'ovphysx')), 'modes': modes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options(parser)
    parser.add_argument('--backend', required=True, choices=BACKENDS)
    parser.add_argument('--device', choices=('cpu', 'cuda:0'))
    parser.add_argument('--asset', default=ASSET)
    args = parser.parse_args()
    args.device = args.device or ('cpu' if args.backend == 'mujoco' else 'cuda:0')
    if args.backend == 'mujoco' and args.device != 'cpu':
        parser.error('MuJoCo physics is CPU-only')
    write_json(args.out, cells(args, __file__, run, '--backend', args.backend, '--asset', args.asset))



if __name__ == '__main__':
    main()
