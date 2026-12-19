"""Seeded pad solids, inline metadata and flat-face contact calibration."""
from contextlib import closing
from dataclasses import replace
import json
from math import pi
import os

import numpy as np
import pytest

from unienv_sim import PhysicsSpec, Pose, SceneSpec, make_world
from unienv_sim.assets import Box, TriangleMesh
from unienv_sim.assets._resources import portable_fingerprint
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.state import fields as f
from unienv_sim_collection.objects.procedural import (
    Recipe, SpongeRecipe, generate, procedural_asset, procedural_info, procedural_metadata,
    procedural_object, recipe_rng, sample_sponge_recipe,
)
from unienv_sim_collection.objects.procedural._common import mesh_inertial
from unienv_sim_collection.objects.procedural._sponge import _PINS
from unienv_sim_collection.scenes import TableRecipe, plane, table


@pytest.fixture(scope='module')
def maps():
    assets = pytest.importorskip('unienv_sim_assets')
    for pin in _PINS.values():
        try:
            assets.resolve(f'hf://UniEnvOrg/unienv-sim-assets/material/{pin}', strict=True, offline=True)
        except FileNotFoundError:
            pytest.skip('Pre-cache the pinned procedural sponge materials')


def test_stream_and_fixed_dimensions():
    batch = generate('sponge', 200, 713)
    assert batch[35:39] == generate('sponge', 4, 713, start=36)
    assert batch[34] == ('sponge_35', sample_sponge_recipe(recipe_rng(713, 'sponge', 35)))
    assert 30 <= sum(r.width <= .05 and r.thickness <= .018 for _, r in batch) <= 55
    assert 80 <= sum(r.scour for _, r in batch) <= 120
    for _, r in batch:
        assert .035 <= r.width <= min(.11, .85 * r.length)
        assert .010 <= r.thickness <= .045 and .06 <= r.length <= .15
        data = json.loads(json.dumps(r.to_dict(), allow_nan=False))
        assert data['generator_version'] == '1' and data['category'] == 'sponge'
        assert Recipe.from_dict(data) == r == SpongeRecipe.from_dict(data)
        info = procedural_info(r)
        assert info.mass > 0 and 0 < info.com[2] < r.thickness
        assert info.scour_face == ('+z' if r.scour else None)
        assert info.foam_friction == r.foam_friction and info.scour_friction == (1. if r.scour else None)
        assert info.metadata == procedural_metadata(r)
        assert info.metadata['mass'] == info.mass and info.metadata['procedural'] == r.to_dict()
        assert info.metadata['graspable'] and '3.4 mm' in info.metadata['collider_note']
        xx, yy, zz, xy, xz, yz = info.inertia
        moments = np.linalg.eigvalsh(((xx, xy, xz), (xy, yy, yz), (xz, yz, zz)))
        assert moments[0] > 0 and moments[0] + moments[1] >= moments[2]
    for _, r in generate('sponge', 20, 713, width=.11, thickness=.010, scour=True, kind='cellulose'):
        assert r.length >= .11 / .85 and r.thickness == .010 and r.scour_thickness == .003
        assert r.kind == 'cellulose'


def test_scour_fraction_and_thin_pads():
    samples = generate('sponge', 1000, 7)
    for _, r in samples:
        assert r.scour_thickness <= .4 * r.thickness
        if r.thickness < .014:
            assert r.scour_thickness == (.003 if r.scour else 0.)
    # The entire top is visible on this very wide, thin pad, but scour is 27%.
    _, wide = samples[2]
    assert wide.scour_thickness == .003 and wide.thickness == pytest.approx(.011108, abs=1e-7)


@pytest.mark.parametrize('bad', [dict(shape='sphere'), dict(foam_density=70), dict(kind='steel'),
                                 dict(width=.1, length=.11), dict(scour=False, scour_color='white'),
                                 dict(scour=True, thickness=.010, scour_thickness=.004),
                                 dict(foam_friction=1.01), dict(modulus=0.), dict(hsv_jitter=(0., 0., np.nan))])
def test_invalid_sponge(bad):
    with pytest.raises(ValueError):
        SpongeRecipe(**bad)


def test_analytic_volume_and_layer_com():
    r = SpongeRecipe(scour=True, scour_thickness=.005)
    info = procedural_info(r)
    m1 = r.length * r.width * .020 * r.foam_density
    m2 = r.length * r.width * .005 * r.scour_density
    assert info.mass == pytest.approx(m1 + m2)
    assert info.com[2] == pytest.approx((m1 * .010 + m2 * .0225)/(m1 + m2), abs=5e-8)
    # A rounded slice at depth z below the top is a rounded rectangle
    # inset by e-sqrt(e²-(e-z)²). Independently integrate 20k such slices.
    r = SpongeRecipe(shape='rounded_box', corner_radius=.008, edge_radius=.003, thickness=.010)
    z = (np.arange(20000) + .5) * (r.thickness/2 / 20000)
    inset = r.edge_radius - np.sqrt(r.edge_radius**2 - np.maximum(r.edge_radius-z, 0.)**2)
    area = ((r.length-2*inset) * (r.width-2*inset) - (4-pi) * (r.corner_radius-inset)**2)
    assert procedural_info(r).mass == pytest.approx(area.mean() * r.thickness * r.foam_density, rel=1e-7)


def test_materialized_geometry(maps):
    for name, r in generate('sponge', 200, 713):
        info = procedural_info(r)
        ir = procedural_asset(r, name=name).ir
        link, = ir.links
        assert ir.name == name and len(link.visuals) == len(link.collisions) == info.collider_count <= 2
        assert link.inertial.mass == info.mass and link.inertial.com == info.com and link.inertial.inertia == info.inertia
        assert tuple(f.name for f in ir.frames) == (('scour_face',) if r.scour else ())
        if r.scour:
            assert ir.frames[0].origin.position == (0., 0., info.thickness)
        mass = 0.
        for i, (visual, geom) in enumerate(zip(link.visuals, link.collisions)):
            assert isinstance(geom.geometry, Box)
            assert geom.contact.friction == (info.scour_friction if i else info.foam_friction)
            assert geom.contact.restitution == 0.
            assert geom.contact.backends['mujoco']['priority'] == 2
            assert geom.contact.backends['mujoco']['solimp'][:2] == (.6, .6)
            mesh = visual.geometry
            assert isinstance(mesh, TriangleMesh)
            assert len(mesh.faces) == len(mesh.texcoords) == len(mesh.normals)
            edges = [(a, b) for face in mesh.faces for a, b in zip(face, face[1:] + face[:1])]
            assert len(edges) == len(set(edges)) and set(edges) == {(b, a) for a, b in edges}
            props = mesh_inertial(mesh, r.scour_density if i else r.foam_density)
            assert props.mass > 0
            mass += props.mass
        assert info.mass == pytest.approx(mass, rel=.01)


def test_inline_fingerprint_and_pose(maps):
    pose = Pose((.1, 0., .75))
    for name, recipe in generate('sponge', 8, 55):
        decoded = Recipe.from_dict(json.loads(json.dumps(recipe.to_dict())))
        obj = procedural_object(name, decoded, pose, fixed=True)
        assert obj.fixed and obj.pose == pose
        assert portable_fingerprint(obj.asset.ir) == portable_fingerprint(procedural_asset(recipe, name=name).ir)


@pytest.mark.parametrize('backend', ['mujoco', 'mjwarp'])
def test_drop_and_press(maps, backend):
    """Four-point flat contacts. Measure the force/displacement slope at two normal loads."""
    if backend == 'mjwarp' and os.environ.get('UNIENV_TEST_MJWARP_GPU') != '1':
        pytest.skip('set UNIENV_TEST_MJWARP_GPU=1 for the Warp CUDA parity probe')
    pytest.importorskip('mujoco')
    recipes = generate('sponge', 20, 713)
    props = [procedural_object(name, r) for name, r in recipes]
    dt = .00025
    for on_table, load in [(False, 9.81), (True, 9.81), (True, 100.)]:
        # Vary the body force through the COM, not the mass (solref depends
        # on it). No gripper or second compliant contact in the measurement.
        scene = SceneSpec(.01, physics=PhysicsSpec(gravity=(0., 0., -load)))
        options = dict(timestep=dt, cone='elliptic', option={'tolerance': 1e-6 if backend == 'mjwarp' else 1e-10})
        with closing(make_world(scene, physics=backend, device='cuda:0' if backend == 'mjwarp' else 'cpu',
                                render=False, options=options)) as world:
            if on_table:
                h = table(world, 'support', TableRecipe()).top.pose.position[2]
            else:
                plane(world)
                h = 0.
            for i, obj in enumerate(props):
                pose = Pose(((i % 5 - 2)*.20, (i // 5 - 1.5)*.16, h + (.005 if load == 9.81 else 0.)))
                world.scene.add_object(replace(obj, pose=pose), owner='base')
            initialize(world)
            assert world.world_timestep == pytest.approx(dt)
            for _ in range(round(1./dt)):
                world.step()
            state = world.state()
            for name, r in recipes:
                pose = host(state[name][f.ROOT_POSE])[0]
                assert abs(pose[3]) > .9999
                assert np.max(abs(host(state[name][f.ROOT_TWIST])[0])) < .001
                depth = h - pose[2]
                assert depth > 0
                if load == 9.81:
                    assert depth < .001
                measured = load * procedural_info(r).mass / depth
                assert measured == pytest.approx(r.modulus * r.length * r.width / r.thickness, rel=.15)
