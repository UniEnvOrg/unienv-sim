"""Local materials keep goal and contact tests independent of the asset store."""

from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.assets._kinematics import rotation
from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Link, PBRMaterial, TriangleMesh
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.scene.contributions import SceneContributions
from unienv_sim.state import fields as f
from unienv_sim_collection.scenes import (
    DustpanRecipe, TrayRecipe, dustpan, sample_dustpan_recipe, sample_tray_recipe, table, tray,
)

_LOCAL = PBRMaterial('plastic')


def _build(builder, recipe, pose=Pose(), fixed=True):
    world = SimpleNamespace(scene=SceneContributions(SceneSpec(.002)))
    handle = builder(world, 'goal', replace(recipe, material=_LOCAL), pose, fixed=fixed, owner='task')
    spec, = world.scene.objects
    assert world.scene.owners['goal'] == 'task' and spec.fixed is fixed and handle.entity == spec.name
    assert not spec.asset.ir.joints
    link, = spec.asset.ir.links
    assert link.inertial.mass == recipe.mass
    assert all(isinstance(g.geometry, Box) for g in link.collisions)
    return handle, link


@pytest.mark.parametrize('builder,sample', [(dustpan, sample_dustpan_recipe), (tray, sample_tray_recipe)])
def test_sampler_and_mesh(builder, sample):
    recipe = sample(np.random.default_rng(1))
    assert recipe == sample(np.random.default_rng(1)) != sample(np.random.default_rng(2))
    assert recipe.mass > 0
    _, link = _build(builder, recipe, fixed=False)
    assert _build(builder, recipe, fixed=True)[1] == link
    for visual in link.visuals:
        mesh = visual.geometry
        assert isinstance(mesh, TriangleMesh)
        triangles = np.array(mesh.vertices)[np.array(mesh.faces)]
        normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
        assert (np.sum(normals[:, None] * np.asarray(mesh.normals), axis=-1) > 0).all()
        uv = np.array(mesh.texcoords)
        assert 0 <= uv.min() <= uv.max() <= 1


def test_recipe_validation():
    with pytest.raises(ValueError, match='rim'):
        TrayRecipe(rim=.03)
    with pytest.raises(ValueError, match='width'):
        DustpanRecipe(size=(.1, .02))
    with pytest.raises(ValueError, match='mass'):
        DustpanRecipe(mass=np.nan)
    with pytest.raises(ValueError, match='color'):
        TrayRecipe(color='invisible')


@pytest.mark.parametrize('size', [(.18, .14), (.25, .18), (.36, .28)])
def test_dustpan_contact_section(size):
    w, d = size
    # Check the actual rotated box corners, not just its nominal thickness.
    pose = Pose((1., 2., .75), (.70710678, 0., 0., .70710678))
    handle, link = _build(dustpan, DustpanRecipe(size), pose)
    np.testing.assert_allclose(handle.floor.pose.position, (1-.0085, 2., .7524))
    assert abs(link.inertial.com[1]) < d/2
    boxes = {g.name: g for g in link.collisions}
    assert boxes.keys() == {'floor', 'left_front', 'right_front', 'left', 'right', 'back', 'lip', 'handle'}
    lip, plate = boxes['lip'], boxes['floor']
    assert plate.geometry.size == pytest.approx((w, d-.032, .0024))
    assert lip.geometry.size[0] == w
    xyz = np.array([[0, -1, -1], [0, -1, 1], [0, 1, 1]]) * lip.geometry.size / 2
    bottom, nose, rear = xyz @ rotation(lip.origin.quat).T + lip.origin.position
    assert bottom[2] == pytest.approx(0.)
    assert 0 < nose[2] < .001
    np.testing.assert_allclose(nose[1:], [-d/2, .0004])
    np.testing.assert_allclose(rear, np.array(plate.origin.position) + [0., -(d-.032)/2, .0012])
    for sign, key in [(-1, 'left'), (1, 'right')]:
        side, low = boxes[key], boxes[key+'_front']
        assert low.origin.position[0] == side.origin.position[0] == sign*(w-.0035)/2
        assert low.geometry.size[1] + side.geometry.size[1] == pytest.approx(d-.032-.0035)
        assert low.geometry.size[2] < side.geometry.size[2] == boxes['back'].geometry.size[2]
    assert boxes['handle'].origin.position[1] > d/2


@pytest.mark.parametrize('finish,t,side', [('wood', .005, .007), ('plastic', .003, .004), ('stainless', .002, .003)])
def test_tray_contact_section(finish, t, side):
    recipe = TrayRecipe(finish=finish)
    handle, link = _build(tray, recipe)
    assert handle.floor.pose.position == (0., 0., t)
    boxes = {g.name: g for g in link.collisions}
    assert boxes.keys() == {'floor', 'left', 'right', 'front', 'back'}
    w, d = recipe.size
    assert boxes['floor'].geometry.size == (w, d, t)
    for sign, x, y in [(-1, 'left', 'front'), (1, 'right', 'back')]:
        assert boxes[x].geometry.size == (side, d-2*side, recipe.rim)
        assert boxes[y].geometry.size == (w, side, recipe.rim)
        assert boxes[x].origin.position == (sign*(w-side)/2, 0., t+recipe.rim/2)
        assert boxes[y].origin.position == (0., sign*(d-side)/2, t+recipe.rim/2)


def _box(name, size, xyz, fixed=False):
    body = Link('base', collisions=(CollisionGeom('box', Box(size)),))
    return ObjectSpec(name, Asset(AssetIR(name, 'base', (body,))), Pose(xyz), fixed=fixed,
                      mass=None if fixed else .008)


@pytest.mark.b7
def test_sweep_and_retain(collection_backend):
    if collection_backend not in ('mujoco', 'mjwarp'):
        pytest.skip('MuJoCo family contact regression')
    dt, h = .002, .75
    recipe = DustpanRecipe(material=_LOCAL)
    front = -recipe.size[1] / 2
    start = front - .06
    x = -.2
    objects = [
        _box('cube', (.02,)*3, (x, front - .038, h+.0101)),
        _box('blade', (.09, .01, .012), (x, start, h+.010), fixed=True),
        _box('block', (.02,)*3, (.284, 0., h+.040)),
    ]
    device = None if collection_backend == 'mujoco' else 'cuda:0'
    with closing(make_world(SceneSpec(dt, objects=objects), physics=collection_backend,
                            render=False, device=device)) as world:
        support = table(world, 'table')
        assert support.top.pose.position[2] == h
        pan = dustpan(world, 'pan', recipe, Pose((x, 0., h)))
        dish = tray(world, 'dish', TrayRecipe(material=_LOCAL), Pose((.2, 0., h)))
        initialize(world)
        # Drop a second cube with enough horizontal velocity to hit the tray rim.
        world.write_state({'block': {f.ROOT_TWIST: [[.72, 0., 0., 0., 0., 0.]]}})

        def move(y):
            world.write_state({'blade': {f.ROOT_POSE: [[x, y, h+.010, 1., 0., 0., 0.]]}})
            world.step()

        def xyz(key):
            return host(world.state()[key][f.ROOT_POSE])[0, :3]

        assert xyz('cube')[1] + .01 < front
        # A kinematic sweep at 14 cm/s. Never write the swept cube or the pan.
        for i, y in enumerate(np.linspace(start, .004, 540)):
            move(float(y))
            if i == 240:
                mid = xyz('cube')
                assert front < mid[1] < front + .032 and h+.010 < mid[2] < h+.014
        entered = xyz('cube')
        np.testing.assert_allclose(entered, (x, .015, pan.floor.pose.position[2]+.01), atol=.002)
        for y in np.linspace(.004, start, 120):
            move(float(y))
        for _ in range(250):
            world.step()
        settled = xyz('cube')
        assert np.linalg.norm(settled - entered) < .006
        assert settled[2] == pytest.approx(h+.0124, abs=.0005)
        np.testing.assert_allclose(xyz('block'), (.333, 0., dish.floor.pose.position[2]+.01), atol=.002)


@pytest.mark.b7
def test_free_receptacles_settle(collection_backend):
    if collection_backend not in ('mujoco', 'mjwarp'):
        pytest.skip('MuJoCo family contact regression')
    device = None if collection_backend == 'mujoco' else 'cuda:0'
    with closing(make_world(SceneSpec(.002), physics=collection_backend, render=False, device=device)) as world:
        h = table(world, 'support').top.pose.position[2]
        dustpan(world, 'pan', DustpanRecipe(material=_LOCAL), Pose((-.2, 0., h+.002)), fixed=False)
        tray(world, 'tray', TrayRecipe(material=_LOCAL), Pose((.2, 0., h+.002)), fixed=False)
        initialize(world)
        for _ in range(500):
            world.step()
        for name in ('pan', 'tray'):
            state = world.state()[name]
            assert host(state[f.ROOT_POSE])[0, 2] == pytest.approx(h, abs=.0005)
            assert np.linalg.norm(host(state[f.ROOT_TWIST])) < .001
