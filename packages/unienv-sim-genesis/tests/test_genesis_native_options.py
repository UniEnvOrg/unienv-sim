
import pytest

from unienv_sim import PhysicsSpec, SceneSpec, make_world
from unienv_sim.conformance.scenes import contact_scene, host, initialize


def test_noslip_reaches_genesis_and_changes_box_creep(genesis_device):
    pytest.importorskip('genesis')
    pytest.importorskip('torch')
    device = genesis_device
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


def test_default_scene_step_uses_a_divisor_no_larger_than_two_ms():
    pytest.importorskip("genesis")
    for hz, steps in ((10, 50), (20, 25), (25, 20), (30, 17), (40, 13), (50, 10),
                      (60, 9), (80, 7), (100, 5), (120, 5), (125, 4), (200, 3)):
        world = make_world(SceneSpec(1 / hz), physics='genesis', device='cpu')
        try:
            world.freeze_scene()
            assert world.world_timestep == (1 / hz) / steps
        finally:
            world.close()


@pytest.mark.parametrize('field, expected', [('default_position', False), ('damping', True)])
def test_sampled_dof_properties_require_per_environment_native_storage(genesis_device, field, expected):
    pytest.importorskip('genesis')
    from unienv_sim import RobotSpec, Uniform
    from unienv_sim.assets import AssetOverrides, JointOverride
    from unienv_sim.conformance.helpers import mechanism

    overrides = AssetOverrides(joints={'slide': JointOverride(**{field: Uniform(.1, .5)})})
    scene = SceneSpec(.02, robots=[RobotSpec('slide', mechanism(), overrides=overrides)])
    world = make_world(scene, physics='genesis', device=genesis_device, num_envs=3)
    try:
        initialize(world)
        options = world.build_report()['native_options']['physics']['effective']['rigid']
        assert options['batch_dofs_info'] is expected
    finally:
        world.close()


@pytest.mark.parametrize('batched', [False, True])
def test_friction_hold_pinned_clock(genesis_device, batched):
    pytest.importorskip('genesis')
    from unienv_sim import Asset, RobotSpec
    from unienv_sim.assets import AssetIR, Inertial, Joint, Link

    inertia = Inertial(.003, com=(.02, 0., 0.), inertia=(1e-6, 2e-6, 2e-6, 0., 0., 0.))
    names = ('held', 'stock')
    links = (Link('base'),) + tuple(Link(name, inertia) for name in names)
    joints = tuple(Joint(name, 'continuous', 'base', name, axis=(0., 1., 0.),
                         friction=.0009, friction_hold=name == 'held') for name in names)
    clock = Asset(AssetIR('clock', 'base', links, joints))
    scene = SceneSpec(.005, robots=[RobotSpec('clock', clock)], physics=PhysicsSpec(
        backends={'genesis': {'rigid': {'batch_joints_info': batched}, 'adapter': {'timestep': .005}}}))
    world = make_world(scene, physics='genesis', device=genesis_device, num_envs=2)
    try:
        initialize(world)
        effective = world.build_report()['native_options']['physics']['effective']
        assert effective['friction_hold'] == {
            'joints': {'clock': ['held']}, 'sol_params': [.01, 1., .9999, .9999, .001, .5, 2.],
            'shared_with_joint_limits': True}
        for _ in range(round(1. / world.world_timestep)):
            world.step()
        drift = abs(host(world.state()['clock']['joint_pos']))
        assert drift[:, 0].max() < .001
        assert drift[:, 1].min() > .05
    finally:
        world.close()


@pytest.mark.parametrize("key, name", [("broadphase_traversal", "SAP"), ("broadphase_traversal", "ALL_VS_ALL"),
                                       ("constraint_solver", "CG"), ("constraint_solver", "Newton"),
                                       ("integrator", "Euler")])
def test_rigid_enum_spellings(key, name):
    gs = pytest.importorskip("genesis")
    from unienv_sim.world.native_options import resolve
    from unienv_sim_genesis._native_options import option
    from unienv_sim_genesis.spec import BACKEND

    for spelling in (name, name.lower()):
        raw = {key: spelling}
        resolved, _ = resolve(BACKEND, "physics", {"genesis": {"rigid": raw}})
        for values in (raw, resolved["rigid"]):
            rigid = option(gs.options.RigidOptions, values, "rigid")
            assert getattr(rigid, key).name == name
