"""CPU checks for the narrow PID visual-only still route."""
from pathlib import Path
import json
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import render_asset_previews as rap
import _visual_ovrtx as visual


def asset(*, slew=.2):
    from unienv_sim import Asset, Pose
    from unienv_sim.assets.ir import Actuator, AssetIR, Box, Joint, Link, PBRMaterial, PIDDrive, VisualGeom

    base = Link('base', visuals=(VisualGeom('base', Box((.1, .1, .1))),))
    finger = Link('finger', visuals=(VisualGeom('marker', Box((.06, .02, .03)),
                                               Pose((.1, 0., 0.)), PBRMaterial(base_color=(.9, .2, .1, 1.))),))
    joint = Joint('joint', 'revolute', 'base', 'finger', axis=(0., 0., 1.))
    drive = Actuator('servo', 'joint', 'pid', pid=PIDDrive(30., 0., .1, slewmax=slew))
    return Asset(AssetIR('asset', 'base', (base, finger), (joint,), actuators=(drive,),
                         keyframes={'home': {'joint': .7}}, default_keyframe='home'))


def test_only_stock_newton_pid_refusal_can_select_visual_still(monkeypatch):
    from unienv_sim.errors import UnsupportedError
    from unienv_sim.scene.parity import FallbackItem
    _pid = pytest.importorskip("unienv_sim_isaaclab._pid")

    assert visual.pid_refusal(asset(slew=None)) is None
    refused = visual.pid_refusal(asset())
    assert 'setpoint slew' in refused['message']
    assert refused['items'][0]['rule_id'] == 'asset.actuator.unsupported'
    refusal = UnsupportedError('unrelated refusal', items=(FallbackItem('asset', 'geometry', 'unsupported',
                      category='refused', rule_id='asset.geometry.unsupported', subject_id='shape/geometry',
                      consumer='isaaclab-newton:physics', role='physics'),))

    def reject(*a, **kw):
        raise refusal

    monkeypatch.setattr(_pid, 'validate_pid', reject)
    with pytest.raises(UnsupportedError, match='unrelated refusal'):
        visual.pid_refusal(asset())


def test_visual_still_has_honest_provenance_and_binds_as_still_without_world(tmp_path, monkeypatch):
    import unienv_sim
    from unienv_sim import Intrinsics, Pose
    _check_still = pytest.importorskip("unienv_sim_assets.publish.ovrtx")._check_still
    pytest.importorskip("unienv_sim_isaaclab._pid")

    res, ray, key = (4, 4), 'isaaclab-newton.ovrtx', 'd' * 64
    a = asset()
    package = rap.Package('local://tests/example@0.1.0', tmp_path,
                          {'id': 'tests/example', 'kind': 'fixture', 'version': '0.1.0'})
    for name, fn in {'_find': lambda r: package, 'content_hash': lambda r: key, '_load': lambda p: (a, None),
                     '_points': lambda *_: np.zeros((1, 3)), 'framing': lambda *_: (Pose(), Intrinsics(9., 9., 2., 2.), 0., 1.),
                     'hdri_path': lambda *_: None, 'studio': lambda *_, **__: (None, {}), '_versions': lambda *_: {}}.items():
        monkeypatch.setattr(rap, name, fn)
    monkeypatch.setattr(rap, 'RESOLUTION', res)

    def no_world(*a, **kw):
        raise RuntimeError('load error must propagate')

    def draw(directory, ir, floor, positions, *rest):
        assert ir is a.ir and positions == {'joint': (.7,)}
        assert ir.actuators[0].kind == 'pid'  # no asset mutation for export
        return np.arange(48, dtype=np.uint8).reshape(4, 4, 3), {}

    monkeypatch.setattr(unienv_sim, 'make_world', no_world)
    monkeypatch.setattr(visual, 'capture', draw)
    assert rap.render_one(package.ref, ray, tmp_path, None, still_only=True)['written'] == ['still']
    still = rap.render_dir(tmp_path / key, ray) / 'still.webp'
    proof = json.loads(still.with_suffix('.json').read_bytes())
    assert (proof['render_mode'], proof['physics_realized'], proof['drive_realization'], proof['keyframe']) == (
        'visual-only', False, 'none', 'home')
    assert 'setpoint slew' in proof['loaded_route_refusal']['message']
    assert 'Visual-only still' in rap._lighting_note(still.with_suffix('.json'))
    _check_still(still, still.with_suffix('.json'), key)
    with pytest.raises(RuntimeError, match='load error must propagate'):
        rap.render_one(package.ref, 'mujoco.gl', tmp_path, None, still_only=True)
    a = asset(slew=None)
    other = tmp_path / 'other'; other.mkdir()
    with pytest.raises(RuntimeError, match='load error must propagate'):
        rap.render_one(package.ref, ray, other, None, still_only=True)


def test_ovphysx_still_requires_actual_ovphysx_and_native_ovrtx(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import unienv_sim
    from unienv_sim import Intrinsics, Pose
    from unienv_sim.conformance import scenes
    ovrtx = pytest.importorskip("unienv_sim_assets.publish.ovrtx")

    ray, key = rap.OVPHYSX_STILL, 'c' * 64
    a = asset()  # A PID asset must not trigger the detached Newton path here.
    package = rap.Package('local://tests/example@0.1.0', tmp_path, {'id': 'tests/example', 'kind': 'fixture'})
    for name, fn in {'_find': lambda r: package, 'content_hash': lambda r: key, '_load': lambda p: (a, None),
                     '_points': lambda *_: np.zeros((1, 3)), 'framing': lambda *_: (Pose(), Intrinsics(9., 9., 2., 2.), 0., 1.),
                     'hdri_path': lambda *_: None, 'studio': lambda *_, **__: (None, {})}.items():
        monkeypatch.setattr(rap, name, fn)
    monkeypatch.setattr(rap, 'RESOLUTION', (4, 4))
    monkeypatch.setattr(scenes, 'initialize', lambda world: world)
    monkeypatch.setattr(scenes, 'host', lambda frame: frame)

    native = {'renderer': ray, 'render_api': 'ovrtx'}
    pipeline = SimpleNamespace(
        render=lambda _: {'preview': {'rgb': np.arange(48, dtype=np.uint8).reshape(1, 4, 4, 3)}},
        output_metadata=lambda *_: native)
    world = SimpleNamespace(backend_name='ovphysx', device='cuda:0', render_pipeline=pipeline,
                            backend=SimpleNamespace(asarray=lambda q, **_: q), write_state=lambda _: None,
                            asset_ir={'asset': a.ir}.__getitem__, close=lambda: None)

    def make_world(scene, *, physics, seed):
        assert scene.cameras[0].outputs['rgb'] == ray and physics == 'ovphysx'
        return world

    monkeypatch.setattr(unienv_sim, 'make_world', make_world)
    with pytest.raises(ValueError, match='requires --still-only'):
        rap.render_one(package.ref, ray, tmp_path, None)
    with pytest.raises(ValueError, match='OvPhysX physics'):
        rap.render_one(package.ref, ray, tmp_path, None, physics='isaaclab-newton', still_only=True)
    for field, wrong in (('backend_name', 'isaaclab-newton'), ('renderer', 'isaaclab-newton.ovrtx'), ('render_api', 'warp')):
        provenance = vars(world) if field == 'backend_name' else native
        actual = provenance[field]
        provenance[field] = wrong
        with pytest.raises(RuntimeError, match='native OVRTX'):
            rap.render_one(package.ref, ray, tmp_path, None, still_only=True)
        provenance[field] = actual
    assert rap.render_one(package.ref, ray, tmp_path, None, still_only=True)['written'] == ['still']
    still = rap.render_dir(tmp_path / key, ray) / 'still.webp'
    proof = json.loads(still.with_suffix('.json').read_bytes())
    assert (proof['renderer'], proof['physics'], proof['render_mode'], proof['physics_realized'], proof['frames']) == (
        ray, 'ovphysx', 'loaded', True, 1)
    ovrtx._check_still(still, still.with_suffix('.json'), key)


def test_detached_usd_keeps_authored_pose_and_material_without_physics(tmp_path):
    pytest.importorskip('pxr')
    pytest.importorskip('torch')
    pytest.importorskip("unienv_sim_isaaclab._cameras")
    from pxr import Usd, UsdGeom, UsdPhysics, UsdShade
    from unienv_sim import Intrinsics, Lighting, Pose

    stage_path = tmp_path / 'view.usda'
    a = asset()
    visual._stage(stage_path, a.ir, rap._studio_floor(), {'joint': .7}, Pose((0., -2., 1.)),
                  Intrinsics(400., 400., 320., 240.), 0., (640, 480), Lighting())
    stage = Usd.Stage.Open(str(stage_path))
    assert UsdGeom.GetStageMetersPerUnit(stage) == 1.
    assert not any(p.IsA(UsdPhysics.Joint) or p.HasAPI(UsdPhysics.RigidBodyAPI) for p in stage.Traverse())
    mesh = next(p for p in stage.Traverse() if p.IsA(UsdGeom.Mesh) and p.GetDisplayName() == 'marker')
    xyz = UsdGeom.XformCache().GetLocalToWorldTransform(mesh).ExtractTranslation()
    assert list(xyz) == pytest.approx([.1*np.cos(.7), .1*np.sin(.7), 0.])
    mat, _ = UsdShade.MaterialBindingAPI(mesh).ComputeBoundMaterial()
    assert mat and stage.GetPrimAtPath('/Render/Product')
    assert stage.GetPrimAtPath('/Render/Product').GetAttribute('omni:rtx:rtpt:extraSpecularAndTransmissiveBounces').Get() == 2


def test_leap_contact_pair_fallback_is_scoped_to_exact_recipe_and_refusal():
    from types import SimpleNamespace

    from unienv_sim.errors import SelectionError
    from unienv_sim.scene.parity import FallbackItem

    key = '6c0e6ac9ffe7a148fd66e7d26b858227cfdbd8e15cb802e9830fa9f23c42c627'
    item = FallbackItem('asset', 'explicit_contact_pair', 'unavailable', category='refused',
                        rule_id='asset.explicit_contact_pair.dropped', subject_id='mujoco/contact/pair[0]',
                        consumer='isaaclab-newton:physics', role='physics')
    refusal = SelectionError('native contacts unavailable', items=(item,))

    def select(backend, role):
        assert (backend, role) == ('isaaclab-newton', 'physics')

        def file(kind):
            assert kind == 'usd'
            raise refusal

        return SimpleNamespace(file=file)

    leaf = SimpleNamespace(handle=select)
    assembled = SimpleNamespace(composition=SimpleNamespace(parts={'eef_arm': leaf}))
    assert visual.contact_pair_refusal(assembled, '0' * 64) is None
    right = '620d52b8763d5b5beb67f0661e3a273f1cc3c2185f2b1dd2fbb76e6a666bf5e3'
    assert visual.contact_pair_refusal(leaf, right)['items'] == [item.to_metadata()]
    assert visual.contact_pair_refusal(assembled, key)['items'] == [item.to_metadata()]
    refusal = SelectionError('unrelated selection error', items=())
    with pytest.raises(SelectionError, match='unrelated selection error'):
        visual.contact_pair_refusal(assembled, key)
