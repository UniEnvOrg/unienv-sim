import json
from contextlib import closing
from dataclasses import replace
from itertools import combinations, pairwise
from random import Random
from types import SimpleNamespace

import numpy as np
import pytest
from unienv_sim import Pose, SceneSpec, make_world
from unienv_sim.assets import (
    Actuator,
    Asset,
    AssetIR,
    Box,
    CollisionGeom,
    ContactParams,
    Inertial,
    Joint,
    JointLimits,
    Link,
    PBRMaterial,
)
from unienv_sim_assets.layout import WALLS, decode_layout, pin_layout
from unienv_sim_collection.embodiments import (
    GEN3_STAND,
    IIWA14_STAND,
    UR5E_STAND,
    XARM7_STAND,
    gen3_workstation,
    iiwa14_workstation,
    ur5e_workstation,
    xarm7_workstation,
)
from unienv_sim_collection.scenes import build_room
from unienv_sim_collection.scenes.shell import shell_boxes, tiled_box
from unienv_sim_procgen import PROGRAMS, RoomCatalog, room
from unienv_sim_procgen.catalog import Item, canonical, inspect
from unienv_sim_procgen.placement import furniture, project, separated, shell
from unienv_sim_procgen.room import plan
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
        for key in (
            'material/white_plaster_02',
            'material/interior_tiles',
            'hdri/kloofendal_48d_partly_cloudy',
        )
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
    for invalid in (
        {'door_wall': 'sideways'},
        {'window_wall': recipe.shell.door_wall},
        {'window_offset': 3.0},
        {'door_offset': -4},
        {'door_offset': float('inf')},
    ):
        with pytest.raises(ValueError):
            decode_layout({**first, 'shell': {**first['shell'], **invalid}})
    original = {k: v for k, v in first['shell'].items() if not k.endswith(('_wall', '_offset'))}
    legacy = decode_layout({**first, 'shell': original}).shell
    assert (legacy.door_wall, legacy.window_wall, legacy.door_offset, legacy.window_offset) == (
        'south',
        'east',
        0,
        0,
    )
    first['physics']['block_0']['contacts']['base/box']['friction'].pop('source')
    with pytest.raises(ValueError, match='source'):
        decode_layout(first)


@pytest.fixture
def carton(tmp_path, monkeypatch):
    pid = 'objects/simready/food_processed_eggcontainer_a01'
    (tmp_path / 'package.json').write_text(json.dumps({'id': pid, 'kind': 'object', 'version': '0.1.2'}))
    links = (
        Link('world'),
        Link(
            'base',
            Inertial(1.0, inertia=(0.002, 0.002, 0.002, 0.0, 0.0, 0.0)),
            collisions=(CollisionGeom('box', Box((0.1,) * 3)),),
        ),
        Link(
            'lid',
            Inertial(0.05, inertia=(5e-5, 5e-5, 9e-5, 0.0, 0.0, 0.0)),
            collisions=(CollisionGeom('top', Box((0.1, 0.1, 0.01))),),
        ),
    )
    joints = (
        Joint('place', 'floating', 'world', 'base'),
        Joint(
            'hinge',
            'revolute',
            'base',
            'lid',
            origin=Pose((0.0, 0.0, 0.06)),
            pivot=(-0.05, 0.0, 0.0),
            axis=(0.0, 1.0, 0.0),
            limits=JointLimits(-3.0, 0.0),
            damping=0.01,
        ),
    )
    asset = Asset(AssetIR('carton', 'world', links, joints, scene_base='place'))
    monkeypatch.setattr(Asset, 'load', lambda path: asset)
    sidecar = {
        'tier': 'public',
        'frame': {'up': '+z', 'front': '+x'},
        'frame_check': {'bounds_m': [[-0.05, -0.05, -0.05], [0.05, 0.05, 0.065]]},
    }
    item = inspect(pin(pid), tmp_path, sidecar)
    assert item.articulated and not item.fixed
    return item, asset, sidecar


def test_swept_prop_support_and_headroom(carton, catalog):
    from unienv_sim_procgen.placement import NoFit, scatter

    item, _, _ = carton
    assert item.bounds[0][0] < -0.148  # open footprint, beyond the closed box
    assert item.swept[1][2] >= 0.16  # highest part of the arc, not either endpoint
    program = replace(PROGRAMS['kitchen'], furniture=(), scatter=(('egg_carton', 1),))
    props = replace(catalog, items=(item,))
    # A 15 cm square can fit the closed box, but not the swept footprint.
    with pytest.raises(NoFit):
        scatter(program, {'size': [0.35, 0.35, 0.3]}, [], props, Random(0))
    # A closed carton would fit under this ceiling; its lid would not.
    with pytest.raises(NoFit):
        scatter(program, {'size': [1.0, 1.0, 0.17]}, [], props, Random(0))
    placed, _ = scatter(program, {'size': [1.0, 1.0, 0.3]}, [], props, Random(0))
    assert placed[0].clearance[1, 2] > 0.21


def test_no_rigid_substitute_or_active_joint(carton, tmp_path, monkeypatch):
    item, asset, sidecar = carton
    ir = asset.ir
    root, hinge = ir.joints
    for invalid in (
        replace(ir, joints=(root, replace(hinge, type='fixed'))),
        replace(ir, joints=(root, replace(hinge, limits=None))),
        replace(ir, actuators=(Actuator('drive', 'hinge', kind='effort'),)),
        replace(ir, joints=(replace(root, origin=Pose((0.1, 0.0, 0.0))), hinge)),
    ):
        monkeypatch.setattr(Asset, 'load', lambda path, ir=invalid: Asset(ir))
        assert inspect(item.ref, tmp_path, sidecar) is None


def test_joint_excursion_during_hold():
    from unienv_sim_procgen.settle import stable_joints

    hinge = Joint('hinge', 'revolute', 'base', 'lid')
    slide = Joint('slide', 'prismatic', 'base', 'button')
    samples = np.zeros((101, 2))
    samples[50] = [0.05, 0.002]
    assert stable_joints([hinge, slide], samples)
    for column in range(2):
        motion = samples.copy()
        motion[51, column] = -0.0001
        assert not stable_joints([hinge, slide], motion)


def test_passive_prop_settle_and_replay(carton, catalog, tmp_path, monkeypatch):
    pytest.importorskip('mujoco')
    import importlib

    from unienv_sim.conformance.scenes import initialize

    item, asset, _ = carton
    material = tmp_path / 'material'
    material.mkdir()
    (material / 'package.json').write_text(
        json.dumps({'kind': 'material', 'metadata': {'physical_class': 'ceramic_tile'}})
    )
    monkeypatch.setattr('unienv_sim_procgen.settle.load', lambda ref, offline: asset)
    monkeypatch.setattr(
        importlib.import_module('unienv_sim_procgen.room'),
        'resolve',
        lambda ref, offline: SimpleNamespace(path=material),
    )
    program = replace(PROGRAMS['kitchen'], furniture=(), scatter=(('egg_carton', 1),))
    data = room(program, replace(catalog, items=(item,)), 42)
    row = data['objects']['egg_carton_0']
    assert row['mode'] == 'dynamic' and 'initial_open' not in row
    data['receptacles']['carton_top'] = {'entity': 'egg_carton_0', 'size': [0.1, 0.1, 0.01]}
    assert row['pose']['position'][2] == pytest.approx(0.05, abs=0.001)  # fell from .053
    monkeypatch.setattr('unienv_sim_assets.resolve', lambda ref: SimpleNamespace(path=tmp_path, ref=ref))
    monkeypatch.setattr('unienv_sim_assets.load', lambda ref: asset)
    monkeypatch.setattr('unienv_sim_collection.scenes.shell.lighting', lambda *args: None)
    monkeypatch.setattr('unienv_sim_collection.scenes.shell.surface', lambda *args: (PBRMaterial(), 1.0))
    with closing(make_world(SceneSpec(0.01), physics='mujoco', device='cpu', render=False)) as world:
        row['mode'] = 'fixed'
        with pytest.raises(ValueError, match='must be dynamic'):
            build_room(world, data)
        row['mode'] = 'dynamic'
        handle = build_room(world, data)
        assert not world.scene.robots and 'egg_carton_0' in handle.objects
        assert handle.receptacles['carton_top'].link == 'base'
        initialize(world)
        state = world.state()['egg_carton_0']
        np.testing.assert_allclose(state['joint_pos'], [[0.0]])
        world.write_state({'egg_carton_0': {'joint_pos': [[-0.5]]}})
        np.testing.assert_allclose(world.state()['egg_carton_0']['joint_pos'], [[-0.5]])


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
        along = [-facing[1], facing[0]]
        for a, b in pairwise(row):
            assert 0 <= project(b.bounds, along).min() - project(a.bounds, along).max() <= 0.01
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
            assert sum(lamp['power'] for lamp in lamps) * 0.65 / (w * d) == pytest.approx(
                program.lux, abs=0.1
            )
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

    for seed in range(20):
        room = ProceduralShell(**shell(PROGRAMS['office'], Random(seed)))
        openings = []
        for key in ('window', 'door'):
            along, sign = WALLS[getattr(room, key + '_wall')]
            across = 1 - along
            offset = getattr(room, key + '_offset')
            width, height, *sill = getattr(room, key)
            opening = np.zeros((2, 3))
            opening[:, along] = offset + np.array([-width / 2, width / 2])
            opening[:, across] = sign * room.size[across] / 2 + np.array([-0.1, 0.1])
            opening[:, 2] = np.array([0, height]) + (sill[0] if sill else 0)
            openings.append(opening)
        boxes = list(shell_boxes(room))
        # Looking through the doorway, the far end is enclosed.
        back = room.size[across] / 2 + 0.1 + room.hallway_depth
        assert room.hallway_depth > 1.0
        assert any(
            role == 'wall'
            and size[along] == room.size[along]
            and sign * pos[across] - size[across] / 2 == pytest.approx(back)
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
        along, sign = WALLS[scene['door_wall']]
        across = 1 - along
        offset = scene['door_offset']
        edge = scene['size'][across] / 2
        door, *others = furniture(program, scene, catalog, rng)
        assert door.row()['initial_open'] == {'leaf': pytest.approx(0.7)}
        np.testing.assert_allclose(door.bounds[:, along] - offset, [-0.5207, 0.5207])
        assert door.bounds[0, 2] == 0.0
        assert min(sign * door.clearance[:, across]) == pytest.approx(edge + 0.031 - 0.916)
        assert all(separated(door.clearance, p.clearance, program.walkway) for p in others)
        beyond_old_threshold = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
        beyond_old_threshold[:, along] = offset + np.array([-0.5, -0.42])
        beyond_old_threshold[:, across] = sign * (edge - 0.8) + np.array([-0.02, 0.02])
        assert separated(door.bounds, beyond_old_threshold, 0.0)
        assert not separated(door.clearance, beyond_old_threshold, 0.0)
    with pytest.raises(ValueError, match='hinge'):
        shell(replace(program, door_hinge='east'), rng, catalog)
    with pytest.raises(ValueError, match='casing'):
        entry_door(program, {**scene, 'door': [0.94, 2.15]}, catalog, rng)
    assert not entry_door(program, {'size': scene['size']}, catalog, rng)


def kitchen_modules(catalog):
    def module(tag, depth, width, height, travel):
        box = [[-depth / 2, -width / 2, 0.0], [depth / 2, width / 2, height]]
        return replace(
            catalog.items[-1],
            tags=[tag],
            kind='fixture',
            bounds=box,
            swept=[box[0], [depth / 2 + travel, width / 2, height]],
        )

    return (
        module('corner_120', 1.2, 1.2, 0.901, 0.0),
        module('base_60', 0.682, 0.60, 0.901, 0.25),
        module('drawers_60', 0.682, 0.6, 0.901, 0.44),
        module('sink_80', 0.682, 0.80, 0.909, 0.35),
        module('wall_60', 0.364, 0.60, 0.85, 0.26),
        module('refrigerator', 0.695, 0.93, 1.8, 0.72),
    )


def test_fitted_l_kitchen_with_wall_cabinets(catalog):
    from unienv_sim_procgen.placement import supports

    catalog = replace(catalog, items=kitchen_modules(catalog))
    kitchen = PROGRAMS['kitchen']
    program = replace(
        kitchen, door=False, window=False, furniture=tuple(x for x in kitchen.furniture if x[0] != 'wall_art')
    )
    assert_repeatable(replace(program, scatter=()), catalog)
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
        front = np.array(assert_backed(corner, scene))
        tangent = np.array([front[1], -front[0]])
        for run, direction in ((west, tangent), (north, front)):
            along = np.argmax(abs(direction))
            for a, b in pairwise([corner, *run]):
                assert project(b.bounds, direction).min() - project(
                    a.bounds, direction
                ).max() == pytest.approx(0.002)
            # Each return has a continuous pair directly over two matching bases.
            a, b = [p for p in uppers if p.quat == run[0].quat]
            assert abs(a.bounds.mean(0)[along] - b.bounds.mean(0)[along]) == pytest.approx(0.602)
            for upper in (a, b):
                assert any(np.allclose(upper.bounds[:, along], base.bounds[:, along]) for base in run)
        surfaces = supports(row, scene)
        assert 'sink_80_0' not in surfaces
        center, size, _ = surfaces['base_60_0']
        assert center[2] == 0.901 and size[np.argmax(abs(tangent))] > 1.1
    with pytest.raises(ValueError, match='clearance'):
        furniture(program, {'size': [3.0, 3.0, 2.8]}, catalog, rng)


def assert_repeatable(program, catalog):
    def generate():
        rng = Random(42)
        scene, pieces, props, supports = plan(program, catalog, rng, 42)
        return canonical([scene, {p.name: p.row() for p in pieces + props}, supports]).encode()

    assert generate() == generate()


def furnishing(catalog, tag, size, *, pid=None, travel=0, table=False):
    x, y, z = size
    box = [[-x / 2, -y / 2, 0], [x / 2, y / 2, z]]
    return replace(
        catalog.items[-1],
        ref=pin('fixtures/molmospaces/' + (pid or tag)),
        kind='fixture',
        tags=[tag, 'table'] if table else [tag],
        bounds=box,
        swept=[box[0], [x / 2 + travel, y / 2, z]],
    )


def test_bedside_alignment_and_drawer_sweeps(catalog):
    bed = furnishing(catalog, 'bed', (2.09, 1.44, 0.72))
    nightstand = furnishing(catalog, 'nightstand', (0.43, 0.46, 0.54), travel=0.285, table=True)
    dresser = furnishing(catalog, 'dresser', (0.51, 0.96, 0.88), travel=0.35, table=True)
    wardrobe = furnishing(catalog, 'wardrobe', (0.57, 1.74, 2.29))
    rug = replace(furnishing(catalog, 'rug', (1.49, 0.50, 0.01)), front='none')
    lamp = replace(catalog.items[0], tags=['lamp'], fixed=True)
    door = replace(
        furnishing(catalog, 'door', (0.20, 1.04, 2.10)),
        tags=['door', 'hinge_west'],
        door_joint='leaf',
        swept=[[-0.92, -0.56, 0], [0.1, 0.52, 2.1]],
    )
    catalog = replace(catalog, items=(bed, nightstand, dresser, wardrobe, rug, lamp, door))
    bedroom = PROGRAMS['bedroom']
    program = replace(bedroom, furniture=bedroom.furniture[:-1], scatter=(('lamp', 2),))
    assert_repeatable(program, catalog)
    for seed in range(8):
        rng = Random(seed)
        scene, pieces, lamps, _ = plan(program, catalog, rng, seed)
        entry, frame, left, right, closet, chest, mat = pieces
        assert assert_backed(frame, scene) == assert_backed(left, scene) == assert_backed(right, scene)
        assert_backed(closet, scene)
        assert_backed(chest, scene)
        front = np.array(assert_backed(frame, scene))
        along = [-front[1], front[0]]
        for a, b in ((left, frame), (frame, right)):
            assert project(b.bounds, along).min() - project(a.bounds, along).max() == pytest.approx(0.08)
        assert project(mat.bounds, front).min() > project(frame.bounds, front).max()
        travel = project(left.clearance, front).max() - project(left.bounds, front).max()
        assert travel == pytest.approx(0.285)
        assert all(separated(a.clearance, b.clearance, 0) for a, b in combinations(pieces, 2))
        assert all(separated(entry.clearance, p.clearance, program.walkway) for p in pieces[1:])
        for side in (left, right):
            assert any(np.allclose(obj.bounds.mean(0)[:2], side.bounds.mean(0)[:2]) for obj in lamps)
    # Closed boxes fit, but opening this drawer would cross the rug and door.
    long_slide = replace(nightstand, swept=[nightstand.bounds[0], [4.5, 0.23, 0.54]])
    impossible = replace(catalog, items=(bed, long_slide, dresser, wardrobe, rug, lamp, door))
    with pytest.raises(ValueError, match='cannot fit'):
        furniture(program, scene, impossible, Random(0))


def test_dining_uses_highest_compatible_patch_per_fixture(catalog):
    from unienv_sim_procgen.placement import NoFit, dining_group

    table = furnishing(catalog, 'dining_table', (1, 1.47, 0.75), pid='dining_table_203_1', table=True)
    chair = furnishing(catalog, 'dining_chair', (0.46, 0.40, 1.03), pid='chair_203_1')

    def patched(item, version):
        return replace(item, ref=item.ref.replace('@0.1.0', '@' + version))

    def group(items):
        return dining_group(PROGRAMS['dining'], {'size': [6, 6, 3]}, replace(catalog, items=items), Random(0), [])

    newest_table = patched(table, '0.1.10')
    newest_chair = patched(chair, '0.1.1')
    items = (newest_table, newest_chair, table, chair, patched(table, '0.1.9'), patched(chair, '0.2.0'))
    for order in (items, items[::-1]):
        top, *seats = group(order)
        assert top.item == newest_table
        assert [seat.item for seat in seats] == [newest_chair] * 6
    with pytest.raises(NoFit):
        group((table, patched(chair, '0.2.0')))


@pytest.mark.parametrize('table_id,chair_id', [('203_1', '203_1'), ('204_1', '203_3')])
def test_centred_matched_dining_set_and_settings(catalog, table_id, chair_id):
    from unienv_sim.assets.importers.primitives import rotation
    from unienv_sim_procgen.placement import scatter

    length = 1.47 if table_id == '203_1' else 1.82
    table = furnishing(catalog, 'dining_table', (1, length, 0.75), pid='dining_table_' + table_id, table=True)
    chair = furnishing(catalog, 'dining_chair', (0.46, 0.40, 1.03), pid='chair_' + chair_id)
    other_id = '203_3' if chair_id == '203_1' else '203_1'
    other = replace(chair, ref=pin('fixtures/molmospaces/chair_' + other_id))
    plate = replace(catalog.items[0], tags=['plate'])
    catalog = replace(catalog, items=(table, other, chair, plate))
    dining = PROGRAMS['dining']
    program = replace(dining, furniture=dining.furniture[:2], scatter=(('plate', 6),))
    assert_repeatable(program, catalog)
    rng = Random(1)
    scene = shell(program, rng)
    pieces = furniture(program, scene, catalog, rng)
    top, *seats = pieces
    np.testing.assert_allclose(top.bounds.mean(0)[:2], 0.0)
    assert len(seats) == 6 and all(s.item == chair for s in seats)
    assert all(separated(a.clearance, b.clearance, 0.05) for a, b in combinations(seats, 2))
    props, _ = scatter(program, scene, pieces, catalog, rng)
    assert len(props) == len(seats)
    for seat, setting in zip(seats, props):
        facing = rotation(seat.quat)[:2, 0]
        centre = seat.bounds.mean(0)[:2]
        axis = np.argmax(abs(facing))
        assert facing @ centre < 0
        assert abs(centre[1 - axis]) == pytest.approx(
            length / 4 if axis != np.argmax(np.ptp(top.bounds[:, :2], axis=0)) else 0
        )
        tuck = (seat.bounds[:, :2] @ facing).max() - (top.bounds[:, :2] @ facing).min()
        assert tuck == pytest.approx(0.14)
        assert setting.bounds.mean(0)[1 - axis] == pytest.approx(centre[1 - axis])
        assert setting.bounds[0, 2] == pytest.approx(top.bounds[1, 2] + 0.003)
        assert np.all(abs(setting.bounds[:, :2]) < top.bounds[1, :2])
    with pytest.raises(ValueError, match='matched'):
        furniture(program, scene, replace(catalog, items=(table, other)), rng)
    with pytest.raises(ValueError, match='clearance'):
        furniture(program, {**scene, 'size': [5, 2.5, 3]}, catalog, rng)


def test_tv_opposes_sofa_and_shelving_fits(catalog):
    sofa = furnishing(catalog, 'sofa', (0.94, 2.28, 0.85))
    tv = furnishing(catalog, 'tv_stand', (0.35, 1.02, 0.715))
    shelves = furnishing(catalog, 'shelving_unit', (0.24, 1.10, 1.00))
    catalog = replace(catalog, items=(sofa, tv, shelves))
    program = replace(PROGRAMS['living_room'], furniture=(('sofa', 1), ('tv_stand', 1), ('shelving_unit', 1)))
    assert_repeatable(replace(program, scatter=()), catalog)
    rng = Random(2)
    scene = shell(program, rng)
    seat, stand, shelf = furniture(program, scene, catalog, rng)
    front = np.array(assert_backed(seat, scene))
    np.testing.assert_allclose(assert_backed(stand, scene), -front)
    diff = (stand.bounds.mean(0) - seat.bounds.mean(0))[:2]
    np.testing.assert_allclose(diff, front * np.linalg.norm(diff), atol=1e-10)
    assert_backed(shelf, scene)
    assert all(separated(p.clearance, shelf.clearance, program.walkway) for p in (seat, stand))
    # Missing optional pieces never force an unrelated fallback facing.
    assert len(furniture(program, scene, replace(catalog, items=(sofa,)), rng)) == 1


def test_dresser_props_clear_projecting_window_sill(catalog):
    from math import pi

    from unienv_sim_procgen.placement import floor_piece, scatter

    # The low sideboard fits under the window. A large prop in a rear
    # corner of its top would clip the sill, even with the support inset.
    dresser = furnishing(catalog, 'dresser', (0.508, 0.96, 0.88), table=True)
    cabinet = floor_piece('dresser_0', dresser, pi, np.array([2.5 - 0.024 - 0.254, 0]))
    planter = furnishing(catalog, 'planter', (0.29, 0.20, 0.2))
    catalog = replace(catalog, items=(dresser, planter))
    program = replace(PROGRAMS['bedroom'], scatter=(('planter', 1),))
    scene = {'size': [5, 5, 3], 'window': [1.65, 1.3, 0.96], 'baseboard': 0.095}
    for seed in range(12):
        (prop,), _ = scatter(program, scene, [cabinet], catalog, Random(seed))
        assert prop.bounds[1, 0] < 2.5 - 0.06


@pytest.mark.parametrize(
    'name,anchors',
    [
        ('bedroom', ('bed', 'wardrobe')),
        ('dining', ('dresser',)),
        ('kitchen', ('refrigerator', 'sink_80')),
        ('living_room', ('sofa', 'tv_stand')),
        ('office', ('desk',)),
    ],
)
def test_twenty_seed_variety(catalog, name, anchors):
    """Use the real programs and planning path, with small offline stand-ins."""
    from unienv_sim_procgen.placement import opening_space

    program = PROGRAMS[name]
    door = replace(
        furnishing(catalog, 'door', (0.2, 1.04, 2.1)),
        tags=['door', 'hinge_west'],
        door_joint='leaf',
        swept=[[-0.92, -0.56, 0], [0.10, 0.52, 2.1]],
    )
    items = [
        door,
        *kitchen_modules(catalog),
        furnishing(catalog, 'bed', (2.09, 1.44, 0.72)),
        furnishing(catalog, 'wardrobe', (0.57, 1.74, 2.29)),
        furnishing(catalog, 'nightstand', (0.43, 0.46, 0.54), travel=0.285, table=True),
        furnishing(catalog, 'dresser', (0.51, 0.96, 0.88), travel=0.35, table=True),
        replace(furnishing(catalog, 'rug', (1.49, 0.50, 0.01)), front='none'),
        furnishing(catalog, 'dining_table', (1, 1.47, 0.75), pid='dining_table_203_1', table=True),
        furnishing(catalog, 'dining_chair', (0.46, 0.40, 1.03), pid='chair_203_1'),
        furnishing(catalog, 'sofa', (0.94, 1.48, 0.85)),
        furnishing(catalog, 'tv_stand', (0.35, 1.02, 0.715)),
        furnishing(catalog, 'armchair', (0.90, 0.71, 1.02)),
        furnishing(catalog, 'end_tables', (0.44, 0.56, 0.58), table=True),
        furnishing(catalog, 'shelving_unit', (0.24, 1.1, 1)),
        replace(furnishing(catalog, 'coffee_tables', (1, 0.55, 0.42), table=True), front='none'),
        furnishing(catalog, 'desk', (0.83, 1.82, 0.79)),
        furnishing(catalog, 'chair', (0.55, 0.48, 0.98)),
        furnishing(catalog, 'cabinet', (0.42, 1.21, 0.92), travel=0.31),
        replace(furnishing(catalog, 'wall_art', (0.04, 0.51, 0.75)), category='wall_mounted'),
    ]
    for tag, _ in program.scatter:
        items.append(replace(catalog.items[0], tags=[tag], ref=pin('objects/' + tag)))
    catalog = replace(catalog, items=tuple(items))
    arrangements, shapes, decor = set(), set(), set()
    scenes = []
    for seed in range(20):
        scene, placed, objects, _ = plan(program, catalog, Random(seed), seed)
        scenes.append(scene)
        pieces = {p.name: p for p in placed}
        fronts = tuple(assert_backed(pieces[tag + '_0'], scene) for tag in anchors)
        arrangements.add(fronts)
        decor.add(sum('wall_art' in p.item.tags for p in placed))
        assert scene['door_wall'] != scene['window_wall']
        window = opening_space(scene, 'window')
        for p in placed + objects:
            assert separated(p.clearance, window, 0)
            if p.name != 'door_0':
                assert separated(p.clearance, pieces['door_0'].clearance, 0.02)
        if name == 'kitchen':
            n_corners = sum('corner_120' in p.item.tags for p in placed)
            shapes.add((n_corners, np.dot(*fronts)))
            assert all(separated(a.clearance, b.clearance, 0) for a, b in combinations(placed, 2))
            fridge = pieces['refrigerator_0']
            front = fronts[0]
            along = [front[1], -front[0]]
            # The adjoining run ends with the fridge on its free -Y side.
            row = [
                p
                for p in placed
                if p is not fridge
                and p.name.startswith(('base_60', 'drawers_60', 'sink_80'))
                and assert_backed(p, scene) == front
            ]
            gap = project(fridge.bounds, along).min() - max(project(p.bounds, along).max() for p in row)
            assert gap == pytest.approx(0.002)
    assert len(arrangements) >= 3 and len(decor) > 1
    assert len({s['door_wall'] for s in scenes}) >= 3
    assert len({s['window_wall'] for s in scenes}) >= 3
    assert np.ptp([s['door_offset'] for s in scenes]) > 1
    if name == 'kitchen':
        assert shapes == {(0, 1), (0, -1), (1, 0), (2, 0)}  # I, galley, L, U
    for axis, (lo, hi) in enumerate((program.width, program.depth)):
        sizes = [s['size'][axis] for s in scenes]
        assert lo <= min(sizes) <= lo + 0.1 * (hi - lo)
        assert hi >= max(sizes) >= hi - 0.1 * (hi - lo)


def pendant(catalog, drop):
    box = [[-0.2, -0.2, -drop / 2], [0.2, 0.2, drop / 2]]
    return replace(
        catalog.items[-1],
        ref=pin('objects/abo/pendant'),
        category='ceiling_mounted',
        tags=['lamp'],
        bounds=box,
        swept=box,
        mount=[0.1, -0.1, drop / 2],
    )


@pytest.mark.parametrize('tag,clearance', [('dining_table', 1.5), ('coffee_tables', 2.0), ('bed', 2.0)])
def test_ceiling_anchor_and_clearance(catalog, tag, clearance):
    from unienv_sim_procgen.placement import ceiling_items, floor_piece

    anchor = furnishing(catalog, tag, (1.6, 0.8, 0.75))
    target = floor_piece(tag + '_0', anchor, 0.0, np.array([0.6, 0.4]))
    scene = {'size': [4, 4, 3]}
    program = PROGRAMS['dining']
    light = pendant(catalog, 3 - clearance)
    too_long = pendant(catalog, 3 - clearance + 0.001)
    assert not ceiling_items(program, scene, [target], [too_long], Random(0))
    (placed,) = ceiling_items(program, scene, [target], [light, too_long], Random(0))
    np.testing.assert_allclose(placed.position + light.mount, [0.6, 0.4, 3.0])
    assert placed.quat == (1, 0, 0, 0) and placed.row()['mode'] == 'fixed'
    assert placed.bounds[0, 2] == pytest.approx(clearance)


def test_ceiling_default_limit_and_scatter_isolation(catalog):
    table = furnishing(catalog, 'dining_table', (1.2, 0.8, 0.75), table=True)
    lamp = replace(catalog.items[0], tags=['lamp'], fixed=True)
    light = pendant(catalog, 0.4)
    pool = replace(catalog, items=(table, light, lamp))
    program = replace(PROGRAMS['office'], furniture=(('dining_table', 2),), scatter=(('lamp', 1),))
    for prog, count in (
        (program, 1),
        (replace(program, max_ceiling_items=0), 0),
        (replace(program, max_ceiling_items=2), 2),
    ):
        _, fixed, props, _ = plan(prog, pool, Random(2), 2)
        assert [p.item for p in props] == [lamp]
        assert [p.name for p in fixed[2:]] == [f'ceiling_light_{i}' for i in range(count)]


def test_ceiling_centre_rejects_walls_and_door_sweep(catalog):
    from unienv_sim_procgen.placement import ceiling_items, entry_door

    program = replace(PROGRAMS['office'], door_ajar_deg=0)
    scene = {'size': [3, 1.9, 3], 'door': [1.04, 2.1]}
    light = pendant(catalog, 1.0)
    (placed,) = ceiling_items(program, scene, [], [light], Random(0))
    np.testing.assert_allclose(placed.position + light.mount, [0, 0, 3])
    assert not ceiling_items(program, scene, [], [pendant(catalog, 1.001)], Random(0))
    assert not ceiling_items(program, {'size': [0.5, 3, 3]}, [], [light], Random(0))
    door = replace(
        furnishing(catalog, 'door', (0.2, 1.04, 2.1)),
        tags=['door', 'hinge_west'],
        door_joint='leaf',
        swept=[[-0.92, -0.56, 0], [0.1, 0.52, 2.1]],
    )
    entry = entry_door(program, scene, replace(catalog, items=(door,)), Random(0))
    assert separated(entry.bounds, placed.bounds, 0.0)
    assert not separated(entry.clearance, placed.bounds, 0.0)
    assert not ceiling_items(program, scene, [entry], [light], Random(0))


def assert_wall_mount(p, scene):
    from unienv_sim.assets.importers.primitives import rotation

    rot = rotation(p.quat)
    mount = p.position + rot @ p.item.mount
    normal = -rot[:, 0]
    axis = np.argmax(abs(normal))
    assert 1.5 <= mount[2] <= 2.0
    assert mount @ normal == pytest.approx(scene['size'][axis] / 2 - 0.002, abs=1e-6)
    assert p.row()['mode'] == 'fixed'


def test_wall_light_quota_height_and_sweeps(catalog):
    art = replace(furnishing(catalog, 'wall_art', (0.04, 0.68, 0.8)), category='wall_mounted')
    light = replace(
        furnishing(catalog, 'wall_light', (0.2, 0.2, 0.6)),
        kind='object',
        category='wall_mounted',
        mount=[-0.1, 0, 0.05],  # mounting plate well below the shade centre
    )
    door = replace(
        furnishing(catalog, 'door', (0.2, 1.04, 2.1)),
        tags=['door', 'hinge_west'],
        door_joint='leaf',
        swept=[[-0.92, -0.56, 0], [0.1, 0.52, 2.1]],
    )
    pool = replace(catalog, items=(art, light, door))
    for seed in range(8):
        rng = Random(seed)
        program = replace(PROGRAMS['office'], furniture=(('wall_light', 3), ('wall_art', 2)))
        scene = shell(program, rng, pool)
        pieces = furniture(program, scene, pool, rng)
        assert [p.item for p in pieces] == [door, art, art, light, light]
        for p in pieces[-2:]:
            assert_wall_mount(p, scene)
            assert all(separated(p.bounds, other.clearance, 0.0) for other in pieces if p is not other)


@pytest.mark.parametrize(
    'sku,digest,material',
    [
        ('b071f6w28t', '6f20c41a9f8b743a5b28e71958c4fc12e2814e94ad30dc9e2354fdf22fe96db5', 'steel'),
        ('b071hsmwgb', '2800d2bdd3ac3e9252a2611205103d55e319a71c89a89cb39b5bc17a05172934', 'steel'),
        ('b07dbhkfzp', '410e537641ce162140d6d9970023c57df5f1092f9fe8f4220538154537d8456a', 'glass'),
        ('b075hr1xb1', '9e1376d65094524bdc6f7dc07e939a21144e66fb69df72d5b656b1b39348ba6b', 'glass'),
    ],
)
def test_pinned_abo_mounted_lights(tmp_path, catalog, sku, digest, material):
    import os

    from unienv_sim_procgen.placement import ceiling_items, floor_piece

    if os.getenv('UNIENV_TEST_ABO_LIGHTS') != '1':
        pytest.skip('Set UNIENV_TEST_ABO_LIGHTS=1 with a primed public ABO .26 and .41 cache')
    pid = f'objects/abo/{sku}'
    row = {'kind': 'object', 'digest': 'sha256:' + digest}
    index = {'schema': 1, 'tier': 'public', 'packages': {pid: {'0.1.0': row}}}
    pool = RoomCatalog.build(index, tmp_path, offline=True)
    (light,) = pool.items
    assert light.fixed and light.material == material
    program = replace(PROGRAMS['dining'], furniture=())
    scene = {'size': [4, 4, 2.7]}
    if sku == 'b075hr1xb1':
        assert light.tags == ['wall_light']
        a, b = furniture(program, scene, pool, Random(0))
        assert_wall_mount(a, scene)
        assert_wall_mount(b, scene)
    else:
        table = furnishing(catalog, 'dining_table', (1.6, 1.0, 0.75))
        anchor = floor_piece('table', table, 0, np.array([0.5, 0.0]))
        (p,) = ceiling_items(program, scene, [anchor], pool.items, Random(0))
        np.testing.assert_allclose(p.position + light.mount, [0.5, 0, 2.7])
        assert p.bounds[1, 2] <= 2.700101
        if sku in ('b071hsmwgb', 'b071f6w28t'):
            assert not ceiling_items(program, scene, [], pool.items, Random(0))


@pytest.mark.parametrize('turn', [0, np.pi / 2])
def test_mug_inset_at_exposed_counter_ends(catalog, turn):
    from unienv_sim_procgen.placement import floor_piece, scatter, supports

    base = furnishing(catalog, 'base_60', (0.68, 0.60, 0.90))
    counter = floor_piece('base_60_1', base, turn, np.zeros(2))
    mug = replace(catalog.items[0], tags=['mug'])
    catalog = replace(catalog, items=(base, mug))
    program = replace(PROGRAMS['kitchen'], scatter=(('mug', 1),))
    scene = {'size': [5, 5, 3]}
    center, size, _ = supports([counter], scene)[counter.name]
    axis = 0 if turn else 1
    for seed in range(8):
        (prop,), _ = scatter(program, scene, [counter], catalog, Random(seed))
        assert np.all(abs(prop.bounds[:, axis] - center[axis]) <= size[axis] / 2 - 0.20)


@pytest.mark.parametrize('turn', [0, np.pi / 2, np.pi, -np.pi / 2])
def test_cabinet_support_clips_handle_overhang_on_front_only(catalog, turn):
    from unienv_sim_procgen.placement import floor_piece, rotation, supports

    item = replace(catalog.items[1], bounds=[[-0.209179, -0.606605, 0], [0.203414, 0.606602, 0.903]])
    for version, end in [('0.1.0', 0.178414), ('0.2.0', 0.175900), ('0.2.1', 0.175900)]:
        ref = pin('fixtures/molmospaces/ikeacabinet_1').replace('0.1.0', version)
        piece = floor_piece('cabinet', replace(item, ref=ref), turn, np.array([0.2, -0.5]))
        center, size, _ = supports([piece], {'size': [4, 4, 2.7]})['cabinet']
        axes = rotation(piece.quat)[:2, :2].T
        local = axes @ (center[:2] - piece.position[:2])
        half = abs(axes) @ size / 2
        np.testing.assert_allclose(local + half, [end, 0.581602])
        np.testing.assert_allclose(local - half, [-0.184179, -0.581605])


def test_pinned_ikeacabinet_support_matches_each_top_hull(tmp_path):
    import os

    from unienv_sim.state.kinematics import link_pose_map
    from unienv_sim_assets import load
    from unienv_sim_procgen.catalog import transform
    from unienv_sim_procgen.placement import floor_piece, supports

    if os.getenv('UNIENV_TEST_IKEACABINET') != '1':
        pytest.skip('Set UNIENV_TEST_IKEACABINET=1 with the public ikeacabinet_1@0.2.0 cache')
    pid = 'fixtures/molmospaces/ikeacabinet_1'
    digest = 'sha256:c4fd7bdbb01f176c45cb810f9eab54be98eb5b20c3d52070fc0e7faa7d0ce638'
    row = {'kind': 'fixture', 'digest': digest}
    index = {'schema': 1, 'tier': 'public', 'packages': {pid: {'0.2.0': row}}}
    (item,) = RoomCatalog.build(index, tmp_path, offline=True).items
    cabinet = floor_piece('cabinet', item, 0, np.zeros(2))
    center, size, _ = supports([cabinet], {'size': [4, 4, 2.7]})['cabinet']
    assert center[0] + size[0] / 2 - cabinet.position[0] == pytest.approx(0.175900, abs=1e-6)
    top = center[2] - cabinet.position[2]
    assert top == pytest.approx(0.903001, abs=0.00025)
    ir = load(item.ref, offline=True).ir
    poses = link_pose_map(ir, {})
    expected = {f'skruvby_sideboard_cabinet_collision_{i}' for i in (0, 2, 4, 6, 8, 19)}
    for link in ir.links:
        for geom in link.collisions:
            if geom.name in expected:
                vertices = transform(transform(geom.geometry.vertices, geom.origin), poses[link.name])
                assert vertices[:, 2].max() == pytest.approx(top, abs=0.00025)
                assert np.count_nonzero(abs(vertices[:, 2] - top) < 0.00025) >= 4
                expected.remove(geom.name)
    assert not expected


def test_sole_case_review_does_not_extend_to_other_articulated_props(carton, tmp_path):
    _, _, sidecar = carton

    def reviewed(name, version):
        pid = 'objects/simready/' + name
        (tmp_path / 'package.json').write_text(json.dumps({'id': pid, 'kind': 'object', 'version': version}))
        return inspect(pin(pid).replace('@0.1.0', '@' + version), tmp_path, sidecar)

    for version in ('0.1.3', '0.2.0', '0.2.1'):
        case = reviewed('instrument_storage_a01', version)
        assert case.articulated and not case.fixed and 'sliding_case' in case.tags
    assert reviewed('instrument_storage_a01', '0.3.0') is None
    assert reviewed('food_processed_eggcontainer_a01', '0.2.0') is None


@pytest.fixture
def station_catalog(catalog, tmp_path, monkeypatch):
    pytest.importorskip('mujoco')
    import importlib

    (tmp_path / 'package.json').write_text(
        json.dumps({'kind': 'material', 'metadata': {'physical_class': 'ceramic_tile'}})
    )
    monkeypatch.setattr(
        importlib.import_module('unienv_sim_procgen.room'),
        'resolve',
        lambda ref, offline: SimpleNamespace(path=tmp_path),
    )
    monkeypatch.setattr('unienv_sim_collection.scenes.shell.lighting', lambda *args: None)
    monkeypatch.setattr('unienv_sim_collection.scenes.shell.surface', lambda *args: (PBRMaterial(), 1.0))
    return catalog


def test_single_station_hash_compatibility():
    from dataclasses import asdict

    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_procgen import WorkstationSpec

    for factory, digest in (
        (marvin_ccs_696_workstation, '24346fe58fe778e15f6e70780ba39e730236d485a2b26d299716cbc26d47feb4'),
        (ur5e_workstation, '37512096f8526bc3edbd8be4478900c2882e06aaaa31a23bbabd81ce1219ed9d'),
        (xarm7_workstation, 'df165cb16c9d4fca6c1dc30ee11cc747391ed27d168bd1b77baa3652710db386'),
    ):
        spec = factory(table_probability=0)
        legacy = asdict(spec)
        assert legacy.pop('mounts') == ()
        assert WorkstationSpec.from_dict(legacy) == spec
        assert spec._digest() == digest


@pytest.mark.parametrize('kind', ['kitchen', 'office'])
@pytest.mark.parametrize(
    'factory,stand,setback,radius',
    [
        (ur5e_workstation, UR5E_STAND, 0.320, 0.076),
        (xarm7_workstation, XARM7_STAND, 0.220, 0.095),
        (gen3_workstation, GEN3_STAND, 0.220, 0.055),
        (iiwa14_workstation, IIWA14_STAND, 0.245, 0.151),
    ],
)
def test_bare_arm_station(station_catalog, kind, factory, stand, setback, radius):
    from dataclasses import asdict

    from unienv_sim.conformance.scenes import initialize
    from unienv_sim_collection.scenes import workstation_stand
    from unienv_sim_procgen import WorkstationSpec

    spec = factory(table_probability=0)
    assert WorkstationSpec.from_dict(json.loads(canonical(asdict(spec)))) == spec
    assert spec.setback == setback and spec.base_z_range == spec.surface_height == stand['height_range']
    half_width = 0.423 if factory is gen3_workstation else 0.25
    assert spec.swept[0].y == (-half_width, half_width)
    assert spec.min_free == (0.95, 0.55) and len(spec.footprint) == 64
    np.testing.assert_allclose(np.linalg.norm(spec.footprint, axis=1), 0.2)
    assert [v.clip_wall for v in spec.swept] == [False, True, True, False]
    assert spec.approach.z[1] == ('base', 0.0)
    program = replace(PROGRAMS[kind], furniture=(), scatter=(), floors=('interior_tiles',), workstation=spec)
    data = room(program, station_catalog, 0)
    (ws,) = decode_layout(data, pinned=True).workstations
    assert not ws.mounts and 'mounts' not in data['workstations'][0]
    assert ws.top.z == ws.base.z == 0.75
    assert len(ws.swept) == 4
    with closing(make_world(SceneSpec(0.01), physics='mujoco', render=False)) as world:
        with pytest.raises(ValueError, match='height range'):
            workstation_stand(world, ws, name='too_short', height_range=(0.9, 1.3))
        workstation_stand(world, ws, name='pedestal', **stand)
        initialize(world)
        foot, column, sleeve, collar = world.asset_ir('pedestal').links[0].collisions
        assert sleeve.geometry.radius == radius + .010 and collar.geometry.radius == radius + .014
        assert foot.geometry.radius == 0.2 and column.geometry.radius == radius
        assert foot.geometry.length + column.geometry.length == pytest.approx(ws.base.z - ws.floor_z)


@pytest.mark.parametrize('kind', ['kitchen', 'office'])
@pytest.mark.parametrize(
    'factory,stand,half,setback,angle,below_xmax',
    [
        (ur5e_workstation, UR5E_STAND, 0.250, 0.395, 0, 0.250),
        (xarm7_workstation, XARM7_STAND, 0.225, 0.220, 20, 0.250),
        (gen3_workstation, GEN3_STAND, 0.300, 0.295, 10, 0.416),
        (iiwa14_workstation, IIWA14_STAND, 0.350, 0.220, 0, 0.512),
    ],
)
def test_dual_arm_station(station_catalog, kind, factory, stand, half, setback, angle, below_xmax):
    from dataclasses import asdict

    from unienv_sim.assets.importers.primitives import compose_pose, inverse
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim_collection.scenes import workstation_stand
    from unienv_sim_procgen import WorkstationSpec
    from unienv_sim_procgen.placement import yaw

    spec = factory(dual=True)
    single = factory()
    for key in ('table_probability', 'table_size_range', 'table_height_range'):
        assert getattr(spec, key) == getattr(single, key)
    sampled = factory(dual=True, table_probability=1, table_height_range=(0.73, 0.77),
                      table_size_range=((1.10, 1.20), (0.65, 0.75)))
    assert sampled.table_probability == 1
    assert sampled.table_height_range == (0.73, 0.77)
    assert sampled.table_size_range == ((1.10, 1.20), (0.65, 0.75))
    assert factory(dual=True, table_probability=0).table_size_range is None
    assert WorkstationSpec.from_dict(json.loads(canonical(asdict(spec)))) == spec
    left, right = spec.mounts
    assert (left.name, right.name) == ('left', 'right')
    assert spec.setback == setback
    assert left.xy == (0, half) and right.xy == (0, -half)
    assert left.yaw == -right.yaw == pytest.approx(-np.deg2rad(angle))
    assert len(spec.footprint) >= 64
    x, y = np.asarray(spec.footprint).T
    np.testing.assert_allclose(np.hypot(x, abs(y) - half), 0.2)
    assert spec.swept[0].x == (-0.25, below_xmax)
    assert spec.swept[0].y == (-half - 0.25, half + 0.25)
    assert spec.approach.y == (-half - 0.6, half + 0.6)
    program = replace(PROGRAMS[kind], furniture=(), scatter=(), floors=('interior_tiles',), workstation=spec)
    data = room(program, station_catalog, 0)
    assert data['version'] == 3
    (ws,) = decode_layout(data, pinned=True).workstations
    assert len(ws.mounts) == 2
    offset = Pose((1.0, 2.0, 0.5), yaw(0.7))
    with closing(make_world(SceneSpec(0.01), physics='mujoco', render=False)) as world:
        (shifted,) = build_room(world, data, offset=offset).workstations
        assert workstation_stand(world, shifted, name='pedestal', **stand) == 'pedestal'
        initialize(world)
        geoms = {g.name: g for g in world.asset_ir('pedestal').links[0].collisions}
        parts = ('foot', 'column', 'sleeve', 'collar')
        assert set(geoms) == {f'{part}_{side}' for part in parts for side in ('left', 'right')}
        for local, mount, moved in zip(spec.mounts, ws.mounts, shifted.mounts, strict=True):
            assert local.name == mount.name == moved.name
            assert local.park_q == mount.park_q == moved.park_q
            assert len(mount.park_q) == (6 if factory is ur5e_workstation else 7)
            expected = compose_pose(ws.base.pose, Pose((*local.xy, 0.0), yaw(local.yaw)))
            restored = compose_pose(inverse(offset), moved.pose)
            for pose in (mount.pose, restored):
                np.testing.assert_allclose(pose.position, expected.position, atol=1e-12)
                np.testing.assert_allclose(pose.quat, expected.quat, atol=1e-12)
            foot, column, sleeve, collar = (geoms[f'{part}_{local.name}'] for part in parts)
            for geom in (foot, column, sleeve, collar):
                np.testing.assert_allclose(geom.origin.position[:2], local.xy, atol=1e-12)
            assert foot.geometry.length + column.geometry.length == pytest.approx(ws.base.z)


def test_mount_validation_and_yaw(station_catalog):
    from unienv_sim.assets.importers.primitives import compose_pose
    from unienv_sim_procgen.placement import yaw

    spec = ur5e_workstation(dual=True)
    left, right = spec.mounts
    with pytest.raises(ValueError, match='mount'):
        replace(left, name='')
    with pytest.raises(ValueError, match='unique'):
        replace(spec, mounts=(left, left))
    with pytest.raises(ValueError, match='park_q'):
        replace(left, park_q=(float('nan'),))
    turned = replace(spec, mounts=(replace(left, yaw=-0.2), replace(right, yaw=0.2)))
    program = replace(PROGRAMS['kitchen'], furniture=(), scatter=(), workstation=turned)
    data = room(program, station_catalog, 0)
    (ws,) = decode_layout(data).workstations
    assert ws.spec_sha256 != spec._digest()
    for local, mount in zip(turned.mounts, ws.mounts, strict=True):
        expected = compose_pose(ws.base.pose, Pose(quat=yaw(local.yaw)))
        np.testing.assert_allclose(mount.pose.quat, expected.quat, atol=1e-12)
    row = data['workstations'][0]
    m = row['mounts'][0]
    for bad in (
        [],
        [m, m],
        [{**m, 'name': ''}],
        [{**m, 'pose': [0, 0, 0, 1, 0, 0, 0]}],
        [{**m, 'park_q': []}],
        [{**m, 'park_q': [float('inf')]}],
    ):
        with pytest.raises(ValueError):
            decode_layout({**data, 'workstations': [{**row, 'mounts': bad}]})


def test_detailed_station_preserves_support(station_catalog):
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_collection.scenes import TableRecipe

    program = replace(PROGRAMS['kitchen'], furniture=(), scatter=(),
                      workstation=marvin_ccs_696_workstation(table_probability=0))
    data = room(program, station_catalog, 0)
    ws, = decode_layout(data, pinned=True).workstations
    t = ws.surface
    recipe = TableRecipe(t.size, t.top, archetype='workbench')
    with pytest.raises(ValueError, match='table_recipes'):
        replace(program.workstation, fallback_table=recipe)
    with closing(make_world(SceneSpec(.01), physics='mujoco', render=False)) as world:
        with pytest.raises(ValueError, match='Unknown workstation'):
            build_room(world, data, table_recipes={'typo': recipe})
        with pytest.raises(ValueError, match='support box'):
            build_room(world, data, table_recipes={t.name: replace(recipe, top=t.top * 1.1)})
        handle = build_room(world, data, table_recipes={t.name: recipe})
        initialize(world)
        assert handle.workstations[0].top == ws.top
        link, = world.asset_ir(t.name).links
        assert link.collisions[0].geometry.size == (*t.size[:2], t.top)
        assert link.visuals[0].geometry.texcoords


@pytest.mark.parametrize('tuned', [False, True])
def test_workstation_round_trip_and_table(station_catalog, tuned):
    from dataclasses import asdict

    from unienv_sim.conformance.scenes import initialize
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_collection.scenes import workstation_stand
    from unienv_sim_procgen import WorkstationSpec

    spec = marvin_ccs_696_workstation(table_probability=0)
    spec = replace(spec, fallback_table=replace(spec.fallback_table, tuned_contact=tuned))
    assert WorkstationSpec.from_dict(json.loads(canonical(asdict(spec)))) == spec
    program = replace(PROGRAMS['kitchen'], furniture=(), scatter=(), workstation=spec)
    data = room(program, station_catalog, 0)
    assert 'flush_neighbors' not in data['workstations'][0]
    explicit = replace(program, workstation=replace(spec, flush_neighbors=None))
    assert canonical(room(explicit, station_catalog, 0)) == canonical(data)
    assert data['version'] == 3
    recipe = decode_layout(data, pinned=True)
    (ws,) = recipe.workstations
    assert ws.surface.tuned_contact is tuned
    if tuned:  # Legacy layouts lack this field and use today's contacts.
        assert 'tuned_contact' not in data['workstations'][0]['surface']
    assert ws.mode == 'table' and ws.base.z == pytest.approx(1.254573)
    assert ws.top.z == 0.968 and len(ws.swept) == 4
    assert ws.swept[0].pose.position[2] == pytest.approx(0.484)
    assert sorted(ws.swept[1].size) == pytest.approx((0.476573, 1.033, 1.406))
    assert decode_layout(pin_layout(data, recipe.parts), pinned=True) == recipe
    with pytest.raises(ValueError):
        decode_layout({**data, 'version': 2})
    for patch in (
        {'spec_sha256': 'abc'},
        {'footprint': []},
        {'swept': [[[1] * 3, [0] * 3]]},
        {'mode': 'furniture', 'surface': 'missing'},
        {'blocked_articulations': {'desk': ['arm']}},
    ):
        with pytest.raises(ValueError):
            decode_layout({**data, 'workstations': [{**data['workstations'][0], **patch}]})
    with closing(make_world(SceneSpec(0.01), physics='mujoco', render=False)) as world:
        handle = build_room(world, data, offset=Pose((1.0, 2.0, 0.5), (0.0, 0.0, 0.0, 1.0)))
        (shifted,) = handle.workstations
        assert shifted.base.z == pytest.approx(ws.base.z + 0.5)
        np.testing.assert_allclose(shifted.top.free, [1.0, 2.0] - np.array(ws.top.free))
        assert shifted.approach.pose.position[2] == pytest.approx(ws.approach.pose.position[2] + 0.5)
        workstation_stand(world, shifted, name='pedestal')
        initialize(world)
        boxes = world.asset_ir(ws.surface.name).links[0].collisions
        assert len(boxes) == 5
        assert boxes[0].contact.friction == (.30 if tuned else None)
        foot, column = world.asset_ir('pedestal').links[0].collisions
        assert foot.geometry.radius == 0.2 and column.geometry.radius == 0.076
        assert foot.geometry.length + column.geometry.length == pytest.approx(shifted.base.z - 0.5 - 0.015)


def test_wall_clipping_only_shortens_forward_reach(catalog):
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_procgen.placement import NoFit, floor_piece
    from unienv_sim_procgen.workstation import reserve

    spec = replace(marvin_ccs_696_workstation(table_probability=0), fallback_table=None)
    desk = furnishing(catalog, 'desk', (0.58, 1.40, 0.8))
    piece = floor_piece('desk_0', desk, 0, np.array([-2 + 0.024 + 0.29, 0.0]))
    scene = {'size': [4.0, 4.0, 3.0]}
    row = reserve(spec, scene, [], [piece], Random(1)).row
    assert row['clip']['wall'] == 'west'
    assert row['clip']['depth_from_edge'] == pytest.approx(0.604)
    assert row['swept'][1][0][0] == pytest.approx(-2.0)
    assert np.ptp(row['top']['free'], axis=0) == pytest.approx([0.58, 0.95])
    no_clip = replace(spec, swept=tuple(replace(v, clip_wall=False) for v in spec.swept))
    with pytest.raises(NoFit):
        reserve(no_clip, scene, [], [piece], Random(1))
    # A fixture whose articulated sweep enters the volume still rejects it.
    obstruct = furnishing(catalog, 'cabinet', (0.25, 0.25, 0.95), travel=0.7)
    other = floor_piece('cabinet_0', obstruct, -np.pi / 2, np.array([-1.65, 1.0]))
    with pytest.raises(NoFit):
        reserve(spec, scene, [], [piece, other], Random(1))
    with pytest.raises(NoFit):
        reserve(replace(spec, min_free=(0.95, 0.61)), scene, [], [piece], Random(1))


def test_workstation_reserves_before_scatter_and_removes_only_overlapping_chairs(catalog):
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_procgen.room import _plan

    table = furnishing(catalog, 'dining_table', (1, 1.47, 0.75), pid='dining_table_203_1', table=True)
    chair = furnishing(catalog, 'dining_chair', (0.46, 0.4, 1.03), pid='chair_203_1')
    plate = replace(catalog.items[0], tags=['plate'])
    catalog = replace(catalog, items=(table, chair, plate))
    program = replace(
        PROGRAMS['dining'],
        furniture=(('dining_table', 1), ('dining_chair', 6)),
        scatter=(('plate', 6),),
        workstation=marvin_ccs_696_workstation(table_probability=0),
    )
    for seed in range(10):
        scene, fixed, objects, _, stations, shortfall, _ = _plan(program, catalog, Random(seed), seed)
        (cell,) = stations
        assert cell.row['surface'] == 'dining_table_0' and cell.removed
        assert len(fixed) + len(cell.removed) == 7
        assert len(objects) + shortfall['plate'] == 6
        for p in fixed[1:] + objects:
            assert all(separated(p.clearance, b, 0.0) for b in cell.blocks)
        stock = furniture(replace(program, workstation=None), scene, catalog, Random(seed))
        assert all(
            any(not separated(p.clearance, b, 0.0) for b in cell.blocks)
            for p in stock
            if p.name in cell.removed and np.allclose(stock[0].bounds, fixed[0].bounds)
        )


def test_optional_workstation_and_bounded_resampling(catalog, monkeypatch):
    import importlib

    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_procgen.room import _plan

    spec = replace(marvin_ccs_696_workstation(table_probability=0), fallback_table=None)
    p = replace(PROGRAMS['bedroom'], furniture=(), scatter=(), workstation=spec)
    with pytest.raises(ValueError, match='No clear workstation'):
        plan(p, catalog, Random(1), 1)
    optional = replace(p, workstation=replace(spec, required=False))
    assert not _plan(optional, catalog, Random(1), 1)[4]
    sizes = iter(([1.0, 1.0, 3.0], [5.0, 5.0, 3.0]))
    monkeypatch.setattr(
        importlib.import_module('unienv_sim_procgen.room'), 'dimensions', lambda *a: next(sizes)
    )
    p = replace(
        p,
        workstation=marvin_ccs_696_workstation(table_probability=0),
        width=(1.0, 1.0),
        depth=(1.0, 1.0),
        door=False,
        window=False,
    )
    assert _plan(p, catalog, Random(1), 1)[-1] == 1


def test_contiguous_worktop_omits_wall_units_but_never_sink(catalog):
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_procgen.placement import NoFit, floor_piece
    from unienv_sim_procgen.workstation import reserve

    spec = replace(marvin_ccs_696_workstation(table_probability=0), fallback_table=None)
    scene = {'size': [4., 4., 3.]}
    base = furnishing(catalog, 'base_60', (.6, .6, .9), travel=.45)
    cabinet = furnishing(catalog, 'wall_60', (.3, .6, .7))
    modules = [floor_piece(f'base_60_{i}', base, 0., np.array([-1.676, y]))
               for i, y in enumerate((.602, 0., -.602))]
    overhead = floor_piece('wall_60_0', cabinet, 0., np.array([-1.826, 0.]))
    overhead.clearance[:, 2] += 1.45
    overhead.bounds[:, 2] += 1.45
    cell = reserve(spec, scene, [], [*modules, overhead], Random(0))
    assert cell.row['surface'] == 'base_60_1'
    assert set(cell.row['supports']) == {p.name for p in modules}
    assert cell.removed == ['wall_60_0']
    # Only the cabinets under top.free are exempt, not the entire run.
    ends = [floor_piece(f'base_60_{i}', base, 0., np.array([-1.676, y]))
            for i, y in enumerate((1.204, -1.204), 3)]
    long_run = reserve(spec, scene, [], [*modules, *ends], Random(0))
    assert set(long_run.row['supports']) == {p.name for p in modules}
    modules[1].item = replace(modules[1].item, tags=['sink_80'])
    with pytest.raises(NoFit):
        reserve(spec, scene, [], modules, Random(0))


def test_flush_neighbor_options():
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation, r1d_workstation

    for factory in (marvin_ccs_696_workstation, r1d_workstation, ur5e_workstation, xarm7_workstation,
                    gen3_workstation, iiwa14_workstation):
        assert factory(flush_neighbors=.010) == replace(factory(), flush_neighbors=.010)
    for tolerance in (-.01, float('nan'), float('inf'), True):
        with pytest.raises(ValueError, match='flush_neighbors'):
            marvin_ccs_696_workstation(flush_neighbors=tolerance)


def test_flush_neighbor_clearance(catalog, monkeypatch):
    from unienv_sim.assets import Sphere
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_procgen.placement import NoFit, floor_piece
    from unienv_sim_procgen.workstation import reserve

    scene = {'size': [4., 4., 3.]}
    spec = replace(marvin_ccs_696_workstation(table_probability=0, flush_neighbors=.010),
                   fallback_table=None, min_free=(1.202, .55))  # no lateral slack
    base = furnishing(catalog, 'base_60', (.682, 1.202, .901))
    support = floor_piece('base', base, 0., np.zeros(2))
    top = CollisionGeom('top', Box((.682, .8, .03)), origin=Pose((0., 0., .886)))
    assets = {}
    monkeypatch.setattr('unienv_sim_assets.load', lambda ref, *, offline: assets[ref])

    def piece(height=.008, y=-.35, x=0., gap=.002, tag='sink_80', shape=None, tilted=False):
        item = furnishing(catalog, tag, (.682, .8, .901 + height), pid=f'mock_{len(assets)}')
        quat = (np.cos(.1), 0., 0., np.sin(.1)) if tilted else (1., 0., 0., 0.)
        bump = CollisionGeom('rim', shape or Box((.04, .04, height)), origin=Pose((0., y, .901 + height / 2), quat))
        link = Link('base', collisions=(top, bump))
        assets[item.ref] = Asset(AssetIR('sink', 'base', (link,)))
        return floor_piece('neighbor', item, 0., np.array([x, 1.001 + gap]))

    def fit(neighbor, policy=spec, blocked=()):
        return reserve(policy, scene, blocked, [support, neighbor], Random(0)).row

    sink = piece()
    row = fit(sink)
    assert row['supports'] == ['base'] and row['flush_neighbors'] == ['neighbor']
    assert row['top'] == reserve(spec, scene, [], [support], Random(0)).row['top']
    with pytest.raises(NoFit):
        fit(sink, replace(spec, flush_neighbors=None))
    with pytest.raises(NoFit):
        fit(sink, blocked=[sink.bounds])  # opening in the same location
    for other in (piece(.015), piece(x=.021), piece(gap=.005), piece(tag='refrigerator'),
                  piece(shape=Sphere(.004)), piece(tilted=True)):
        with pytest.raises(NoFit):
            fit(other)
    # Same tall AABB, but the protrusion lies entirely outside the arm sweep.
    assert fit(piece(.015, y=.25))['flush_neighbors'] == ['neighbor']


@pytest.mark.parametrize('seed', [0, 1, 3, 4])
def test_marvin_counter_recovery(seed, monkeypatch):
    """Opt-in integration with the pinned Marvin kitchen pilot catalogue and cached packages."""
    import os
    from pathlib import Path

    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_procgen import workstation
    from unienv_sim_procgen.room import _plan

    path = os.getenv('UNIENV_TEST_COUNTER_CATALOG')
    if not path:
        pytest.skip('set UNIENV_TEST_COUNTER_CATALOG to the Marvin kitchen pilot pinned.json')
    raw = json.loads(Path(path).read_text())
    catalog = RoomCatalog(raw['snapshot'], tuple(Item(**i) for i in raw['items']), raw['media'])
    legacy = replace(PROGRAMS['kitchen'], workstation=marvin_ccs_696_workstation())
    spec = marvin_ccs_696_workstation(flush_neighbors=.010)
    candidate = workstation._candidate
    recovered = []

    def trace(policy, scene, blocked, placed, box, front, support, *args, **kwargs):
        inputs = (scene, blocked, placed, box, front, support, *args)
        if kwargs.get('counter') and candidate(spec, *inputs, **kwargs):
            recovered.append((tuple(support), round(kwargs['shift'] * 1000)))
        return candidate(policy, *inputs, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(workstation, '_candidate', trace)
        assert _plan(legacy, catalog, Random(seed), seed)[4][0].row['mode'] == 'table'
    # All and only the flush-only shifts: exclude the window (0), door (4),
    # fridge (all seeds) and the approach into the adjacent perpendicular run.
    pair = ('drawers_60_1', 'base_60_1') if seed != 1 else ('base_60_1', 'drawers_60_1')
    if seed == 4:
        assert recovered == [(('drawers_60_0', 'base_60_0'), 126), (('drawers_60_1', 'base_60_2'), 0),
                             (('drawers_60_1', 'base_60_2'), -126)]
    else:
        assert recovered == [(pair, 0), (pair, 126)]
    layout = room(replace(legacy, workstation=spec), catalog, seed)
    station, = decode_layout(layout, pinned=True).workstations
    assert station.mode == 'furniture' and station.supports == recovered[0][0]
    assert station.flush_neighbors == (('corner_120_0',) if seed == 4 else ('corner_120_0', 'sink_80_0'))
    row = layout['workstations'][0]
    assert set(row['blocked_articulations']) <= set(station.supports)
    for invalid in (['unknown'], [station.supports[0]], [station.flush_neighbors[0]] * 2):
        with pytest.raises(ValueError, match='flush_neighbors'):
            decode_layout({**layout, 'workstations': [{**row, 'flush_neighbors': invalid}]})


def test_low_surfaces_and_calibrated_fallback(catalog):
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_procgen.placement import floor_piece
    from unienv_sim_procgen.workstation import reserve

    spec = marvin_ccs_696_workstation(table_probability=0, surface_kinds=('coffee_table',))
    assert spec.surface_height == (0.30, 0.55)
    assert spec.base_z_range == pytest.approx((0.566573, 0.856573))
    scene = {'size': [5., 5., 3.]}
    row = reserve(spec, scene, [], [], Random(0)).row
    assert row['mode'] == 'table' and row['base']['z'] == 1.254573
    coffee = furnishing(catalog, 'coffee_tables', (1.2, 0.6, 0.40))
    piece = floor_piece('coffee_tables_0', coffee, 0, np.zeros(2))
    row = reserve(spec, scene, [], [piece], Random(1)).row
    assert row['surface'] == piece.name and row['base']['z'] == pytest.approx(0.686573)
    assert 'surface_compliance' not in row and 'surface_support_fraction' not in row
    mixed = marvin_ccs_696_workstation(table_probability=0, surface_kinds=('bed', 'coffee_table', 'desk'))
    assert mixed.surface_height == (0.30, 1.02)
    with pytest.raises(ValueError):
        marvin_ccs_696_workstation(table_probability=0, surface_kinds=('coffee_tables',))


def test_bed_rays_and_rug_removal(catalog, monkeypatch):
    pytest.importorskip('mujoco')
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_procgen.placement import floor_piece
    from unienv_sim_procgen.workstation import _bed_top, _surfaces, reserve

    def box(name, x, width, height):
        return CollisionGeom(name, Box((width, 1.2, height)), Pose((x, 0., height / 2)))

    asset = Asset(AssetIR('bed', 'base', (Link('base', collisions=(
        box('mattress', 0., 1.92, 0.42), box('head', -0.98, 0.04, 0.7), box('rail', 0.98, 0.04, 0.3),
    )),)))
    monkeypatch.setattr('unienv_sim_assets.load', lambda ref, offline: asset)
    spec = marvin_ccs_696_workstation(table_probability=0, surface_kinds=('bed',))
    bed = replace(furnishing(catalog, 'bed', (2., 1.2, 0.7), pid='synthetic_bed'), front='+x')
    piece = floor_piece('bed_0', bed, np.pi / 2, np.zeros(2))
    rug = floor_piece('rug_0', furnishing(catalog, 'rug', (1., 0.6, 0.01)), 0, np.array([0., 1.4]))
    assert [tuple(f) for _, f in _surfaces('bed', [piece])] == [(0, 1), (-1, 0), (1, 0)]
    reservation = reserve(spec, {'size': [6., 6., 3.]}, [], [piece, rug], Random(42))
    assert reservation.removed == ['rug_0']
    assert reservation.row['top']['z'] == pytest.approx(0.42)
    assert reservation.row['surface_support_fraction'] == pytest.approx(10 / 11)
    assert reservation.row['surface_compliance'] == {'modelled': False, 'material_class': bed.material}
    assert reservation.blocks[-1][0, 2] == pytest.approx(0.42)
    assert _bed_top(bed.ref, ((-1., -0.475), (-0.45, 0.475))) is None  # headboard
    assert _bed_top(bed.ref, ((0., 0.), (0.55, 0.7))) is None  # misses


def test_random_station_and_legacy_hash(station_catalog):
    from dataclasses import asdict

    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_procgen import WorkstationSpec

    legacy = marvin_ccs_696_workstation(table_probability=0)
    assert legacy._digest() == '24346fe58fe778e15f6e70780ba39e730236d485a2b26d299716cbc26d47feb4'
    assert legacy.table_size_range is legacy.table_height_range is None
    old = asdict(legacy)
    assert old.pop('flush_neighbors') is None
    for key in ('table_probability', 'table_size_range', 'table_height_range'):
        del old[key]
    assert WorkstationSpec.from_dict(old) == legacy
    for factory in (marvin_ccs_696_workstation, ur5e_workstation, xarm7_workstation, gen3_workstation, iiwa14_workstation):
        spec = factory()
        assert spec.table_probability == 0.25
        assert spec.table_size_range == ((1.0, 1.8), (0.6, 0.9))
        assert spec.table_height_range == (0.65, 1.02)
        assert spec._digest() != factory(table_probability=0)._digest()
        assert WorkstationSpec.from_dict(json.loads(canonical(asdict(spec)))) == spec
        with pytest.raises(ValueError, match='stand travel'):
            factory(table_height_range=(0.65, 1.03))
    for kwargs in (
        {'table_probability': 1.01}, {'table_probability': float('nan')},
        {'table_size_range': ((0.99, 1.2), (0.6, 0.8))},
        {'table_size_range': ((1., 1.2), (0.59, 0.8))},
        {'table_height_range': (0.98, 0.8)},
    ):
        with pytest.raises(ValueError):
            marvin_ccs_696_workstation(**kwargs)
    spec = marvin_ccs_696_workstation(surface_kinds=('coffee_table',))
    program = replace(PROGRAMS['kitchen'], furniture=(), scatter=(), workstation=spec)
    layout = room(program, station_catalog, 0)
    ws, = decode_layout(layout, pinned=True).workstations
    assert ws.random_table and ws.mode == 'table'
    assert 0.65 <= ws.top.z <= 1.02 and ws.base.z == pytest.approx(ws.top.z + 0.286573)
    assert ws.surface.size[2] == ws.top.z
    assert ws.top.z > spec.surface_height[1] and ws.base.z > spec.base_z_range[1]
    layout['workstations'][0]['random_table'] = 1
    with pytest.raises(ValueError, match='random_table'):
        decode_layout(layout)


def test_random_table_and_furniture_order(catalog):
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_procgen.placement import floor_piece
    from unienv_sim_procgen.workstation import reserve

    desk = furnishing(catalog, 'desk', (0.8, 1.4, 0.8))
    piece = floor_piece('desk_0', desk, 0, np.zeros(2))
    scene = {'size': [10., 10., 3.]}
    spec = marvin_ccs_696_workstation()
    # First draws for seeds 1 and 0 fall below and above p respectively.
    first = reserve(spec, scene, [], [piece], Random(1)).row
    assert first['random_table'] and first['mode'] == 'table'
    assert reserve(spec, scene, [], [piece], Random(0)).row['surface'] == 'desk_0'
    assert first == reserve(spec, scene, [], [piece], Random(1)).row
    fallback = reserve(spec, scene, [], [], Random(0)).row
    assert fallback['random_table'] and fallback['surface']['size'] != first['surface']['size']
    for row in (first, fallback):
        for x, (lo, hi) in zip(row['surface']['size'], (*spec.table_size_range, spec.table_height_range)):
            assert lo <= x <= hi and round(x, 3) == x
    # A rejected sample must not displace the desk or abort the attempt.
    too_big = replace(spec, table_probability=1, table_size_range=((11., 12.), (0.6, 0.8)))
    assert reserve(too_big, scene, [], [piece], Random(1)).row['surface'] == 'desk_0'
    fixed = replace(spec, table_size_range=None, table_height_range=None)
    assert reserve(fixed, scene, [], [], Random(1)).row['random_table']
    assert 'random_table' not in reserve(fixed, scene, [], [], Random(0)).row


@pytest.mark.parametrize('kind', ['kitchen', 'office'])
@pytest.mark.parametrize('lift', [None, 0.0, 0.42, 0.84])
def test_r1d_floor_station(station_catalog, kind, lift):
    from dataclasses import asdict

    from unienv_sim_collection.embodiments import r1d_workstation
    from unienv_sim_procgen import WorkstationSpec

    spec = r1d_workstation(lift=lift, table_probability=1)
    assert WorkstationSpec.from_dict(json.loads(canonical(asdict(spec)))) == spec
    assert spec.setback - max(x for x, _ in spec.footprint) >= 0.02
    program = replace(PROGRAMS[kind], furniture=(), scatter=(), floors=('interior_tiles',), workstation=spec)
    (ws,) = decode_layout(room(program, station_catalog, 0), pinned=True).workstations
    assert not ws.mounts and ws.floor_z == 0
    assert ws.base.z == pytest.approx(ws.top.z - 0.06)
    if lift is not None:
        assert ws.top.z == pytest.approx(0.375 + lift)
        assert spec.surface_height == pytest.approx((ws.top.z - 0.01, ws.top.z + 0.01))
        assert spec.table_height_range is None
    else:
        assert 0.275 <= ws.base.z - 0.315 <= 0.645
