"""Wall-first placement and support-local standing-pose scatter."""

from dataclasses import dataclass
from itertools import product
from math import cos, pi, sin

import numpy as np
from unienv_sim.assets.importers.primitives import quat_product, rotation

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

    def row(self):
        result = {'ref': self.item.ref, 'pose': {'position': self.position.tolist(), 'quat': list(self.quat)}}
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


def shell(program, rng):
    result = {
        'size': [round(rng.uniform(*span), 3) for span in (program.width, program.depth, program.height)],
        'baseboard': 0.095,
    }
    if program.door:
        result['door'] = [0.94, 2.15]
        result['hallway_depth'] = 1.35
    if program.window:
        result['window'] = [1.65, 1.3, 0.96]
    return result


WALL_GAP = 0.024  # clears the 18 mm baseboard
INTERIOR = {'coffee_tables', 'rug', 'chair'}


def project(box, axis):
    return corners(box)[:, :2] @ axis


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


def furniture(program, scene, catalog, rng):
    w, d, h = scene['size']
    limit = np.array([w / 2, d / 2]) - WALL_GAP
    blocked = []
    if 'door' in scene:
        width, height = scene['door']
        blocked.append(np.array([[-width / 2, -d / 2, 0], [width / 2, -d / 2 + 0.75, height]]))
    if 'window' in scene:
        width, height, sill = scene['window']
        blocked.append(np.array([[w / 2 - 0.08, -width / 2, sill], [w / 2, width / 2, sill + height]]))
    placed = counter_run(dict(program.furniture), scene, catalog, rng, blocked)
    for tag, count in program.furniture:
        pool = [
            i
            for i in catalog.items
            if tag in i.tags
            and i.fixed
            and (i.front != 'none' or tag in INTERIOR)
            # This release's cushion requires repeat wrapping outside the unit tile.
            and '/objects/abo/b07hyy8zgy@0.1.0#' not in i.ref
        ]
        if not pool:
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
                    or (tag == 'coffee_tables' and 'sofa' in p.item.tags)
                ),
                None,
            )
            options = list(candidates(tag, rng))
            if anchor:
                f = rotation(anchor.quat)[:2, :2] @ rotation(yaw(FRONT[anchor.item.front]))[:2, 0]
                facing = np.arctan2(-f[1], -f[0])
                if tag == 'chair':
                    # No fallback to an unrelated wall or arbitrary grid point.
                    options = [(facing, 'paired', None)]
                else:
                    options.insert(0, (facing, 'paired', None))
            for angle, wall, frac in options:
                for item in pool:
                    front = FRONT[item.front] if item.front != 'none' else pi / 2
                    q = yaw(angle - front)
                    box, sweep = bounds(item.bounds, q), bounds(item.swept, q)
                    edge = limit + WALL_GAP - 0.002 if item.category == 'wall_mounted' else limit
                    lo, hi = -edge - sweep[0, :2], edge - sweep[1, :2]
                    if (lo > hi).any():
                        continue
                    if wall == 'paired' and tag == 'chair':
                        # The knee space is centred under the desktop. The gap
                        # between the two front faces isn't a pedestrian aisle.
                        xy = anchor.bounds.mean(0)[:2] - box.mean(0)[:2]
                        xy += f * (
                            np.ptp(anchor.bounds[:, :2], axis=0) / 2 + np.ptp(box[:, :2], axis=0) / 2 + 0.15
                        )
                    elif wall == 'paired':
                        delta = np.ptp(anchor.clearance[:, :2], axis=0) / 2 + np.ptp(sweep[:, :2], axis=0) / 2
                        xy = (
                            anchor.clearance.mean(0)[:2]
                            + f * (delta + program.walkway + 0.04)
                            - sweep.mean(0)[:2]
                        )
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
                            not separated(
                                space, p.clearance, 0.1 if tag == 'chair' and p is anchor else program.walkway
                            )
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
                raise ValueError(f'{program.name}: cannot fit {tag} #{n + 1} with {program.walkway}m walkway')
    return placed


def supports(placed, scene):
    result = {}
    for p in placed:
        if 'sink_base' in p.item.tags:
            # Leave the recessed centre of the SimReady sink empty. Usable
            # side strips measured from the base hulls, in the fixture frame.
            for side, y in (('left', 0.215), ('right', 1.454)):
                center = p.position + rotation(p.quat) @ [0.32, y, 0.0]
                center[2] = p.bounds[1, 2]
                size = abs(rotation(p.quat)[:2, :2]) @ [0.535, 0.315]
                result[p.name + '_' + side] = (center, size, p)
            continue
        if not set(p.item.tags) & {'table', 'cabinet', 'desk', 'countertop'}:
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
                if tag in ('monitor', 'keyboard') and 'desk' not in tags:
                    continue
                if tag in ('microwave', 'toaster', 'kettle') and not tags & {'pantry', 'cabinet', 'sink_base'}:
                    continue
                if tag == 'kettle' and 'cabinet' in tags:
                    continue
                if tag == 'microwave' and 'pantry' not in tags:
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
                        xy = center[:2] + offset - box.mean(0)[:2]
                        pos = np.array([*xy, center[2] - box[0, 2] + (0.001 if item.fixed else 0.003)])
                        space = pos + sweep
                        if (
                            space[1, 2] >= scene['size'][2]
                            or (abs(space[:, :2]) >= np.array(scene['size'][:2]) / 2 - 0.02).any()
                            or any(
                                p is not owner and not separated(space, p.clearance, 0.035)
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
