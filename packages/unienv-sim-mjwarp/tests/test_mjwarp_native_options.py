from types import SimpleNamespace

import pytest


def test_mjoption_reaches_warp_translation():
    mj = pytest.importorskip('mujoco')
    mjw = pytest.importorskip('mujoco_warp')
    wp = pytest.importorskip('warp')
    from unienv_sim_mujoco._native_options import apply, observe

    spec = mj.MjSpec.from_string('''<mujoco><worldbody><body><freejoint/>
      <geom type="sphere" size=".1" mass="1"/></body></worldbody></mujoco>''')
    apply(mj, spec.option, {'iterations': 13, 'noslip_iterations': 3, 'tolerance': 2e-6}, 'mjwarp', native=mjw)
    model = spec.compile()
    with wp.ScopedDevice('cpu'):
        translated = mjw.put_model(model)
        assert translated.opt.iterations == 13
        assert translated.opt.noslip_iterations == 3
        assert float(translated.opt.tolerance.numpy()[0]) == pytest.approx(2e-6, rel=1e-6, abs=1e-12)
        evidence = SimpleNamespace()
        observe(evidence, mj, model.opt, 'mjwarp', translated.opt)
        assert evidence._native_effective['physics']['option']['noslip_iterations'] == 3
        assert evidence._native_effective['physics']['option']['gravity'] == pytest.approx([0, 0, -9.81])
