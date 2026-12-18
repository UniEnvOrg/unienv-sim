from types import SimpleNamespace

import numpy as np
import pytest
from unienv_sim_isaaclab import _lab_api as lab


def test_collision_identity():
    # Opening the first stage freezes OpenUSD's schema registry. Register the
    # Newton schemas first so later Newton worlds in this process keep NewtonMimicAPI.
    try:
        from unienv_sim_isaaclab._runtime import prepare_newton_assets

        prepare_newton_assets()
    except ImportError:
        pass
    Usd = pytest.importorskip('pxr.Usd')
    from unienv_sim_isaaclab._identity import _build

    stage = Usd.Stage.CreateInMemory()
    base = '/World/envs/env_0/Entity0'
    link = base + '/Asset/L0_A_B'
    stage.DefinePrim(link).SetDisplayName('A-B')
    source = link + '/C0_sole_1'
    stage.DefinePrim(source).SetDisplayName('sole-1')
    copy = base + '/Asset/WeldedCollision0'
    stage.DefinePrim(copy).SetCustomDataByKey('unienvSimWeldSource', source)
    plane = base + '/StaticColliders/Plane0'
    stage.DefinePrim(plane).GetReferences().AddInternalReference(source)
    stage.GetPrimAtPath(plane).SetCustomDataByKey('unienvSimStaticOwner', link)
    native = base + '/Asset/native'
    stage.DefinePrim(native)
    entry = SimpleNamespace(ir=SimpleNamespace(links=[SimpleNamespace(name='A-B', collisions=[
        SimpleNamespace(name='sole-1')])]))
    world = SimpleNamespace(_entries={'tool/pad': entry}, _slot_sources={'tool/pad': ('tool', 0)},
                            split_slots={'tool'}, native=SimpleNamespace(stage=stage),
                            _collider_paths={'tool/pad': [(native, ('base', 'native'))]})
    labels = [source, copy, plane, source + '_convex_2', native, base + '/unknown', 'unowned']
    with pytest.warns(RuntimeWarning, match='2 unresolved') as caught:
        table = _build(world, labels, [4, 2, 3, 0, 1, 5, 6])
    assert len(caught) == 1
    assert table.geom_identity[0] == ('tool.pad', 'base', 'native')
    assert table.geom_identity[1:5] == (('tool.pad', 'A-B', 'sole-1'),) * 4
    assert table.unresolved == (('tool.pad', '?', labels[5]), ('?', '?', 'unowned'))
    assert table.names == tuple(sorted(set(table.geom_identity)))


@pytest.mark.gpu
@pytest.mark.newton
def test_template_mapping(isaac_backend, isaac_world):
    from unienv_sim import Asset, ObjectSpec, SceneSpec
    from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Inertial, Link
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim_isaaclab._identity import geom_identity, mjwarp_solver

    link = Link('a-b', Inertial(1., inertia=(.01, .01, .01, 0, 0, 0)),
                collisions=(CollisionGeom('a+b', Box((.1, .1, .1))),))
    scene = SceneSpec(.002, objects=[ObjectSpec('box', Asset(AssetIR('box', 'a-b', (link,))), fixed=False)])
    world = isaac_world(scene, physics=isaac_backend, render=False, num_envs=3)
    initialize(world)
    table = geom_identity(world)
    assert table is geom_identity(world)
    assert table.geom_identity == (('box', 'a-b', 'a+b'),)
    mapping = mjwarp_solver(world).mjc_geom_to_newton_shape.numpy()
    worlds = lab.newton_model(world).shape_world.numpy()
    for row, shapes in enumerate(mapping):
        expected = np.where(worlds[mapping[0]] < 0, mapping[0], mapping[0] + row * (worlds == 0).sum())
        np.testing.assert_array_equal(shapes, expected)
