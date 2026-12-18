"""Wall-first placement and support-local standing-pose scatter."""

from dataclasses import dataclass
from itertools import product
from math import cos, pi, sin

import numpy as np
from unienv_sim.assets.importers.primitives import quat_product, rotation
from unienv_sim_assets.layout import WALLS
from unienv_sim_assets.ref import AssetRef, Version, parse_ref

from .catalog import Item, corners

FRONT = {'+x': 0.0, '+y': pi / 2, '-x': pi, '-y': -pi / 2, 'none': 0.0}


class NoFit(ValueError):
    """An unlucky layout, not a missing or malformed catalogue input."""


@dataclass
class Placed:
    name: str
    item: Item
    position: np.ndarray
    quat: tuple
    bounds: np.ndarray
    clearance: np.ndarray
    initial_open: dict[str, float] | None = None

    def row(self):
        result = {'ref': self.item.ref, 'pose': {'position': self.position.tolist(), 'quat': list(self.quat)}}
        if self.initial_open:
            result['initial_open'] = self.initial_open
        if self.item.kind == 'object':
            result['mode'] = 'fixed' if self.item.fixed else 'dynamic'
        return result


def yaw(angle):
    return (cos(angle / 2), 0.0, 0.0, sin(angle / 2))


def bounds(box, quat):
    pts = corners(box) @ rotation(quat).T
    return np.array([pts.min(0), pts.max(0)])


def separated(a, b, margin):
    if a[1, 2] <= b[0, 2] or b[1, 2] <= a[0, 2]:
        return True
    return np.any(np.maximum(a[0, :2] - b[1, :2], b[0, :2] - a[1, :2]) >= margin)


def dimensions(program, rng):
    return [round(rng.uniform(*span), 3) for span in (program.width, program.depth, program.height)]


def shell(program, rng, catalog=None, *, size=None):
    result = {
        'size': size or dimensions(program, rng),
        'baseboard': 0.095,
    }
    if program.door:
        # The 36 inch leaf ships prehung. Fit the rough opening to the
        # casing, rounding G13 dimensions up to an even millimetre.
        doors = [i for i in catalog.items if i.door_joint] if catalog else []
        if doors:
            sizes = {
                tuple(np.ceil(np.ptp(i.bounds, axis=0)[1:] * 500) / 500)
                for i in doors
                if 'hinge_' + program.door_hinge in i.tags
            }
            if not sizes:
                raise ValueError(f'No inward door with {program.door_hinge} hinge')
            result['door'] = list(min(sizes))
        else:
            result['door'] = [0.94, 2.15]
        result['hallway_depth'] = 1.35
    if program.window:
        result['window'] = [round(rng.uniform(1.35, 1.95), 3), 1.3, 1.0]
    # The entry wall is interior (transverse hall). Any of the remaining
    # walls may be exterior in these standalone rectangular shells.
    walls = list(WALLS)
    for key, jamb in [('door', 0.30), ('window', 0.42)]:
        if key not in result:
            continue
        wall = rng.choice(walls)
        walls.remove(wall)
        length = result['size'][WALLS[wall][0]]
        travel = max(0, (length - result[key][0]) / 2 - jamb)
        result[key + '_wall'] = wall
        result[key + '_offset'] = round(rng.uniform(-travel, travel), 3)
    return result


WALL_GAP = 0.024  # clears the 18 mm baseboard
INTERIOR = {'coffee_tables', 'rug', 'chair'}


def project(box, axis):
    return corners(box)[:, :2] @ axis


KITCHEN_MODULES = ('base_60', 'drawers_60', 'sink_80', 'wall_60', 'refrigerator', 'corner_120')
SEAM = 0.002


def kitchen_shape(program, size, rng):
    """Select a fitted run, snapping only near-exact U spans to the module grid."""
    if size[0] / size[1] >= 1.20:
        return 'galley'
    # Straight run: five bases, sink, fridge including hinge travel.
    if size[0] >= 4.97 and rng.choice((True, False)):
        return 'I'
    # Back of a U: two corners, two bases, sink, four seams and two back gaps.
    bridge = round(2 * 1.2 + 2 * 0.6 + 0.8 + 4 * SEAM + 2 * WALL_GAP, 3)
    if program.depth[0] <= bridge <= program.depth[1] and abs(size[1] - bridge) < 0.10:
        size[1] = bridge
        return 'U'
    return 'L'


def fitted_run(shape, scene, catalog, rng, blocked):
    """Build in a local frame, then try the four rotations against actual openings.

    The first base/drawer pair supports the microwave. A refrigerator's
    swing projects past local -Y; that must always be the free end.
    """
    w, d, h = scene['size']
    if shape not in ('I', 'L', 'U', 'galley'):
        raise ValueError(f'Invalid kitchen shape {shape}')
    pools = {}
    for tag in KITCHEN_MODULES:
        pools[tag] = [i for i in catalog.items if tag in i.tags and i.fixed and i.front == '+x']
        if not pools[tag] and (tag != 'corner_120' or shape in ('L', 'U')):
            raise ValueError(f'Missing fitted kitchen module {tag}')
    # Each row starts at a corner (or a free end). Capital letters
    # identify bases with a matching 60 cm wall unit directly above.
    tags = {'b': 'base_60', 'd': 'drawers_60', 's': 'sink_80', 'f': 'refrigerator'}
    sink = rng.choice(('bsDB', 'BDsb'))
    turns = [0, 1, 2, 3]
    rng.shuffle(turns)

    def assemble(turn):
        angle = turn * pi / 2
        transform = np.round(rotation(yaw(angle))[:2, :2])
        x, y = abs(transform.T) @ (np.array([w, d]) / 2 - WALL_GAP)
        pieces, counts = [], {}

        def install(tag, item, local_angle, center, bottom=0.0):
            q = yaw(local_angle + angle)
            box = bounds(item.bounds, q)
            pos = np.array([*(transform @ center - box.mean(0)[:2]), bottom - box[0, 2]])
            space = bounds(item.swept, q) + pos
            n = counts.get(tag, 0)
            counts[tag] = n + 1
            pieces.append(Placed(f'{tag}_{n}', item, pos, q, box + pos, space))

        def row(pattern, origin, facing, along, inset):
            normal = np.round(rotation(yaw(facing))[:2, 0])
            cursor = inset
            for code in pattern:
                tag = tags[code.lower()]
                item = rng.choice(pools[tag])
                depth, width, _ = np.ptp(item.bounds, axis=0)
                back = origin + along * (cursor + width / 2)
                install(tag, item, facing, back + normal * depth / 2)
                if code.isupper():
                    upper = rng.choice(pools['wall_60'])
                    install(
                        'wall_60', upper, facing, back + normal * np.ptp(upper.bounds, axis=0)[0] / 2, 1.45
                    )
                cursor += width + SEAM
            return cursor

        nw, ne = np.array([-x, y]), np.array([x, y])
        down, right = np.array([0, -1]), np.array([1, 0])
        if shape == 'I':
            row('BDbsDBf', nw, 0, down, 0)
        elif shape == 'galley':
            if y < x:
                return []
            # Short galleys cannot always centre both rows without losing
            # the entry aisle. Leave one end clear of the full door swing.
            start = (2 * y - 2.3) / 2
            opposite = (2 * y - 2.6) / 2
            if start < 1.35:
                start = opposite = 1.45
            row('BDf', nw, 0, down, start)
            row(sink, ne, pi, down, opposite)
        else:
            corner = rng.choice(pools['corner_120'])
            span = np.ptp(corner.bounds, axis=0)[0]
            install('corner_120', corner, 0, nw + np.array([1, -1]) * span / 2)
            row('BDf', nw, 0, down, span + SEAM)
            if shape == 'L':
                row(sink, nw, -pi / 2, right, span + SEAM)
            else:
                end = row('BDs', nw, -pi / 2, right, span + SEAM)
                if abs(end + span - 2 * x) > 1e-6:
                    return []
                install('corner_120', corner, -pi / 2, ne - span / 2)
                row('bb', ne, pi, down, span + SEAM)
        return pieces

    for turn in turns:
        pieces = assemble(turn)
        if not pieces or any(
            p.clearance[1, 2] >= h
            or (np.abs(p.clearance[:, :2]) > np.array([w, d]) / 2 - 0.018).any()
            or any(not separated(p.clearance, b, 0.02) for b in blocked)
            or any(not separated(p.clearance, q.clearance, 0.0) for q in pieces[:idx])
            for idx, p in enumerate(pieces)
        ):
            continue
        return pieces
    raise NoFit(f'Cannot fit {shape}-run with full swing clearance')


def counter_run(quotas, scene, catalog, rng, blocked):
    """Tangent +Y in the cabinets' front frame runs along the wall.

    Abutting units share a single aisle on the exposed side. Space them
    laterally by their full swings, not by the pedestrian walkway width.
    The fridge hinge and pantry swing face away from the adjacent counter.
    """
    run = ('refrigerator', 'pantry', 'sink_base')
    if not all(quotas.get(tag) for tag in run):
        return []
    w, d, height = scene['size']
    walls = [(0.0, d, w), (-pi / 2, w, d), (pi, d, w), (pi / 2, w, d)]
    rng.shuffle(walls)
    pools = [[i for i in catalog.items if tag in i.tags and i.fixed and i.front != 'none'] for tag in run]
    for pool in pools:
        rng.shuffle(pool)
    for angle, length, depth in walls:
        normal = np.round(rotation(yaw(angle))[:2, 0])
        tangent = np.array([-normal[1], normal[0]])
        for items in product(*pools):
            cursor, row = WALL_GAP, []
            for tag, item in zip(run, items):
                q = yaw(angle - FRONT[item.front])
                box, sweep = bounds(item.bounds, q), bounds(item.swept, q)
                back = -depth / 2 + WALL_GAP - project(box, normal).min()
                along = cursor - project(sweep, tangent).min()
                xy = normal * back + tangent * along
                pos = np.array([*xy, -box[0, 2]])
                cursor = along + project(sweep, tangent).max() + 0.003
                row.append(Placed(tag + '_0', item, pos, q, box + pos, sweep + pos))
            if cursor > length - WALL_GAP:
                continue
            shift = np.array([*(tangent * (-cursor / 2)), 0.0])
            for piece in row:
                piece.position += shift
                piece.bounds += shift
                piece.clearance += shift
            if any(
                (abs(p.clearance[:, :2]) > np.array([w, d]) / 2 - 0.018).any()
                or p.clearance[1, 2] > height
                or any(not separated(p.clearance, b, 0.02) for b in blocked)
                for p in row
            ):
                continue
            # Reject mismatched base units instead of bridging arbitrary gaps.
            a, b = row[1:]
            if (
                abs(a.bounds[1, 2] - b.bounds[1, 2]) > 0.005
                or abs(project(a.bounds, normal).max() - project(b.bounds, normal).max()) > 0.01
                or project(b.bounds, tangent).min() - project(a.bounds, tangent).max() > 0.01
            ):
                continue
            return row
    raise NoFit('Cannot fit a continuous fridge, pantry and sink base run with open-door clearance')


def candidates(tag, rng):
    """(facing, wall index, offset fraction) followed by an interior grid."""
    walls = [0, 1, 2, 3]  # north, west, east, south
    rng.shuffle(walls)
    offsets = [0.5, 0.0, 1.0, 0.27, 0.73, 0.12, 0.88]
    if tag in ('wardrobe', 'dresser', 'wall_art', 'shelving_unit', 'armchair', 'cabinet'):
        rng.shuffle(offsets)
    if tag in ('desk', 'sofa', 'bed'):
        offsets.insert(0, rng.uniform(0.34, 0.66))
    if tag == 'end_tables':
        offsets = [0.0, 1.0, 0.12, 0.88, 0.5, 0.27, 0.73]
    for frac in offsets:
        for wall in walls:
            yield (-pi / 2, 0.0, pi, pi / 2)[wall], wall, frac
    if tag not in INTERIOR:
        return
    for x in (0.5, 0.3, 0.7, 0.1, 0.9):
        for y in (0.5, 0.3, 0.7, 0.1, 0.9):
            yield rng.choice((0.0, pi / 2, pi, -pi / 2)), None, (x, y)


def entry_door(program, scene, catalog, rng):
    """Fit the prehung assembly without mirroring or scaling its colliders."""
    choices = [i for i in catalog.items if i.door_joint and i.kind == 'fixture' and i.fixed]
    if not choices or 'door' not in scene:
        return None
    w, d, h = scene['size']
    width, height = scene['door']
    along, sign = WALLS[scene.get('door_wall', 'south')]
    across = 1 - along
    if not 0 <= program.door_ajar_deg <= 90 or width >= scene['size'][along] or height >= h:
        raise ValueError('Invalid door angle or cutout')
    matches = [
        i
        for i in choices
        if 'hinge_' + program.door_hinge in i.tags
        and np.allclose(np.ptp(i.bounds, axis=0)[1:], [width, height], rtol=0, atol=0.002)
        and np.all(np.ptp(i.bounds, axis=0)[1:] <= [width, height])
    ]
    if not matches:
        raise ValueError('No matching inward door for casing and hinge side')
    # Local -X swings inward. Align the centre of the casing profile
    # (local X = .019), not the handle bounds, with the wall midplane.
    item = rng.choice(matches)
    q = yaw((pi / 2 if along == 0 else 0) + (pi if sign < 0 else 0))
    box = bounds(item.bounds, q)
    pos = np.array([0.0, 0.0, -box[0, 2]])
    pos[along] = scene.get('door_offset', 0) - box.mean(0)[along]
    pos[across] = sign * (scene['size'][across] / 2 + 0.05 - 0.019)
    sweep = bounds(item.swept, q) + pos
    limit = np.array([w, d]) / 2 - WALL_GAP
    if (np.abs(sweep[:, along]) > limit[along]).any() or (-sign * sweep[:, across] > limit[across]).any():
        raise NoFit('Door swing does not fit room')
    # v2 fractions interpolate from the lower stop (fully open) to upper (closed).
    initial = {item.door_joint: 1.0 - program.door_ajar_deg / 90.0}
    return Placed('door_0', item, pos, q, box + pos, sweep, initial)


def floor_piece(name, item, facing, center):
    q = yaw(facing - FRONT[item.front])
    box = bounds(item.bounds, q)
    pos = np.array([*(center - box.mean(0)[:2]), -box[0, 2]])
    return Placed(name, item, pos, q, box + pos, bounds(item.swept, q) + pos)


# Only these two audited THOR pairs have a known clear tuck volume.
DINING_SETS = {'dining_table_203_1': 'chair_203_1', 'dining_table_204_1': 'chair_203_3'}


def dining_group(program, scene, catalog, rng, blocked):
    """Centre a matched set; four side places and one at each end."""
    quotas = dict(program.furniture)
    if (quotas.get('dining_table'), quotas.get('dining_chair')) != (1, 6):
        raise ValueError('Expected one dining table with six chairs')
    fixtures, ranks = {}, {}
    for item in catalog.items:
        if not item.fixed or item.front != '+x' or not {'dining_table', 'dining_chair'} & set(item.tags):
            continue
        ref = parse_ref(item.ref)
        if not ref.id.startswith('fixtures/molmospaces/') or not ref.spec:
            continue
        name = ref.id.removeprefix('fixtures/molmospaces/')
        if name not in DINING_SETS and name not in DINING_SETS.values():
            continue
        version = Version.parse(ref.spec.removeprefix('='))
        rank = (version.precedence, str(version))
        if AssetRef(ref.id, '^0.1.0').matches(version) and rank > ranks.get(name, ()):
            ranks[name] = rank
            fixtures[name] = item
    pairs = [(fixtures[t], fixtures[c]) for t, c in DINING_SETS.items() if t in fixtures and c in fixtures]
    rng.shuffle(pairs)
    limit = np.array(scene['size'][:2]) / 2 - WALL_GAP
    turns = [0, pi / 2]
    rng.shuffle(turns)
    for (table, chair), turn in product(pairs, turns):
        top = floor_piece('dining_table_0', table, pi / 2, np.zeros(2))
        half = np.ptp(top.bounds[:, :2], axis=0) / 2
        # The seats top out at 507 mm, below both aprons (655 mm).
        # At quarter points the seat edges clear the inner legs by >=6 cm.
        # Only the forward 14 cm may overlap the table footprint.
        reach = np.ptp(chair.bounds, axis=0)[0] / 2 - 0.14
        chairs = []
        for side in (-1, 1):
            for offset in (-0.5, 0.5):
                center = np.array([offset * half[0], side * (half[1] + reach)])
                chairs.append(floor_piece(f'dining_chair_{len(chairs)}', chair, -side * pi / 2, center))
            center = np.array([side * (half[0] + reach), 0.0])
            chairs.append(floor_piece(f'dining_chair_{len(chairs)}', chair, pi if side > 0 else 0.0, center))
        if turn:
            for piece in [top, *chairs]:
                piece.position = rotation(yaw(turn)) @ piece.position
                piece.quat = quat_product(yaw(turn), piece.quat)
                piece.bounds = bounds(piece.item.bounds, piece.quat) + piece.position
                piece.clearance = bounds(piece.item.swept, piece.quat) + piece.position
        group = [top, *chairs]
        if any(
            (abs(p.clearance[:, :2]) + program.walkway > limit).any()
            or p.clearance[1, 2] > scene['size'][2]
            or any(not separated(p.clearance, b, program.walkway) for b in blocked)
            for p in group
        ):
            continue
        return group
    raise NoFit('Cannot fit a matched dining set with door and aisle clearance')


def paired_position(tag, anchor, front, side, box, sweep, edge, walkway):
    """Use closed faces for alignment, and swept faces to size shared aisles."""
    if tag == 'coffee_tables':
        delta = (np.ptp(anchor.clearance[:, :2], axis=0) + np.ptp(sweep[:, :2], axis=0)) / 2
        return anchor.clearance.mean(0)[:2] + front * (delta + walkway + 0.04) - sweep.mean(0)[:2]
    xy = anchor.bounds.mean(0)[:2] - box.mean(0)[:2]
    spans = (np.ptp(anchor.bounds[:, :2], axis=0) + np.ptp(box[:, :2], axis=0)) / 2
    if tag in ('chair', 'rug'):
        # A desk chair faces the work surface. A rug lies across the foot of the bed.
        return xy + front * (spans + (0.15 if tag == 'chair' else 0.10))
    axis = np.argmax(abs(front))
    wall = np.sign(front[axis])
    if tag == 'nightstand':
        # Same backing wall as the bed; reserve a gap either side of the frame.
        xy += side * np.array([-front[1], front[0]]) * (spans + 0.08)
        wall = -wall
    # The TV stand belongs on the opposite wall, centred on the sofa.
    xy[axis] = wall * edge[axis] - box[int(wall > 0), axis]
    return xy


def opening_space(scene, key):
    width, height, *bottom = scene[key]
    axis, sign = WALLS[scene.get(key + '_wall', 'south' if key == 'door' else 'east')]
    edge = scene['size'][1 - axis] / 2
    offset = scene.get(key + '_offset', 0)
    z = bottom[0] if bottom else 0
    trim = 0.055 if scene.get('baseboard') else 0
    box = np.empty((2, 3))
    box[:, axis] = [offset - width / 2 - trim, offset + width / 2 + trim]
    depth = 0.75 if key == 'door' else 0.08
    box[:, 1 - axis] = sorted([sign * edge, sign * (edge - depth)])
    box[:, 2] = [z - trim, z + height + trim]
    return box


def furniture(program, scene, catalog, rng, *, shape='L', station=None):
    blocked = []
    door = entry_door(program, scene, catalog, rng)
    if door:
        blocked.append(door.clearance)
    elif 'door' in scene:
        blocked.append(opening_space(scene, 'door'))
    if 'window' in scene:
        blocked.append(opening_space(scene, 'window'))
    if station is None:
        station = []
    quotas = dict(program.furniture)
    if quotas.get('corner_120'):
        placed = fitted_run(shape, scene, catalog, rng, blocked)
        if door and any(not separated(p.clearance, door.clearance, program.walkway) for p in placed):
            raise NoFit('Entry aisle blocked by fitted kitchen')
        # Modules are placed as a complete assembly, never individually.
        for tag in KITCHEN_MODULES:
            quotas.pop(tag, None)
    else:
        placed = counter_run(quotas, scene, catalog, rng, blocked)
    if quotas.get('dining_chair'):
        placed.extend(dining_group(program, scene, catalog, rng, blocked))
    if door:
        placed.append(door)
    if program.workstation:
        from .workstation import reserve

        # Complete the normal surface placement before the remaining quotas.
        # Do not let the quota loop put removed chairs back.
        if quotas.get('countertop'):
            _fill(program, scene, catalog, rng, {'countertop': quotas.pop('countertop')}, placed, blocked)
        if quotas.get('desk'):
            _fill(program, scene, catalog, rng, {'desk': quotas.pop('desk')}, placed, blocked)
        for kind, tags in (('bed', ('bed', 'nightstand', 'rug')), ('coffee_table', ('sofa', 'coffee_tables'))):
            if kind in program.workstation.surface_kinds:
                group = {tag: quotas.pop(tag) for tag in tags if quotas.get(tag)}
                if group:
                    _fill(program, scene, catalog, rng, group, placed, blocked)
        reservation = reserve(program.workstation, scene, blocked, placed, rng)
        if reservation:
            quotas.pop('dining_chair', None)
            placed[:] = [p for p in placed if p.name not in reservation.removed]
            blocked.extend(reservation.blocks)
            station.append(reservation)
    # Reserve wall art and furniture first. Missing or crowded sconces do
    # not cause a retry, nor do absent lights change the sampling stream.
    lights = min(2, quotas.pop('wall_light', 2))
    if lights and any('wall_light' in i.tags for i in catalog.items):
        quotas['wall_light'] = lights
    _fill(program, scene, catalog, rng, quotas, placed, blocked, station)
    return placed


def _fill(program, scene, catalog, rng, quotas, placed, blocked, station=None):
    w, d, h = scene['size']
    limit = np.array([w / 2, d / 2]) - WALL_GAP
    for tag, count in quotas.items():
        optional = tag in ('shelving_unit', 'tv_stand', 'wall_light')
        pool = [
            i
            for i in catalog.items
            if tag in i.tags
            and i.category != 'ceiling_mounted'
            and i.fixed
            and (i.front != 'none' or tag in INTERIOR)
            # This release's cushion requires repeat wrapping outside the unit tile.
            and '/objects/abo/b07hyy8zgy@0.1.0#' not in i.ref
        ]
        if not pool and not optional:
            raise ValueError(f'{program.name}: no eligible furniture for {tag}')
        for n in range(count):
            if any(p.name == f'{tag}_{n}' for p in placed):
                continue
            rng.shuffle(pool)
            pool.sort(key=lambda item: sum(p.item.ref == item.ref for p in placed))
            anchor = next(
                (
                    p
                    for p in placed
                    if (tag == 'chair' and {'desk', 'dining_table'} & set(p.item.tags))
                    or (tag in ('coffee_tables', 'tv_stand') and 'sofa' in p.item.tags)
                    or (tag in ('nightstand', 'rug') and 'bed' in p.item.tags)
                ),
                None,
            )
            options = list(candidates(tag, rng))
            if anchor:
                f = rotation(anchor.quat)[:2, :2] @ rotation(yaw(FRONT[anchor.item.front]))[:2, 0]
                facing = np.arctan2(-f[1], -f[0])
                if tag in ('nightstand', 'rug'):
                    sides = (-1, 1) if tag == 'nightstand' else (0,)
                    options = [(np.arctan2(f[1], f[0]), 'paired', side) for side in sides]
                else:
                    # No fallback to an unrelated wall or arbitrary grid point.
                    options = [(facing, 'paired', None)]
            pair_gap = {'nightstand': 0.05, 'rug': 0.05, 'chair': 0.10}.get(tag, program.walkway)
            blocked_chair = False
            for angle, wall, frac in options:
                for item in pool:
                    front = FRONT[item.front] if item.front != 'none' else pi / 2
                    q = yaw(angle - front)
                    box, sweep = bounds(item.bounds, q), bounds(item.swept, q)
                    edge = limit + WALL_GAP - 0.002 if item.category == 'wall_mounted' else limit
                    lo, hi = -edge - sweep[0, :2], edge - sweep[1, :2]
                    if (lo > hi).any():
                        continue
                    if wall == 'paired':
                        xy = paired_position(tag, anchor, f, frac, box, sweep, edge, program.walkway)
                    elif wall is None:
                        xy = lo + (hi - lo) * frac
                    else:
                        xy = lo + (hi - lo) * frac
                        axis = 1 if wall in (0, 3) else 0
                        # Back gap uses the *closed* G13 box. Reject a swing
                        # that penetrates the wall rather than pushing the
                        # entire piece away from its backing surface.
                        xy[axis] = edge[axis] - box[1, axis] if wall in (0, 2) else -edge[axis] - box[0, axis]
                    z = -box[0, 2] if item.category != 'wall_mounted' else 1.64 - box.mean(0)[2]
                    if tag == 'wall_light':
                        z = 1.75 - item.mount[2]
                    pos = np.array([*xy, z])
                    space = sweep + pos
                    if tag == 'chair' and station and any(
                        not separated(space, b, 0.) for b in station[0].blocks
                    ):
                        blocked_chair = True
                        continue
                    if (
                        (xy < lo - 0.001).any()
                        or (xy > hi + 0.001).any()
                        or space[1, 2] > h
                        or z + box[0, 2] < 0
                        or any(not separated(space, b, 0.02) for b in blocked)
                        or any(
                            not separated(space, p.clearance, pair_gap if p is anchor else program.walkway)
                            for p in placed
                        )
                    ):
                        continue
                    placed.append(Placed(f'{tag}_{n}', item, pos, q, box + pos, space))
                    break
                else:
                    continue
                break
            else:
                if blocked_chair:
                    station[0].removed.append(f'{tag}_{n}')
                    continue
                if optional and (not pool or tag != 'tv_stand'):
                    continue
                raise NoFit(f'{program.name}: cannot fit {tag} #{n + 1} with {program.walkway}m walkway')


def ceiling_items(program, scene, placed, pool, rng, *, reserved=()):
    """Optional, one per anchor. Reject the light, never resample the room."""
    if not pool or not program.max_ceiling_items:
        return []
    width, depth, height = scene['size']
    limit = np.array([width, depth]) / 2 - WALL_GAP
    blocked = [p.clearance for p in placed]
    blocked.extend(reserved)
    for key in ('door', 'window'):
        if key in scene:
            blocked.append(opening_space(scene, key))
    targets = []
    for p in placed:
        if 'dining_table' in p.item.tags:
            targets.append((p.bounds.mean(0)[:2], p.bounds[1, 2] + 0.75))
        elif 'coffee_tables' in p.item.tags or 'bed' in p.item.tags:
            targets.append((p.bounds.mean(0)[:2], 2.0))
    result = []
    for xy, minimum in targets or [((0.0, 0.0), 2.0)]:
        if len(result) >= program.max_ceiling_items:
            break
        for item in rng.sample(pool, len(pool)):
            # The checked local +Z normal already points into the ceiling.
            pos = np.array([*xy, height]) - item.mount
            box = pos + item.bounds
            if (
                box[0, 2] < minimum
                or (abs(box[:, :2]) > limit).any()
                or any(not separated(box, other, 0.02) for other in blocked)
            ):
                continue
            result.append(Placed(f'ceiling_light_{len(result)}', item, pos, yaw(0), box, box))
            blocked.append(box)
            break
    return result


# Local +X of ikeacabinet_1 0.2.x's worktop front edge (m), measured from its collider;
# the package bounds reach further only because of the door handles.
_IKEACABINET_WORKTOP_FRONT = 0.175900


def supports(placed, scene):
    result = {}
    for p in placed:
        if p.name == 'base_60_0' and any(q.name == 'sink_80_0' for q in placed):
            # The 61 cm microwave won't safely fit a single 60 cm cabinet.
            # Treat the continuous level worktop across the pair as one
            # support in the base's frame, inset on all four outside edges.
            neighbour = next(q for q in placed if q.name == 'drawers_60_0')
            lo = np.minimum(p.bounds[0], neighbour.bounds[0])
            hi = np.maximum(p.bounds[1], neighbour.bounds[1])
            result[p.name] = (np.array([*((lo + hi)[:2] / 2), hi[2]]), hi[:2] - lo[:2] - 0.05, p)
            continue
        if p.name == 'drawers_60_0' and any(q.name == 'sink_80_0' for q in placed):
            continue
        if 'sink_base' in p.item.tags:
            # Leave the recessed centre of the SimReady sink empty. Usable
            # side strips measured from the base hulls, in the fixture frame.
            for side, y in (('left', 0.215), ('right', 1.454)):
                center = p.position + rotation(p.quat) @ [0.32, y, 0.0]
                center[2] = p.bounds[1, 2]
                size = abs(rotation(p.quat)[:2, :2]) @ [0.535, 0.315]
                result[p.name + '_' + side] = (center, size, p)
            continue
        if not set(p.item.tags) & {'table', 'cabinet', 'desk', 'countertop', 'base_60', 'drawers_60'}:
            continue
        size = np.ptp(p.bounds, axis=0)
        center = p.bounds.mean(0)
        center[2] = p.bounds[1, 2]
        # Inset to avoid support edges and cabinet handles.
        size[:2] -= 0.08 if 'pantry' in p.item.tags else 0.05
        if 'cabinet' in p.item.tags:
            ref = parse_ref(p.item.ref)
            if ref.id == 'fixtures/molmospaces/ikeacabinet_1' and AssetRef(ref.id, '^0.2.0').matches(
                Version.parse(ref.spec.removeprefix('='))
            ):
                # Handles extend beyond the 0.2.x worktop. Clip only local +X,
                # retaining the generic inset on the rear and sides.
                front = rotation(p.quat)[:2, 0]
                excess = max(0.0, p.item.bounds[1][0] - 0.025 - _IKEACABINET_WORKTOP_FRONT)
                center[:2] -= front * (excess / 2)
                size[:2] -= abs(front) * excess
        result[p.name] = (center, size[:2], p)
    result['shell'] = (np.zeros(3), np.array(scene['size'][:2]) - 0.2, None)
    return result


def obb(item, position, quat):
    center, size, q = item.obb
    return (position + rotation(quat) @ center, np.asarray(size) / 2, rotation(quat_product(quat, q)))


def intersects(a, b, margin=0.025):
    """Separating-axis test including edge cross products."""
    ca, ha, ra = a
    cb, hb, rb = b
    for axis in [*ra.T, *rb.T, *(np.cross(x, y) for x in ra.T for y in rb.T)]:
        norm = np.linalg.norm(axis)
        if norm > 1e-9 and abs(axis @ (ca - cb)) > abs(axis @ ra) @ ha + abs(axis @ rb) @ hb + margin * norm:
            return False
    return True


def mug_margin(center, size, owner, placed):
    """Keep loose mugs away from exposed ends of fitted counter runs."""
    axis = int(np.argmax(abs(rotation(owner.quat)[:2, 1])))
    lo, hi = center[axis] + np.array([-0.5, 0.5]) * size[axis]
    margins = np.zeros((2, 2))
    for side, end in enumerate((lo, hi)):
        point = center.copy()
        point[2] -= 0.01
        point[axis] = end + (0.05 if side else -0.05)
        if not any(np.all((p.bounds[0] <= point) & (point <= p.bounds[1])) for p in placed):
            # A tipped mug can roll ~20 cm after a short drop. Keep its
            # entire footprint on the inner part of the terminal module.
            margins[side, axis] = 0.20
    return margins


def scatter(program, scene, placed, catalog, rng, *, reserved=(), shortfall=None):
    surfaces = supports(placed, scene)
    window = opening_space(scene, 'window') if scene.get('window') else None
    quotas = dict(program.furniture)
    result, boxes, receptacles = [], [], {}
    for name, (center, size, owner) in surfaces.items():
        local = rotation(owner.quat).T @ (center - owner.position) if owner else center
        dims = abs(rotation(owner.quat)[:2, :2].T) @ size if owner else size
        receptacles[name + '_top'] = {
            'entity': owner.name if owner else 'shell',
            'size': [*dims, 0.01],
            'pose': {'position': local.tolist()},
        }
    occupancy = {name: 0 for name in surfaces}
    for tag, count in program.scatter:
        pool = [i for i in catalog.items if tag in i.tags and i.mount is None]
        for n in range(count):
            rng.shuffle(pool)
            pool.sort(key=lambda item: sum(p.item.ref == item.ref for p in result))
            options = list(surfaces)
            rng.shuffle(options)
            options.sort(key=lambda name: (name == 'shell', occupancy[name]))
            for name in options:
                center, size, owner = surfaces[name]
                if not owner and placed:
                    continue  # tabletop props must never fall back to the floor
                tags = set(owner.item.tags) if owner else set()
                if quotas.get('nightstand') and tag == 'lamp' and 'nightstand' not in tags:
                    continue
                if quotas.get('dining_chair') and tag in ('plate', 'vase') and 'dining_table' not in tags:
                    continue
                if tag in ('monitor', 'keyboard') and 'desk' not in tags:
                    continue
                if tag in ('microwave', 'toaster', 'kettle') and not tags & {
                    'pantry',
                    'cabinet',
                    'sink_base',
                    'base_60',
                    'drawers_60',
                }:
                    continue
                if tag == 'kettle' and 'cabinet' in tags:
                    continue
                if tag == 'microwave' and 'pantry' not in tags and name != 'base_60_0':
                    continue
                if tag == 'lamp' and 'coffee_tables' in tags:
                    continue
                for item in pool:
                    standing = (
                        rng.choice(item.standing)
                        if item.standing
                        else {'quat': [1, 0, 0, 0], 'position': [0, 0, 0]}
                    )
                    q = (
                        owner.quat
                        if item.fixed and owner
                        else quat_product(yaw(rng.uniform(-pi, pi)), standing['quat'])
                    )
                    # These two SimReady releases face -Y in the package frame.
                    if any(
                        pid in item.ref
                        for pid in (
                            '/objects/simready/computer_keyboard_a01@0.1.0#',
                            '/objects/simready/computer_monitor_office_a01@0.1.0#',
                        )
                    ):
                        q = quat_product(owner.quat, yaw(pi / 2))
                    if tag in ('plate', 'bowl', 'book', 'paper_product', 'kettle', 'mug'):
                        q = quat_product(yaw(rng.choice((0.0, pi / 2, -pi / 2, pi))), standing['quat'])
                    box, sweep = bounds(item.bounds, q), bounds(item.swept, q)
                    freedom = size - np.ptp(box[:, :2], axis=0)
                    if tag == 'mug' and tags & {'base_60', 'drawers_60'}:
                        lo, hi = mug_margin(center, size, owner, placed)
                        freedom -= lo + hi
                        offset_bias = (lo - hi) / 2
                    else:
                        offset_bias = 0.0
                    if np.min(freedom) < 0:
                        continue
                    # Try opposite ends before the interior, leaving space
                    # for later settings on shallow tops.
                    offsets = [(a, b) for a in (-0.45, 0.45, 0.0) for b in (-0.45, 0.45, 0.0)]
                    rng.shuffle(offsets)
                    offsets.sort(key=lambda xy: -abs(xy[0]) - abs(xy[1]))
                    for attempt in range(24):
                        uv = (
                            offsets[attempt]
                            if attempt < len(offsets)
                            else [rng.uniform(-0.47, 0.47) for _ in range(2)]
                        )
                        offset = np.array(uv) * freedom + offset_bias
                        if tag in ('monitor', 'keyboard') and attempt == 0:
                            sign = -1 if tag == 'monitor' else 1
                            offset = sign * rotation(owner.quat)[:2, 0] * freedom * 0.32
                        if tag == 'kettle' and attempt == 0:
                            offset = np.zeros(2)
                        if tag == 'microwave' and attempt == 0:
                            offset = rotation(owner.quat)[:2, 1] * freedom * 0.40
                        if quotas.get('dining_chair') and tag in ('plate', 'vase'):
                            offset = np.zeros(2)
                            if tag == 'plate':
                                seat = next((p for p in placed if p.name == f'dining_chair_{n}'), None)
                                if seat is None:
                                    continue
                                facing = rotation(seat.quat)[:2, 0]
                                offset = seat.bounds.mean(0)[:2] - center[:2]
                                offset = np.where(abs(facing) > 0.5, -facing * (size / 2 - 0.15), offset)
                        if 'nightstand' in tags and tag == 'lamp':
                            offset = np.zeros(2)
                        xy = center[:2] + offset - box.mean(0)[:2]
                        pos = np.array([*xy, center[2] - box[0, 2] + (0.001 if item.fixed else 0.003)])
                        space = pos + sweep
                        if (
                            space[1, 2] >= scene['size'][2]
                            or any(not separated(space, b, 0.025) for b in reserved)
                            or (window is not None and not separated(space, window, 0.002))
                            or (abs(space[:, :2]) >= np.array(scene['size'][:2]) / 2 - 0.02).any()
                            or any(
                                p is not owner
                                # Only seat pads and legs project under the
                                # supported tabletop; the backs are outside.
                                and not ('dining_table' in tags and 'dining_chair' in p.item.tags)
                                and not separated(space, p.clearance, 0.035)
                                for p in placed + result
                            )
                        ):
                            continue
                        if item.obb:
                            rect = obb(item, pos, q)
                            if any(intersects(rect, other) for other in boxes):
                                continue
                            boxes.append(rect)
                        occupancy[name] += 1
                        result.append(Placed(f'{tag}_{n}', item, pos, q, box + pos, space))
                        break
                    else:
                        continue
                    break
                else:
                    continue
                break
            else:
                if reserved and pool and shortfall is not None:
                    shortfall[tag] = shortfall.get(tag, 0) + 1
                    continue
                raise NoFit(f'{program.name}: cannot fit supported {tag} #{n + 1}')
    return result, receptacles
