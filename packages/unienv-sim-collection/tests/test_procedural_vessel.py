"""Open vessels: repeatable recipes, physical geometry and payload containment."""
from contextlib import closing
from dataclasses import replace
import json
from math import cos, pi, sin

import numpy as np
import pytest

from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.assets._resources import portable_fingerprint
from unienv_sim.assets.ir import AssetIR, Box, Capsule, CollisionGeom, ContactParams, Link, PBRMaterial, Sphere, TriangleMesh
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.state import fields as f
from unienv_sim_collection.objects.procedural import (
    HandleRecipe, Recipe, generate, procedural_asset, procedural_info, procedural_metadata,
    procedural_object, sample_bowl_recipe, sample_cup_recipe,
)
from unienv_sim_collection.objects.procedural._common import quantize
from unienv_sim_collection.objects.procedural._vessel import _arc, _handle, _lathe, _partition, _profile
from unienv_sim_collection.scenes import TableRecipe, plane, table
from unienv_sim_collection.scenes._table_mesh import Mesh


def test_fixed_and_validation():
    rng = np.random.default_rng(77)
    for diameter, height in ((.045, .050), (.100, .130)):
        recipe = sample_cup_recipe(rng, diameter=diameter, height=height, handle=None, material='plastic')
        assert (recipe.diameter, recipe.height, recipe.handle, recipe.material) == (diameter, height, None, 'plastic')
    for changes in (dict(profile='conical'), dict(foot=True), dict(wall=.0031), dict(unknown=1),
                    dict(diameter=.044), dict(height=.131), dict(base_ratio=.64), dict(handle={})):
        with pytest.raises(ValueError):
            sample_cup_recipe(rng, material='plastic', **changes)
    with pytest.raises(ValueError, match='fit'):
        sample_cup_recipe(rng, height=.05, handle=HandleRecipe())
    with pytest.raises(ValueError, match='corner_radius'):
        HandleRecipe(breadth=.012, corner_radius=.008)
    with pytest.raises(ValueError, match='height'):
        sample_bowl_recipe(rng, diameter=.14, height=.08)
    with pytest.raises(ValueError, match='wall'):
        replace(recipe, wall=np.nan)


@pytest.mark.parametrize('category', ['cup', 'bowl'])
def test_vessel_samples(category):
    rows = generate(category, 200, 713)
    assert rows[29:31] == generate(category, 2, 713, start=30)
    offsets = []
    for name, r in rows:
        assert Recipe.from_dict(json.loads(json.dumps(r.to_dict()))) == r
        i = procedural_info(r)
        assert 0 < i.floor_height < i.rim_height == pytest.approx(r.height, abs=1e-7)
        assert i.aabb[0][2] == 0. and i.aabb[1][2] == i.rim_height
        assert 0 < i.floor_inner_radius and 0 < i.rim_inner_radius < r.diameter / 2
        assert i.interior_volume_ml > 0 and i.collider_count <= (64 if category == 'bowl' else 40)
        offsets.append(i.cavity_collider_offset)
        assert i.cavity_collider_offset == i.collider_tolerance
        assert i.cavity_collider_padding == max(0., .002 - r.wall)
        assert i.cavity_collider_sag + i.cavity_collider_padding == pytest.approx(i.cavity_collider_offset)
        assert i.collider_tolerance >= max(.0015, .4 * r.wall)
        assert ('thickened' in i.metadata['collider_note']) == (r.wall < .002)
        assert i.metadata['mass'] == i.mass and i.metadata['procedural'] == r.to_dict()
        xx, yy, zz, xy, xz, yz = i.inertia
        a, b, c = np.linalg.eigvalsh(((xx, xy, xz), (xy, yy, yz), (xz, yz, zz)))
        assert 0 < a and c < a + b
        # Independent of the tetrahedral mass computation: signed conical
        # frusta, plus swept elliptical area integrated along the handle.
        p = _profile(r)
        x, z = p.outline.T
        volume = (pi / 3) * np.diff(z) @ (x[:-1]**2 + x[1:]**2 + x[1:] * x[:-1])
        if i.noun == 'mug':
            assert i.handle_axis == (1., 0., 0.)
            h = r.handle
            assert h.width >= .018 and h.height >= .035 and h.breadth >= .006 and h.thickness >= .004
            _, path = _handle(r, p)
            root = min(.006, .95 * (path[[1, -2], 0] - path[[0, -1], 0]).min())
            # Integral of (1 + .4 s²)² - 1 over the two flared roots.
            equivalent = _arc(path)[-1] + 2 * root * (.8 / 3 + .16 / 5)
            volume += pi * h.breadth * h.thickness / 4 * equivalent
        else:
            assert i.handle_axis is None and i.noun == category
        assert i.mass == pytest.approx(volume * r.density, rel=.01), name
    if category == 'bowl':
        # Two thin stainless shells need >3 mm including inward padding.
        assert np.median(offsets) <= .002 and max(offsets) <= .0035
        assert sum(offset > .003 for offset in offsets) <= 2


def _solid(meshes):
    # Weld the positions shared by material patches; UVs are per corner.
    facets = np.concatenate([np.asarray(g.vertices)[np.asarray(g.faces)] for g in meshes])
    xyz, idx = np.unique(facets.reshape(-1, 3), axis=0, return_inverse=True)
    faces = idx.reshape(-1, 3)
    edges = np.stack((faces, np.roll(faces, -1, axis=1)), axis=2).reshape(-1, 2)
    edges, counts = np.unique(edges, axis=0, return_counts=True)
    assert counts.max() == 1
    assert np.array_equal(edges, np.unique(edges[:, ::-1], axis=0))
    a, b, c = facets.transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    assert np.linalg.norm(normal, axis=1).min() > 0
    assert np.sum(a * normal) > 0
    return xyz, a, normal


@pytest.mark.parametrize('category,profile,handle', [
    ('cup', 'taper', None), ('cup', 'belly', HandleRecipe('C')), ('cup', 'tulip', HandleRecipe()),
    ('bowl', 'superellipse', None), ('bowl', 'conical', None),
])
def test_inline_solids_and_round_trip(category, profile, handle):
    pytest.importorskip('scipy')
    fixed = {'handle': handle} if category == 'cup' else {}
    name, r = generate(category, 1, 312, profile=profile, material='ceramic', foot=True, two_tone=True, **fixed)[0]
    ir = procedural_asset(r, name=name).ir
    copied = Recipe.from_dict(json.loads(json.dumps(r.to_dict())))
    assert portable_fingerprint(ir) == portable_fingerprint(procedural_asset(copied, name=name).ir)
    info = procedural_info(r)
    assert procedural_metadata(copied) == info.metadata
    link, = ir.links
    assert (link.inertial.mass, link.inertial.com, link.inertial.inertia) == (info.mass, info.com, info.inertia)
    assert len(link.collisions) == info.collider_count
    frames = {x.name: x.origin.position for x in ir.frames}
    assert frames['rim_center'] == (0., 0., info.rim_height)
    if handle:
        assert frames['handle'][0] > r.diameter / 2
        _solid([g.geometry for g in link.visuals if g.name == 'handle'])
    _solid([g.geometry for g in link.visuals if g.name != 'handle'])
    hulls = set()
    for g in link.collisions:
        assert g.contact.restitution is None and g.contact.friction > 0
        if isinstance(g.geometry, Capsule):
            assert handle
        else:
            assert isinstance(g.geometry, TriangleMesh) and g.mesh_approximation == 'convex_hull'
            hulls.add(g.geometry)
    for hull in hulls:
        assert quantize(hull.vertices) == hull.vertices
        pts, a, normal = _solid([hull])
        # Every supporting plane faces out; no vertex in front of a facet.
        assert np.einsum('fki,fi->fk', pts - a[:, None], normal).max() < 1e-15


def test_distinct_almost_coplanar_cup_facets():
    pytest.importorskip('scipy')
    # Two pairs of planes differ by ~3e-12. Each pair of triangles
    # shares just a vertex, so merging their fans creates extra faces.
    name, r = generate('cup', 1, 148, start=105)[0]
    link, = procedural_asset(r, name=name).ir.links
    wall = next(g.geometry for g in link.collisions if g.name == 'wall_1_0')
    points, a, normal = _solid([wall])
    assert len(wall.faces) == 2 * len(points) - 4
    assert np.einsum('fki,fi->fk', points - a[:, None], normal).max() < 1e-15


def test_repeated_uv_seams():
    # Force both angular and meridional texture cuts without downloading maps.
    _, r = generate('bowl', 1, 85, diameter=.22, profile='superellipse')[0]
    body = _lathe(_profile(r))
    mesh = body.visual(Mesh('repeat', PBRMaterial('stone'), .18, (.5, .09)), slice(None)).geometry
    _solid([mesh])
    uv = np.asarray(mesh.texcoords)
    assert len(uv) > len(body.faces) and uv.min() == 0 and uv.max() == 1
    assert np.allclose(np.linalg.norm(mesh.normals, axis=-1), 1.)


@pytest.mark.parametrize('category', ['cup', 'bowl'])
def test_wall_sagitta(category):
    # Upper bound for intrusion: project every patch onto its sector
    # bisector. Its convex envelope contains the entire inward boundary.
    hull = pytest.importorskip('scipy.spatial').ConvexHull
    for _, r in generate(category, 12, 713):
        p = _profile(r)
        sectors, patches, tol = _partition(r, p)
        inner = np.vstack((p.inner, p.rim[-2:5:-1]))
        for n, patch in zip(sectors, patches, strict=True):
            pts = np.vstack((patch, patch * (cos(pi / n), 1.)))
            a, b = pts[hull(pts).simplices].transpose(1, 0, 2)
            sample = a[:, None] + (b - a)[:, None] * np.linspace(0, 1, 17)[None, :, None]
            x, z = sample.reshape(-1, 2).T
            # Distance to either the inner meridian or the floor.
            u = inner[:-1]
            d = np.diff(inner, axis=0)
            delta = np.column_stack((x, z))[:, None] - u
            t = (np.sum(delta * d, axis=2) / np.sum(d * d, axis=1)).clip(0, 1)
            distance = np.linalg.norm(delta - t[:, :, None] * d, axis=-1).min(axis=1)
            inside = (z > inner[0, 1]) & (x < np.interp(z, inner[:, 1], inner[:, 0]))
            assert np.all(np.minimum(distance, z - inner[0, 1])[inside] <= tol + 1e-7)


def _world(backend):
    if backend not in ('mujoco', 'mjwarp'):
        pytest.skip('MuJoCo family contact regression')
    pytest.importorskip('scipy')
    options = {'timestep': .001, 'cone': 'elliptic'}
    if backend == 'mjwarp':
        options.update(nconmax=512, njmax=1536)
    return closing(make_world(SceneSpec(.002), physics=backend, render=False, options=options,
                              device='cuda:0' if backend == 'mjwarp' else None))


@pytest.mark.b7
@pytest.mark.parametrize('on_table', (False, True))
def test_upright_drop(collection_backend, on_table):
    with _world(collection_backend) as world:
        if on_table:
            height = table(world, 'support', TableRecipe()).top.pose.position[2]
        else:
            plane(world)
            height = 0.
        for category, x in (('cup', -.15), ('bowl', .15)):
            _, r = generate(category, 1, 713, material='ceramic')[0]
            spec = procedural_object(category, r, Pose((x, 0., height + .002)))
            world.scene.add_object(spec, owner='base')
        initialize(world)
        for _ in range(500):
            world.step()
        state = world.state()
        for key in ('cup', 'bowl'):
            pos = host(state[key][f.ROOT_POSE])[0]
            twist = host(state[key][f.ROOT_TWIST])[0]
            assert abs(pos[2] - height) < .001 and np.linalg.norm(pos[4:6]) < .01
            assert np.linalg.norm(twist[:3]) < .001 and np.linalg.norm(twist[3:]) < .05


def _payload(kind, floor, radius=.004):
    # Hexagonal layers for the 30-bead case; one rigid piece otherwise.
    if kind != 'beads':
        radius = .010
    shape = Box((2 * radius,) * 3) if kind == 'box' else Sphere(radius)
    # A hard payload, not the 20 ms soft default (which lets a stack of
    # 8 mm beads sink through the floor). Same tuning as the rigid table.
    contact = ContactParams(friction=.35, backends={'mujoco': {
        'solref': (.004, 1.), 'solimp': (.95, .99, .001, .5, 2.)}})
    link = Link('base', collisions=(CollisionGeom('piece', shape, contact=contact),))
    piece = Asset(AssetIR('piece', 'base', (link,)))
    for j in range(30 if kind == 'beads' else 1):
        a = (j % 7) * pi / 3
        d = 2.02 * radius if j % 7 else 0.
        z = floor + .0003 + radius * (1 + 2.02 * (j // 7))
        pose = Pose((d * cos(a), d * sin(a), z))
        yield ObjectSpec(f'piece_{j}', piece, pose=pose, mass=.0003 if kind == 'beads' else .006)


@pytest.mark.b7
@pytest.mark.parametrize('category,kind', [('cup', 'box'), ('bowl', 'sphere'), ('cup', 'beads')])
def test_hold_and_pour(collection_backend, category, kind):
    _, r = generate(category, 1, 37, material='plastic', diameter=.09 if category == 'cup' else .16)[0]
    info = procedural_info(r)
    with _world(collection_backend) as world:
        world.scene.add_object(procedural_object('vessel', r, fixed=True), owner='base')
        pieces = list(_payload(kind, info.floor_height))
        for piece in pieces:
            world.scene.add_object(piece, owner='base')
        initialize(world)
        angle = 120 if kind == 'beads' else 125
        x, h = r.diameter / 2, r.height
        # Rotate around the rim edge at y = -x, holding at both endpoints.
        last = 0
        for end, steps in ((0, 100), (15, 200), (15, 150), (angle, 1300), (angle, 425)):
            start = last
            for a in np.deg2rad(np.linspace(start, end, steps)):
                if start != end:
                    y, z = x * (cos(a) - 1) + h * sin(a), h * (1 - cos(a)) + x * sin(a)
                    pose = [0., y, z, cos(a / 2), sin(a / 2), 0., 0.]
                    world.write_state({'vessel': {f.ROOT_POSE: [pose]}})
                world.step()
            last = end
            if start == end and end > 0:
                state = world.state()
                xyz = np.array([host(state[p.name][f.ROOT_POSE])[0, :3] for p in pieces])
                depth = (h - xyz[:, 2]) * cos(a) + (x + xyz[:, 1]) * sin(a)
                if end == 15:
                    assert np.all((depth > 0) & (depth < h))
                else:
                    assert np.all(depth < 0)
