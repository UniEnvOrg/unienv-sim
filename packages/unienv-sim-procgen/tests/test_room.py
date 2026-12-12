import json
from dataclasses import replace
from itertools import combinations
from random import Random
from types import SimpleNamespace

import numpy as np
import pytest
from unienv_sim.assets import (
    Asset,
    AssetIR,
    Box,
    CollisionGeom,
    ContactParams,
    Inertial,
    Link,
)
from unienv_sim_assets.layout import decode_layout, pin_layout
from unienv_sim_collection.scenes.shell import shell_boxes, tiled_box
from unienv_sim_procgen import PROGRAMS, RoomCatalog, room
from unienv_sim_procgen.catalog import Item, canonical
from unienv_sim_procgen.placement import furniture, separated, shell
from unienv_sim_procgen.settle import stable


def pin(pid):
    return f'hf://UniEnvOrg/unienv-sim-assets/{pid}@0.1.0#sha256:' + 'a' * 64


@pytest.fixture
def catalog():
    physics = {
        'mass': {'base': {'kg': 1.0, 'source': ['file']}},
        'contacts': {
            'base/box': {
                'friction': {'value': 0.5, 'source': 'file'},
                'restitution': {'value': 0.0, 'source': 'file'},
            }
        },
    }
    block = Item(
        pin('objects/block'),
        'object',
        'tabletop_object',
        ['block'],
        [[-0.05, -0.05, -0.05], [0.05, 0.05, 0.05]],
        [[-0.05, -0.05, -0.05], [0.05, 0.05, 0.05]],
        'none',
        'public',
        False,
        'wood',
        1.0,
        [{'position': [0, 0, 0], 'quat': [1, 0, 0, 0]}],
        [[0] * 3, [0.1] * 3, [1, 0, 0, 0]],
        physics,
    )
    cabinet = replace(
        block,
        ref=pin('objects/box'),
        category='floor_furniture',
        tags=['cabinet'],
        fixed=True,
        bounds=[[-0.3, -0.3, 0.0], [0.3, 0.3, 1.0]],
        front='+x',
        swept=[[-0.3, -0.35, 0.0], [1.0, 0.35, 1.0]],
    )
    media = {
        key: pin(key) for key in ('material/white_plaster_02', 'material/interior_tiles', 'hdri/school_quad')
    }
    return RoomCatalog('sha256:' + 'b' * 64, (block, cabinet), media)


def test_fit_clearances_and_failure(catalog):
    program = replace(PROGRAMS['kitchen'], furniture=(('cabinet', 4),))
    for seed in range(10):
        rng = Random(seed)
        scene = shell(program, rng)
        items = furniture(program, scene, catalog, rng)
        for a, b in combinations(items, 2):
            assert separated(a.clearance, b.clearance, program.walkway)
        for item in items:
            assert (abs(item.clearance[:, :2]) < np.array(scene['size'][:2]) / 2).all()
    with pytest.raises(ValueError, match='cannot fit'):
        furniture(program, {'size': [0.2, 0.2, 1.0]}, catalog, Random(0))


def test_settle_rejects_motion_and_tip():
    p = np.array([0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0])
    assert stable(p, p, p, np.zeros(6))
    assert not stable(p, p, p, np.ones(6))
    assert not stable(p, p, np.roll(p, 1), np.zeros(6))


def test_bake_and_pin(catalog, tmp_path, monkeypatch):
    pytest.importorskip('mujoco')
    block = Asset(
        AssetIR(
            'block',
            'base',
            (
                Link(
                    'base',
                    Inertial(1.0, inertia=(0.002, 0.002, 0.002, 0.0, 0.0, 0.0)),
                    collisions=(CollisionGeom('box', Box((0.1,) * 3), contact=ContactParams(0.5, 0.0)),),
                ),
            ),
        )
    )
    monkeypatch.setattr('unienv_sim_procgen.settle.load', lambda ref, offline: block)
    (tmp_path / 'package.json').write_text(
        json.dumps({'kind': 'material', 'metadata': {'physical_class': 'ceramic_tile'}})
    )
    import importlib

    monkeypatch.setattr(
        importlib.import_module('unienv_sim_procgen.room'),
        'resolve',
        lambda ref, offline: SimpleNamespace(path=tmp_path),
    )
    program = replace(PROGRAMS['kitchen'], furniture=(), scatter=(('block', 2),))
    first = room(program, catalog, 42)
    assert canonical(first).encode() == canonical(room(program, catalog, 42)).encode()
    assert first['generator']['mujoco_version']
    assert len(first['objects']) == 2
    for p in first['objects'].values():
        assert p['pose']['position'][2] == pytest.approx(0.05, abs=0.001)
    recipe = decode_layout(first, pinned=True)
    assert recipe.validate_asset(recipe.objects[0], 'object', block.ir) == {}
    assignment = recipe.physics['block_0']
    assignment['mass']['base']['kg'] = 2.0
    with pytest.raises(ValueError, match='authored mass'):
        recipe.validate_asset(recipe.objects[0], 'object', block.ir)
    assignment['mass']['base']['kg'] = 1.0
    assignment['contacts']['wrong'] = assignment['contacts']['base/box']
    with pytest.raises(ValueError, match='links and colliders'):
        recipe.validate_asset(recipe.objects[0], 'object', block.ir)
    assignment['contacts'].pop('wrong')
    pins = {name: pin('objects/replacement') for name in recipe.parts}
    assert decode_layout(pin_layout(first, pins), pinned=True).parts == pins
    assert len(list(shell_boxes(recipe.shell))) > 10
    first['physics']['block_0']['contacts']['base/box']['friction'].pop('source')
    with pytest.raises(ValueError, match='source'):
        decode_layout(first)


def test_tiling_and_v1():
    mesh = tiled_box((4.0, 2.0, 0.1), (0.0, 0.0, 0.0), 0.5)
    assert np.min(mesh.texcoords) == 0 and np.max(mesh.texcoords) == 1
    top = [i for i, n in enumerate(mesh.normals) if n[0][2] == 1]
    assert len(top) == 8 * 4 * 2
    for i in top:
        xyz = np.asarray(mesh.vertices)[list(mesh.faces[i])]
        np.testing.assert_allclose(np.ptp(xyz, axis=0), [0.5, 0.5, 0.0])
    ref = pin('scenes/example')
    assert decode_layout({'version': 1, 'shell': {'ref': ref}, 'fixtures': {}}, pinned=True).parts == {
        'shell': ref
    }


def test_scatter_uses_both_counters_before_floor(catalog):
    from unienv_sim_procgen.placement import scatter

    program = replace(PROGRAMS['kitchen'], furniture=(('cabinet', 2),), scatter=(('block', 2),))
    rng = Random(0)
    scene = shell(program, rng)
    items = furniture(program, scene, catalog, rng)
    objects, receptacles = scatter(program, scene, items, catalog, rng)
    assert set(receptacles) == {'shell_top', 'cabinet_0_top', 'cabinet_1_top'}
    for cabinet in items:
        assert (
            sum(
                np.all(obj.bounds[0, :2] >= cabinet.bounds[0, :2])
                and np.all(obj.bounds[1, :2] <= cabinet.bounds[1, :2])
                and obj.bounds[0, 2] > cabinet.bounds[1, 2]
                for obj in objects
            )
            == 1
        )
