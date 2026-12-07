import os

import pytest

from unienv_sim import PhysicsSpec, make_world
from unienv_sim.conformance.scenes import contact_scene, host, initialize


def test_noslip_reaches_genesis_and_changes_box_creep():
    pytest.importorskip('genesis')
    torch = pytest.importorskip('torch')
    device = os.getenv('UNIENV_GENESIS_TEST_DEVICE', 'cuda' if torch.cuda.is_available() else 'cpu')
    travel = []
    for n in (0, 3):
        scene = contact_scene()
        scene.physics = PhysicsSpec(gravity=(2., 0., -9.81), backends={'genesis': {
            'rigid': {'iterations': 2, 'noslip_iterations': n, 'friction_cone': 'pyramidal'},
            'pbd': {'max_stretch_solver_iterations': 3}, 'sim': {'requires_grad': False}}})
        world = make_world(scene, physics='genesis', device=device)
        try:
            initialize(world)
            assert world.native.options.rigid.noslip_iterations == n
            options = world.build_report()['native_options']['physics']['effective']
            assert options['rigid']['noslip_iterations'] == n
            assert options['pbd']['max_stretch_solver_iterations'] == 3
            assert options['sim']['dt'] == world.world_timestep
            for _ in range(round(1. / world.world_timestep)):
                world.step()
            travel.append(float(host(world.state()['box']['root_pose'])[0, 0]))
        finally:
            world.close()
    assert travel[0] - travel[1] > .0002, travel
