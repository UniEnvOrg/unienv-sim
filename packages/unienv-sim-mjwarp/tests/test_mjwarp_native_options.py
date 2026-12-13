from types import SimpleNamespace

import pytest


def test_mjoption_reaches_warp_translation():
    mj = pytest.importorskip('mujoco')
    mjw = pytest.importorskip('mujoco_warp')
    wp = pytest.importorskip('warp')
    from unienv_sim_mujoco.options import apply, observe

    spec = mj.MjSpec.from_string('''<mujoco><worldbody><body><freejoint/>
      <geom type="sphere" size=".1" mass="1"/></body></worldbody></mujoco>''')
    apply(mj, spec.option, {'iterations': 13, 'noslip_iterations': 3, 'tolerance': 2e-6}, 'mjwarp', native=mjw)
    model = spec.compile()
    with wp.ScopedDevice('cpu'):
        translated = mjw.put_model(model)
        assert translated.opt.iterations == 13
        assert translated.opt.noslip_iterations == 3
        assert float(translated.opt.tolerance.numpy()[0]) == pytest.approx(2e-6, rel=1e-6, abs=1e-12)
        evidence = SimpleNamespace(_parts={})
        observe(evidence, mj, model.opt, 'mjwarp', translated.opt)
        assert evidence._native_effective['physics']['option']['noslip_iterations'] == 3
        assert evidence._native_effective['physics']['option']['gravity'] == pytest.approx([0, 0, -9.81])


@pytest.mark.parametrize(('field', 'value'), [('fricmix', 'geometric'), ('solmix', 'series')])
def test_standalone_warp_does_not_consume_contact_mix_options(field, value):
    pytest.importorskip('mujoco_warp')
    from unienv_sim import make_world
    from unienv_sim.conformance.scenes import contact_scene

    # MJX's vendored Warp has these options; the standalone 4.1.0 wheel does not.
    world = make_world(contact_scene(), physics='mjwarp', options={'option': {field: value}})
    try:
        with pytest.raises(ValueError, match=rf'{field}.*does not consume'):
            world.freeze_scene()
    finally:
        world.close()


def test_determinism_capability_is_opt_in():
    from unienv_sim import SceneSpec, make_world
    from unienv_sim.scene import PhysicsSpec
    from unienv_sim_mjwarp.spec import BACKEND, select_capabilities

    base = BACKEND.physics.capabilities
    assert select_capabilities(base, {}).deterministic == 'none'
    assert select_capabilities(base, {'deterministic': False}) is base
    assert select_capabilities(base, {'deterministic': True}).deterministic == 'per_process'
    physics = PhysicsSpec(backends={'mjwarp': {'adapter': {'deterministic': 'true'}}})
    world = make_world(SceneSpec(.02, physics=physics), physics='mjwarp')
    try:
        with pytest.raises(ValueError, match='deterministic must be a boolean'):
            world.freeze_scene()
    finally:
        world.close()



def test_friction_hold_reaches_warp_translation(tmp_path):
    mj = pytest.importorskip('mujoco')
    mjw = pytest.importorskip('mujoco_warp')
    wp = pytest.importorskip('warp')
    from unienv_sim import Asset
    from unienv_sim.assets import AssetIR, Inertial, Joint, Link

    tip = Link('tip', Inertial(.003, inertia=(1e-6, 2e-6, 2e-6, 0., 0., 0.)))
    joint = Joint('hand', 'continuous', 'base', 'tip', friction=.0009, friction_hold=True)
    clock = Asset(AssetIR('clock', 'base', (Link('base'), tip), (joint,)))
    path = clock.export('mjcf', tmp_path / 'mjcf').path
    with wp.ScopedDevice('cpu'):
        model = mjw.put_model(mj.MjModel.from_xml_path(str(path)))
        assert model.dof_solimp.numpy()[0, 0].tolist() == pytest.approx([.9999, .9999, .001, .5, 2.])
        assert model.dof_solref.numpy()[0, 0].tolist() == pytest.approx([.02, 1.])
