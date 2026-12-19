"""Offline park cache identity and promotion without running an optimiser."""

from dataclasses import asdict, replace
import json
from types import SimpleNamespace

import pytest
from unienv_sim import Asset, Pose
from unienv_sim.assets import ir
from unienv_sim.assets._resources import bind
from unienv_sim.assets.composition import Composition, Mount, PartInterface
from unienv_sim_collection import embodiments
from unienv_sim_procgen.workstation import Cylinder

pytest.importorskip('mujoco')
pytest.importorskip('scipy')
from unienv_sim_procgen import _station_cache as cache, _station_model as model, _station_search as search


def _asset(visual=1., radius=1.):
    link = ir.Link('base', visuals=(ir.VisualGeom('view', ir.Sphere(visual)),),
                   collisions=(ir.CollisionGeom('body', ir.Sphere(radius)),))
    return Asset(ir.AssetIR('part', 'base', (link,)))


def test_table_contact_changes_physics_digest():
    from unienv_sim_collection.scenes.table import TableRecipe, _table_spec

    def digest(tuned):
        return cache.physics_digest(_table_spec('table', TableRecipe(tuned_contact=tuned), Pose()).asset)

    assert digest(True) != digest(False)


def test_physics_digest(tmp_path):
    original = _asset()
    digest = cache.physics_digest(original)
    assert digest == cache.physics_digest(_asset(visual=2.))
    assert digest != cache.physics_digest(_asset(radius=2.))
    source = ir.SourceLocation('old.xml', 12)
    other = replace(original.ir, links=(replace(original.ir.links[0], source=source),),
                    provenance=ir.Provenance('new.xml', 'mjcf', 'new', 'reader', '1'))
    assert digest == cache.physics_digest(Asset(other))

    def mounted(origin, location=None):
        frame = ir.Frame('flange', 'base', origin, source=location)
        return SimpleNamespace(ir=other, interface=PartInterface('arm', {'flange': frame}))

    assert cache.physics_digest(mounted(Pose(), source)) == cache.physics_digest(mounted(Pose()))
    assert cache.physics_digest(mounted(Pose((0, 0, .1)))) != cache.physics_digest(mounted(Pose()))
    mesh = tmp_path / 'body.obj'
    geom = ir.CollisionGeom('body', ir.Mesh('bundle.obj'))
    asset = Asset(bind(replace(other, links=(ir.Link('base', collisions=(geom,)),)), {'bundle.obj': mesh}))
    mesh.write_text('v 0 0 0\n')
    before = cache.physics_digest(asset)
    mesh.write_text('v 0 0 1\n')
    assert before != cache.physics_digest(asset)


@pytest.fixture
def station(tmp_path, monkeypatch):
    spec = replace(embodiments.ur5e_workstation(dual=True), keep_out=(Cylinder((0, 0, 1), .01, .1),))
    pkg = SimpleNamespace(ref='arm', digest='sha256:' + 'a'*64)
    monkeypatch.setattr(search, 'package', lambda ref: pkg)
    monkeypatch.setattr(search, 'load', lambda ref: _asset())
    monkeypatch.setattr(search, 'cache_home', lambda: tmp_path)
    monkeypatch.setattr(embodiments, 'EEF_SEATS', {'franka_hand': embodiments.EEF_SEATS['franka_hand']})
    return spec


def test_flush_neighbors_does_not_invalidate_park(station, tmp_path, monkeypatch):
    path = tmp_path / 'cached.json'
    cache.write(path, {'spec': asdict(station), 'digest': station._digest()})
    requests = []

    def follow(alias, records, name):
        requests.append((alias.name, name))
        return path

    monkeypatch.setattr(cache, 'follow', follow)
    monkeypatch.setattr(search, 'Model', lambda *args: SimpleNamespace(count=0))
    for tolerance in (None, .010):
        spec = embodiments.ur5e_workstation(dual=True, keep_out=station.keep_out, flush_neighbors=tolerance)
        assert spec == replace(station, flush_neighbors=tolerance)
        search.report(spec, keep_out=station.keep_out)  # explicit override also reparks
    alias = cache._alias_key('ur5e', station, search.tools_for('ur5e'))
    assert requests == [(alias + '.json', station._digest() + '.json')] * 4
    assert spec._digest() != station._digest()  # room policy does enter the reservation hash


def test_tool_bump_and_fast_alias(station, monkeypatch):
    loaded, searched = [], []
    tool = _asset()

    def assemble(arm, ref):
        loaded.append(ref)
        seat = embodiments.EEF_SEATS['franka_hand']
        recipe = Composition('body', {'body': arm, 'eef': tool}, (Mount('eef', 'body', 'flange', seat.pose),))
        return SimpleNamespace(composition=recipe, overrides=tool.overrides)

    monkeypatch.setattr(search, 'equipped', assemble)
    monkeypatch.setattr(search, '_search', lambda *args: searched.append(True) or station)

    def twice(loads, searches):
        for _ in range(2):
            assert search.repark('ur5e', station) == station
            assert (len(loaded), len(searched)) == (loads, searches)

    monkeypatch.setitem(model.EEF_VERSIONS, 'franka_hand', '0.2.1')
    twice(1, 1)
    monkeypatch.setitem(model.EEF_VERSIONS, 'franka_hand', '0.3.0')
    tool = _asset(visual=2.)
    twice(2, 1)  # new alias, same physics
    monkeypatch.setitem(model.EEF_VERSIONS, 'franka_hand', '0.3.1')
    tool = _asset(radius=2.)
    twice(3, 2)
    seat = embodiments.EEF_SEATS['franka_hand']
    monkeypatch.setitem(embodiments.EEF_SEATS, 'franka_hand', replace(seat, pose=Pose((.1, 0, 0))))
    twice(4, 3)


def test_v2_promotion_and_unresolved_tool(station, tmp_path, monkeypatch):
    root = tmp_path / 'workstation'
    old = root / 'v2' / ('a'*64) / (station._digest() + '.json')
    old.parent.mkdir(parents=True)
    old.write_text(json.dumps({'spec': asdict(station), 'digest': station._digest()}))
    stat = old.stat()

    def unavailable(*args):
        raise FileNotFoundError('missing tool')

    monkeypatch.setattr(search, 'equipped', unavailable)
    monkeypatch.setattr(search, '_search', lambda *args: pytest.fail('unexpected search'))
    with pytest.warns(RuntimeWarning, match='unchecked'):
        assert search.repark('ur5e', station) == station
    assert not (root / 'aliases').exists() and not (root / 'v3').exists()
    monkeypatch.setattr(embodiments, 'EEF_SEATS', {})
    envelope = cache.envelope_digest('ur5e', {})
    monkeypatch.setitem(cache._V2_ENVELOPE, 'ur5e', envelope)
    assert search.repark('ur5e', station) == station
    assert old.stat().st_mtime_ns == stat.st_mtime_ns and list(old.parent.iterdir()) == [old]
    assert len(list((root / 'v3').glob('*/*.json'))) == 1
    assert not cache.can_promote('ur5e', 'changed', [])
    assert not cache.can_promote('ur5e', envelope, [('robots/parts/cameras/zed_2i@^0.1', cache._V2_ZED)])
    assert not cache.can_promote('ur5e', envelope, [('robots/parts/cameras/zed_2i@0.1.1', 'changed')])


def test_floating_adapter_and_fixture_are_pinned(station, tmp_path, monkeypatch):
    from unienv_sim_procgen.workstation import PartKeepOut

    selected = {'mounts': '0.1.1', 'cameras': '0.1.1'}

    def resolve(ref, *, offline):
        assert offline
        version = selected[ref.split('/')[2]]
        return SimpleNamespace(ref=ref.split('@')[0] + '@' + version, digest='sha256:' + 'a'*64)

    monkeypatch.setattr(cache, 'resolve', resolve)
    spec = replace(station, keep_out=(PartKeepOut('robots/parts/cameras/zed_2i@^0.1', Pose()),))
    keys = set()
    for kind, version in [('mounts', '0.1.1'), ('mounts', '0.1.2'), ('cameras', '0.1.2')]:
        selected[kind] = version
        keys.add(cache.alias_path(tmp_path, 'gen3', spec, model.tools_for('gen3')))
    assert len(keys) == 3
