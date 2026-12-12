import json
from dataclasses import replace
from itertools import combinations, pairwise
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
        key: pin(key)
        for key in ('material/white_plaster_02', 'material/interior_tiles', 'hdri/kloofendal_48d_partly_cloudy')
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
    assert recipe.shell.paint['wall'] == program.paints[0]
    unpainted = {**first, 'shell': dict(first['shell'])}
    unpainted['shell'].pop('paint')
    assert not decode_layout(unpainted).shell.paint
    unpainted['shell'].pop('hallway_depth')
    assert decode_layout(unpainted).shell.hallway_depth == 0.0
    for depth in (0.0, -1.0):
        with pytest.raises(ValueError, match='hallway depth'):
            decode_layout({**first, 'shell': {**first['shell'], 'hallway_depth': depth}})
    no_door = {**first, 'shell': dict(first['shell'])}
    no_door['shell'].pop('door')
    with pytest.raises(ValueError, match='requires a door'):
        decode_layout(no_door)
    invalid = {**first, 'shell': {**first['shell'], 'paint': {'wall': [-0.1, 0.2, 1.0]}}}
    with pytest.raises(ValueError, match='linear RGB'):
        decode_layout(invalid)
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


def assert_backed(piece, scene):
    """Measure the back face in room coordinates, not the asset pivot."""
    from unienv_sim.assets.importers.primitives import rotation

    front = {'+x': [1, 0], '-x': [-1, 0], '+y': [0, 1], '-y': [0, -1]}[piece.item.front]
    facing = rotation(piece.quat)[:2, :2] @ front
    axis = np.argmax(abs(facing))
    side = np.sign(facing[axis])
    np.testing.assert_allclose(facing, np.eye(2)[axis] * side, atol=1e-12)
    wall = scene['size'][axis] / 2
    gap = wall + side * piece.bounds[int(side < 0), axis]
    assert 0.01 <= gap <= 0.03, (piece.name, facing, gap)
    return tuple(np.round(facing).astype(int))


@pytest.mark.parametrize('front', ('+x', '-x', '+y', '-y'))
def test_wall_alignment_all_walls(catalog, front):
    # Asymmetric G13 box with an off-centre pivot; a four-piece program
    # forces use of both side walls as well as the south camera wall.
    box = [[-0.2, -0.4, -0.03], [0.45, 0.23, 0.9]]
    tags = ('desk', 'cabinet', 'refrigerator', 'shelf')
    base = catalog.items[-1]
    items = tuple(replace(base, tags=[tag], front=front, bounds=box, swept=box) for tag in tags)
    program = replace(PROGRAMS['office'], furniture=tuple((tag, 1) for tag in tags), door=False, window=False)
    rng = Random(1)
    scene = shell(program, rng)
    pieces = furniture(program, scene, replace(catalog, items=items), rng)
    assert {assert_backed(p, scene) for p in pieces} == {(-1, 0), (1, 0), (0, -1), (0, 1)}
    corner = replace(base, tags=['end_tables'], front=front, bounds=box, swept=box)
    program = replace(program, furniture=(('end_tables', 4),))
    for p in furniture(program, scene, replace(catalog, items=(corner,)), rng):
        assert_backed(p, scene)
        gaps = np.array(scene['size'][:2]) / 2 - abs(p.bounds[:, :2]).max(0)
        assert np.all((0.01 <= gaps) & (gaps <= 0.03))


def test_continuous_counter_and_fridge(catalog):
    quotas = (('refrigerator', 1), ('pantry', 1), ('sink_base', 1))
    program = replace(PROGRAMS['kitchen'], furniture=quotas)
    pieces = []
    for (tag, _), front in zip(quotas, ('+x', '-y', '-x')):
        box = [[0.0, 0.0, 0.0], [0.65, 0.65, 1.8 if tag == 'refrigerator' else 0.9]]
        pieces.append(replace(catalog.items[-1], tags=[tag], front=front, bounds=box, swept=box))
    catalog = replace(catalog, items=tuple(pieces))
    for seed in range(8):
        rng = Random(seed)
        scene = shell(program, rng)
        row = furniture(program, scene, catalog, rng)
        assert [p.name for p in row] == ['refrigerator_0', 'pantry_0', 'sink_base_0']
        (facing,) = {assert_backed(p, scene) for p in row}
        along = 1 if facing[0] else 0
        for a, b in pairwise(row):
            assert 0 <= b.bounds[0, along] - a.bounds[1, along] <= 0.01
            assert separated(a.clearance, b.clearance, 0.0)
        assert row[1].bounds[1, 2] == row[2].bounds[1, 2]
    taller = replace(pieces[-1], bounds=[[0, 0, 0], [0.65, 0.65, 1.0]])
    with pytest.raises(ValueError, match='continuous'):
        furniture(program, scene, replace(catalog, items=(*pieces[:2], taller)), rng)


def test_palette_and_panel_flux(catalog):
    from unienv_sim.assets.importers.primitives import rotation
    from unienv_sim_procgen.room import look

    for key in ('material/oak_wood_planks', 'material/kitchen_wood'):
        catalog.media[key] = pin(key)
    for program in PROGRAMS.values():
        rooms, floors, walls = set(), set(), set()
        for seed in range(3):
            rng = Random(seed)
            scene = shell(program, rng)
            paint, materials, lights = look(program, scene, catalog, rng, seed)
            rooms.add(tuple(scene['size']))
            floors.add(materials['floor'])
            walls.add((materials['wall'], tuple(paint.get('wall', ()))))
            assert lights['dome'] == pin('hdri/kloofendal_48d_partly_cloudy')
            np.testing.assert_allclose(
                rotation(lights['sun']['pose']['quat'])[:, 2],
                [0.5412195, 0.3937266, 0.74300795],
                atol=1e-6,
            )
            lamps = lights['ceiling']
            assert 1 <= len(lamps) <= 2
            w, d, _ = scene['size']
            assert sum(lamp['power'] for lamp in lamps) * 0.65 / (w * d) == pytest.approx(program.lux, abs=0.1)
            assert materials['wall'] == pin('material/white_plaster_02') and 'wall' in paint
            if program.name != 'kitchen':
                assert materials['floor'] != pin('material/interior_tiles')
        assert len(rooms) == len(walls) == 3
        assert len(floors) == len(program.floors)


@pytest.mark.parametrize('anchor', ('desk', 'dining_table'))
@pytest.mark.parametrize('front', ('+x', '-y'))
def test_chair_faces_and_centres_on_work_surface(catalog, anchor, front):
    from unienv_sim.assets.importers.primitives import rotation

    surface = [[-0.38, -0.9, 0.0], [0.4, 0.87, 0.78]]
    seat = [[-0.25, -0.3, 0.0], [0.22, 0.22, 0.8]]
    base = catalog.items[-1]
    table = replace(base, tags=[anchor], bounds=surface, swept=surface)
    chair = replace(base, tags=['chair'], bounds=seat, swept=seat, front=front)
    catalog = replace(catalog, items=(table, chair))
    program = replace(PROGRAMS['office'], furniture=((anchor, 1), ('chair', 1)))
    for seed in range(6):
        rng = Random(seed)
        scene = shell(program, rng)
        desk, chair = furniture(program, scene, catalog, rng)
        normal = np.array(assert_backed(desk, scene))
        chair_front = rotation(chair.quat)[:2, :2] @ ([1, 0] if front == '+x' else [0, -1])
        np.testing.assert_allclose(chair_front, -normal, atol=1e-12)
        between = (chair.bounds.mean(0) - desk.bounds.mean(0))[:2]
        gap = between - normal * (np.ptp(chair.bounds, axis=0) + np.ptp(desk.bounds, axis=0))[:2] / 2
        np.testing.assert_allclose(gap, normal * 0.15, atol=1e-12)


def test_door_and_window_clear_with_trim():
    from unienv_sim_assets.layout import ProceduralShell

    for program in PROGRAMS.values():
        room = ProceduralShell(**shell(program, Random(0)))
        w, d, _ = room.size
        door_width, door_height = room.door
        width, height, sill = room.window
        openings = [
            np.array([[-door_width / 2, -d / 2 - 0.1, 0], [door_width / 2, -d / 2 + 0.1, door_height]]),
            np.array([[w / 2 - 0.1, -width / 2, sill], [w / 2 + 0.1, width / 2, sill + height]]),
        ]
        boxes = list(shell_boxes(room))
        # South-facing rays through the door meet an interior wall, not the sky.
        back = -d / 2 - 0.1 - room.hallway_depth
        assert room.hallway_depth > 1.0
        assert any(
            role == 'wall' and size[0] == w and pos[1] + size[1] / 2 == pytest.approx(back)
            for role, size, pos in boxes
        )
        assert sum(role == 'baseboard' for role, _, _ in boxes) >= 12
        for _, size, center in boxes:
            lo, hi = np.array(center) - np.array(size) / 2, np.array(center) + np.array(size) / 2
            for low, high in openings:
                assert np.any(np.minimum(hi, high) - np.maximum(lo, low) < 1e-9)


def test_prehung_door_fit_hinge_and_full_sweep(catalog):
    from unienv_sim_procgen.placement import entry_door

    frame = replace(
        catalog.items[-1],
        kind='fixture',
        tags=['door', 'hinge_west'],
        door_joint='leaf',
        bounds=[[-0.10, -0.5207, -1.052], [0.10, 0.5207, 1.051]],
        swept=[[-0.916, -0.56, -1.052], [0.10, 0.5207, 1.051]],
    )
    catalog = replace(catalog, items=(*catalog.items, frame))
    program = replace(PROGRAMS['office'], furniture=(('cabinet', 3),), door_ajar_deg=27.0)
    for seed in range(8):
        rng = Random(seed)
        scene = shell(program, rng, catalog)
        assert scene['door'] == [1.042, 2.104]
        south = -scene['size'][1] / 2
        door, *others = furniture(program, scene, catalog, rng)
        assert door.row()['initial_open'] == {'leaf': pytest.approx(0.7)}
        np.testing.assert_allclose(door.bounds[:, 0], [-0.5207, 0.5207])
        assert door.bounds[0, 2] == 0.0
        assert door.clearance[1, 1] == pytest.approx(south - 0.031 + 0.916)
        assert all(separated(door.clearance, p.clearance, program.walkway) for p in others)
        beyond_old_threshold = np.array([[-0.50, south + 0.78, 0.0], [-0.42, south + 0.82, 1.0]])
        assert separated(door.bounds, beyond_old_threshold, 0.0)
        assert not separated(door.clearance, beyond_old_threshold, 0.0)
    with pytest.raises(ValueError, match='hinge'):
        shell(replace(program, door_hinge='east'), rng, catalog)
    with pytest.raises(ValueError, match='casing'):
        entry_door(program, {**scene, 'door': [0.94, 2.15]}, catalog, rng)
    assert not entry_door(program, {'size': scene['size']}, catalog, rng)


def test_fitted_l_kitchen_with_wall_cabinets(catalog):
    from unienv_sim_procgen.placement import supports

    def module(tag, depth, width, height, travel):
        box = [[-depth / 2, -width / 2, 0.0], [depth / 2, width / 2, height]]
        return replace(
            catalog.items[-1],
            tags=[tag],
            kind='fixture',
            bounds=box,
            swept=[box[0], [depth / 2 + travel, width / 2, height]],
        )

    modules = (
        module('corner_120', 1.2, 1.2, 0.901, 0.0),
        module('base_60', 0.682, 0.60, 0.901, 0.25),
        module('drawers_60', 0.682, 0.6, 0.901, 0.44),
        module('sink_80', 0.682, 0.80, 0.909, 0.35),
        module('wall_60', 0.364, 0.60, 0.85, 0.26),
        module('refrigerator', 0.695, 0.93, 1.8, 0.72),
    )
    catalog = replace(catalog, items=modules)
    kitchen = PROGRAMS['kitchen']
    program = replace(kitchen, furniture=tuple(x for x in kitchen.furniture if x[0] != 'wall_art'))
    for seed in range(8):
        rng = Random(seed)
        scene = shell(program, rng, catalog)
        row = furniture(program, scene, catalog, rng)
        assert len(row) == 12
        for a, b in combinations(row, 2):
            assert separated(a.clearance, b.clearance, 0.0)
        for p in row:
            assert_backed(p, scene)
        corner, fridge = row[0], next(p for p in row if 'refrigerator' in p.item.tags)
        uppers = [p for p in row if 'wall_60' in p.item.tags]
        assert len(uppers) == 4 and all(p.bounds[0, 2] == 1.45 for p in uppers)
        bases = [p for p in row if p.position[2] == 0 and p is not corner]
        west = [p for p in bases if p.quat == corner.quat]
        north = [p for p in bases if p.quat != corner.quat]
        assert west[-1] is fridge and len(north) == 4
        for a, b in pairwise([corner, *west]):
            assert a.bounds[0, 1] - b.bounds[1, 1] == pytest.approx(0.002)
        for a, b in pairwise([corner, *north]):
            assert b.bounds[0, 0] - a.bounds[1, 0] == pytest.approx(0.002)
        surfaces = supports(row, scene)
        assert 'sink_80_0' not in surfaces
        center, size, _ = surfaces['base_60_0']
        assert center[2] == 0.901 and size[1] > 1.1
    with pytest.raises(ValueError, match='clearance'):
        furniture(program, {'size': [3.0, 3.0, 2.8]}, catalog, rng)
