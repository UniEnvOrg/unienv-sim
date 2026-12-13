from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Asset, MeshImport, ObjectSpec, SceneSpec, make_world
from unienv_sim.assets import AssetError, AssetIR, Box, get_importer, validate_ir


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path, monkeypatch):
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))


@pytest.mark.parametrize('kind', ('obj', 'stl', 'ply', 'off', 'dae'))
def test_closed_volume_in_si_and_asset_serialization(tmp_path, kind):
    t = pytest.importorskip('trimesh')
    if kind == 'dae':
        pytest.importorskip('collada')
    shape = t.creation.box(extents=(2, 4, 6), transform=t.transformations.translation_matrix((3, 4, 5)))
    path = tmp_path / f'object.{kind}'
    shape.export(path)
    options = MeshImport(up='y', unit=.01, density=1000., collision='primitive_fit')
    loaded = Asset.load(path, mesh=options)
    link, = loaded.ir.links
    assert link.inertial.mass == pytest.approx(.048)
    assert link.inertial.com == pytest.approx((.03, -.05, .04))
    assert link.inertial.inertia == pytest.approx((.048 * (.06**2 + .04**2) / 12,
                                                  .048 * (.02**2 + .04**2) / 12,
                                                  .048 * (.02**2 + .06**2) / 12, 0, 0, 0), abs=1e-10)
    assert link.collisions[0].geometry.size == pytest.approx((.02, .06, .04))
    assert not validate_ir(loaded.ir)
    assert loaded.ir == AssetIR.from_dict(loaded.ir.to_dict())
    scene = SceneSpec(.01, objects=[ObjectSpec('geometry', loaded)])
    result = SceneSpec.from_dict(scene.to_dict()).objects[0].asset
    assert result.mesh_options == options and result.ir == loaded.ir
    report = loaded.export('ir-json', tmp_path / 'out')
    assert 'derived_collision' in report.loss.features()
    assert any(e.feature == 'derived_inertia' and e.action == 'approximated' for e in report.loss.entries)
    assert Asset.load(path, mesh=MeshImport(mass=2.)).ir.links[0].inertial.mass == 2.


def test_boundary_triangles_colors_and_splat_refusal(tmp_path):
    t = pytest.importorskip('trimesh')
    mesh = t.creation.box()
    mesh.update_faces(np.arange(len(mesh.faces) - 1))
    mesh.visual.vertex_colors = np.repeat([[13, 78, 203, 255]], len(mesh.vertices), axis=0)
    p = tmp_path / 'surface.ply'
    mesh.export(p)
    asset = Asset.load(p, mesh=MeshImport(collision='none', mass=.1))
    assert any(d.code == 'MESH_INERTIA_CONVEX_HULL' for d in asset.diagnostics)
    link, = asset.ir.links
    assert link.inertial.mass == .1 and not link.collisions
    out = asset.export('gltf', tmp_path / 'out', role='render')
    exported = next(iter(t.load_scene(out.path, process=False).geometry.values()))
    assert np.array_equal(exported.visual.vertex_colors[0], [13, 78, 203, 255])
    p.write_text('ply\nformat ascii 1.0\nelement vertex 0\nproperty float f_dc_0\nproperty float opacity\n'
                 'property float scale_0\nproperty float rot_0\nend_header\n')
    with pytest.raises(AssetError, match='MESH_PLY_SPLAT.*\\n?.*SplatSpec'):
        Asset.load(p)


def _replace_obj_loader(t, monkeypatch):
    def replaced(*args, **kwargs):
        pytest.fail('must not use the replacement OBJ loader')

    monkeypatch.setattr(t.exchange.obj, 'load_obj', replaced)
    monkeypatch.setitem(t.exchange.load.mesh_loaders, 'obj', replaced)


def test_replaced_obj_loader_without_original_codec(tmp_path, monkeypatch):
    t = pytest.importorskip('trimesh')
    path = tmp_path / 'box.obj'
    t.creation.box().export(path)
    _replace_obj_loader(t, monkeypatch)
    monkeypatch.delattr(t.exchange.obj, '_obj_loaders', raising=False)
    with pytest.raises(AssetError, match='OBJ material names would be lost'):
        Asset.load(path)


@pytest.mark.parametrize('replaced', [False, True])
def test_obj_groups_mtl_and_cache_invalidation(tmp_path, monkeypatch, replaced):
    t = pytest.importorskip('trimesh')
    from PIL import Image
    from unienv_sim.assets.importers.mesh import MeshImporter

    if replaced:
        _replace_obj_loader(t, monkeypatch)
    p = tmp_path / 'part.obj'
    p.write_text('mtllib part.mtl\nv 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\nvt 0 0\nvt 1 0\nvt 0 1\n'
                 'o top\nusemtl upper\nf 1/1 3/3 2/2\nf 1/1 2/2 4/3\n'
                 'g bottom\nusemtl lower\nf 2/1 3/2 4/3\nf 3/1 1/2 4/3\n')
    mtl = tmp_path / 'part.mtl'
    mtl.write_text('newmtl upper\nKd 0.123 0.456 0.789\nNs 6\nmap_Kd base.png\n'
                   'newmtl lower\nPm 0.8\nPr 0.3\nmap_Pr rough.png\nmap_Pm metal.png\n')
    for name in ('base', 'rough', 'metal'):
        Image.new('RGB', (2, 2), (64, 60, 32)).save(tmp_path / (name + '.png'))
    first = Asset.load(p)
    by_mat = {v.material.name: v.material for v in first.ir.links[0].visuals}
    assert set(by_mat) == {'upper', 'lower'}
    assert by_mat['upper'].base_color == (.123, .456, .789, 1.) and by_mat['upper'].roughness == .5
    assert by_mat['upper'].source.line == 1 and Path(by_mat['upper'].source.file) == mtl
    assert by_mat['lower'].roughness == .3 and by_mat['lower'].metallic == .8
    assert by_mat['lower'].metallic_texture == str(tmp_path / 'metal.png')
    with monkeypatch.context() as patch:
        def fail(*_a, **_kw):
            pytest.fail('unchanged import should hit the derived mesh cache')
        patch.setattr(MeshImporter, '_build', fail)
        assert Asset.load(p).ir == first.ir
    Image.new('RGB', (2, 2), (64, 60, 33)).save(tmp_path / 'base.png')
    assert Asset.load(p).ir.links[0].visuals[0].geometry.path != first.ir.links[0].visuals[0].geometry.path


def test_static_mesh_cannot_be_dynamic(tmp_path):
    t = pytest.importorskip('trimesh')
    p = tmp_path / 'part.obj'
    t.creation.box().export(p)
    loaded = Asset.load(p, mesh=MeshImport(collision='mesh'))
    assert loaded.ir.links[0].collisions[0].mesh_approximation == 'mesh'
    with pytest.raises(ValueError, match='must be fixed'):
        make_world(SceneSpec(.01, objects=[ObjectSpec('free', loaded)]), physics='reference').freeze_scene()
    world = make_world(SceneSpec(.01, objects=[ObjectSpec('fixed', loaded, fixed=True)]), physics='reference')
    world.freeze_scene()
    world.close()


def test_convex_decomposition_is_cached(tmp_path, monkeypatch):
    t = pytest.importorskip('trimesh')
    coacd = pytest.importorskip('coacd')
    p = tmp_path / 'box.off'
    t.creation.box().export(p)
    calls = []

    def decompose(mesh, *, seed):
        calls.append(seed)
        return [(mesh.vertices, mesh.indices)]

    monkeypatch.setattr(coacd, 'run_coacd', decompose)
    options = MeshImport(collision='convex_decomposition')
    first = Asset.load(p, mesh=options)
    assert first.ir.links[0].collisions[0].mesh_approximation == 'convex_hull'
    assert Asset.load(p, mesh=options).ir == first.ir and calls == [0]


def test_bad_options_and_bad_file(tmp_path):
    with pytest.raises(ValueError, match='density or mass'):
        MeshImport(density=50, mass=1)
    p = tmp_path / 'bad.stl'
    p.write_text('broken')
    with pytest.raises(AssetError, match='MESH_(READ|NO_TRIANGLES)'):
        get_importer('stl').load(p)
    with pytest.raises(AssetError, match='Blender'):
        get_importer('fbx').load(tmp_path / 'closed.fbx')


def test_decoded_mesh_memo_evicts_by_bytes_in_lru_order():
    trimesh = pytest.importorskip("trimesh")
    from unienv_sim.assets.exporters._mesh import MeshMemo, _mesh_bytes

    small = trimesh.creation.box()
    large = trimesh.creation.icosphere(subdivisions=2)
    memo = MeshMemo(max_bytes=2 * _mesh_bytes(small))
    for key in ("first", "second"):
        assert memo.put(key, [small])
    assert memo.get("first") == [small]
    assert memo.put("third", [small])
    assert memo.get("second") is None
    assert not memo.put("large", [large]) and memo.get("large") is None
    assert memo.get("first") == memo.get("third") == [small]
