"""Q1: run the original UniEnv Genesis policies in the retained legacy interpreter."""
from __future__ import annotations

import argparse
import math
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar

from _measure import (
    CUBE_MASS,
    CUBE_SIZE,
    DT,
    GOAL,
    NO_OPEN_JOINT,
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


def run(args, count):
    row = {'stack': 'legacy', 'backend': 'genesis', 'device': args.device, 'envs': count, 'policy': args.policy}
    if args.policy == 'open_joint':
        return {**row, 'status': 'not_comparable', 'reason': NO_OPEN_JOINT}

    import genesis as gs
    import torch
    import unienv_genesis
    from unienv_genesis import GenesisWorld
    from unienv_genesis_collection.objects import BoxObject
    from unienv_genesis_collection.robots.franka_fr3_robotiq_2f85 import (
        FrankaFR3WithRobotiq2F85,
    )
    from unienv_genesis_refpolicy.base.tip_frame import tip_frame_controller
    from unienv_genesis_refpolicy.implementations.goto_policy import GoToRefPolicy
    from unienv_genesis_refpolicy.implementations.grasp_policy import (
        BoxGripperGraspPolicy,
    )
    from unienv_genesis_refpolicy.implementations.pickplace_policy import (
        PickPlaceRefPolicy,
    )
    from unienv_interface.world import WorldEnv
    from unienv_interface.world.node import WorldNode

    gs.init(backend=gs.cpu if args.device == 'cpu' else gs.gpu, logging_level='warning')
    batch = None if count == 1 else count
    world = GenesisWorld(batch_size=batch, lights={}, scene_init_kwargs={
        'show_viewer': False, 'sim_options': gs.options.SimOptions(dt=DT, substeps=10),
        'rigid_options': gs.options.RigidOptions(box_box_detection=True, batch_dofs_info=batch is not None,
                                                integrator=gs.integrator.implicitfast,
                                                friction_cone=gs.friction_cone.elliptic, impratio=10.),
    })
    robot = FrankaFR3WithRobotiq2F85(world, name='robot', pos=(0., 0., 0.), quat=(1., 0., 0., 0.),
                                   gravity_compensation=True)
    cube = BoxObject((CUBE_SIZE,) * 3, name='cube')
    parts = SimpleNamespace()

    class Fixture(WorldNode):
        reload_priorities: ClassVar = {0}

        @property
        def name(self):
            return 'benchmark_fixture'

        @property
        def world(self):
            return world

        def reload(self, *, priority=0, **_):
            if priority != 0:
                return
            world.scene.add_entity(gs.morphs.Box(size=TABLE_SIZE, pos=TABLE_POS, fixed=True), name='table')
            parts.entity = cube.load_into_scene(world, pos=START)

    env = WorldEnv(world, [robot, Fixture()] if args.policy == 'pickplace' else [robot], render_mode=None)
    try:
        with torch.inference_mode():
            env.reset(seed=args.seed, reload=True)
            arm, gripper = robot.controller['arm'], robot.controller['gripper']
            if args.policy == 'pickplace':
                parts.entity.set_mass(CUBE_MASS)
                goal = torch.tensor(GOAL, device=gs.device)
                task = SimpleNamespace(_goal_pos=goal if batch is None else goal.expand(count, -1),
                                       target_object_entity=parts.entity)
                policy = PickPlaceRefPolicy(world, arm, gripper, task, cube, target_entity=parts.entity,
                                            lift_height=.10, retreat_height=.08, release_seconds=.45,
                                            grasp_kwargs={'filter_candidate_fn': BoxGripperGraspPolicy.filter_fn_top_down,
                                                          'phase_patience_seconds': 6., 'max_seconds': 13.},
                                            goto_kwargs={'max_linear_speed': .25, 'max_angular_speed': 2.,
                                                         'position_threshold': .01, 'orientation_threshold': 1 - math.cos(.06),
                                                         'max_seconds': 6.})
            else:
                tcp = tip_frame_controller(arm, gripper)
                pos, quat = tcp.get_eef_pose_absolute()
                policy = GoToRefPolicy(world, tcp, pos + pos.new_tensor([TRAVEL, 0., 0.]), quat,
                                       max_linear_speed=.15, max_angular_speed=2., position_threshold=.004,
                                       orientation_threshold=1 - math.cos(.02), max_seconds=6., stall_seconds=0.)
                shape = (1,) if batch is None else (count, 1)
                opened = torch.full(shape, float(gripper.gripper_open_action), device=gs.device)

            def reset(mode):
                env.reset(seed=args.seed)
                policy.reset(seed=args.seed)

                def step():
                    action = policy.get_action()
                    if mode == 'env_policy':
                        if args.policy == 'goto':
                            action = {'arm': action, 'gripper': opened}
                        _, _, _, _, info = env.step(action)
                        dt = info['control_step_elapsed_time']
                    else:
                        dt = DT
                    policy.step(dt=dt)

                def status():
                    return {key: int(torch.as_tensor(value).sum().item())
                            for key, value in [('success', policy.get_success()), ('failure', policy.get_failure()),
                                               ('timeout', policy.get_timeout())]}

                return step, status

            modes = measure(reset, kernel_sync(args.device), lambda: counters(args.device), args)
    finally:
        env.close()
    git = subprocess.run(['git', '-C', str(Path(unienv_genesis.__file__).parent), 'rev-parse', 'HEAD'],
                         text=True, capture_output=True, check=False)
    return {**row, 'status': 'measured', 'legacy_batch_size': batch, 'physics_substep_s': DT / 10, 'legacy_commit': git.stdout.strip() or None,
            'versions': identity(('unienv-genesis', 'genesis-world', 'unienv', 'torch', 'typing-extensions')), 'modes': modes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options(parser)
    parser.add_argument('--device', choices=('cpu', 'cuda:0'), default='cuda:0')
    args = parser.parse_args()
    write_json(args.out, cells(args, __file__, run))



if __name__ == '__main__':
    main()
