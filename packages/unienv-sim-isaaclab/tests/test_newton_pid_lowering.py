"""Validate the Newton-only USD schema without initializing simulators or graphics."""
from pathlib import Path

import pytest

from unienv_sim import Asset
from unienv_sim.errors import UnsupportedError

FIXTURE = Path(__file__).resolve().parents[3] / 'library/tests/pid_reference/pid_reference.xml'


@pytest.mark.parametrize('subset', [False, True])
def test_newton_pid_schema_and_refusal(tmp_path, subset):
    pytest.importorskip('mujoco')
    Usd = pytest.importorskip('pxr.Usd')
    from pxr import UsdGeom, UsdPhysics
    from unienv_sim_isaaclab._pid import author, validate_pid

    xml = FIXTURE.read_text()
    if subset:
        xml = (xml.replace('<config key="slewmax" value="1.2"/>', '')
               .replace('joint="hinge" actdim="2"', 'joint="hinge" actdim="1"')
               .replace('forcerange="-.18 .29"', 'forcerange="-.29 .29"'))
    path = tmp_path/'pid.xml'
    path.write_text(xml)
    asset = Asset.load(path)
    handle = asset.handle('isaaclab-newton', 'physics')
    if not subset:
        with pytest.raises(UnsupportedError, match='hinge_pid.*setpoint slew.*symmetric force limits') as err:
            validate_pid(handle, asset.ir)
        assert err.value.items[0].subject == 'hinge_pid'
        return
    drives = validate_pid(handle, asset.ir)
    stage = Usd.Stage.CreateInMemory()
    root = UsdGeom.Xform.Define(stage, '/Asset').GetPrim()
    joints = {'hinge': UsdPhysics.RevoluteJoint.Define(stage, '/Asset/Hinge').GetPrim(),
              'slide': UsdPhysics.PrismaticJoint.Define(stage, '/Asset/Slide').GetPrim()}
    author(stage, root, joints, drives)
    hinge = stage.GetPrimAtPath('/Asset/UniEnvPID_0')
    assert hinge.GetTypeName() == 'NewtonActuator'
    assert str(hinge.GetRelationship('newton:targets').GetTargets()[0]) == '/Asset/Hinge'
    assert hinge.GetAttribute('newton:maxEffort').Get() == pytest.approx(.29)
    assert hinge.GetAttribute('newton:integralMax').Get() == pytest.approx(.0006 / 4)
    assert hinge.GetAttribute('newton:ki').Get() == 4
