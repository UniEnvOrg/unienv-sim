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


def test_skip_unreviewed_articulation(tmp_path, monkeypatch):
    # Only n01 is reviewed for a moving kettle lid, not i01.
    (tmp_path / 'package.json').write_text(
        '{"id":"objects/simready/kitchenware_kettle_i01","version":"0.1.0","kind":"object"}'
    )
    ir = AssetIR(
        'pot',
        'base',
        (Link('base'), Link('lid')),
        (Joint('hinge', 'revolute', 'base', 'lid', limits=JointLimits(-1, 0)),),
    )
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


@pytest.mark.parametrize('pid', sorted(catalog.CEILING_MATERIALS))
def test_ceiling_material_requires_review_after_minor_bump(tmp_path, pid):
    row = {'kind': 'object', 'digest': 'sha256:' + '1' * 64}
    index = {'schema': 1, 'tier': 'public', 'packages': {pid: {'0.1.0': row, '0.2.0': row}}}
    with pytest.raises(ValueError, match='Ceiling material .*requires review'):
        catalog.RoomCatalog.build(index, tmp_path)


def test_ceiling_mount_requires_fixed_object_and_upward_top_face(tmp_path, monkeypatch):
    pid = 'objects/abo/pendant'
    lamp = Link('lamp', inertial=Inertial(1), collisions=(CollisionGeom('shade', Box((0.4, 0.4, 1))),))
    asset = catalog.Asset(AssetIR('pendant', 'lamp', (lamp,)))
    monkeypatch.setattr(catalog.Asset, 'load', lambda path: asset)
    sidecar = {
        'tier': 'public',
        'frame': {'up': '+z', 'front': 'none'},
        'frame_check': {'bounds_m': [[-0.2, -0.2, -0.5], [0.2, 0.2, 0.5]]},
    }
    mount = {'surface': 'ceiling', 'position_m': [0.1, 0, 0.5], 'normal': '+z'}

    def inspect(declaration, fixed=True, material='steel'):
        meta = {'category': 'ceiling_mounted', 'fixed': fixed, 'material_class': material, 'mount': declaration}
        pkg = {'id': pid, 'version': '0.1.0', 'kind': 'object', 'metadata': meta}
        (tmp_path / 'package.json').write_text(json.dumps(pkg))
        return catalog.inspect('lamp', tmp_path, sidecar)

    assert inspect(mount).mount == [0.1, 0, 0.5]
    assert inspect(mount, fixed=False) is None
    assert inspect(mount, material='mixed') is None
    for invalid in (
        None,
        {k: v for k, v in mount.items() if k != 'normal'},
        {**mount, 'normal': '-z'},
        {**mount, 'position_m': [0, 0, 0.49989]},
        {**mount, 'surface': 'wall'},
        *({**mount, 'position_m': p} for p in (None, [0, 0], [0, 0, 0], [1, 0, 0.5], [0, 0, '0.5'])),
    ):
        assert inspect(invalid) is None


@pytest.mark.parametrize('tag', ['wall_lamps_sconces', 'wall_lights'])
def test_sconce_requires_wall_mount_and_signed_front(tmp_path, monkeypatch, tag):
    lamp = Link('lamp', inertial=Inertial(1), collisions=(CollisionGeom('shade', Box((0.2, 0.2, 0.4))),))
    asset = catalog.Asset(AssetIR('lamp', 'lamp', (lamp,)))
    monkeypatch.setattr(catalog.Asset, 'load', lambda path: asset)
    sidecar = {
        'tier': 'public',
        'frame': {'up': '+z', 'front': '+x'},
        'frame_check': {'bounds_m': [[-0.1, -0.1, -0.2], [0.1, 0.1, 0.2]]},
    }
    mount = {'surface': 'wall', 'position_m': [-0.1, 0, -0.05], 'normal': '-x'}
    meta = {
        'category': 'wall_mounted', 'fixed': True, 'material_class': 'glass', 'tags': [tag], 'mount': mount
    }
    pkg = {'id': 'objects/abo/light', 'version': '0.1.0', 'kind': 'object', 'metadata': meta}
    (tmp_path / 'package.json').write_text(json.dumps(pkg))
    assert catalog.inspect('sconce', tmp_path, sidecar).tags == ['wall_light']
    assert catalog.inspect('sconce', tmp_path, {**sidecar, 'frame': {'up': '+z', 'front': '-x'}}) is None
    mount['normal'] = '+x'
    (tmp_path / 'package.json').write_text(json.dumps(pkg))
    assert catalog.inspect('sconce', tmp_path, sidecar) is None


def test_open_bay_end_table_annotation_is_version_and_id_specific(tmp_path, monkeypatch):
    body = Link('body', inertial=Inertial(1), collisions=(CollisionGeom('top', Box((0.44, 0.56, 0.03))),))
    asset = SimpleNamespace(ir=AssetIR('table', 'body', (body,), ()), physics_provenance={})
    monkeypatch.setattr(catalog.Asset, 'load', lambda path: asset)
    sidecar = {
        'tier': 'public',
        'frame': {'up': '+z', 'front': '+x'},
        'frame_check': {'bounds_m': [[-0.22, -0.28, 0], [0.22, 0.28, 0.585]]},
    }

    def inspect(sku, version):
        pkg = {'id': f'objects/abo/{sku}', 'version': version, 'kind': 'object'}
        (tmp_path / 'package.json').write_text(json.dumps(pkg))
        return catalog.inspect('table', tmp_path, sidecar)

    for version in ('0.1.0', '0.2.0', '0.2.5'):
        item = inspect('b07177355j', version)
        assert item.fixed and item.material == 'hardwood' and item.tags == ['end_tables', 'table']
    assert inspect('b07177355j', '0.3.0') is None
    assert inspect('b07hsh278q', '0.2.0') is None


def test_cabinet_annotation_requires_review_beyond_02(tmp_path, monkeypatch):
    pid = 'fixtures/molmospaces/ikeacabinet_1'
    body = Link('body', inertial=Inertial(1), collisions=(CollisionGeom('top', Box((0.37, 1.2, 0.03))),))
    asset = catalog.Asset(AssetIR('cabinet', 'body', (body,)))
    monkeypatch.setattr(catalog.Asset, 'load', lambda path: asset)
    monkeypatch.setattr(catalog, 'resolve', lambda *a, **kw: SimpleNamespace(path=tmp_path))
    sidecar = {
        'tier': 'public',
        'frame': {'up': '+z', 'front': '+x'},
        'frame_check': {'bounds_m': [[-0.185, -0.6, 0], [0.185, 0.6, 0.903]]},
    }
    (tmp_path / '.sidecar.json').write_text(json.dumps({'sidecar': sidecar}))
    row = {'kind': 'fixture', 'digest': 'sha256:' + '1' * 64}
    for version in ('0.1.0', '0.2.0', '0.2.5'):
        package = {'id': pid, 'kind': 'fixture', 'version': version}
        (tmp_path / 'package.json').write_text(json.dumps(package))
        index = {'schema': 1, 'tier': 'public', 'packages': {pid: {version: row}}}
        (item,) = catalog.RoomCatalog.build(index, tmp_path / 'cache').items
        assert item.tags == ['cabinet'] and item.fixed and item.material == 'laminate'
    index['packages'][pid]['0.3.0'] = row
    with pytest.raises(ValueError, match='requires review'):
        catalog.RoomCatalog.build(index, tmp_path / 'cache')


def test_level_desk_annotation_is_limited_to_reviewed_series(tmp_path, monkeypatch):
    body = Link('body', inertial=Inertial(1), collisions=(CollisionGeom('top', Box((0.8, 1.8, 0.05))),))
    asset = SimpleNamespace(ir=AssetIR('desk', 'body', (body,), ()), physics_provenance={})
    monkeypatch.setattr(catalog.Asset, 'load', lambda path: asset)
    sidecar = {
        'tier': 'public',
        'frame': {'up': '+z', 'front': '+x'},
        'frame_check': {'bounds_m': [[-0.414, -0.915, 0.000535], [0.414, 0.906, 0.758063]]},
    }
    for version in ('0.1.0', '0.2.0', '0.2.1', '0.3.0'):
        pkg = {'id': 'objects/simready/desk_a01', 'version': version, 'kind': 'object'}
        (tmp_path / 'package.json').write_text(json.dumps(pkg))
        item = catalog.inspect('desk', tmp_path, sidecar)
        if version == '0.3.0':
            assert item is None
        else:
            assert item.fixed and item.tags == ['desk'] and item.material == 'laminate'


def test_flat_book_remains_a_loose_paper_prop_only_in_reviewed_series(tmp_path, monkeypatch):
    body = Link('body', inertial=Inertial(0.3031), collisions=(CollisionGeom('sole', Box((0.18, 0.18, 0.002))),))
    asset = SimpleNamespace(ir=AssetIR('book', 'body', (body,), ()), physics_provenance={})
    monkeypatch.setattr(catalog.Asset, 'load', lambda path: asset)
    sidecar = {
        'tier': 'public',
        'frame': {'up': '+z', 'front': '+x'},
        'frame_check': {'bounds_m': [[-0.09, -0.09, 0], [0.09, 0.09, 0.014]]},
    }
    for version in ('0.1.0', '0.2.0', '0.2.1', '0.3.0'):
        pkg = {'id': 'objects/simready/decor_book_cooking_a03', 'version': version, 'kind': 'object'}
        (tmp_path / 'package.json').write_text(json.dumps(pkg))
        item = catalog.inspect('book', tmp_path, sidecar)
        if version == '0.3.0':
            assert item is None
        else:
            assert not item.fixed and item.tags == ['book'] and item.material == 'paper'


def test_station_materials_match_room_replay():
    from unienv_sim_assets.ref import Version
    from unienv_sim_collection.scenes._work_surfaces import WORK_SURFACES, reviewed_material

    tags = {'dining_table', 'desk', 'coffee_tables', 'bed', 'base_60', 'drawers_60', 'countertop'}
    assert {k: v for k, v in catalog.ANNOTATIONS.items() if v[1] in tags} == WORK_SURFACES
    for pid, (_, _, material) in WORK_SURFACES.items():
        for version in ('0.1.1', '0.2.1', '0.3.0'):
            expected = material if catalog._reviewed(pid, Version.parse(version)) else None
            assert reviewed_material({'id': pid, 'version': version}) == expected
