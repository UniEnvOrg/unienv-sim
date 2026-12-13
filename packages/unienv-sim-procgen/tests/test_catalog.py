import json
from math import pi
from types import SimpleNamespace

import pytest
from unienv_sim import Pose
from unienv_sim.assets import (
    AssetIR,
    Box,
    CollisionGeom,
    Inertial,
    Joint,
    JointLimits,
    Link,
)
from unienv_sim_procgen import catalog


def test_sweep_includes_intermediate_and_open():
    links = (
        Link('frame'),
        Link('door', collisions=(CollisionGeom('handle', Box((0.1, 0.1, 0.1)), Pose((1.0, 0.0, 0.0))),)),
    )
    joint = Joint('hinge', 'revolute', 'frame', 'door', limits=JointLimits(0.0, pi))
    ir = AssetIR('test', 'frame', links, (joint,))
    low, high = catalog.swept_bounds(ir, [[0, 0, 0], [1.05, 0.05, 0.05]])
    assert low[0] <= -1.05 and high[1] >= 1.05
    assert high[1] < 1.06


def test_cache_excludes_missing_frame_and_binds_digest(tmp_path, monkeypatch):
    (tmp_path / '.sidecar.json').write_text('{"sidecar":{"tier":"public"}}')
    (tmp_path / 'package.json').write_text('{"id":"objects/test","version":"0.1.0"}')
    calls = []

    def resolve(ref, **kwargs):
        calls.append(ref)
        return SimpleNamespace(path=tmp_path)

    monkeypatch.setattr(catalog, 'resolve', resolve)
    index = {
        'schema': 1,
        'tier': 'public',
        'packages': {'objects/test': {'0.1.0': {'kind': 'object', 'digest': 'sha256:' + '1' * 64}}},
    }
    first = catalog.RoomCatalog.build(index, tmp_path)
    assert not first.items and catalog.RoomCatalog.build(index, tmp_path) == first and len(calls) == 1
    index['packages']['objects/test']['0.1.0']['digest'] = 'sha256:' + '2' * 64
    assert catalog.RoomCatalog.build(index, tmp_path).snapshot != first.snapshot
    with pytest.raises(ValueError):
        catalog.RoomCatalog.build({**index, 'tier': 'nc'}, tmp_path)


def test_skip_articulated_objects(tmp_path, monkeypatch):
    # An articulated pick-up is not a stationary fixture. It cannot be
    # represented by v2's rigid object placements and must not be welded.
    (tmp_path / 'package.json').write_text(
        '{"id":"objects/simready/kitchenware_kettle_i01","version":"0.1.0","kind":"object"}'
    )
    ir = AssetIR('pot', 'base', (Link('base'), Link('lid')), (Joint('hinge', 'revolute', 'base', 'lid'),))
    monkeypatch.setattr(catalog.Asset, 'load', lambda path: SimpleNamespace(ir=ir))
    sidecar = {
        'tier': 'public',
        'frame': {'up': '+z', 'front': '+x'},
        'frame_check': {'bounds_m': [[0, 0, 0], [0.2, 0.2, 0.2]]},
    }
    assert catalog.inspect('kettle', tmp_path, sidecar) is None


def test_drawer_and_bypass_door_sweeps():
    links = (
        Link('frame'),
        Link('drawer', collisions=(CollisionGeom('pull', Box((0.04, 0.10, 0.03)), Pose((0.24, 0, 0.3))),)),
        Link('panel', collisions=(CollisionGeom('door', Box((0.02, 0.80, 1.8)), Pose((0.2, 0, 1.6))),)),
    )
    joints = (
        Joint('slide', 'prismatic', 'frame', 'drawer', axis=(1, 0, 0), limits=JointLimits(0, 0.35)),
        Joint('bypass', 'prismatic', 'frame', 'panel', axis=(0, 1, 0), limits=JointLimits(-0.45, 0.40)),
    )
    low, high = catalog.swept_bounds(
        AssetIR('storage', 'frame', links, joints), [[-0.24, -0.48, 0], [0.26, 0.48, 2.5]]
    )
    assert low == pytest.approx([-0.24, -0.85, 0])
    assert high == pytest.approx([0.61, 0.80, 2.5])


@pytest.mark.parametrize('pid', ['fixtures/molmospaces/doorway_4', 'fixtures/molmospaces/doorway_10'])
def test_patched_door_cannot_disappear_from_catalog(tmp_path, monkeypatch, pid):
    links = (
        Link(
            'frame',
            inertial=Inertial(1),
            collisions=(CollisionGeom('jamb', Box((0.1, 0.1, 2.0))),),
        ),
        Link('door'),
        Link('handle'),
    )
    joints = (
        Joint('leaf', 'revolute', 'frame', 'door', limits=JointLimits(-pi / 2, 0)),
        Joint('lever', 'revolute', 'door', 'handle', limits=JointLimits(0, pi / 2)),
    )
    asset = SimpleNamespace(ir=AssetIR('door', 'frame', links, joints), physics_provenance={})
    monkeypatch.setattr(catalog.Asset, 'load', lambda path: asset)
    monkeypatch.setattr(catalog, 'resolve', lambda *a, **kw: SimpleNamespace(path=tmp_path))
    sidecar = {
        'tier': 'public',
        'frame': {'up': '+z', 'front': '+x'},
        'frame_check': {'bounds_m': [[0, 0, 0], [0.2, 1, 2]]},
    }
    package = {'id': pid, 'version': '0.1.7', 'kind': 'fixture'}
    (tmp_path / '.sidecar.json').write_text(json.dumps({'sidecar': sidecar}))
    (tmp_path / 'package.json').write_text(json.dumps(package))
    row = {'kind': 'fixture', 'digest': 'sha256:' + '1' * 64}
    index = {'schema': 1, 'tier': 'public', 'packages': {pid: {'0.1.7': row}}}
    cache = tmp_path / 'cache'
    (door,) = catalog.RoomCatalog.build(index, cache).items
    assert door.door_joint == 'leaf' and 'hinge_west' in door.tags
    # A cache created by an older generator could be missing this exact ref.
    (path,) = cache.glob('*.json')
    path.write_text(json.dumps({**json.loads(path.read_text()), 'items': []}))
    with pytest.raises(ValueError, match='Annotated fixture .*doorway_'):
        catalog.RoomCatalog.build(index, cache)
    sidecar['frame']['front'] = '-x'
    (tmp_path / '.sidecar.json').write_text(json.dumps({'sidecar': sidecar}))
    with pytest.raises(ValueError, match='Annotated fixture .*doorway_'):
        catalog.RoomCatalog.build(index, tmp_path / 'wrong-frame')
    index['packages'][pid]['0.2.0'] = row
    with pytest.raises(ValueError, match='requires review'):
        catalog.RoomCatalog.build(index, cache)
