"""Offline tests. Optional UNIENV_BULK_{LISTINGS,THOR,ARTVIP} point at original caches."""
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tomllib

import pytest

pytest.importorskip('pxr')
from pxr import Gf, Sdf, Usd, UsdGeom as Geom, UsdPhysics as Physics, UsdUtils

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _bulk_usd_sources as sources
import bulk_usd_intake as bulk
from _bulk_usd_wrapper import _check_colliders, _orient_joints, _passive
sys.path.pop(0)


def test_pins_roundtrip(tmp_path):
    path = tmp_path / '_bulk_pins.json'
    pins = sources.Pins(path, 'rev')
    pins.check('x', b'abc')
    pins.save()
    replay = sources.Pins(path, 'rev')
    assert replay.check('x', b'abc') == sha256(b'abc').hexdigest()
    with pytest.raises(ValueError, match='Pin mismatch'):
        replay.check('x', b'abd')
    with pytest.raises(ValueError, match='revision'):
        sources.Pins(path, 'other')


def test_pin_discovery_requires_exact_range_and_length(monkeypatch):
    def reply(payload, start=512):
        stream = io.BytesIO(payload)
        stream.status = 206
        stream.headers = {'Content-Range': f'bytes {start}-514/{sources.thor.SHARD_SIZE}'}
        monkeypatch.setattr(sources.thor, 'urlopen', lambda request, timeout: stream)

    reply(b'abc')
    assert sources.thor.fetch_member(512, 3, None) == b'abc'
    reply(b'abc', 511)
    with pytest.raises(ValueError, match='range'):
        sources.thor.fetch_member(512, 3, None)
    for data in (b'ab', b'abcd'):
        reply(data)
        with pytest.raises(ValueError, match='size'):
            sources.thor.fetch_member(512, 3, None)
    reply(b'abc')
    with pytest.raises(ValueError, match='SHA-256'):
        sources.thor.fetch_member(512, 3, '0' * 64)


def test_listing_resolution():
    row = dict(path='thor_Desk.tar.zst', shard_id=0, offset=512, size=123)
    index = sources.thor_index([row], {row['path']: {
        'Desk_1_mesh': {'Desk_1_mesh.usda': {}}, 'Desk_2_mesh': {'Desk_2_mesh.usda': {}}, 'Desk_1': {}}})
    assert index == {'desk_1': ('Desk_1', row), 'desk_2': ('Desk_2', row)}
    paths = ['small_furniture/cabinet/cabinet_4/cabinet_4.usdc',
             'small_furniture/cabinet/cabinet_4/resource/material.usd',
             'household_items/stationery/folder/File 5/file.usda']
    art = sources.art_index([dict(rfilename='Articulated_objects/' + p) for p in paths])
    assert set(art) == {'cabinet_4', 'folder_file_5'}
    assert art['folder_file_5'][0][0] == 'folder'
    categories = tomllib.loads((bulk.HERE / '_bulk_categories.toml').read_text())
    assert bulk.thor_family('robothor_desk_lamp_a', categories['molmospaces']) == 'desk_lamp'
    assert bulk.thor_family('toilet_paper_hanger_1', categories['molmospaces']) == 'toilet_paper_hanger'


def test_cached_listings():
    if 'UNIENV_BULK_LISTINGS' not in os.environ:
        pytest.skip('set UNIENV_BULK_LISTINGS to cached listings and *.ids')
    folder = Path(os.environ['UNIENV_BULK_LISTINGS'])
    idx = sources.thor_index(json.loads((folder / 'arrow_table.json').read_text()),
                             json.loads(sources.gzip.decompress((folder / 'mjthor_resources_combined_meta.json.gz').read_bytes())))
    art = sources.art_index(json.loads((folder / 'upstream-files.json').read_text()))
    cats = tomllib.loads((bulk.HERE / '_bulk_categories.toml').read_text())
    thor_ids = (folder / 'molmospaces.ids').read_text().lower().split()
    art_ids = (folder / 'artvip.ids').read_text().lower().split()
    assert len({idx[name][1]['path'] for name in thor_ids}) == 224
    assert {bulk.thor_family(name, cats['molmospaces']) for name in thor_ids} == set(cats['molmospaces'])
    assert len(art_ids) == 405 and all(len(art[name]) == 1 for name in art_ids)
    assert {art[name][0][0] for name in art_ids} == set(cats['artvip'])


@pytest.mark.parametrize('ref', ['../../other.usda', '/tmp/not-local.usd', 'https://invalid/a', 'a.py', '%2e%2e/x.usd'])
def test_reject_external(tmp_path, ref):
    with pytest.raises(ValueError, match='Forbidden'):
        sources.local_path(tmp_path, tmp_path, ref)


def test_script_and_drive_policy(tmp_path):
    root = tmp_path / 'unsafe.usda'
    stage = Usd.Stage.CreateNew(str(root))
    p = stage.DefinePrim('/root', 'Xform')
    p.CreateAttribute('omni:scripting:other', Sdf.ValueTypeNames.String).Set('unexpected')
    stage.GetRootLayer().Save()
    with pytest.raises(ValueError, match='Unexpected scripting'):
        sources.scrub(root)
    s = Usd.Stage.CreateInMemory()
    prim = Physics.RevoluteJoint.Define(s, '/joint').GetPrim()
    drive = Physics.DriveAPI.Apply(prim, 'angular')
    drive.CreateTypeAttr('force')
    drive.CreateTargetVelocityAttr(10.)
    assert _passive(s) == 1
    assert not prim.HasAPI(Physics.DriveAPI, 'angular')
    assert prim.GetAttribute('drive:angular:physics:targetVelocity').Get() is None


def test_collapse_swaps_anchors_and_limits():
    stage = Usd.Stage.CreateInMemory()
    for name, offset in [('datum', 1.), ('base', 3.), ('leaf', 2.)]:
        p = Geom.Xform.Define(stage, '/' + name)
        p.AddTranslateOp().Set(Gf.Vec3d(offset, 0, 0))
        Physics.RigidBodyAPI.Apply(p.GetPrim())
    dummy = stage.GetPrimAtPath('/datum')
    Physics.ArticulationRootAPI.Apply(dummy)
    Physics.MassAPI.Apply(dummy).CreateMassAttr(1e-8)
    weld = Physics.FixedJoint.Define(stage, '/weld')
    weld.CreateBody0Rel().SetTargets(['/base'])
    weld.CreateBody1Rel().SetTargets(['/datum'])
    j = Physics.PrismaticJoint.Define(stage, '/joint')
    j.CreateBody0Rel().SetTargets(['/leaf'])
    j.CreateBody1Rel().SetTargets(['/datum'])
    j.CreateLocalPos1Attr(Gf.Vec3f(1., 0., 0.))
    j.CreateLowerLimitAttr(-3.)
    j.CreateUpperLimitAttr(1.)
    changes = _orient_joints(stage, True)
    assert changes['collapsed_datums'] == changes['joints_swapped'] == 1
    assert j.GetBody0Rel().GetTargets() == [Sdf.Path('/base')]
    assert tuple(j.GetLocalPos0Attr().Get()) == (-1., 0., 0.)
    assert (j.GetLowerLimitAttr().Get(), j.GetUpperLimitAttr().Get()) == (-1., 3.)


def _roundtrip(out, package):
    from unienv_sim.assets import Asset
    from unienv_sim_assets.publish.catalog import Catalog
    from unienv_sim_assets.publish.stage import stage
    from unienv_sim_assets.publish import checks
    from unienv_sim_assets.spec import read_spec
    from unienv_sim.assets.manifest import read_manifest
    catalog = Catalog('public', target=f'dir://{out}/offline')
    version, = stage([package], library=out / 'library', intake=out / 'intake', out=out / 'stage', catalog=catalog)
    tree = version / 'tree'
    spec = read_spec(version / 'package.toml')
    meta = json.loads((tree / 'package.json').read_text())
    checks.notices(spec, tree, meta['licenses'])
    checks.closure(read_manifest(tree), meta['licenses'])
    ir = Asset.load(tree).ir
    assert sum(l.inertial.mass for l in ir.links if l.inertial) == pytest.approx(spec.attribution['physics']['mass_kg'])
    assert all(g.contact.friction == pytest.approx(spec.attribution['physics']['dynamic_friction'])
               for link in ir.links for g in link.collisions)
    return Usd.Stage.Open(str(tree / 'asset.usda')), spec


def _pack(entries):
    zstd = pytest.importorskip('zstandard')
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w') as archive:
        for path, data in entries.items():
            entry = tarfile.TarInfo(path)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    return zstd.ZstdCompressor().compress(buffer.getvalue())


def _mock_thor(monkeypatch, files):
    payload = _pack(files)
    calls = []
    idx = {name.split('/')[0][:-5].lower(): (name.split('/')[0][:-5], dict(path='member', offset=512, size=len(payload)))
           for name in files if name.endswith('.usda')}
    def init(adapter):
        adapter.index, adapter.cache = idx, {}
    def fetch(offset, size, digest):
        calls.append(digest)
        return payload
    monkeypatch.setattr(sources.Thor, '__init__', init)
    monkeypatch.setattr(sources.thor, 'fetch_member', fetch)
    return calls


def test_solid_shared_member_and_second_fetch(tmp_path, monkeypatch):
    raw = b'''#usda 1.0
(
    doc = """converter info
"""
    defaultPrim = "Root"
    metersPerUnit = 1
)
def Xform "Root" (prepend apiSchemas = ["PhysicsRigidBodyAPI"]) {
    def Cube "Box" (prepend apiSchemas = ["PhysicsCollisionAPI"]) {
        double size = 0.1
    }
}
'''
    calls = _mock_thor(monkeypatch, {f'Book_{i}_mesh/Book_{i}_mesh.usda': raw for i in [1, 2]})
    names = ['book_1', 'book_2']
    pins = tmp_path / 'pins.json'
    report = bulk.prepare('molmospaces', names, tmp_path, pins)
    assert calls == [None]
    stage, spec = _roundtrip(tmp_path, report['book_1']['package'])
    assert spec.attribution['physics']['mass_kg'] == pytest.approx(.8)
    assert Geom.GetStageUpAxis(stage) == 'Z'
    bulk.prepare('molmospaces', names, tmp_path / 'replay', pins)
    assert calls[1] == json.loads(pins.read_text())['files']['member']['sha256']


@pytest.mark.parametrize('collection', ['molmospaces', 'artvip'])
def test_original_caches(collection, tmp_path, monkeypatch):
    thor = collection == 'molmospaces'
    env = 'UNIENV_BULK_THOR' if thor else 'UNIENV_BULK_ARTVIP'
    if env not in os.environ:
        pytest.skip('set ' + env + ' to original source cache')
    cache = Path(os.environ[env])
    if thor:
        name = 'fridge_26'
        _mock_thor(monkeypatch, {p.relative_to(cache).as_posix(): p.read_bytes()
                                 for p in (cache / 'Fridge_26_mesh').rglob('*') if p.is_file()})
    else:
        pytest.importorskip('coacd')
        name = 'cabinet_4'
        def fetch(url):
            if url == sources.ART_LIST:
                return json.dumps(dict(siblings=json.loads((cache / 'upstream-files.json').read_text()))).encode()
            assert not url.endswith('.py')
            return (cache / url.removeprefix(sources.art.UPSTREAM + '/')).read_bytes()
        monkeypatch.setattr(sources, 'download', fetch)
    review = dict(annotation='Reviewed cabinet or fridge', reviewed='2026-12-14')
    item = bulk.prepare(collection, [name], tmp_path, reviews={name: review})[name]
    stage, spec = _roundtrip(tmp_path, item['package'])
    replay = tmp_path / 'second'
    bulk.prepare(collection, [name], replay, reviews={name: review})
    for tree in ('library', 'intake'):
        for file in (replay / tree / item['package']).rglob('*'):
            if file.is_file():
                assert file.read_bytes() == (tmp_path / file.relative_to(replay)).read_bytes(), file.name
    assert spec.metadata['language_provenance']['source'] == 'visual-review'
    assert not stage.GetCompositionErrors()
    _, _, missing = UsdUtils.ComputeAllDependencies(Sdf.AssetPath(stage.GetRootLayer().realPath))
    assert not missing
    assert all(not p.GetProperty('omni:scripting:scripts') for p in stage.Traverse())
    assert spec.attribution['drives_removed'] == (0 if thor else 4)
    assert spec.attribution['collapsed_datums'] == int(thor)
    assert spec.attribution['joints_swapped'] == (4 if thor else 0)
    assert sum(p.IsA(Physics.Joint) for p in stage.Traverse()) == 4
    if not thor:
        assert spec.attribution['scripts_removed'] == ['./resource/cabinet_control.py']
        from unienv_sim_assets.publish import checks
        checks.privacy(Path(stage.GetRootLayer().realPath).parent, ['package.json'])
        assert spec.attribution['disabled_colliders']
        for path in spec.attribution['disabled_colliders']:
            prim = stage.GetPrimAtPath('/' + path)
            assert not Physics.CollisionAPI(prim).GetCollisionEnabledAttr().Get()
        assert spec.attribution['original_sha256'] == sources.art.ASSETS[name]['files']['cabinet_4.usd']


def test_nested_child_does_not_supply_parent_collider():
    s = Usd.Stage.CreateInMemory()
    Physics.RigidBodyAPI.Apply(s.DefinePrim('/root', 'Xform'))
    child = Geom.Cube.Define(s, '/root/child').GetPrim()
    Physics.RigidBodyAPI.Apply(child)
    Physics.CollisionAPI.Apply(child)
    with pytest.raises(ValueError, match='no-collider: /root$'):
        _check_colliders(s)


def test_mdl_needs_preview(tmp_path):
    src = tmp_path / 'model.usda'
    (tmp_path / 'local.mdl').write_text('mdl 1.0;')
    stage = Usd.Stage.CreateNew(str(src))
    shader = stage.DefinePrim('/A', 'Shader')
    shader.CreateAttribute('info:mdl:sourceAsset', Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath('./local.mdl'))
    stage.GetRootLayer().Save()
    with pytest.raises(ValueError, match='mdl-only'):
        sources.closure(src)
    stage.DefinePrim('/B', 'Shader').CreateAttribute('info:id', Sdf.ValueTypeNames.Token).Set('UsdPreviewSurface')
    stage.GetRootLayer().Save()
    sources.closure(src)


def test_bulk_wrapper_filters_only_overlapping_siblings(tmp_path):
    from unienv_sim.assets import Asset
    source = tmp_path / 'source' / 'model.usda'
    source.parent.mkdir()
    stage = Usd.Stage.CreateNew(str(source))
    Geom.SetStageMetersPerUnit(stage, 1.)
    stage.SetDefaultPrim(Geom.Xform.Define(stage, '/Root').GetPrim())
    for name in ('base', 'left', 'right'):
        body = Geom.Xform.Define(stage, '/Root/' + name).GetPrim()
        Physics.RigidBodyAPI.Apply(body)
        Physics.CollisionAPI.Apply(Geom.Cube.Define(stage, f'/Root/{name}/box').GetPrim())
        if name == 'base':
            Physics.ArticulationRootAPI.Apply(body)
        else:
            joint = Physics.RevoluteJoint.Define(stage, f'/Root/{name}_hinge')
            joint.CreateBody0Rel().SetTargets(['/Root/base'])
            joint.CreateBody1Rel().SetTargets([body.GetPath()])
    stage.GetRootLayer().Save()
    wrapper = tmp_path / 'asset.usda'
    category = dict(material='abs', shell=False, mass_kg_range=[1, 5])
    _, physics = bulk.normalize(source, wrapper, category, thor=False, up='Z', yaw=0.)
    assert "[('left', 'right')]" in physics['collision_filter_basis']
    before = set(Asset.load(source).intrinsic_ir.collision_filter.exclude_pairs)
    after = set(Asset.load(wrapper).intrinsic_ir.collision_filter.exclude_pairs)
    assert after - before == {('left', 'right')}
    assert before <= after
    assert not stage.GetPrimAtPath('/Root/left').HasAPI(Physics.FilteredPairsAPI)


def test_bulk_origin_uses_visual_xy_and_lowest_enabled_collider(tmp_path):
    source = tmp_path / 'source' / 'model.usda'
    source.parent.mkdir()
    stage = Usd.Stage.CreateNew(str(source))
    Geom.SetStageMetersPerUnit(stage, .01)
    root = Geom.Xform.Define(stage, '/Root').GetPrim()
    stage.SetDefaultPrim(root)
    Physics.RigidBodyAPI.Apply(root)
    for name, x, z in [('visual', 3., 4.), ('guide', 5., 3.), ('disabled', -3., -7.)]:
        cube = Geom.Cube.Define(stage, f'/Root/{name}')
        cube.CreateSizeAttr(2.)
        cube.AddTranslateOp().Set(Gf.Vec3d(x, 2., z))
        if name != 'visual':
            cube.CreatePurposeAttr('guide')
            Physics.CollisionAPI.Apply(cube.GetPrim()).CreateCollisionEnabledAttr(name != 'disabled')
    stage.GetRootLayer().Save()
    wrapper = tmp_path / 'asset.usda'
    category = dict(material='abs', shell=False, mass_kg_range=[.001, 5])
    bulk.normalize(source, wrapper, category, thor=False, up='Z', yaw=0.)
    loaded = Usd.Stage.Open(str(wrapper))
    shift = loaded.GetDefaultPrim().GetAttribute('xformOp:translate:uniEnvBase').Get()
    assert tuple(shift) == pytest.approx((-3., -2., -2.))


def test_artvip_mdl_requires_fallback_on_same_material(tmp_path, monkeypatch):
    from pxr import UsdShade
    src = tmp_path / 'materials.usda'
    s = Usd.Stage.CreateNew(str(src))
    s.SetDefaultPrim(Geom.Xform.Define(s, '/Root').GetPrim())
    box = Geom.Cube.Define(s, '/Root/box').GetPrim()
    Physics.RigidBodyAPI.Apply(box)
    Physics.CollisionAPI.Apply(box)
    material = UsdShade.Material.Define(s, '/Root/metal')
    mdl = UsdShade.Shader.Define(s, '/Root/metal/mdl')
    mdl.SetSourceAsset(Sdf.AssetPath('./steel.mdl'), 'mdl')
    material.CreateSurfaceOutput('mdl').ConnectToSource(mdl.CreateOutput('out', Sdf.ValueTypeNames.Token))
    UsdShade.MaterialBindingAPI.Apply(box).Bind(material)
    preview = UsdShade.Shader.Define(s, '/Root/metal/preview')
    preview.CreateIdAttr('UsdPreviewSurface')
    output = preview.CreateOutput('surface', Sdf.ValueTypeNames.Token)
    UsdShade.Material.Define(s, '/Root/other').CreateSurfaceOutput().ConnectToSource(output)
    key = 'Articulated_objects/a/chair/chair_1/asset.usda'

    def fetch(url):
        if url == sources.ART_LIST:
            return json.dumps({'siblings': [{'rfilename': key}]}).encode()
        assert url == sources.art.UPSTREAM + '/' + key  # no MDL download
        return src.read_bytes()

    monkeypatch.setattr(sources, 'download', fetch)
    s.GetRootLayer().Save()
    name = 'chair_1'
    held = bulk.prepare('artvip', [name], tmp_path / 'held')[name]
    assert 'mdl-only: /Root/metal' in held['hold']
    material.CreateSurfaceOutput().ConnectToSource(output)
    s.GetRootLayer().Save()
    out = tmp_path / 'pass'
    item = bulk.prepare('artvip', [name], out)[name]
    loaded, spec = _roundtrip(out, item['package'])
    attr = spec.attribution
    assert attr['blocked_mdl_outputs'] == ['Root/metal.outputs:mdl:surface']
    assert attr['mdl_paths_removed'] == ['./steel.mdl']
    assert attr['original_layer_sha256'] == [sha256(src.read_bytes()).hexdigest()]
    assert attr['modified'] == ['asset.usda', 'source/asset.usda']
    assert not any(k.endswith('.mdl') for k in spec.files)
    m = UsdShade.Material(loaded.GetPrimAtPath('/Root/metal'))
    assert not m.GetSurfaceOutput('mdl').GetAttr().GetConnections()
    assert m.ComputeSurfaceSource()[0].GetIdAttr().Get() == 'UsdPreviewSurface'
    assert len(material.GetSurfaceOutput('mdl').GetAttr().GetConnections()) == 1


def test_artvip_nested_dynamic_collider_only():
    pytest.importorskip('coacd')
    import numpy as np
    import trimesh
    from pxr import UsdShade
    from _bulk_artvip import replace_colliders
    from _bulk_usd_wrapper import _contact, material_class
    s = Usd.Stage.CreateInMemory()
    root = Geom.Xform.Define(s, '/Root')
    s.SetDefaultPrim(root.GetPrim())
    link = Geom.Xform.Define(s, '/Root/body')
    Physics.RigidBodyAPI.Apply(link.GetPrim())
    link.AddTranslateOp().Set((20., 10., 0.))
    Geom.Xform.Define(s, '/Root/body/sub').AddTranslateOp().Set((3., -2., 1.))
    cube = trimesh.creation.box()
    for path, mode in [('/Root/body/sub/visible', 'sdf'), ('/Root/static', 'sdf'),
                       ('/Root/body/old', 'convexHull'), ('/Root/body/disabled', 'none')]:
        m = Geom.Mesh.Define(s, path)
        m.CreatePointsAttr(cube.vertices.tolist())
        m.CreateFaceVertexCountsAttr([3] * len(cube.faces))
        m.CreateFaceVertexIndicesAttr(cube.faces.ravel().tolist())
        Physics.CollisionAPI.Apply(m.GetPrim()).CreateCollisionEnabledAttr(not path.endswith('disabled'))
        Physics.MeshCollisionAPI.Apply(m.GetPrim()).CreateApproximationAttr(mode)
    modified, n = replace_colliders(s)
    _contact(s, material_class('abs'))
    assert modified == {'/Root/body/sub/visible': 'sdf'} and n == 1
    p = s.GetPrimAtPath('/Root/body/UniEnvConvex_0000')
    assert Geom.Imageable(p).ComputePurpose() == 'guide'
    assert Physics.MeshCollisionAPI(p).GetApproximationAttr().Get() == 'convexHull'
    assert UsdShade.MaterialBindingAPI(p).ComputeBoundMaterial('physics')[0]
    vertices = np.asarray(Geom.Mesh(p).GetPointsAttr().Get())
    assert vertices.mean(0) == pytest.approx([3., -2., 1.], abs=1e-4)
    visual = s.GetPrimAtPath('/Root/body/sub/visible')
    assert not Physics.CollisionAPI(visual).GetCollisionEnabledAttr().Get()
    assert Geom.Imageable(visual).ComputeVisibility() != 'invisible'
    assert np.allclose(Geom.Mesh(visual).GetPointsAttr().Get(), cube.vertices)
    assert Physics.CollisionAPI(s.GetPrimAtPath('/Root/static')).GetCollisionEnabledAttr().Get()
    Physics.CollisionAPI(visual).CreateCollisionEnabledAttr(True)
    Geom.Mesh(visual).GetPointsAttr().Set((cube.vertices * [1, 0, 1]).tolist())
    with pytest.raises(ValueError, match='planar-collider'):
        replace_colliders(s)
