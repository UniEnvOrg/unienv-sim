from types import SimpleNamespace as NS

import numpy as np
import pytest

from unienv_sim import Pose
from unienv_sim.assets import AssetIR, Inertial, Joint, Link
from unienv_sim.assets._loaded_model import _newton_welded_body
from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _static


def _fixture():
    q = (np.sqrt(.5), 0., 0., np.sqrt(.5))
    ir = AssetIR('assembly', 'world', (
        Link('world', inertial=Inertial(2., (0., 0., 0.), (1., 2., 3., 0., 0., 0.))),
        Link('child', inertial=Inertial(1., (1., 0., 0.), (4., 5., 6., .2, 0., 0.))),
    ), (Joint('weld', 'fixed', 'world', 'child', origin=Pose((3., 0., 0.), q)),))
    # Child COM at (3,1,0), its tensor rotates 90 degrees, and 2/3 is
    # the reduced mass in the parallel-axis correction. Pack native XYZW.
    mass, com = 3., [1., 1/3, 0.]
    tensor = [[6 + 2/3, -2.2, 0], [-2.2, 12., 0], [0, 0, 9 + 20/3]]
    data = NS(body_mass=np.asarray([[[mass]]]), body_com_pos_b=np.asarray([[com]]),
              body_inertia=np.asarray(tensor).reshape(1, 1, 9),
              body_link_pose_w=np.asarray([[[11., 22., 33., 0., 0., -q[3], -q[0]]]]))
    placement = Pose((1., 2., 3.), q)
    world = NS(batch_size=1, _origins=np.asarray([[10., 20., 30.]]))
    bind = NS(ir=ir, index=NS(body_names=('world', 'child'), native_body_ids=(0, 0)), native=NS(data=data))
    return world, bind, placement


@pytest.mark.parametrize('fault, check', [(None, None), ('mass', 'inertia.mass'), ('com', 'inertia.com'),
                                         ('tensor', 'inertia.tensor'), ('position', 'kinematics.position'),
                                         ('orientation', 'kinematics.orientation')])
def test_welded_aggregate_uses_native_readback(fault, check):
    world, bind, placement = _fixture()
    record = _newton_welded_body(world, bind, {'welded_collision_root': 'world'})
    if fault == 'mass':
        record['mass'] += .25
    elif fault == 'com':
        record['com'][1] += .01
    elif fault == 'tensor':
        record['tensor'][0][1] = 0.
    elif fault == 'position':
        record['pose'][2] += .01
    elif fault == 'orientation':
        record['pose'][3:] = [1., 0., 0., 0.]
    audit = Audit('isaaclab-newton', bind.ir, ParityTolerances())
    _static(audit, {'welded_body': record}, placement)
    report = audit.result()
    if check is None:
        assert report['status'] == 'passed', report['items']
        assert report['evidence']['welded_aggregate']['links'] == ['world', 'child']
    else:
        assert report['status'] == 'failed'
        assert report['checks'][check] == {'failed': 1}


def test_welded_aggregate_requires_verified_mapping_and_finite_readback():
    world, bind, _ = _fixture()
    model = {'welded_collision_root': 'world'}
    assert _newton_welded_body(world, bind, {}) is None
    bind.index.native_body_ids = (0, -1)
    assert _newton_welded_body(world, bind, model) is None
    bind.index.native_body_ids = (0, 0)
    bind.native.data.body_mass[:] = np.nan
    assert _newton_welded_body(world, bind, model) is None


def test_welded_aggregate_keeps_unmeasured_coverage():
    _, bind, placement = _fixture()
    audit = Audit('isaaclab-newton', bind.ir, ParityTolerances())
    _static(audit, {'unavailable': {'inertia': 'no native aggregate'},
                    'unavailable_cause': {'inertia': 'native_welded_ownership'}}, placement)
    assert audit.result()['status'] == 'incomplete'
    assert audit.result()['checks'] == {'inertia': {'unavailable': 1}}


@pytest.mark.parametrize('supplied', [False, True])
def test_newton_generated_weld_preserves_mass_without_rewriting_native_usd(tmp_path, supplied):
    pytest.importorskip('pxr')
    from pxr import Usd, UsdGeom, UsdPhysics

    from unienv_sim import Asset
    from unienv_sim_isaaclab._usd import spawn_physics

    _, bind, pose = _fixture()
    asset = Asset(bind.ir)
    if supplied:
        asset = Asset.load({'*': asset.export('usd', tmp_path, role='physics').path})
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    handle = asset.handle('isaaclab-newton', 'physics')
    links, *_ = spawn_physics(stage, '/Asset', handle, (*pose.position, *pose.quat), fixed=True,
                              newton=True, consumer='isaaclab-newton')
    assert handle.native is supplied
    assert not UsdPhysics.RigidBodyAPI(links['child'])
    props = UsdPhysics.MassAPI(links['world'])
    assert props.GetMassAttr().Get() == (2. if supplied else 3.)
    assert list(props.GetCenterOfMassAttr().Get()) == pytest.approx([0., 0., 0.] if supplied else [1., 1/3, 0.])
