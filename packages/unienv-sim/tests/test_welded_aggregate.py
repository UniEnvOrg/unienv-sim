from contextlib import nullcontext
import sys
from types import SimpleNamespace as NS

import numpy as np
import pytest

from unienv_sim import Pose
from unienv_sim.assets import AssetIR, Inertial, Joint, Link
from unienv_sim.assets._loaded_model import _isaac, _newton_welded_body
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
    bind = NS(ir=ir, index=NS(body_names=('world', 'child'), native_body_ids=(0, 0), joint_names=(), native_joint_ids=()),
              native=NS(data=data))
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


@pytest.mark.parametrize('backend', ['isaaclab', 'ovphysx'])
@pytest.mark.parametrize('fault', [None, 'mass', 'wrong_path'])
def test_physx_checks_welded_observations_instead_of_skipping_inertia(backend, fault, monkeypatch):
    world, bind, placement = _fixture()
    root = '/World/peg'
    path = '/World/other' if fault == 'wrong_path' else root
    transform = bind.native.data.body_link_pose_w.reshape(1, 7)
    com = bind.native.data.body_com_pos_b.reshape(1, 3)
    inertia = bind.native.data.body_inertia.reshape(1, 9)
    masses = bind.native.data.body_mass.reshape(1, 1).copy()
    if fault == 'mass':
        masses[0, 0] *= .35
    bind.fixed, bind.welded_static, bind.scene_base = True, True, None
    bind.empty_frames = ()
    bind.anchored = frozenset()  # An ordinary welded body, not an MJCF scene wrapper.
    world.index, world._rigids, world.native_assets = ({'peg': x} for x in (bind.index, bind, bind.native))
    world._sensor_paths = {'peg': {'world': root}}
    world.numbered_path = lambda value, row: value
    world.uses_newton = False
    world.backend_name = backend
    world.uses_kit = backend == 'isaaclab'
    if world.uses_kit:
        view = NS(count=1, prim_paths=[path], get_transforms=lambda: transform, get_masses=lambda: masses,
                  get_coms=lambda: np.c_[com, [[0., 0., 0., 1.]]], get_inertias=lambda: inertia)
        world.native = NS(physics_sim_view=NS(create_rigid_body_view=lambda chosen: view))
    else:
        # Mix path order by column so a fixed row-index fetch cannot pass.
        def read(kind, requested):
            assert kind == 'rigid' and set(requested) == {'position', 'orientation', 'mass', 'centerOfMassPosition', 'inertia'}
            columns = {'position': transform[:, :3], 'orientation': transform[:, 3:], 'mass': masses[:, 0],
                       'centerOfMassPosition': com, 'inertia': inertia}
            groups = []
            for i, (name, value) in enumerate(columns.items()):
                values = [(path, value[0]), ('/World/unrelated', np.zeros_like(value[0]))]
                if i % 2:
                    values.reverse()
                prims, data = zip(*values)
                groups.append(NS(attribute=name, is_array=False, prim_list=prims, tensors=[np.asarray(data)],
                                 index_map=None, prim_index_map=None))
            return nullcontext(NS(groups=groups))
        dictionary = NS(get_path_strings=lambda paths: paths, token_to_string=lambda token: token)
        monkeypatch.setitem(sys.modules, 'ovstage', NS(PathDictionary=lambda stage: nullcontext(dictionary)))
        monkeypatch.setitem(sys.modules, 'ovphysx.types', NS(SimObjectType=NS(RIGID_BODY='rigid')))
        world.native = NS(physics_manager=NS(backend=NS(stage=object()), get_physx_instance=lambda: NS(read=read)))
    model = _isaac(world, 'peg')
    audit = Audit(backend, bind.ir, ParityTolerances())
    _static(audit, model, placement)
    result = audit.result()
    if backend == 'isaaclab':
        # Geometry and filter membership are collected later by terminal RepX.
        assert 'collision_geometry' not in result['checks'] and 'collision_filter' not in result['checks']
    else:
        assert result['checks']['collision_geometry'] == result['checks']['collision_filter'] == {'unavailable': 1}
    if fault == 'wrong_path':
        assert 'welded_body' not in model and result['checks']['inertia'] == {'unavailable': 1}
    else:
        assert 'inertia' not in model['unavailable']
        assert result['checks']['kinematics.position'] == result['checks']['kinematics.orientation'] == {'passed': 1}
        assert result['checks']['inertia.com'] == result['checks']['inertia.tensor'] == {'passed': 1}
        assert result['checks']['inertia.mass'] == {('failed' if fault == 'mass' else 'passed'): 1}
        assert result['status'] == ('failed' if fault == 'mass' else
                                    'passed' if backend == 'isaaclab' else 'incomplete')


@pytest.mark.parametrize('backend', ['isaaclab', 'isaaclab-newton', 'ovphysx'])
@pytest.mark.parametrize('supplied', [False, True])
def test_generated_weld_preserves_mass_without_rewriting_native_usd(tmp_path, supplied, backend):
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
    handle = asset.handle(backend, 'physics')
    links, *_ = spawn_physics(stage, '/Asset', handle, (*pose.position, *pose.quat), fixed=True,
                              newton=backend == 'isaaclab-newton', consumer=backend)
    assert handle.native is supplied
    assert not UsdPhysics.RigidBodyAPI(links['child'])
    props = UsdPhysics.MassAPI(links['world'])
    assert props.GetMassAttr().Get() == (2. if supplied else 3.)
    assert list(props.GetCenterOfMassAttr().Get()) == pytest.approx([0., 0., 0.] if supplied else [1., 1/3, 0.])
