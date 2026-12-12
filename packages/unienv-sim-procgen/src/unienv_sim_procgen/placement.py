"""Wall-first placement and support-local standing-pose scatter."""

from dataclasses import dataclass
from itertools import product
from math import cos, pi, sin

import numpy as np
from unienv_sim.assets.importers.primitives import quat_product, rotation
from unienv_sim_assets.ref import parse_ref

from .catalog import Item, corners

FRONT = {'+x': 0.0, '+y': pi / 2, '-x': pi, '-y': -pi / 2, 'none': 0.0}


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


def shell(program, rng, catalog=None):
    result = {
        'size': [round(rng.uniform(*span), 3) for span in (program.width, program.depth, program.height)],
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
        result['window'] = [1.65, 1.3, 0.96]
    return result


WALL_GAP = 0.024  # clears the 18 mm baseboard
INTERIOR = {'coffee_tables', 'rug', 'chair'}


def project(box, axis):
    return corners(box)[:, :2] @ axis


def corner_run(quotas, scene, catalog, rng, blocked):
    """Grow two THOR returns from the north-west corner into the aisle.

    The refrigerator's door projects beyond its -Y side, so that side faces
    the free end of the west return. Neighbouring modules share an aisle.
    """
    w, d, h = scene['size']
    origin = np.array([-w / 2 + WALL_GAP, d / 2 - WALL_GAP])
    seam = 0.002
    pieces, counts = [], {}

    def module(tag):
        pool = [i for i in catalog.items if tag in i.tags and i.fixed and i.front == '+x']
        if not pool:
            raise ValueError(f'Missing fitted kitchen module {tag}')
        return rng.choice(pool)

    def install(tag, item, q, xy, bottom=0.0):
        box = bounds(item.bounds, q)
        pos = np.array([*xy, bottom - box[0, 2]])
        space = bounds(item.swept, q) + pos
        if (
            space[1, 2] >= h
            or (np.abs(space[:, :2]) > np.array([w, d]) / 2 - 0.018).any()
            or any(not separated(space, b, 0.02) for b in blocked)
            or any(not separated(space, p.clearance, 0.0) for p in pieces)
        ):
            raise ValueError(f'Cannot fit {tag} in L-run with full swing clearance')
        n = counts.get(tag, 0)
        counts[tag] = n + 1
        pieces.append(Placed(f'{tag}_{n}', item, pos, q, box + pos, space))

    corner = module('corner_120')
    corner_size = np.ptp(corner.bounds, axis=0)
    install('corner_120', corner, yaw(0), origin + [-corner.bounds[0][0], -corner.bounds[1][1]])
    # Keep the sink clear of uppers and put the microwave across the seam
    # of the two west bases. The east and south walls carry the openings.
    north = ['base_60', 'sink_80', 'drawers_60', 'base_60']
    if rng.choice([False, True]):
        north.reverse()
    west = ['base_60', 'drawers_60', 'refrigerator']
    for angle, run, along, span in [
        (0.0, west, [0.0, -1.0], corner_size[1]),
        (-pi / 2, north, [1.0, 0.0], corner_size[0]),
    ]:
        q = yaw(angle)
        normal = np.round(rotation(q)[:2, 0])
        along = np.array(along)
        cursor = span + seam
        for idx, tag in enumerate(run):
            item = module(tag)
            box = bounds(item.bounds, q)
            offset = cursor - project(box, along).min()
            xy = origin + along * offset - normal * project(box, normal).min()
            install(tag, item, q, xy)
            cursor += np.ptp(project(box, along)) + seam
            # One continuous pair on each return; the 80 cm sink breaks
            # the north run, so use the adjacent drawer and base there.
            if tag in ('base_60', 'drawers_60') and abs(idx - run.index('drawers_60')) <= 1:
                upper = module('wall_60')
                upper_box = bounds(upper.bounds, q)
                centered = offset + project(box, along).mean() - project(upper_box, along).mean()
                xy = origin + along * centered - normal * project(upper_box, normal).min()
                install('wall_60', upper, q, xy, 1.45)
    if any(quotas.get(tag) != n for tag, n in counts.items()):
        raise ValueError('Fitted kitchen quotas do not match the L-run')
    return pieces


def counter_run(quotas, scene, catalog, rng, blocked):
    """Tangent +Y in the cabinets' front frame runs along the wall.

    Abutting units share a single aisle on the exposed side. Space them
    laterally by their full swings, not by the pedestrian walkway width.
    The fridge hinge and pantry swing face away from the adjacent counter.
    """
    if quotas.get('corner_120'):
        return corner_run(quotas, scene, catalog, rng, blocked)
    run = ('refrigerator', 'pantry', 'sink_base')
    if not all(quotas.get(tag) for tag in run):
        return []
    w, d, height = scene['size']
    walls = [(0.0, d, w), (-pi / 2, w, d)]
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
    raise ValueError('Cannot fit a continuous fridge, pantry and sink base run with open-door clearance')


def candidates(tag, rng):
    """(facing, wall index, offset fraction) followed by an interior grid."""
    walls = [0, 1, 2, 3]  # north, west, east, south
    rng.shuffle(walls)
    if tag in ('sofa', 'desk', 'refrigerator', 'cabinet', 'armchair', 'end_tables', 'wall_art'):
        walls.sort(key=lambda i: i >= 2)
    offsets = [0.5, 0.0, 1.0, 0.27, 0.73, 0.12, 0.88]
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
    if not 0 <= program.door_ajar_deg <= 90 or width >= w or height >= h:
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
    # Rotate -X toward +Y. The casing spans [-.033, .071] in local X;
    # centre that profile, not the handle bounds, in the 10 cm wall.
    item = rng.choice(matches)
    q = yaw(-pi / 2)
    box = bounds(item.bounds, q)
    pos = np.array([-box.mean(0)[0], -d / 2 - 0.05 + 0.019, -box[0, 2]])
    sweep = bounds(item.swept, q) + pos
    if (np.abs(sweep[:, 0]) > w / 2 - WALL_GAP).any() or sweep[1, 1] > d / 2 - WALL_GAP:
        raise ValueError('Door swing does not fit room')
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
    fixtures = {}
    for item in catalog.items:
        if not item.fixed or item.front != '+x' or not {'dining_table', 'dining_chair'} & set(item.tags):
            continue
        ref = parse_ref(item.ref)
        if ref.spec == '0.1.0' and ref.id.startswith('fixtures/molmospaces/'):
            fixtures[ref.id.removeprefix('fixtures/molmospaces/')] = item
    pairs = [(fixtures[t], fixtures[c]) for t, c in DINING_SETS.items() if t in fixtures and c in fixtures]
    rng.shuffle(pairs)
    limit = np.array(scene['size'][:2]) / 2 - WALL_GAP
    for table, chair in pairs:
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
        group = [top, *chairs]
        if any(
            (abs(p.clearance[:, :2]) + program.walkway > limit).any()
            or p.clearance[1, 2] > scene['size'][2]
            or any(not separated(p.clearance, b, program.walkway) for b in blocked)
            for p in group
        ):
            continue
        return group
    raise ValueError('Cannot fit a matched dining set with door and aisle clearance')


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


def furniture(program, scene, catalog, rng):
    w, d, h = scene['size']
    limit = np.array([w / 2, d / 2]) - WALL_GAP
    blocked = []
    door = entry_door(program, scene, catalog, rng)
    if door:
        blocked.append(door.clearance)
    elif 'door' in scene:
        width, height = scene['door']
        blocked.append(np.array([[-width / 2, -d / 2, 0], [width / 2, -d / 2 + 0.75, height]]))
    if 'window' in scene:
        width, height, sill = scene['window']
        blocked.append(np.array([[w / 2 - 0.08, -width / 2, sill], [w / 2, width / 2, sill + height]]))
    quotas = dict(program.furniture)
    placed = counter_run(quotas, scene, catalog, rng, blocked)
    if quotas.get('dining_chair'):
        placed.extend(dining_group(program, scene, catalog, rng, blocked))
    if door:
        placed.append(door)
    for tag, count in program.furniture:
        optional = tag in ('shelving_unit', 'tv_stand')
        pool = [
            i
            for i in catalog.items
            if tag in i.tags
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
            if tag == 'sofa' and quotas.get('tv_stand'):
                # The south wall has the entry. Place the TV below the east window.
                options.sort(key=lambda o: o[1] != 1)
            if tag == 'bed':
                options.sort(key=lambda o: o[1] != 0)
            if anchor:
                f = rotation(anchor.quat)[:2, :2] @ rotation(yaw(FRONT[anchor.item.front]))[:2, 0]
                facing = np.arctan2(-f[1], -f[0])
                if tag in ('nightstand', 'rug'):
                    sides = (-1, 1) if tag == 'nightstand' else (0,)
                    options = [(np.arctan2(f[1], f[0]), 'paired', side) for side in sides]
                elif tag in ('chair', 'tv_stand'):
                    # No fallback to an unrelated wall or arbitrary grid point.
                    options = [(facing, 'paired', None)]
                else:
                    options.insert(0, (facing, 'paired', None))
            pair_gap = {'nightstand': 0.05, 'rug': 0.05, 'chair': 0.10}.get(tag, program.walkway)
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
                    pos = np.array([*xy, z])
                    space = sweep + pos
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
                if optional:
                    continue
                raise ValueError(f'{program.name}: cannot fit {tag} #{n + 1} with {program.walkway}m walkway')
    return placed


def supports(placed, scene):
    result = {}
    for p in placed:
        if p.name == 'base_60_0' and any(q.name == 'corner_120_0' for q in placed):
            # The 61 cm microwave won't safely fit a single 60 cm cabinet.
            # Treat the continuous level worktop on the west return as one
            # support in the base's frame, inset on all four outside edges.
            neighbour = next(q for q in placed if q.name == 'drawers_60_0')
            lo = np.minimum(p.bounds[0], neighbour.bounds[0])
            hi = np.maximum(p.bounds[1], neighbour.bounds[1])
            result[p.name] = (np.array([*((lo + hi)[:2] / 2), hi[2]]), hi[:2] - lo[:2] - 0.05, p)
            continue
        if p.name == 'drawers_60_0' and any(q.name == 'corner_120_0' for q in placed):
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


def scatter(program, scene, placed, catalog, rng):
    surfaces = supports(placed, scene)
    # A low cabinet fits under the window, but its contents must also
    # clear the projecting sill (60 mm into the room, 55 mm deep).
    sill_box = None
    if scene.get('window') and scene.get('baseboard'):
        width, _, sill = scene['window']
        x, y = scene['size'][0] / 2, width / 2 + 0.055
        sill_box = np.array([[x - 0.06, -y, sill - 0.055], [x, y, sill]])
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
        pool = [i for i in catalog.items if tag in i.tags]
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
                        offset = np.array(uv) * freedom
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
                            or (sill_box is not None and not separated(space, sill_box, 0.002))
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
                raise ValueError(f'{program.name}: cannot fit supported {tag} #{n + 1}')
    return result, receptacles
