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
                              'isaaclab': {'physx': {'enable_ccd': True}}}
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
        assert report['physics']['sections'] == {'mujoco': 'applied', 'isaaclab': 'not applied'}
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
