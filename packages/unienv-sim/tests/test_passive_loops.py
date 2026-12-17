"""Excluded USD point closures retain their source owners and have a native motion probe."""
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from unienv_sim.assets import Asset
from unienv_sim.assets import loaded_parity as parity
from unienv_sim.assets._closed_chain_probe import passive_kick
from unienv_sim.assets._usd_joint_audit import compare_source_joint_owners
from unienv_sim.state import fields as f


@pytest.fixture
def four_bar(tmp_path):
    pytest.importorskip('pxr.Usd')
    from pxr import Usd, UsdGeom as G, UsdPhysics as P

    path = tmp_path / 'four.usda'
    stage = Usd.Stage.CreateNew(str(path))
    G.SetStageMetersPerUnit(stage, 1.)
    G.SetStageUpAxis(stage, 'Z')
    stage.SetDefaultPrim(G.Xform.Define(stage, '/Bar').GetPrim())
    for i, name in enumerate(('base', 'left', 'top', 'right')):
        body = G.Xform.Define(stage, '/Bar/' + name).GetPrim()
        P.RigidBodyAPI.Apply(body)
        if name == 'base':
            P.ArticulationRootAPI.Apply(body)
        cube = G.Cube.Define(stage, f'/Bar/{name}/box')
        cube.CreateSizeAttr(.05)
        cube.AddTranslateOp().Set((i * .2, 0., 0.))
        P.CollisionAPI.Apply(cube.GetPrim())

    def hinge(name, a, b, x, y, cut=False):
        cls = P.SphericalJoint if cut else P.RevoluteJoint
        j = cls.Define(stage, '/Bar/' + name)
        j.CreateBody0Rel().SetTargets(['/Bar/' + a])
        j.CreateBody1Rel().SetTargets(['/Bar/' + b])
        j.CreateLocalPos0Attr((x, y, 0.))
        j.CreateLocalPos1Attr((x, y, 0.))
        if cut:
            j.CreateExcludeFromArticulationAttr(True)
        else:
            j.CreateAxisAttr('Z')
        return j

    left = hinge('a', 'base', 'left', 0., 0.)
    left.CreateLowerLimitAttr(-45.)
    left.CreateUpperLimitAttr(0.)
    hinge('b', 'left', 'top', 0., .2)
    hinge('c', 'base', 'right', .4, 0.)
    hinge('d', 'right', 'top', .4, .2).GetPrim().SetActive(False)
    hinge('closure_d', 'right', 'top', .4, .2, cut=True)
    stage.GetRootLayer().Save()
    return path


def test_excluded_point_ownership_and_scene_base(four_bar):
    asset = Asset.load(four_bar)
    ir = asset.ir
    assert ir.scene_base_joint.child == 'base'
    assert ir.provenance.importer_version == '35'
    closure, = ir.loop_closures
    assert (closure.kind, closure.link_a, closure.link_b) == ('point', 'right', 'top')
    assert closure.source.element_path == '/Bar/closure_d'
    audit = parity.Audit('mujoco', ir, parity.ParityTolerances())
    compare_source_joint_owners(audit, asset)
    assert audit.result()['checks']['source_joint_ownership'] == {'passed': 4}
    q, v, cols, speed = passive_kick(ir)
    assert np.all(v[:6] == 0.) and len(cols) == 3
    assert max(abs(speed)) == pytest.approx(.2)
    assert speed[0] < 0.  # a starts at its upper stop


def test_multi_parent_hinge_still_refused(four_bar):
    from pxr import Usd

    stage = Usd.Stage.Open(str(four_bar))
    stage.GetPrimAtPath('/Bar/d').SetActive(True)
    stage.GetRootLayer().Save()
    asset = Asset.load(four_bar)
    assert asset.ir.scene_base is None
    result = parity.run_loaded(asset, 'mujoco', device='cpu')
    assert result['checks']['source_joint_ownership']['failed'] == 1
    assert 'native_build' not in result['checks']


def test_loaded_four_bar(four_bar):
    pytest.importorskip('mujoco')
    result = parity.run_loaded(Asset.load(four_bar), 'mujoco', device='cpu')
    assert result['status'] == 'passed', result['items']
    assert result['checks']['passive_closure'] == {'passed': 1}
    evidence = result['evidence']['passive_closure']
    assert evidence['signed_travel_fraction'] >= .2
    assert evidence['peak_gap_m']['closure_d'] <= .001


def _world(ir):
    names = [link.name for link in ir.links]
    index = SimpleNamespace(body_names=names, native_body_ids=range(len(names)))
    pose = np.array([[0., 0., 0., 1., 0., 0., 0.]])
    state = {f.ROOT_POSE: pose, f.BODY_POSE: np.tile(pose[:, None], (1, len(names), 1)),
             f.JOINT_POS: passive_kick(ir)[0][None]}
    return SimpleNamespace(index={'asset': index}, world_timestep=.01, state=lambda: {'asset': state},
                           write_state=lambda values: state.update(values['asset']))


@pytest.mark.parametrize('scale,gap,expected', [(0., 0., 'failed'), (-1., 0., 'failed'),
                                                (1., .0011, 'failed'), (1., .0009, 'passed')])
def test_passive_motion_requires_signed_travel_and_closure_at_every_tick(four_bar, scale, gap, expected):
    ir = Asset.load(four_bar).ir.with_pinned_scene_base()
    world = _world(ir)
    state = world.state()['asset']
    ticks = iter(range(10))

    def step():
        state[f.JOINT_POS] += state[f.JOINT_VEL] * world.world_timestep * scale
        state[f.BODY_POSE][0, world.index['asset'].body_names.index('top'), 2] = gap if next(ticks) == 3 else 0.
        return world.world_timestep

    world.step = step
    audit = parity.Audit('mujoco', ir, parity.ParityTolerances())
    parity._passive_closure(audit, world)
    assert audit.result()['checks']['passive_closure'] == {expected: 1}
    assert audit.evidence['passive_closure']['signed_travel_fraction'] == pytest.approx(scale)


def test_rest_reads_both_native_gaps(four_bar, monkeypatch):
    from unienv_sim import Pose

    ir = Asset.load(four_bar).ir
    world = _world(ir)
    world.step = lambda: .01
    state = world.state()['asset']
    poses = {link.name: state[f.BODY_POSE][:, i] for i, link in enumerate(ir.links)}
    gaps = iter((.0003, .0012))

    def observe():
        poses['right'][0, 2] = next(gaps)
        return poses

    audit = parity.Audit('ovphysx', ir, parity.ParityTolerances())
    monkeypatch.setattr(parity, '_static', lambda *args, **kwargs: None)
    parity._ovphysx_rest(audit, world, state, {}, Pose(), observe)
    assert audit.result()['checks']['rest.closure'] == {'passed': 1, 'failed': 1}
    assert audit.evidence['rest_closure_gap_m'] == {'initial': {'closure_d': .0003}, 'settled': {'closure_d': .0012}}


def test_passive_kick_does_not_cover_welds_or_multiple_tangents(four_bar):
    ir = Asset.load(four_bar).ir
    closure, = ir.loop_closures
    assert passive_kick(replace(ir, loop_closures=(replace(closure, kind='weld'),))) is None
    # A collinear dead centre leaves two instantaneous tangents.
    from unienv_sim import Pose
    ir = replace(ir, joints=tuple(replace(j, pivot=(.2, 0., 0.)) if j.name == 'b' else j for j in ir.joints))
    assert passive_kick(replace(ir, loop_closures=(replace(closure, anchor_a=Pose(), anchor_b=Pose()),))) is None
