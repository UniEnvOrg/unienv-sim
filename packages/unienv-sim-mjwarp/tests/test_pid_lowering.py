"""No GPU: require a typed native lowering and fail closed on slew."""
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from unienv_sim import Asset
from unienv_sim.errors import UnsupportedError

FIXTURE = Path(__file__).resolve().parents[3] / 'library/tests/pid_reference/pid_reference.xml'


@pytest.mark.parametrize('no_slew', [False, True])
def test_builtin_pid_lowering(tmp_path, no_slew):
    mj = pytest.importorskip('mujoco')
    from unienv_sim_mjwarp._pid import bind, lower

    xml = FIXTURE.read_text()
    if no_slew:
        xml = xml.replace('<config key="slewmax" value="1.2"/>', '').replace('joint="hinge" actdim="2"', 'joint="hinge" actdim="1"')
    path = tmp_path/'pid.xml'
    path.write_text(xml)
    asset = Asset.load(path)
    part = SimpleNamespace(ir=asset.ir, key='pid', mapped_pid=set())
    handle = SimpleNamespace(native=True, composition=None, ir=asset.ir)
    spec = mj.MjSpec.from_file(str(path))
    if not no_slew:
        with pytest.raises(UnsupportedError, match='hinge_pid.*first command after reset') as err:
            lower(spec, part, handle)
        assert err.value.items[0].subject == 'hinge_pid'
        assert not part.mapped_pid and spec.compile().nplugin == 2
        return
    lower(spec, part, handle)
    model = spec.compile()
    assert model.nplugin == 0 and part.mapped_pid == {'hinge_pid', 'slide_pid'}
    np.testing.assert_allclose(model.actuator_actrange, [[-.0006/4, .0006/4], [-.002/120, .002/120]])
    for i, drive in enumerate(asset.ir.actuators):
        assert bind(model, i, drive, i) == (i, 1.)
    model.actuator_actearly[0] = False
    with pytest.raises(UnsupportedError, match='compiled builtin PID differs'):
        bind(model, 0, asset.ir.actuators[0], 0)
