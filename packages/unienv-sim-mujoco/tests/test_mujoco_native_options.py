import json
import sys

import numpy as np
import pytest
from unienv_sim import HostConfig, PhysicsSpec, make_world
from unienv_sim.conformance.scenes import contact_scene, host, initialize


@pytest.mark.parametrize('hosted', [False, pytest.param(True, marks=pytest.mark.hosting)])
@pytest.mark.parametrize('grouped', [False, True], ids=['legacy-flat', 'grouped'])
def test_effective_mjoption_and_recording(hosted, grouped):
    mj = pytest.importorskip('mujoco')
    scene = contact_scene()
    scene.physics.backends = {'mujoco': {'option': {'noslip_iterations': 3, 'disableflags': ['warmstart'],
                                                   'o_solref': [0.03, 1.0], 'fricmix': 'geometric',
                                                   'solmix': 'series'}, 'timestep': .001},
                              'ovphysx': {'ovphysx': {'enable_enhanced_determinism': True}}}
    if grouped:
        options = scene.physics.backends['mujoco']
        options['adapter'] = {'timestep': options.pop('timestep')}
    world = make_world(scene, physics='mujoco',
                       options={'option': {'ls_iterations': 19}},
                       physics_host=HostConfig(interpreter=sys.executable) if hosted else None)
    try:
        if grouped:
            initialize(world)
        else:
            with pytest.warns(DeprecationWarning, match=r"timestep.*\['adapter'\]") as warnings:
                initialize(world)
            assert len(warnings) == 1
        if not hosted:
            native = world.native[0].opt
            assert native.noslip_iterations == 3
            assert native.disableflags == int(mj.mjtDisableBit.mjDSBL_WARMSTART)
            np.testing.assert_allclose(native.o_solref, [.03, 1.])
            assert native.fricmix == mj.mjtFricMix.mjFRICMIX_GEOMETRIC
            assert native.solmix == mj.mjtSolMix.mjSOLMIX_SERIES
        build_report = world.build_report()
        assert build_report['version'] == 5
        report = build_report['native_options']
        assert report['physics']['sections'] == {'mujoco': 'applied', 'ovphysx': 'not applied'}
        values = report['physics']['effective']['option']
        assert values['noslip_iterations'] == 3 and values['disableflags'] == ['warmstart']
        assert values['o_solref'] == [.03, 1.] and values['timestep'] == .001 and values['integrator'] == 'implicitfast'
        assert values['fricmix'] == 'geometric' and values['solmix'] == 'series'
        document = json.loads(json.dumps(world.recorded_scene().to_dict(), allow_nan=False))
        assert document['metadata']['native_options'] == report
        assert document['physics']['backends']['mujoco']['adapter'] == {'timestep': .001}
        assert document['physics']['backends']['mujoco:physics']['option'] == {'ls_iterations': 19} and values['ls_iterations'] == 19
    finally:
        world.close()


def test_noslip_changes_box_creep():
    pytest.importorskip('mujoco')
    travel = []
    for n in (0, 3):
        scene = contact_scene()
        scene.physics = PhysicsSpec(gravity=(2., 0., -9.81), backends={
            'mujoco': {'option': {'iterations': 2, 'noslip_iterations': n}}})
        world = initialize(make_world(scene, physics='mujoco'))
        try:
            for _ in range(round(1. / world.world_timestep)):
                world.step()
            travel.append(float(host(world.state()['box']['root_pose'])[0, 0]))
        finally:
            world.close()
    assert travel[0] - travel[1] > .00025, travel


@pytest.mark.parametrize('dt', [.002, .005])
def test_friction_hold_pinned_clock(dt):
    mj = pytest.importorskip('mujoco')
    from unienv_sim import Asset, RobotSpec, SceneSpec
    from unienv_sim.assets import AssetIR, Inertial, Joint, Link

    # Two otherwise identical hands under gravity below breakaway torque,
    # plus a marked but frictionless control. No contacts or actuators.
    inertia = Inertial(.003, com=(.02, 0., 0.), inertia=(1e-6, 2e-6, 2e-6, 0., 0., 0.))
    names = ('held', 'stock', 'zero')
    links = (Link('base'),) + tuple(Link(name, inertia) for name in names)
    joints = tuple(Joint(name, 'continuous', 'base', name, axis=(0., 1., 0.),
                         friction=.0009 if name != 'zero' else 0., friction_hold=name != 'stock') for name in names)
    clock = Asset(AssetIR('clock', 'base', links, joints))
    scene = SceneSpec(dt, robots=[RobotSpec('clock', clock, fixed_base=True)], objects=[])
    world = make_world(scene, physics='mujoco', options={'timestep': dt})
    try:
        initialize(world)
        model, (data,) = world.native
        assert model.opt.timestep == dt
        imp = [.9999, .9999, .001, .5, 2.]
        stock = [.9, .95, .001, .5, 2.]
        np.testing.assert_allclose(model.dof_solimp, [imp, stock, stock])
        np.testing.assert_allclose(model.dof_solref, [[.02, 1.]] * 3)
        np.testing.assert_allclose(model.dof_frictionloss, [.0009, .0009, 0.])
        effective = world.build_report()['native_options']['physics']['effective']
        assert effective['friction_hold'] == {'joints': {'clock': ['held']}, 'solimpfriction': imp}
        mj.mj_step(model, data, nstep=round(10 / dt))
        assert abs(data.qpos[0]) < .005
        assert abs(data.qpos[1]) > .05
        data.qfrc_applied[0] = .002
        mj.mj_step(model, data, nstep=round(.1 / dt))
        assert data.qpos[0] > .1
        assert not np.any(data.warning.number)
    finally:
        world.close()
