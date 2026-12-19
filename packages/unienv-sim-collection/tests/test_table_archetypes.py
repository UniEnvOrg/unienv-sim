"""Detailed table geometry and support invariants; no catalogue downloads."""

from contextlib import closing
from hashlib import sha256
import json

import numpy as np
import pytest
from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Link, PBRMaterial, Sphere, TriangleMesh
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.state import fields as f
from unienv_sim_collection.scenes import TableRecipe, sample_table_recipe, table
from unienv_sim_collection.scenes.table import _table_spec

_ARCHETYPES = ('office_desk', 'dining', 'kitchen_island', 'workbench', 'lab_bench', 'coffee', 'folding')
_LOCAL = dict(top_material=PBRMaterial('oak'), frame_material=PBRMaterial('steel'))


def test_legacy_digests():
    spec = _table_spec('table', TableRecipe(tuned_contact=False), Pose())
    scene = json.dumps(SceneSpec(.01, objects=[spec]).to_dict(), sort_keys=True, separators=(',', ':'))
    assert spec.asset.ir.content_hash() == '66250ad2af525cbc435749f65352a3ee4466c630944a40f3cc31dc8f3b883d19'
    assert sha256(scene.encode()).hexdigest() == 'a492bbf06ffed2158b9546f16361692a367b1b270dbbcea2eeb2c42816b516b9'


@pytest.mark.parametrize('finish, mu', [(None, .30), ('oak', .30), ('melamine', .30), ('linoleum', .30),
                                        ('stainless', .30), ('quartz', .40), ('granite', .40)])
def test_table_contact(finish, mu):
    recipe = TableRecipe(archetype='lab_bench', finish=finish, **_LOCAL) if finish else TableRecipe()
    link, = _table_spec('table', recipe, Pose()).asset.ir.links
    for geom in link.collisions:
        contact = geom.contact
        assert contact.friction == (mu if geom.name == 'top' else .30)
        assert contact.restitution is None
        assert contact.backends == {'mujoco': {'solref': (.004, 1.), 'solimp': (.95, .99, .001, .5, 2.)}}


@pytest.mark.parametrize('kind', _ARCHETYPES)
def test_mesh_and_sampler(kind):
    def sample(seed):
        return sample_table_recipe(np.random.default_rng(seed), archetype=kind, **_LOCAL)

    recipe = sample(2026)
    assert recipe == sample(2026) and recipe.uv_offset != sample(0).uv_offset
    w, d, h = recipe.size
    assert .34 <= h <= .48 if kind == 'coffee' else .70 <= h <= 1.
    ir = _table_spec('table', recipe, Pose()).asset.ir
    assert ir.content_hash() == _table_spec('table', sample(2026), Pose()).asset.ir.content_hash()
    link, = ir.links
    assert all(isinstance(g.geometry, Box) for g in link.collisions)
    top = link.collisions[0]
    assert top.name == 'top' and top.geometry.size == (w, d, recipe.top)
    assert top.origin.position == (0, 0, h - recipe.top / 2)
    assert all(isinstance(g.geometry, TriangleMesh) for g in link.visuals)
    assert sum(len(g.geometry.faces) for g in link.visuals) <= 20_000
    for g in link.visuals:
        uv = np.asarray(g.geometry.texcoords)
        assert 0 <= uv.min() <= uv.max() <= 1
        tri = np.asarray(g.geometry.vertices)[np.asarray(g.geometry.faces)]
        normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        assert np.all((normal * np.array(g.geometry.normals)[:, 0]).sum(axis=1) > 0)
    points = np.vstack([g.geometry.vertices for g in link.visuals if g.name in ('top', 'edge')])
    assert points[:, 2].max() == pytest.approx(h)
    np.testing.assert_allclose(np.ptp(points, axis=0)[:2], [w, d])


@pytest.mark.parametrize('size', [(1.23, .85, .76), (2.04, .76, .78), (.75, 1.6, .86)])
def test_metric_density_from_metadata(monkeypatch, size):
    pytest.importorskip('unienv_sim_assets')
    tile = .427
    monkeypatch.setattr('unienv_sim_collection.scenes.shell.surface', lambda ref, slot: (PBRMaterial(slot), tile))
    recipe = TableRecipe(size, archetype='dining', uv_offset=(.17, .58))
    mesh = _table_spec('table', recipe, Pose()).asset.ir.links[0].visuals[0].geometry
    faces = np.asarray(mesh.vertices)[np.asarray(mesh.faces)]
    cap = np.isclose(faces[..., 2], size[2]).all(axis=1)
    assert cap.sum() > 6
    xyz = np.diff(faces[cap], axis=1)
    uv = np.diff(np.asarray(mesh.texcoords)[cap], axis=1)
    # Walnut grain is vertical in the source; v must follow the long side.
    np.testing.assert_allclose(xyz[..., int(size[1] > size[0])], uv[..., 1] * tile, atol=1e-9)
    np.testing.assert_allclose(np.linalg.norm(xyz, axis=-1), np.linalg.norm(uv, axis=-1) * tile, atol=1e-9)


@pytest.mark.parametrize('style, layer', [('pedestal', 'cloth'), ('a_frame', 'placemat')])
def test_variants(style, layer):
    recipe = sample_table_recipe(np.random.default_rng(0), archetype='coffee', height=.42, size=(.96, .6),
                                leg_style=style, layer=layer, layer_material=PBRMaterial('linen'), **_LOCAL)
    link = _table_spec('table', recipe, Pose()).asset.ir.links[0]
    assert link.visuals[-1].name == 'cloth'
    if layer == 'cloth':
        assert link.visuals[-2].name == 'hem'
    else:
        points = np.asarray(link.visuals[-1].geometry.vertices)
        assert np.ptp(points[:, 2]) == pytest.approx(.004)
        assert not np.any((points[:, :2] == points[:, :2].max(axis=0)).all(axis=1))
    assert all(isinstance(g.geometry, Box) for g in link.collisions)
    assert link.collisions[0].geometry.size[:2] == (.96, .6)


@pytest.mark.b7
def test_build_all_archetypes(collection_backend):
    if collection_backend not in ('mujoco', 'mjwarp'):
        pytest.skip('MuJoCo family contact regression')
    ball = Asset(AssetIR('ball', 'base', (Link('base', collisions=(CollisionGeom('ball', Sphere(.03)),)),)))
    recipes = [TableRecipe(archetype=k, **_LOCAL) for k in _ARCHETYPES]
    probes = [ObjectSpec(f'probe_{i}', ball, pose=Pose((i * 3., 0, r.size[2] + .07)), mass=.1)
              for i, r in enumerate(recipes)]
    with closing(make_world(SceneSpec(.005, objects=probes), physics=collection_backend, render=False,
                            device=None if collection_backend == 'mujoco' else 'cuda:0')) as world:
        for i, recipe in enumerate(recipes):
            handle = table(world, f'support_{i}', recipe, Pose((i * 3., 0, .01)))
            w, d, h = recipe.size
            assert handle.top.size == (w, d) and handle.top.pose.position == (i * 3., 0, h + .01)
            assert handle.footprint.half == (w / 2, d / 2)
        initialize(world)
        for _ in range(70):
            world.step()
        state = world.state()
        for i, recipe in enumerate(recipes):
            assert host(state[f'probe_{i}'][f.ROOT_POSE])[0, 2] == pytest.approx(recipe.size[2] + .04, abs=.002)

@pytest.mark.parametrize('kind, wood, size', [
    ('workbench', 'white_maple_veneer', (1.45, .79, .87)),
    ('kitchen_island', 'walnut_veneer', (.80, 1.44, .9)),
])
def test_edge_grain_block(monkeypatch, kind, wood, size):
    pytest.importorskip('unienv_sim_assets')
    seen = []

    def finish(ref, slot):
        name = ref.split('@')[0].split('/')[-1]
        seen.append(name)
        return PBRMaterial(slot), .24 if name == 'wood_end_grain' else 1.

    monkeypatch.setattr('unienv_sim_collection.scenes.shell.surface', finish)
    recipe = TableRecipe(size, archetype=kind, finish='butcher_block', uv_offset=(.14, .28))
    link, = _table_spec('table', recipe, Pose()).asset.ir.links
    assert seen[0] == wood and 'wood_end_grain' in seen
    assert recipe.edge_profile == 'round' and .002 <= recipe.edge_radius <= .004
    axis = int(size[1] > size[0])
    tones = set()
    for v in link.visuals:
        m = v.geometry
        tri = np.asarray(m.vertices)[np.asarray(m.faces)]
        if v.name.startswith('end_grain'):
            assert (abs(tri[..., axis]) >= max(size[:2]) / 2 - .025).all()
        if v.name == 'top_glue':
            cap = np.isclose(tri[..., 2], size[2]).all(axis=1)
            seams = np.unique(tri[cap, :, 1 - axis].round(8))
        elif v.name.startswith('top'):
            tones.add(v.material.base_color)
    assert len(tones) == 5
    spans = np.diff(seams)
    np.testing.assert_allclose(spans[::2], .00075, atol=1e-7)
    maximum = .034 if kind == 'workbench' else .045
    assert .025 <= min(spans[1::2]) < max(spans[1::2]) <= maximum
    assert sum(len(v.geometry.faces) for v in link.visuals) <= 20_000
