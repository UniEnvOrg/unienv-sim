import os
from dataclasses import replace
from math import sqrt
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from unienv_sim import Asset, AssetIR, Pose
from unienv_sim.assets import Joint, Link, Mesh, PBRMaterial, VisualGeom
from unienv_sim.assets._resources import bind, references
from unienv_sim.assets.exporters._mesh import geometry
from unienv_sim.assets.importers.primitives import rotation
from unienv_sim.recording import replay_fingerprint
from unienv_sim_assets import resolve
from unienv_sim_assets.ref import Version, parse_ref
from unienv_sim_assets.resolver import PUBLIC
from unienv_sim_procgen import _dressing_fixtures as kit


# Full width, depth and height, including handles. Plates include square European
# outlets and horizontal paired rockers; blinds include the gathered variant.
LIMITS = {
    'outlet': ((.06, .005, .08), (.10, .039, .14)),
    'switch': ((.06, .005, .06), (.13, .039, .15)),
    'wall_cabinet': ((.55, .30, .55), (.65, .46, .90)),
    'art': ((.2, .005, .2), (1.2, .039, 1.2)),
    'shelf_decor': ((.04, .04, .08), (.15, .15, .30)),
    'faucet': ((.04, .15, .12), (.15, .35, .45)),
    'blinds': ((1.8, .04, .4), (2., .1, 2.6)),
}


def test_kit_pins_and_sizes():
    assert {e.kind for e in kit.FIXTURES} == LIMITS.keys()
    assert len({e.ref for e in kit.FIXTURES}) == len(kit.FIXTURES)
    assert len(kit.by_kind('art')) >= 30
    for e in kit.FIXTURES:
        ref = parse_ref(e.ref)
        assert ref.repo == PUBLIC and ref.digest and str(Version.parse(ref.spec)) == ref.spec
        assert e.licenses and set(e.licenses) <= {'BSD-3-Clause', 'CC-BY-4.0', 'MIT'}
        assert (e.forward, e.up) == ('+X', '+Z')
        assert e.normal == ('+Z' if e.kind == 'faucet' else '+X')
        lo, hi = LIMITS[e.kind]
        assert np.all(np.asarray(e.size) >= lo) and np.all(np.asarray(e.size) <= hi)


def _inline(visuals):
    return AssetIR('dressing', 'base', (Link('base', visuals=visuals),))


def test_flatten_reference_pose_and_portable_hash(tmp_path, monkeypatch):
    entry = replace(kit.by_kind('wall_cabinet')[0], back=(.1, .2, .3))
    door = VisualGeom('door', Mesh('face.obj'), Pose((.03, 0., 0.)),
                      PBRMaterial('wood', base_color_texture='a.png', normal_texture='n.png'))
    source = AssetIR('cabinet', 'back', (Link('back'), Link('door', visuals=(door,))),
                     (Joint('hinge', 'revolute', 'back', 'door', Pose(entry.back)),))

    def load(path):
        paths = {name: path / name for name in references(source)}
        for name, file in paths.items():
            file.write_bytes(name.encode())
        return Asset(bind(replace(source), paths))

    monkeypatch.setattr(Asset, 'load', staticmethod(load))
    fingerprints = []
    for store in (tmp_path / 'one', tmp_path / 'two'):
        store.mkdir()
        monkeypatch.setattr(kit, 'resolve', lambda ref, *, offline: SimpleNamespace(path=store))
        visuals = kit.fixture_visuals(entry, Pose())
        (g,) = visuals
        assert g.origin.position == pytest.approx((0., -.031, 0.))
        np.testing.assert_allclose(rotation(g.origin.quat)[:, 0], (0., -1., 0.), atol=1e-12)
        np.testing.assert_allclose(rotation(g.origin.quat)[:, 2], (0., 0., 1.), atol=1e-12)
        ir = _inline(visuals)
        assert set(references(ir)) == {str(store / name) for name in references(source)}
        fingerprints.append(replay_fingerprint(ir))
        assert kit.fixture_visuals(entry, Pose()) == visuals
        (other,) = kit.fixture_visuals(entry, Pose((1., 0., 0.)))
        assert other.name != g.name and other.material == g.material
    assert fingerprints[0] == fingerprints[1]
    (store / 'n.png').write_bytes(b'changed normal')
    assert replay_fingerprint(ir) != fingerprints[-1]


@pytest.mark.skipif(not os.getenv('UNIENV_TEST_DRESSING_FIXTURES'), reason='requires primed public fixture cache')
@pytest.mark.parametrize('entry', kit.FIXTURES, ids=lambda e: parse_ref(e.ref).id.split('/')[-1])
def test_cached_mount(entry):
    package = resolve(entry.ref, offline=True, strict=True)
    assert package.ref == entry.ref and package.licenses == frozenset(entry.licenses)
    # Rotate +90 around Z. The room-facing axis is now +X, right is +Y.
    pose = Pose((2., -1., 1.2), (sqrt(.5), 0., 0., sqrt(.5)))
    visuals = kit.fixture_visuals(entry, pose)
    assert visuals and all(isinstance(v, VisualGeom) for v in visuals)
    assert len({v.name for v in visuals}) == len(visuals)
    assert kit.fixture_visuals(entry, pose) == visuals
    ir = _inline(visuals)
    assert references(ir) and all(Path(r).is_absolute() and Path(r).is_file() for r in references(ir))
    out = SimpleNamespace(ir=ir)
    points = np.vstack([mesh.vertices @ rotation(v.origin.quat).T + v.origin.position
                        for v in visuals for mesh in geometry(out, v.geometry)]) - pose.position
    lo, hi = points.min(axis=0), points.max(axis=0)
    if entry.kind == 'faucet':
        assert lo[2] == pytest.approx(0., abs=1e-6)
        foot = points[points[:, 2] <= .001, :2]
        np.testing.assert_allclose(foot.min(axis=0) + foot.max(axis=0), 0., atol=1e-6)
        assert hi[0] > .2 and lo[0] > -.03  # spout extends forward over basin
    else:
        assert 0. <= lo[0] <= .002
        assert (lo[0], *(lo + hi)[1:] / 2) == pytest.approx((.001, 0., 0.), abs=1e-6)
    np.testing.assert_allclose(entry.bounds, ((lo[1], -hi[0], lo[2]), (hi[1], -lo[0], hi[2])), atol=2e-6)
    assert (hi - lo)[[1, 0, 2]] == pytest.approx(entry.size, abs=2e-6)
