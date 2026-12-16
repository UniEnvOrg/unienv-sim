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
from _bulk_usd_wrapper import _check_colliders, _orient_joints, _passive, _repair_artvip_joints, _unique_joint_names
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


def test_bulk_wrapper_masks_physics_scenes_without_editing_source(tmp_path):
    source = tmp_path / 'source' / 'model.usda'
    source.parent.mkdir()
    stage = Usd.Stage.CreateNew(str(source))
    Geom.SetStageMetersPerUnit(stage, 1.)
    root = Geom.Xform.Define(stage, '/Root').GetPrim()
    stage.SetDefaultPrim(root)
    Physics.RigidBodyAPI.Apply(root)
    Physics.CollisionAPI.Apply(Geom.Cube.Define(stage, '/Root/box').GetPrim())
    paths = ('/Outside', '/Root/Settings')
    for path in paths:
        Physics.Scene.Define(stage, path).CreateGravityMagnitudeAttr(9.81)
    stage.GetRootLayer().Save()
    before = source.read_bytes()
    wrapper = tmp_path / 'asset.usda'
    category = dict(material='abs', shell=False, mass_kg_range=[1, 5])
    _, physics = bulk.normalize(source, wrapper, category, thor=False, up='Z', yaw=0.)
    loaded = Usd.Stage.Open(str(wrapper))
    assert not any(p.IsA(Physics.Scene) for p in loaded.Traverse())
    for path in paths:
        assert stage.GetPrimAtPath(path).IsActive()
        assert not loaded.GetPrimAtPath(path).IsActive()
    assert source.read_bytes() == before
    assert ('Source PhysicsScene Outside, Root/Settings deactivated; scene settings come from the host world'
            in physics['collision_basis'])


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
    assert held['reflected_sites'] == dict(local=0, composed=0, bodies=[])
    material.CreateSurfaceOutput().ConnectToSource(output)
    s.GetRootLayer().Save()
    out = tmp_path / 'pass'
    item = bulk.prepare('artvip', [name], out)[name]
    loaded, spec = _roundtrip(out, item['package'])
    assert item['reflected_sites'] == held['reflected_sites']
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

    # A known preset with no preview is portable even after the original
    # MDL asset path has been removed. Do not infer from the material name.
    material.GetSurfaceOutput().GetAttr().ClearConnections()
    mdl.SetSourceAsset(Sdf.AssetPath('./Materials/Light_2900K.mdl'), 'mdl')
    s.GetRootLayer().Save()
    out = tmp_path / 'preset'
    item = bulk.prepare('artvip', [name], out)[name]
    loaded, spec = _roundtrip(out, item['package'])
    assert item['mdl_preview_from'] == {'Root/metal': 'preset:Light_2900K'}
    assert spec.attribution['mdl_preview_from'] == item['mdl_preview_from']
    assert '1 from a UniEnv preset table' in spec.attribution['text']
    shader = UsdShade.Material(loaded.GetPrimAtPath('/Root/metal')).ComputeSurfaceSource()[0]
    assert tuple(shader.GetInput('emissiveColor').Get()) == pytest.approx((1., .66, .38))

    # Only the wrapper deactivates the unused, unsupported material.
    UsdShade.MaterialBindingAPI(box).UnbindAllBindings()
    mdl.SetSourceAsset(Sdf.AssetPath('./steel.mdl'), 'mdl')
    s.GetRootLayer().Save()
    out = tmp_path / 'unused'
    item = bulk.prepare('artvip', [name], out)[name]
    loaded, spec = _roundtrip(out, item['package'])
    assert material.GetPrim().IsActive()
    assert not loaded.GetPrimAtPath('/Root/metal').IsActive()
    over = loaded.GetRootLayer().GetPrimAtPath('/Root/metal')
    assert over.specifier == Sdf.SpecifierOver and not over.active
    assert spec.attribution['deactivated_mdl_materials'] == ['Root/metal']
    assert '1 unbound source MDL materials deactivated (unused by any geometry)' in spec.attribution['text']


@pytest.mark.parametrize('target,purpose', [('/Root', 'preview'), ('/Root/mesh/part', 'full'),
                                            ('/Root/mesh', 'physics')])
def test_unsupported_mdl_bound_by_purpose(tmp_path, target, purpose):
    from pxr import UsdShade
    from _bulk_mdl import block_mdl

    stage = Usd.Stage.CreateInMemory()
    Geom.Xform.Define(stage, '/Root')
    Geom.Mesh.Define(stage, '/Root/mesh')
    Geom.Subset.Define(stage, '/Root/mesh/part')
    material = UsdShade.Material.Define(stage, '/Mat')
    mdl = UsdShade.Shader.Define(stage, '/Mat/Mdl')
    material.CreateSurfaceOutput('mdl').ConnectToSource(mdl.CreateOutput('out', Sdf.ValueTypeNames.Token))
    UsdShade.MaterialBindingAPI.Apply(stage.GetPrimAtPath(target)).Bind(material, materialPurpose=purpose)
    with pytest.raises(ValueError, match='mdl-only: /Mat'):
        block_mdl(stage, tmp_path, {})
    assert material.GetPrim().IsActive()


def test_a2_single_hull_for_closed_near_convex_only(monkeypatch):
    import numpy as np
    import trimesh
    import _bulk_artvip as a2

    called = []
    monkeypatch.setattr(a2, '_pieces', lambda mesh, stats, **kw: called.append(mesh) or [])
    stats = {}
    cylinder = trimesh.creation.cylinder(radius=.02, height=.1)
    hull, = a2._a2_hulls(cylinder, stats)
    assert hull.is_convex and hull.volume == pytest.approx(cylinder.volume)
    elbow = trimesh.creation.extrude_triangulation(
        np.array([[0, 0], [3, 0], [3, 1], [1, 1], [1, 3], [0, 3]], dtype=float),
        np.array([[0, 1, 2], [0, 2, 3], [0, 3, 5], [3, 4, 5]]), height=1.)
    assert elbow.is_volume and elbow.convex_hull.volume > 1.1 * elbow.volume
    a2._a2_hulls(elbow, stats)
    shell = cylinder.copy()
    shell.update_faces(np.arange(len(shell.faces) - 1))
    assert not shell.is_watertight
    a2._a2_hulls(shell, stats)
    assert called == [elbow, shell] and stats['convex_shortcuts'] == 1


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
    modified, n, slabs, baked = replace_colliders(s)
    assert not slabs and not baked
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


def _panel(points, mode='convexHull'):
    stage = Usd.Stage.CreateInMemory()
    Geom.SetStageMetersPerUnit(stage, 1.)
    body = Geom.Xform.Define(stage, '/body')
    Physics.RigidBodyAPI.Apply(body.GetPrim())
    child = Geom.Xform.Define(stage, '/body/child')
    mesh = Geom.Mesh.Define(stage, '/body/child/panel')
    mesh.CreatePointsAttr(points)
    mesh.CreateFaceVertexCountsAttr([len(points)])
    mesh.CreateFaceVertexIndicesAttr(list(range(len(points))))
    Physics.CollisionAPI.Apply(mesh.GetPrim())
    Physics.MeshCollisionAPI.Apply(mesh.GetPrim()).CreateApproximationAttr(mode)
    return stage, body, child, mesh


def test_artvip_convex_slab_is_centred_in_metres():
    import numpy as np
    from _bulk_artvip import replace_colliders
    stage, body, child, mesh = _panel([(0., 0., 0.), (20., 0., 0.), (20., 10., 0.), (0., 10., 0.)])
    Geom.SetStageMetersPerUnit(stage, .01)
    body.AddScaleOp().Set((1., 2., 3.))
    child.AddTranslateOp().Set((0., 2., 0.))
    child.AddRotateXOp().Set(90.)
    disabled, count, slabs, _ = replace_colliders(stage)
    assert disabled == {'/body/child/panel': 'convexHull'} and count == 1
    assert slabs == {'/body/child/panel': 1}
    assert not Physics.CollisionAPI(mesh.GetPrim()).GetCollisionEnabledAttr().Get()
    hull = Geom.Mesh.Get(stage, '/body/UniEnvConvex_0000')
    y = np.asarray(hull.GetPointsAttr().Get())[:, 1] * .02
    assert [min(y), max(y)] == pytest.approx([.039, .041])


def test_artvip_concave_slab_coacd_coverage():
    pytest.importorskip('coacd')
    import numpy as np
    from scipy.spatial import ConvexHull
    from _bulk_artvip import replace_colliders
    stage, _, _, _ = _panel([(0., 0., 0.), (.2, 0., 0.), (.2, .05, 0.),
                              (.05, .05, 0.), (.05, .2, 0.), (0., .2, 0.)], 'sdf')
    _, count, slabs, _ = replace_colliders(stage)
    assert 1 < count <= 32 and slabs == {'/body/child/panel': count}
    # Probe both arms through the thickness and check the missing corner stays empty.
    samples = np.array([(x, y, z) for x in np.arange(.005, .2, .01) for y in np.arange(.005, .2, .01)
                        if min(x, y) < .05 for z in (-.00099, 0., .00099)] + [(.15, .15, 0.)])
    covered = np.zeros(len(samples), dtype=bool)
    for i in range(count):
        mesh = Geom.Mesh.Get(stage, f'/body/UniEnvConvex_{i:04d}')
        planes = ConvexHull(np.asarray(mesh.GetPointsAttr().Get())).equations
        covered |= (samples @ planes[:, :3].T + planes[:, 3] <= 1e-6).all(axis=1)
    assert covered[:-1].all() and not covered[-1]


def test_artvip_reflected_child_is_not_rewritten():
    from _bulk_artvip import reflected_sites, replace_colliders
    stage, _, child, _ = _panel([(0., 0., 0.), (.2, 0., 0.), (.2, .1, 0.), (0., .1, 0.)])
    child.AddScaleOp().Set((-1., 1., 1.))
    transform = child.GetLocalTransformation()
    assert reflected_sites(stage) == dict(local=1, composed=2, bodies=[])
    assert replace_colliders(stage)[1] == 1
    assert child.GetLocalTransformation() == transform


def test_artvip_degenerate_collider_refused():
    from _bulk_artvip import replace_colliders
    stage, _, _, _ = _panel([(0., 0., 0.), (.1, 0., 0.), (.2, 0., 0.)])
    with pytest.raises(ValueError, match='degenerate collider'):
        replace_colliders(stage)


def test_artvip_near_planar_flap_and_thin_solid():
    from _bulk_artvip import replace_colliders
    # Flattened flap exported as separate triangles, one off-plane by 0.2 μm.
    stage, _, _, mesh = _panel([(0., 0., 0.), (.1, 0., 0.), (.1, .2, 2e-7), (0., .2, 0.)])
    mesh.GetFaceVertexCountsAttr().Set([3, 3])
    mesh.GetFaceVertexIndicesAttr().Set([0, 1, 2, 0, 2, 3])
    assert replace_colliders(stage)[2] == {'/body/child/panel': 1}
    # Four noncoplanar points are a genuine 0.8 mm thick convex collider.
    stage, _, _, mesh = _panel([(0., 0., 0.), (.1, 0., 0.), (.1, .2, .0008), (0., .2, 0.)])
    mesh.GetFaceVertexCountsAttr().Set([3] * 4)
    mesh.GetFaceVertexIndicesAttr().Set([0, 1, 2, 0, 2, 3, 0, 3, 1, 1, 3, 2])
    assert replace_colliders(stage) == ({}, 0, {}, {})


def test_artvip_reflected_convex_hull_bakes_points_without_decomposition():
    import numpy as np
    from _bulk_artvip import replace_colliders
    points = [(0., 0., 0.), (.1, 0., 0.), (.1, .2, 0.), (.1, .2, .03)]
    stage, _, child, mesh = _panel(points)
    mesh.GetFaceVertexCountsAttr().Set([3] * 4)
    mesh.GetFaceVertexIndicesAttr().Set([0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3])
    child.AddScaleOp().Set((-1., 1., 1.))
    disabled, count, slabs, baked = replace_colliders(stage)
    assert disabled == {'/body/child/panel': 'convexHull'} and count == 1
    assert not slabs and baked == {'/body/child/panel': True}
    assert not Physics.CollisionAPI(mesh.GetPrim()).GetCollisionEnabledAttr().Get()
    assert np.allclose(mesh.GetPointsAttr().Get(), points)
    hull = Geom.Mesh.Get(stage, '/body/UniEnvConvex_0000')
    assert hull.GetPurposeAttr().Get() == 'guide'
    assert Physics.MeshCollisionAPI(hull.GetPrim()).GetApproximationAttr().Get() == 'convexHull'
    actual = np.asarray(hull.GetPointsAttr().Get())
    expected = np.asarray(points) * [-1., 1., 1.]
    assert actual.shape == expected.shape
    assert np.allclose(sorted(map(tuple, actual)), sorted(map(tuple, expected)))


@pytest.mark.parametrize('scale', [(-1., 1., 1.), (-1., -1., -1.), (1., 1., 1.)])
def test_artvip_compensated_hull_preserves_world_geometry(scale):
    import numpy as np
    from _bulk_artvip import replace_colliders
    points = [(0., 0., 0.), (.25, 0., 0.), (.25, .5, 0.), (.25, .5, .125)]
    stage, body, child, source = _panel(points)
    source.GetFaceVertexCountsAttr().Set([3] * 4)
    source.GetFaceVertexIndicesAttr().Set([0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3])
    body.AddTranslateOp().Set((1., 2., 3.))
    body.AddScaleOp().Set(scale)
    child.AddScaleOp().Set((-1., 1., 1.))  # A3 always generates a replacement here.
    stats = {}
    assert replace_colliders(stage, stats=stats)[1] == 1
    piece = Geom.Mesh.Get(stage, '/body/UniEnvConvex_0000')
    mirrored = np.prod(scale) < 0
    assert stats.get('collider_reflection_compensated', []) == (['body/UniEnvConvex_0000'] if mirrored else [])
    assert len(piece.GetOrderedXformOps()) == int(mirrored)
    cache = Geom.XformCache()
    world = cache.GetLocalToWorldTransform(piece.GetPrim())
    assert world.GetDeterminant3() > 0
    old = cache.GetLocalToWorldTransform(source.GetPrim())
    before = sorted(tuple(old.Transform(Gf.Vec3d(p))) for p in points)
    after = sorted(tuple(world.Transform(Gf.Vec3d(p))) for p in piece.GetPointsAttr().Get())
    np.testing.assert_allclose(after, before, atol=1e-12, rtol=0)


def test_artvip_compensated_source_hull_is_exact_guide_sibling():
    from pxr import UsdShade
    from _bulk_artvip import replace_colliders
    points = [(0., 0., 0.), (.25, 0., 0.), (.25, .5, 0.), (.25, .5, .125)]
    stage, body, _, source = _panel(points)
    body.AddScaleOp().Set((-1., 1., 1.))
    source.AddTranslateOp().Set((.2, .3, .4))
    source.AddScaleOp().Set((2., 3., 4.))
    source.GetFaceVertexCountsAttr().Set([3] * 4)
    source.GetFaceVertexIndicesAttr().Set([0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3])
    material = UsdShade.Material.Define(stage, '/Contact')
    Physics.MaterialAPI.Apply(material.GetPrim())
    UsdShade.MaterialBindingAPI.Apply(source.GetPrim()).Bind(material, materialPurpose='physics')
    transform = source.GetLocalTransformation()
    stats = {}
    assert replace_colliders(stage, stats=stats) == ({'/body/child/panel': 'convexHull'}, 1, {}, {})
    assert stats['compensated_source_colliders'] == ['body/child/panel']
    path, = stats['collider_reflection_compensated']
    copy = Geom.Mesh.Get(stage, '/' + path)
    assert copy.GetPrim().GetParent() == source.GetPrim().GetParent()
    assert source.GetLocalTransformation() == transform and source.GetPurposeAttr().Get() == 'default'
    assert list(map(tuple, source.GetPointsAttr().Get())) == points
    assert not Physics.CollisionAPI(source).GetCollisionEnabledAttr().Get()
    assert copy.GetPurposeAttr().Get() == 'guide' and Physics.CollisionAPI(copy).GetCollisionEnabledAttr().Get()
    assert Physics.MeshCollisionAPI(copy).GetApproximationAttr().Get() == 'convexHull'
    bound, _ = UsdShade.MaterialBindingAPI(copy.GetPrim()).ComputeBoundMaterial('physics')
    assert bound.GetPath() == material.GetPath()
    assert copy.GetFaceVertexCountsAttr().Get() == source.GetFaceVertexCountsAttr().Get()
    assert copy.GetFaceVertexIndicesAttr().Get() == source.GetFaceVertexIndicesAttr().Get()
    cache = Geom.XformCache()
    old = cache.GetLocalToWorldTransform(source.GetPrim())
    new = cache.GetLocalToWorldTransform(copy.GetPrim())
    assert old.GetDeterminant3() < 0 < new.GetDeterminant3()
    for a, b in zip(points, copy.GetPointsAttr().Get(), strict=True):
        assert Gf.Vec3d(a) == -Gf.Vec3d(b)
        assert old.Transform(Gf.Vec3d(a)) == new.Transform(Gf.Vec3d(b))


@pytest.mark.parametrize('meters', [1., .01])
def test_flat_square_shell_has_positive_margin_after_usd_rounding(meters):
    import numpy as np
    from _bulk_usd_wrapper import _thicken_shell
    from _molmospaces_surface_mass import shell_integrals

    square = .3 * np.array([[0., 0., 0.], [1., 0., 0.], [1., 1., 0.], [0., 1., 0.]])
    _, _, tensor = shell_integrals(square[[[0, 1, 2], [2, 3, 0]]])
    mass = .4
    moments = np.linalg.eigvalsh(mass * tensor / meters**2)
    normal = moments[2]
    assert _thicken_shell(moments, mass, meters)
    assert moments[2] == normal
    a, b, c = moments.astype(np.float32)
    assert a + b > c
    assert (a + b - c) * meters**2 == pytest.approx(mass * .002**2 / 6, rel=.005)
    solid = np.array([1., 2., 2.5])
    assert not _thicken_shell(solid, mass, meters)
    np.testing.assert_array_equal(solid, [1., 2., 2.5])


@pytest.mark.parametrize('name,origin', [('Clear_Glass', 'preset:Clear_Glass'), ('OmniPBR', 'omnipbr-inputs'),
                                         ('OmniGlass', 'omnipbr-inputs'), ('OmniGlass', 'omniglass-defaults'),
                                         ('Unknown', None)])
def test_mdl_preview_from_scrubbed_source(tmp_path, name, origin):
    from pxr import UsdShade
    from _bulk_mdl import block_mdl

    folder = tmp_path / 'source'
    folder.mkdir()
    file = folder / 'model.usda'
    stage = Usd.Stage.CreateNew(str(file))
    material = UsdShade.Material.Define(stage, '/Mat')
    UsdShade.MaterialBindingAPI.Apply(Geom.Cube.Define(stage, '/box').GetPrim()).Bind(material)
    mdl = UsdShade.Shader.Define(stage, '/Mat/Mdl')
    mdl.SetSourceAsset(Sdf.AssetPath('./Materials/' + name + '.mdl'), 'mdl')
    mdl.SetSourceAssetSubIdentifier('NotTheFilename', 'mdl')
    if name == 'OmniPBR':
        mdl.CreateInput('diffuse_color_constant', Sdf.ValueTypeNames.Color3f).Set((.8, .5, .3))
        mdl.CreateInput('diffuse_tint', Sdf.ValueTypeNames.Color3f).Set((.5, .5, 1.))
    if name == 'OmniGlass' and origin == 'omnipbr-inputs':
        mdl.CreateInput('glass_color', Sdf.ValueTypeNames.Color3f).Set((.1, .3, .7))
        mdl.CreateInput('glass_ior', Sdf.ValueTypeNames.Float).Set(1.6)
    material.CreateSurfaceOutput('mdl').ConnectToSource(mdl.CreateOutput('out', Sdf.ValueTypeNames.Token))
    stage.GetRootLayer().Save()
    names = {}
    sources.scrub(file, mdl_assets=names)
    wrapper = Usd.Stage.CreateNew(str(tmp_path / 'wrapper.usda'))
    wrapper.GetRootLayer().subLayerPaths = ['./source/model.usda']
    if not origin:
        with pytest.raises(ValueError, match='mdl-only'):
            block_mdl(wrapper, folder, {file.name: names})
        return
    blocked, origins, unused = block_mdl(wrapper, folder, {file.name: names})
    assert not unused
    assert blocked == ['/Mat.outputs:mdl:surface']
    assert origins == {'Mat': origin}
    m = UsdShade.Material(wrapper.GetPrimAtPath('/Mat'))
    assert not m.GetSurfaceOutput('mdl').GetAttr().GetConnections()
    shader = m.ComputeSurfaceSource()[0]
    assert shader.GetPath() == '/Mat/UniEnvPreview'
    assert shader.GetIdAttr().Get() == 'UsdPreviewSurface'
    if name == 'OmniPBR':
        assert tuple(shader.GetInput('diffuseColor').Get()) == pytest.approx((.4, .25, .3))
    else:
        glass = name == 'OmniGlass' and origin == 'omnipbr-inputs'
        assert tuple(shader.GetInput('diffuseColor').Get()) == pytest.approx((.1, .3, .7) if glass else (1., 1., 1.))
        ior = 1.491 if origin == 'omniglass-defaults' else (1.6 if glass else 1.5)
        assert shader.GetInput('ior').Get() == pytest.approx(ior)
        assert shader.GetInput('opacity').Get() == pytest.approx(.1)
        assert shader.GetInput('metallic').Get() == shader.GetInput('roughness').Get() == 0.


def test_omni_texture_rebased_to_wrapper_and_preserves_tint(tmp_path):
    from pxr import UsdShade
    from _bulk_mdl import block_mdl
    folder = tmp_path / 'source'
    folder.mkdir()
    image = folder / 'color.png'
    image.write_bytes(b'not decoded in this test')
    stage = Usd.Stage.CreateNew(str(folder / 'model.usda'))
    mat = UsdShade.Material.Define(stage, '/Mat')
    mdl = UsdShade.Shader.Define(stage, '/Mat/Mdl')
    mat.CreateSurfaceOutput('mdl').ConnectToSource(mdl.CreateOutput('out', Sdf.ValueTypeNames.Token))
    mdl.CreateInput('diffuse_tint', Sdf.ValueTypeNames.Color3f).Set((.1, .4, .2))
    mdl.CreateInput('diffuse_texture', Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath('./color.png'))
    mdl.CreateInput('enable_opacity', Sdf.ValueTypeNames.Bool).Set(True)
    mdl.CreateInput('opacity_constant', Sdf.ValueTypeNames.Float).Set(.3)
    stage.GetRootLayer().Save()
    wrapper = Usd.Stage.CreateNew(str(tmp_path / 'wrapper.usda'))
    wrapper.GetRootLayer().subLayerPaths = ['./source/model.usda']
    block_mdl(wrapper, folder, {'model.usda': {'/Mat/Mdl': 'OmniPBR_Opacity.mdl'}})
    shader = UsdShade.Material(wrapper.GetPrimAtPath('/Mat')).ComputeSurfaceSource()[0]
    tex = shader.GetInput('diffuseColor').GetConnectedSource()[0]
    assert tex.GetInput('file').Get().path == './source/color.png'
    assert tex.GetInput('file').Get().resolvedPath == str(image)
    assert tuple(tex.GetInput('scale').Get()) == pytest.approx((.1, .4, .2, 1.))
    assert shader.GetInput('opacity').Get() == pytest.approx(.3)


def test_unique_joint_names_in_wrapper():
    source = Usd.Stage.CreateInMemory()
    Geom.Xform.Define(source, '/root/base')
    for door in ('doorA', 'doorB'):
        body = Geom.Xform.Define(source, '/root/' + door)
        hinge = Physics.RevoluteJoint.Define(source, body.GetPath().AppendChild('RevoluteJoint'))
        hinge.CreateAxisAttr('Y')
        hinge.CreateLowerLimitAttr(-20.)
        hinge.CreateUpperLimitAttr(90.)
        hinge.CreateBody0Rel().SetTargets(['/root/base'])
        hinge.CreateBody1Rel().SetTargets([body.GetPath()])
        hinge.CreateLocalPos0Attr(Gf.Vec3f(1., 2., 3.))
        hinge.CreateLocalRot1Attr(Gf.Quatf(.5, .5, .5, .5))
        hinge.GetPrim().SetCustomDataByKey('label', door)
        Physics.LimitAPI.Apply(hinge.GetPrim(), 'rotY').CreateHighAttr(60.)
    wrapper = Usd.Stage.CreateInMemory()
    wrapper.GetRootLayer().subLayerPaths = [source.GetRootLayer().identifier]
    wrapper.GetPrimAtPath('/root/doorA/RevoluteJoint').GetAttribute('physics:upperLimit').Set(75.)
    assert _unique_joint_names(wrapper) == {
        'root/doorA/RevoluteJoint': 'doorA_RevoluteJoint',
        'root/doorB/RevoluteJoint': 'doorB_RevoluteJoint',
    }
    for door in ('doorA', 'doorB'):
        parent = f'/root/{door}/'
        assert not wrapper.GetPrimAtPath(parent + 'RevoluteJoint').IsActive()
        prim = wrapper.GetPrimAtPath(parent + door + '_RevoluteJoint')
        hinge = Physics.RevoluteJoint(prim)
        assert hinge and hinge.GetAxisAttr().Get() == 'Y'
        assert hinge.GetLowerLimitAttr().Get() == -20.
        assert hinge.GetUpperLimitAttr().Get() == (75. if door == 'doorA' else 90.)
        assert hinge.GetBody0Rel().GetTargets() == [Sdf.Path('/root/base')]
        assert hinge.GetBody1Rel().GetTargets() == [Sdf.Path('/root/' + door)]
        assert hinge.GetLocalPos0Attr().Get() == Gf.Vec3f(1., 2., 3.)
        assert hinge.GetLocalRot1Attr().Get() == Gf.Quatf(.5, .5, .5, .5)
        assert prim.GetCustomDataByKey('label') == door
        assert prim.HasAPI(Physics.LimitAPI, 'rotY')
        assert Physics.LimitAPI(prim, 'rotY').GetHighAttr().Get() == 60.
    assert not _unique_joint_names(wrapper)


def _two_bodies(gap_mm):
    stage = Usd.Stage.CreateInMemory()
    Geom.SetStageMetersPerUnit(stage, .001)
    base = Geom.Xform.Define(stage, '/base')
    door = Geom.Xform.Define(stage, '/door')
    door.AddTranslateOp().Set((100, 0, 0))
    door.AddRotateZOp().Set(90.)
    for body in (base, door):
        Physics.RigidBodyAPI.Apply(body.GetPrim())
    hinge = Physics.RevoluteJoint.Define(stage, '/hinge')
    hinge.CreateBody0Rel().SetTargets(['/base'])
    hinge.CreateBody1Rel().SetTargets(['/door'])
    hinge.CreateLocalPos0Attr((100 + gap_mm, 0, 0))
    hinge.CreateLocalRot0Attr(Gf.Quatf(Gf.Rotation(Gf.Vec3d.ZAxis(), 91).GetQuat()))
    return stage, hinge, door


def test_artvip_child_frame_from_parent_pivot():
    stage, hinge, door = _two_bodies(3.)
    pose = door.GetLocalTransformation()
    report = _repair_artvip_joints(stage)
    assert report['joint_anchor_corrections'][0].endswith('source mismatch 3 mm / 1°')
    assert door.GetLocalTransformation() == pose
    assert hinge.GetLocalPos1Attr().Get() == pytest.approx((0., -3., 0.))
    rotation = Gf.Rotation(Gf.Quatd(hinge.GetLocalRot1Attr().Get()).GetNormalized())
    assert rotation.GetAngle() == pytest.approx(1., abs=1e-5)
    assert not _repair_artvip_joints(stage)


def test_artvip_reflected_joint_still_repairs_small_residual():
    stage, hinge, door = _two_bodies(3.)
    door.AddScaleOp().Set((-1., 1., 1.))
    hinge.CreateLocalRot1Attr(Gf.Quatf(0, 1, 0, 0))
    pose = door.GetLocalTransformation()
    report = _repair_artvip_joints(stage)
    assert report['joint_anchor_corrections'][0].endswith('source mismatch 3 mm / 1°')
    assert door.GetLocalTransformation() == pose
    assert not _repair_artvip_joints(stage)


def test_artvip_large_gap_refused():
    stage, hinge, _ = _two_bodies(12.)
    with pytest.raises(ValueError, match='joint anchor gap'):
        _repair_artvip_joints(stage)
    hinge.CreateLocalPos0Attr((100, 0, 0))
    hinge.GetLocalRot0Attr().Set(Gf.Quatf(1))
    with pytest.raises(ValueError, match='joint anchor gap'):
        _repair_artvip_joints(stage)


def test_artvip_tree_gets_one_root():
    stage, _, _ = _two_bodies(0.)
    assert _repair_artvip_joints(stage)['articulation_root'] == 'articulation root authored on base'
    assert [p.GetName() for p in stage.Traverse() if p.HasAPI(Physics.ArticulationRootAPI)] == ['base']


def test_artvip_disconnected_roots_refused():
    stage, _, _ = _two_bodies(0.)
    Physics.RigidBodyAPI.Apply(Geom.Xform.Define(stage, '/other').GetPrim())
    with pytest.raises(ValueError, match='expected one root'):
        _repair_artvip_joints(stage)


def test_slab_subnanometre_edges_and_vertex_contact():
    import numpy as np
    from _bulk_artvip import _slab

    points = np.array([[0, 0], [1e-10, 0], [1, 0], [1, 1], [0, 1],
                       [2, 1], [2, 2], [1, 2], [3, 0], [3.0001, 0], [3, .0001]])
    faces = [[0, 1, 4], [1, 2, 3], [1, 3, 4], [3, 5, 6], [3, 6, 7], [8, 9, 10]]
    stats = {}
    parts = _slab(points, faces, np.zeros(3), np.eye(3), np.eye(3), stats)
    assert len(parts) == 2
    assert all(slab.is_volume and convex for slab, convex in parts)
    assert stats['slab_dropped_parts'] == 1
    assert stats['slab_dropped_area_m2'] == pytest.approx(5e-9)


@pytest.mark.parametrize('width, height, fill', [(.1, .1, True), (2., 1., False)])
def test_touching_slab_holes(width, height, fill):
    import numpy as np
    from _bulk_artvip import _slab

    # 10 mm square. The triangular hole touches the bottom edge at (5, 0).
    points = np.array([[0, 0], [5, 0], [10, 0], [10, 10], [0, 10],
                       [5 - width/2, height], [5 + width/2, height]]) * .001
    faces = [[0, 1, 5], [1, 2, 6], [2, 3, 6], [3, 4, 6], [4, 5, 6], [4, 0, 5]]
    stats = {}
    (slab, _), = _slab(points, faces, np.zeros(3), np.eye(3), np.eye(3), stats)
    assert slab.is_volume
    if fill:
        assert stats['slab_filled_holes'] == 1
        assert stats['slab_filled_area_m2'] == pytest.approx(5e-9)
        assert slab.volume == pytest.approx(100e-6 * .002)
    else:
        assert stats['slab_filled_holes'] == 0
        assert stats['slab_notes'] == ['separated touching rings (1 µm)']
        assert 98.9e-6 * .002 < slab.volume < 99e-6 * .002


def test_a2_coacd_cache_report_is_not_attribution(tmp_path, monkeypatch):
    import numpy as np
    import trimesh
    import _bulk_coacd
    pytest.importorskip('coacd')
    monkeypatch.setenv('UNIENV_COACD_CACHE', str(tmp_path / 'cache'))
    # Exercise the real A2 path, including postprocessing and USD authoring.
    calls = []
    cube = trimesh.creation.box()
    monkeypatch.setattr(_bulk_coacd, 'run', lambda v, f, opts: calls.append(opts) or [(cube.vertices, cube.faces)])
    source = tmp_path / 'source' / 'elbow.usda'
    source.parent.mkdir()
    stage = Usd.Stage.CreateNew(str(source))
    Geom.SetStageMetersPerUnit(stage, 1.)
    body = Geom.Xform.Define(stage, '/body').GetPrim()
    stage.SetDefaultPrim(body)
    Physics.RigidBodyAPI.Apply(body)
    panel = Geom.Mesh.Define(stage, '/body/mesh')
    mesh = trimesh.creation.extrude_triangulation(
        np.array([[0, 0], [3, 0], [3, 1], [1, 1], [1, 3], [0, 3]], dtype=float),
        np.array([[0, 1, 2], [0, 2, 3], [0, 3, 5], [3, 4, 5]]), height=1.)
    panel.CreatePointsAttr(mesh.vertices.tolist())
    panel.CreateFaceVertexCountsAttr([3] * len(mesh.faces))
    panel.CreateFaceVertexIndicesAttr(mesh.faces.ravel().tolist())
    Physics.CollisionAPI.Apply(panel.GetPrim())
    stage.GetRootLayer().Save()
    category = tomllib.loads((bulk.HERE / '_bulk_categories.toml').read_text())['artvip']['chair']
    for i in range(2):
        report = {}
        edits, _ = bulk.normalize(source, tmp_path / f'wrapper{i}.usda', category, thor=False, up='Z', yaw=0.,
                                  report=report)
        assert report['coacd_cache_hits'] == i and 'coacd_cache_hits' not in edits
        assert report['convex_shortcuts'] == 0
    assert len(calls) == 1
    assert (tmp_path / 'wrapper0.usda').read_bytes() == (tmp_path / 'wrapper1.usda').read_bytes()


def test_link_budget_simplifies_smallest_first(monkeypatch):
    import _bulk_artvip as av
    trimesh = pytest.importorskip('trimesh')
    stage = Usd.Stage.CreateInMemory()
    Geom.SetStageMetersPerUnit(stage, .01)
    body = Geom.Xform.Define(stage, '/Body')
    Physics.RigidBodyAPI.Apply(body.GetPrim())
    # Use known decompositions instead of timing a large CoACD run. Even
    # a single unmodified collider matters: 8 * 32 is just within budget.
    Physics.CollisionAPI.Apply(Geom.Cube.Define(stage, '/Body/original').GetPrim())
    for i in reversed(range(1, 9)):
        shape = trimesh.creation.icosphere(subdivisions=2, radius=i)
        mesh = Geom.Mesh.Define(stage, f'/Body/p{i}')
        mesh.CreatePointsAttr(shape.vertices.tolist())
        mesh.CreateFaceVertexCountsAttr([3] * len(shape.faces))
        mesh.CreateFaceVertexIndicesAttr(shape.faces.ravel().tolist())
        Physics.CollisionAPI.Apply(mesh.GetPrim())
    monkeypatch.setattr(av, '_a2_hulls', lambda shape, stats: [shape] * 32)
    stats = {}
    _, n, _, _ = av.replace_colliders(stage, stats=stats)
    assert n == 7 * 32 + 1
    assert stats['budget_hulls'] == ['Body/p1']
    assert '20.0 mm' in stats['budget_notes'][0]
    small = Geom.Mesh.Get(stage, f'/Body/UniEnvConvex_{n - 1:04d}')
    assert len(small.GetPointsAttr().Get()) == 48


def test_link_budget_drops_only_tiny_slab_components():
    import _bulk_artvip as av
    stage = Usd.Stage.CreateInMemory()
    Geom.SetStageMetersPerUnit(stage, 1.)
    body = Geom.Xform.Define(stage, '/Body')
    Physics.RigidBodyAPI.Apply(body.GetPrim())
    mesh = Geom.Mesh.Define(stage, '/Body/decal')
    # A larger patch and tiny text on the very same source mesh.
    pts = [(0., 0., 0.), (.05, 0., 0.), (0., .04, 0.)]
    for i in range(20):
        x = .1 + .01 * i
        pts.extend([(x, 0., 0.), (x + .004, 0., 0.), (x, .002, 0.)])
    mesh.CreatePointsAttr(pts)
    mesh.CreateFaceVertexCountsAttr([3] * 21)
    mesh.CreateFaceVertexIndicesAttr(list(range(len(pts))))
    Physics.CollisionAPI.Apply(mesh.GetPrim())
    for i in range(236):
        Physics.CollisionAPI.Apply(Geom.Cube.Define(stage, f'/Body/c{i}').GetPrim())
    stats = {}
    _, n, slabs, _ = av.replace_colliders(stage, stats=stats)
    assert n == 1 and slabs == {'/Body/decal': 1}
    assert '20 planar slab components' in stats['budget_notes'][0]
    assert 'budget_hulls' not in stats


def test_link_budget_cannot_drop_solids():
    from _bulk_artvip import replace_colliders
    stage = Usd.Stage.CreateInMemory()
    body = Geom.Xform.Define(stage, '/Body')
    Physics.RigidBodyAPI.Apply(body.GetPrim())
    for i in range(257):
        Physics.CollisionAPI.Apply(Geom.Cube.Define(stage, f'/Body/c{i}').GetPrim())
    with pytest.raises(ValueError, match='per-link collider budget'):
        replace_colliders(stage)


@pytest.mark.parametrize('retry_ok', [True, False])
def test_artvip_retry_bad_coacd_per_mesh(monkeypatch, retry_ok):
    import _bulk_artvip as av
    from unienv_sim.assets import _intake_coacd
    trimesh = pytest.importorskip('trimesh')
    stage = Usd.Stage.CreateInMemory()
    prim = Geom.Mesh.Define(stage, '/body/panel').GetPrim()
    shape = trimesh.creation.icosphere(subdivisions=2)
    shape.update_faces(range(len(shape.faces) - 1))  # open shell, no shortcut
    cube = trimesh.creation.box()
    solid = (cube.vertices, cube.faces)
    calls = []

    def decompose(vertices, faces, options, stats, *, run):
        calls.append(options['seed'])
        if options['seed'] == 42:
            return [solid, (vertices, faces)]  # bad volume after one good piece
        return [solid] * (2 if retry_ok else 33)

    monkeypatch.setattr(_intake_coacd, 'decompose', decompose)
    stats = {}
    result = av._fit_part(prim, shape, False, stats, True)
    assert calls == [42, 43]
    if retry_ok:
        assert len(result) == 2 and not stats
    else:
        hull, = result
        assert hull.is_volume and len(hull.vertices) <= 48
        assert stats['budget_hulls'] == ['body/panel']
        assert stats['budget_notes'] == ['CoACD failed on body/panel; replaced by a single convex hull']
    with pytest.raises(ValueError, match='Non-solid CoACD piece'):
        av._fit_part(prim, shape, False, {}, False)
    assert calls == [42, 43, 42]


def _anchored_pair(child='door', scale=(2., 3., 1.)):
    stage = Usd.Stage.CreateInMemory()
    stage.SetDefaultPrim(Geom.Xform.Define(stage, '/root').GetPrim())
    base = Geom.Xform.Define(stage, '/root/main')
    base.AddTranslateOp().Set(Gf.Vec3d(2, 0, 1))
    base.AddRotateZOp().Set(90.)
    base.AddScaleOp().Set(Gf.Vec3f(*scale))
    Geom.Cube.Define(stage, '/root/main/shape')
    Physics.RigidBodyAPI.Apply(base.GetPrim())
    Physics.FixedJoint.Define(stage, '/root/anchor').CreateBody1Rel().SetTargets(['/root/main'])
    part = Geom.Xform.Define(stage, '/root/' + child)
    part.AddTranslateOp().Set(Gf.Vec3d(-1, 2, 1))
    Physics.RigidBodyAPI.Apply(part.GetPrim())
    return stage


@pytest.mark.parametrize('reverse', [False, True])
def test_reanchor_oven_world_hinge_before_standing(reverse):
    source = _anchored_pair()
    joint = Physics.RevoluteJoint.Define(source, '/root/hinge')
    joint.CreateAxisAttr('X')
    joint.CreateLowerLimitAttr(0.)
    joint.CreateUpperLimitAttr(80.)
    Physics.DriveAPI.Apply(joint.GetPrim(), 'angular').CreateStiffnessAttr(12.)
    (joint.CreateBody0Rel() if reverse else joint.CreateBody1Rel()).SetTargets(['/root/door'])
    pivot = Gf.Vec3d(-1, 2, 1)
    (joint.CreateLocalPos1Attr() if reverse else joint.CreateLocalPos0Attr()).Set(Gf.Vec3f(pivot))
    stage = Usd.Stage.CreateInMemory()
    stage.GetRootLayer().subLayerPaths = [source.GetRootLayer().identifier]
    Geom.Xform.Get(stage, '/root').AddTranslateOp().Set(Gf.Vec3d(5, 6, 7))
    changes = _orient_joints(stage, False, original=source)
    assert changes['world_anchors'] == 1
    assert changes['joints_swapped'] == int(reverse)
    assert changes['assembly_notes'] == [
        'World revolute joint root/hinge re-anchored to root/main at its authored world frame']
    hinge = Physics.RevoluteJoint.Get(stage, '/root/hinge')
    assert hinge.GetBody0Rel().GetTargets() == [Sdf.Path('/root/main')]
    assert hinge.GetBody1Rel().GetTargets() == [Sdf.Path('/root/door')]
    assert hinge.GetLocalPos1Attr().Get() == Gf.Vec3f(0)
    assert hinge.GetAxisAttr().Get() == 'X'
    assert Physics.DriveAPI(hinge.GetPrim(), 'angular').GetStiffnessAttr().Get() == 12.
    assert (hinge.GetLowerLimitAttr().Get(), hinge.GetUpperLimitAttr().Get()) == ((-80., 0.) if reverse else (0., 80.))
    xf = Geom.XformCache().GetLocalToWorldTransform(source.GetPrimAtPath('/root/main'))
    assert (xf.Transform(Gf.Vec3d(hinge.GetLocalPos0Attr().Get())) - pivot).GetLength() < 1e-9
    local_axis = Gf.Quatd(hinge.GetLocalRot0Attr().Get()).GetNormalized().Transform(Gf.Vec3d.XAxis())
    assert (xf.TransformDir(local_axis).GetNormalized() - Gf.Vec3d.XAxis()).GetLength() < 1e-9


@pytest.mark.parametrize('scale', [(0., 1., 1.), (-1., 1., 1.)])
def test_refuse_invalid_main_frame(scale):
    stage = _anchored_pair(scale=scale)
    Physics.RevoluteJoint.Define(stage, '/root/j').CreateBody1Rel().SetTargets(['/root/door'])
    with pytest.raises(ValueError, match='singular or reflected'):
        _orient_joints(stage, False)


def test_reanchor_fixed_mirror():
    stage = _anchored_pair('mirror')
    joint = Physics.FixedJoint.Define(stage, '/root/mirror_anchor')
    joint.CreateBody1Rel().SetTargets(['/root/mirror'])
    joint.CreateLocalPos0Attr(Gf.Vec3f(-1, 2, 1))
    assert _orient_joints(stage, False)['world_anchors'] == 1
    assert joint.GetBody0Rel().GetTargets() == [Sdf.Path('/root/main')]
    assert joint.GetLocalPos0Attr().Get() == Gf.Vec3f(1, 1, 0)
    assert joint.GetBody1Rel().GetTargets() == [Sdf.Path('/root/mirror')]
    assert joint.GetLocalPos1Attr().Get() == Gf.Vec3f(0)


def test_loose_part_requires_reviewed_role():
    stage = _anchored_pair('E_Teapot_01_93')
    with pytest.raises(ValueError, match='reviewed role'):
        _orient_joints(stage, False)
    changes = _orient_joints(stage, False, artvip_id='water_dispenser')
    assert 'E_Teapot_01_93 (teapot)' in changes['assembly_notes'][0]
    joint = Physics.FixedJoint.Get(stage, '/root/weld_E_Teapot_01_93')
    assert joint.GetLocalPos0Attr().Get() == Gf.Vec3f(1, 1, 0)
    assert joint.GetBody1Rel().GetTargets() == [Sdf.Path('/root/E_Teapot_01_93')]


def test_redundant_world_anchor_in_main_tree_is_deactivated():
    stage = _anchored_pair()
    hinge = Physics.RevoluteJoint.Define(stage, '/root/hinge')
    hinge.CreateBody0Rel().SetTargets(['/root/main'])
    hinge.CreateBody1Rel().SetTargets(['/root/door'])
    Physics.FixedJoint.Define(stage, '/root/second').CreateBody1Rel().SetTargets(['/root/door'])
    changes = _orient_joints(stage, False)
    assert changes['world_anchors'] == 2 and 'assembly_notes' not in changes
    assert not stage.GetPrimAtPath('/root/second').IsActive()
    assert hinge.GetBody0Rel().GetTargets() == [Sdf.Path('/root/main')]


def test_single_anchor_layer_byte_identical():
    source = _anchored_pair()
    hinge = Physics.RevoluteJoint.Define(source, '/root/hinge')
    hinge.CreateBody0Rel().SetTargets(['/root/main'])
    hinge.CreateBody1Rel().SetTargets(['/root/door'])
    old, new = Usd.Stage.CreateInMemory(), Usd.Stage.CreateInMemory()
    for stage in (old, new):
        stage.GetRootLayer().subLayerPaths = [source.GetRootLayer().identifier]
    old.GetPrimAtPath('/root/anchor').SetActive(False)
    assert _orient_joints(new, False) == dict(world_anchors=1, collapsed_datums=0, joints_swapped=0)
    assert old.GetRootLayer().ExportToString() == new.GetRootLayer().ExportToString()


def test_loose_weld_filters_entire_fixed_island_only(tmp_path):
    pytest.importorskip('mujoco')
    from unienv_sim.assets import get_exporter
    from unienv_sim.assets.importers.usd import read_stage

    stage = _anchored_pair('E_Teapot_01_93', scale=(1., 1., 1.))
    Geom.SetStageUpAxis(stage, Geom.Tokens.z)
    Geom.SetStageMetersPerUnit(stage, 1.)
    for part, kind in [('shelf', Physics.FixedJoint), ('door', Physics.RevoluteJoint)]:
        child = Geom.Xform.Define(stage, '/root/' + part)
        Physics.RigidBodyAPI.Apply(child.GetPrim())
        joint = kind.Define(stage, '/root/joint_' + part)
        joint.CreateBody0Rel().SetTargets(['/root/main'])
        joint.CreateBody1Rel().SetTargets([child.GetPath()])
        joint.CreateLocalPos1Attr(Gf.Vec3f(2, 0, 1))
        joint.CreateLocalRot1Attr(Gf.Quatf(Gf.Rotation(Gf.Vec3d.ZAxis(), 90.).GetQuat()))
    for part in ('main', 'shelf', 'door', 'E_Teapot_01_93'):
        cube = Geom.Cube.Define(stage, f'/root/{part}/shape')
        Physics.CollisionAPI.Apply(cube.GetPrim())
    original = Physics.FilteredPairsAPI.Apply(stage.GetPrimAtPath('/root/shelf'))
    original.CreateFilteredPairsRel().SetTargets(['/root/main'])
    edits = _orient_joints(stage, False, artvip_id='water_dispenser')
    assert 'Collisions between welded E_Teapot_01_93' in edits['assembly_notes'][1]
    rel = Physics.FilteredPairsAPI(stage.GetPrimAtPath('/root/E_Teapot_01_93')).GetFilteredPairsRel()
    assert rel.GetTargets() == [Sdf.Path('/root/main'), Sdf.Path('/root/shelf')]
    assert original.GetFilteredPairsRel().GetTargets() == [Sdf.Path('/root/main')]
    exporter = get_exporter('mjcf')
    result = exporter.export(read_stage(stage), tmp_path / 'filtered')
    assert not any(e.feature == 'collision_welded_island' for e in result.loss.entries)
    rel.ClearTargets(True)
    control = exporter.export(read_stage(stage), tmp_path / 'control')
    assert any(e.feature == 'collision_welded_island' and e.item == 'E_Teapot_01_93/shelf'
               for e in control.loss.entries)


@pytest.mark.parametrize('failure,reason', [
    ('time.sleep(60)', 'timeout'),
    ('os.kill(os.getpid(), signal.SIGSEGV)', 'SIGSEGV'),
    ('raise MemoryError', 'out of memory'),
    ('raise OSError(errno.ENOMEM, "fake")', 'out of memory'),
    ('raise MemoryError', None),  # succeed on the smaller input
])
def test_artvip_native_coacd_failure_is_contained(tmp_path, monkeypatch, failure, reason):
    import os
    import _bulk_artvip as av
    import _bulk_coacd
    trimesh = pytest.importorskip('trimesh')
    pytest.importorskip('fast_simplification')
    stage = Usd.Stage.CreateInMemory()
    prim = Geom.Mesh.Define(stage, '/body/panel').GetPrim()
    shape = trimesh.creation.icosphere(subdivisions=6 if reason is None else 2)
    shape.update_faces(range(len(shape.faces) - 1))  # open shell, no shortcut
    size = len(shape.faces)
    # Inject the fake into the disposable interpreter, never the pytest process.
    (tmp_path / 'coacd.py').write_text(f'''\
import errno, os, resource, signal, time
from pathlib import Path

def set_log_level(level): pass
def Mesh(v, f): return v, f

def run_coacd(mesh, **options):
    assert resource.getrlimit(resource.RLIMIT_AS)[1] <= 32 << 30
    with Path(__file__).with_suffix('.log').open('a') as out:
        print(len(mesh[1]), file=out)
    if {reason is not None} or len(mesh[1]) == {size}:
        {failure}
    import numpy as np
    return [(np.array([[0,0,0],[1,0,0],[0,1,0],[0,0,1]]),
             np.array([[0,2,1],[0,1,3],[1,2,3],[2,0,3]]))]
''')
    monkeypatch.setenv('PYTHONPATH', str(tmp_path) + os.pathsep + os.getenv('PYTHONPATH', ''))
    monkeypatch.delenv('UNIENV_COACD_CACHE', raising=False)
    if reason == 'timeout':
        monkeypatch.setattr(_bulk_coacd, 'PART_SECONDS', 2)
    stats = {}
    hull, = av._fit_part(prim, shape, False, stats, True)
    assert hull.is_volume and len(shape.faces) == size
    first, second = map(int, (tmp_path / 'coacd.log').read_text().split())
    assert first == size and 4 <= second <= 20_000 and second < first
    assert stats['budget_notes'][0] == (
        f'CoACD {reason or "out of memory"} on body/panel; retried on a {second}-face decimated copy')
    if reason is None:
        assert len(hull.vertices) == 4 and 'budget_hulls' not in stats and len(stats['budget_notes']) == 1
    else:
        assert 4 < len(hull.vertices) <= 48 and stats['budget_hulls'] == ['body/panel']
        assert stats['budget_notes'][1] == f'CoACD {reason} on body/panel; replaced by a single convex hull'
