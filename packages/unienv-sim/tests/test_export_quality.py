"""Caps, loss receipts and runtime selection on small, deterministic assets."""
from dataclasses import replace
import xml.etree.ElementTree as ET

import numpy as np
import pytest
from PIL import Image

from unienv_sim import ObjectSpec, RobotSpec, SceneSpec
from unienv_sim._quality import PRESETS, simplifier
from unienv_sim.assets import Asset
from unienv_sim.assets._export_quality import (
    QualityPlan, _clean_faces, _convex_at_quality, _feature_locks, _sampled_surface_error,
    simplify_convex, simplify_triangles,
    texture_size, triangle_budgets,
)
from unienv_sim.assets.convert import get_exporter
from unienv_sim.assets.export import export_scene
from unienv_sim.assets.export_cache import export_cached
from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Inertial, Joint, Link, PBRMaterial, Pose, TriangleMesh, VisualGeom
from unienv_sim.world._asset_plan import _assets, _quality_options, _sources


@pytest.fixture
def mesh():
    t = pytest.importorskip('trimesh')
    return t.creation.icosphere(subdivisions=4, radius=.01)


@pytest.fixture
def opt():
    pytest.importorskip('meshoptimizer')
    pytest.importorskip('rtree')
    return simplifier('low', 'lossless')


def inline(mesh):
    return TriangleMesh(tuple(map(tuple, mesh.vertices.tolist())), tuple(map(tuple, mesh.faces.tolist())))


def test_density_minimum_and_shared_budget(mesh):
    small = mesh.copy().apply_scale(.5)
    low = PRESETS['low']
    assert list(triangle_budgets([mesh, small], low)) == [400, 100]
    large = mesh.copy().apply_scale(8)
    assert list(triangle_budgets([large], low)) == [int(large.area * 1e4 * low.triangles_cm2)]
    assert triangle_budgets([mesh], PRESETS['ultra']) == [len(mesh.faces)]


def test_mesh_cap_and_surface_error(mesh, opt):
    size = np.linalg.norm(mesh.extents)
    assert simplify_triangles(mesh, len(mesh.faces), size, .04, opt, visual=True)[0] is mesh
    reduced, error = simplify_triangles(mesh, 500, size, .04, opt, visual=True)
    assert len(reduced.faces) <= 500 and 0 < error <= .04 * size
    # A perfectly round surface cannot be reduced to a tetrahedron at this tolerance.
    retained, error = simplify_triangles(mesh, 4, size, .0001, opt, visual=True)
    assert len(retained.faces) > 4 and 0 <= error <= .0001 * size
    assert np.all(np.einsum('ij,ij->i', reduced.face_normals, reduced.triangles_center) > 0)


def test_convex_corner_error_wins():
    t = pytest.importorskip('trimesh')
    mesh = t.creation.icosphere(subdivisions=1, radius=1)
    same, _, _ = simplify_convex(mesh, 48, .01)
    assert same is mesh
    free, before, error = simplify_convex(mesh, 12, .5)
    assert before == 42 and len(free.vertices) == 12 and free.is_volume and 0 < error <= .5
    constrained, before, error = simplify_convex(mesh, 12, .15)
    assert constrained is mesh and before == 42 and error == 0.
    dense = t.creation.icosphere(subdivisions=2, radius=1)
    fallback, before, error, tier = _convex_at_quality(dense, 'low', 5.)
    assert before == 162 and tier == 'medium' and len(fallback.vertices) == PRESETS[tier].corners
    assert fallback.is_volume and 0 < error <= PRESETS[tier].collision_error * 5.
    # At the sphere's own size there is no candidate that meets both caps.
    exact, _, error, tier = _convex_at_quality(dense, 'low', np.linalg.norm(dense.extents))
    assert exact is dense and error == 0. and tier == 'lossless'


def test_collision_error_caps():
    tiers = [PRESETS[q] for q in ('ultra', 'high', 'medium', 'low')]
    assert [p.collision_error for p in tiers] == [.01, .02, .04, .08]
    assert [p.visual_error for p in tiers] == [.005, .01, .02, .04]
    assert [p.corners for p in tiers] == [64, 48, 24, 12]


def test_cull_collapsed_faces_and_keep_distinct_sides():
    vertices = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.], [.5, 0., 0.]])
    faces = np.array([[0, 1, 2], [0, 1, 3], [1, 2, 0], [0, 2, 1]], dtype=np.uint32)
    np.testing.assert_array_equal(_clean_faces(vertices, faces), faces[[0, 3]])


def test_flip_check_matches_compatible_side_of_thin_wall(opt):
    import trimesh as t

    vertices = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
    gap = .001
    top = t.Trimesh(vertices, [[0, 1, 2]], process=False)
    bottom = t.Trimesh(vertices - (0., 0., gap), [[0, 2, 1]], process=False)
    shell = t.util.concatenate((top, bottom))
    # A slightly inset triangle on the top side is closer to the opposite
    # wall; there is still a nearby correctly oriented source face.
    candidate = t.Trimesh(vertices - (0., 0., gap*.75), [[0, 1, 2]], process=False)
    _, _, hit = t.proximity.closest_point(shell, candidate.triangles_center)
    assert hit.tolist() == [1]
    assert _sampled_surface_error(shell, candidate, np.array([True]), gap) == pytest.approx(gap*.75)
    assert _sampled_surface_error(shell, candidate, np.array([True]), gap*.5) is None
    flipped = t.Trimesh(vertices, [[0, 2, 1]], process=False)
    assert _sampled_surface_error(top, flipped, np.array([True]), gap) is None


def test_crease_locks_match_split_edge_but_not_flat_interior():
    import trimesh as t

    # The first two triangles share a flat diagonal. The third has its own
    # corner indices (as with split normals) but shares a sharp geometric edge.
    vertices = np.array([[0., 0., 0.], [1., 0., 0.], [1., 1., 0.], [0., 1., 0.],
                         [1., 0., 0.], [0., 0., 0.], [0., 0., 1.]])
    mesh = t.Trimesh(vertices, [[0, 1, 2], [0, 2, 3], [4, 5, 6]], process=False)
    # Continuous attributes: explicitly lock the crease. Split UV/normal
    # attributes already give each side separate simplifier vertex IDs.
    ids = np.array([0, 1, 2, 3, 1, 0, 4])
    np.testing.assert_array_equal(_feature_locks(mesh, vertices, ids, 5, 20), [1, 1, 0, 0, 0])
    assert _feature_locks(mesh, vertices, np.arange(7), 7, 20) is None


def test_triangle_target_can_stop_early_and_keep_valid_reduction(opt):
    import trimesh as t

    # A planar square fan. A stand-in simplifier reduces it to two triangles,
    # but can't make the one requested without losing half the square.
    vertices = [[0., 0., 0.], [1., 0., 0.], [1., 1., 0.], [0., 1., 0.], [.5, .5, 0.]]
    mesh = t.Trimesh(vertices, [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]], process=False)

    class Simplifier:
        @staticmethod
        def simplify(dst, faces, points, **kwargs):
            by_xy = {tuple(point[:2]): i for i, point in enumerate(points)}
            a, b, c, d = (by_xy[xy] for xy in ((0., 0.), (1., 0.), (1., 1.), (0., 1.)))
            dst[:9] = [a, b, c, a, c, d, a, a, b]  # plus one harmless collapsed face
            assert kwargs['target_index_count'] == 3
            return 9

    reduced, error = simplify_triangles(mesh, 1, 1., .01, Simplifier(), visual=True)
    assert len(reduced.faces) == 2 and error < 1e-10


def test_mesh_fallback_respects_each_tier_and_reports_it(tmp_path, opt, mesh, monkeypatch):
    import unienv_sim.assets._export_quality as quality

    original = quality.simplify_triangles
    attempts = []

    def reject_low(source, cap, size, fraction, opt, *, visual, crease_degrees):
        attempts.append((cap, fraction))
        if cap == 500:
            return source, 0.
        return original(source, cap, size, fraction, opt, visual=visual, crease_degrees=crease_degrees)

    monkeypatch.setattr(quality, 'simplify_triangles', reject_low)
    asset = Asset(AssetIR('mesh', 'root', (Link('root', visuals=(VisualGeom('shell', inline(mesh)),)),)))
    result = asset.export('gltf', tmp_path/'fallback', visual_quality='low')
    mesh_loss, = [x for x in result.loss.entries if x.feature == 'visual_mesh_quality']
    assert 'requested low; used medium; 5120 → 2000 triangles' in mesh_loss.detail
    assert attempts == [(500, .04), (2000, .02)]

    attempts.clear()
    monkeypatch.setattr(quality, 'simplify_triangles', lambda source, *args, **kwargs: (source, 0.))
    result = asset.export('gltf', tmp_path/'unchanged', visual_quality='low')
    baseline = asset.export('gltf', tmp_path/'lossless')
    assert result.path.read_bytes() == baseline.path.read_bytes()
    assert 'visual_mesh_quality' not in result.loss.features()
    assert [(d.code, d.element) for d in result.diagnostics if d.code == 'EXPORT_QUALITY_FALLBACK'] == [
        ('EXPORT_QUALITY_FALLBACK', 'root/shell[0]'),
    ]
    assert 'used ultra' in result.diagnostics[0].message  # the original is already below ultra's cap



def test_texture_caps():
    assert texture_size((200, 100), 1e-6, PRESETS['low']) == (200, 100)
    assert texture_size((900, 450), 1e-6, PRESETS['low']) == (256, 128)
    assert texture_size((900, 450), 1e-6, PRESETS['ultra']) == (512, 256)
    assert texture_size((2048, 512), (.70)**2, PRESETS['low']) == (1024, 256)
    assert texture_size((900, 450), .2, PRESETS['low']) == (900, 450)


def test_export_normal_map_and_identity(tmp_path, mesh, opt):
    normal = tmp_path/'normal.jpg'
    Image.new('RGB', (896, 448), (128, 128, 255)).save(normal)
    mat = PBRMaterial(name='normal', normal_texture=str(normal))
    ir = AssetIR('scan', 'root', (Link('root', visuals=(VisualGeom('outer', inline(mesh), material=mat),)),))
    asset = Asset(ir)
    before = asset.export('gltf', tmp_path/'default')
    explicit = asset.export('gltf', tmp_path/'explicit', visual_quality='lossless', collision_quality='lossless')
    assert [f.read_bytes() for f in before.files] == [f.read_bytes() for f in explicit.files]
    result = asset.export('gltf', tmp_path/'low', visual_quality='low')
    import trimesh
    from pygltflib import GLTF2

    gltf = GLTF2().load(str(result.path))
    index = gltf.materials[0].normalTexture.index
    assert gltf.images[gltf.textures[index].source].mimeType == 'image/png'
    geom = next(iter(trimesh.load_scene(result.path, process=False).geometry.values()))
    assert geom.visual.material.normalTexture.size == (256, 128)
    assert geom.visual.uv is not None and normal.stat().st_size > 0
    losses = {entry.feature: entry for entry in result.loss.entries if '_quality' in entry.feature}
    assert losses['visual_mesh_quality'].item == 'root/outer[0]'
    assert '5120 →' in losses['visual_mesh_quality'].detail and 'error' in losses['visual_mesh_quality'].detail
    assert 'normal_texture' in losses['texture_quality'].item and '896×448 → 256×128' in losses['texture_quality'].detail
    assert all(x.action == x.category == 'approximated' for x in losses.values())


def test_convex_collision_mass_properties(tmp_path, opt):
    mj = pytest.importorskip('mujoco')
    t = pytest.importorskip('trimesh')
    shape = inline(t.creation.icosphere(subdivisions=2, radius=.03))
    from unienv_sim.assets._kinematics import rotation

    g = CollisionGeom('hull', shape, mesh_approximation='convex_hull')
    for authored in (None, Inertial(.17, (.001, .002, .003), (.00015, .00016, .00017, 1e-6, 0., 0.))):
        ir = AssetIR('object', 'root', (Link('root', authored, collisions=(g, replace(g, name='piece_2', origin=Pose((.09, 0., 0.))))),))
        a = Asset(ir)
        original = a.export('mjcf', tmp_path/'original')
        reduced = a.export('mjcf', tmp_path/'low', collision_quality='low')
        x, y = (mj.MjModel.from_xml_path(str(r.path)) for r in (original, reduced))
        assert x.ngeom == y.ngeom == 2
        assert np.sum(x.mesh_vertnum) > np.sum(y.mesh_vertnum)
        for attr in ('body_mass', 'body_ipos'):
            np.testing.assert_allclose(getattr(x, attr), getattr(y, attr), rtol=5e-6, atol=1e-12)
        def tensor(model):
            axes = rotation(model.body_iquat[1])
            return (axes * model.body_inertia[1]) @ axes.T
        np.testing.assert_allclose(tensor(x), tensor(y), rtol=5e-6, atol=1e-12)
        assert sum(l.feature == 'collision_mesh_quality' and l.action == 'approximated' for l in reduced.loss.entries) == 2


def test_static_triangle_mesh_only(mesh, opt):
    shape = inline(mesh)
    g = CollisionGeom('surface', shape, mesh_approximation='mesh')
    ir = AssetIR('surface', 'root', (Link('root', collisions=(g,)),))
    assert not QualityPlan(ir, None, 'usd', 'lossless', 'low').changed
    loss = QualityPlan(ir, None, 'usd', 'lossless', 'low', static=True).losses[0]
    assert 'triangles' in loss.detail and 'corners' not in loss.detail
    articulated = replace(ir, links=(Link('root'), Link('moving', collisions=(g,))),
                          joints=(Joint('hinge', 'revolute', 'root', 'moving'),))
    assert not QualityPlan(articulated, None, 'usd', 'lossless', 'low', static=True).changed


def test_cache_and_scene_override(tmp_path, opt):
    a = Asset(AssetIR('cube', 'root', (Link('root', visuals=(VisualGeom('box', Box((.1, .1, .1))),)),)))
    exporter = get_exporter('ir-json')
    results = [export_cached(a.ir, exporter, None, False, tmp_path/'cache', visual_quality=v, collision_quality=c)
               for v, c in (('lossless', 'lossless'), ('low', 'lossless'), ('lossless', 'low'), ('low', 'low'))]
    assert len({r.path for r in results}) == 4
    assert len({r.path.read_bytes() for r in results}) == 1
    scene = SceneSpec(.01, objects=(ObjectSpec('a', a), ObjectSpec('b', a, visual_quality='lossless')),
                      robots=(RobotSpec('r', a, collision_quality='high'),), visual_quality='low')
    assert SceneSpec.from_dict(scene.to_dict()).objects[1].visual_quality == 'lossless'
    handles = _assets(_sources(scene, simulate=False), 'reference', 'render', quality=_quality_options(scene))
    assert handles['a'].export_quality['visual_quality'] == 'low' and handles['b'].export_quality == {}
    assert handles['r'].export_quality['collision_quality'] == 'high'
    assert handles['a'] is not handles['b']


def test_scene_export_only_changes_opted_in_object(tmp_path, mesh, opt):
    a = Asset(AssetIR('scan', 'root', (Link('root', visuals=(VisualGeom('shell', inline(mesh)),)),)))
    scene = SceneSpec(.01, objects=(ObjectSpec('keep', a, visual_quality='lossless'), ObjectSpec('reduce', a)))
    output = export_scene(scene, 'ir-json', tmp_path, visual_quality='low')
    entries = [e for e in output.loss.entries if e.feature == 'visual_mesh_quality']
    assert len(entries) == 1 and entries[0].item == 'reduce/root/shell[0]'


def test_native_switch_only_on_actual_reduction(tmp_path, opt, monkeypatch):
    pytest.importorskip('mujoco')
    t = pytest.importorskip('trimesh')
    monkeypatch.setenv('XDG_CACHE_HOME', str(tmp_path/'cache'))
    source = tmp_path/'native.xml'
    t.creation.icosphere(subdivisions=1, radius=.1).apply_scale([1, 1, .1]).export(tmp_path/'hull.stl')
    source.write_text('''<mujoco><asset><mesh name="h" file="hull.stl"/></asset><worldbody><body name="root">
      <inertial mass="1" pos="0 0 0" diaginertia=".01 .01 .01"/>
      <geom name="hull" type="mesh" mesh="h"/></body></worldbody></mujoco>''')
    a = Asset.load({'*': source, 'mujoco': source})
    under = a.handle('mujoco', 'physics', collision_quality='high')
    assert under.file('mjcf') == source and under.native
    changed = a.handle('mujoco', 'physics', collision_quality='low')
    path = changed.file('mjcf')
    assert path != source and path.is_file() and not changed.native
    assert 'collision_mesh_quality' in changed.loss('mjcf').features()
    assert ET.parse(path).find('.//body/inertial').get('mass') == '1'


def test_missing_extra_and_validation(tmp_path, monkeypatch):
    import unienv_sim._quality as quality

    def unavailable():
        raise ImportError('missing')

    monkeypatch.setattr(quality, '_load_simplifier', unavailable)
    a = Asset(AssetIR('test', 'root', (Link('root'),)))
    with pytest.raises(ImportError, match=r'unienv-sim\[export-quality\]'):
        a.export('ir-json', tmp_path, visual_quality='low')
    with pytest.raises(ValueError, match='collision_quality'):
        a.export('ir-json', tmp_path, collision_quality='bogus')
    assert a.export('ir-json', tmp_path).path.is_file()


def test_world_accepts_portable_options(tmp_path, mesh, opt, monkeypatch):
    from unienv_sim import make_world

    monkeypatch.setenv('XDG_CACHE_HOME', str(tmp_path/'cache'))
    asset = Asset(AssetIR('scan', 'root', (Link('root', visuals=(VisualGeom('shell', inline(mesh)),)),)))
    world = make_world(SceneSpec(.01, objects=(ObjectSpec('one', asset),)), physics='reference',
                       render=False, options={'visual_quality': 'low'}, collision_quality='high')
    assert world.scene.visual_quality == 'low'
    assert world.scene.collision_quality == 'high'


def test_authored_uv_seam_and_normals_survive(opt):
    import trimesh as t

    v, f, uv, normals = [], [], [], []
    n = 12
    for island in range(2):
        offset = len(v)
        for x in range(n + 1):
            for y in range(n + 1):
                v.append((x/n + island, y/n, 0.))
                # Two distinct UV charts, and separate authored normals at the seam.
                uv.append((x/n * .4 + island*.6, y/n))
                normals.append((.28 * island, 0., (1 - (.28*island)**2)**.5))
        for x in range(n):
            for y in range(n):
                i = offset + x*(n+1) + y
                f.extend(((i, i+n+1, i+1), (i+1, i+n+1, i+n+2)))
    mesh = t.Trimesh(v, f, vertex_normals=normals, visual=t.visual.TextureVisuals(uv=uv), process=False)
    reduced, _ = simplify_triangles(mesh, 120, np.linalg.norm(mesh.extents), .01, opt, visual=True)
    assert len(reduced.faces) < len(mesh.faces)
    seam = reduced.vertices[:, 0] == 1.
    assert set(np.round(reduced.visual.uv[seam, 0], 4)) == {.4, .6}
    assert set(np.round(reduced.vertex_normals[seam, 0], 4)) == {0., .28}
