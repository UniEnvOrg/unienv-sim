"""Wall-first placement and support-local standing-pose scatter."""

from dataclasses import dataclass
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
    if program.window:
        result['window'] = [1.65, 1.3, 0.96]
    return result


def candidates(tag, rng):
    """(facing, wall index, offset fraction) followed by an interior grid."""
    walls = [0, 1, 2, 3]  # north, west, east, south
    rng.shuffle(walls)
    if tag in ('sofa', 'desk', 'refrigerator', 'cabinet'):
        walls.sort(key=lambda i: i >= 2)
    for frac in (0.5, 0.08, 0.92, 0.27, 0.73):
        for wall in walls:
            yield (-pi / 2, 0.0, pi, pi / 2)[wall], wall, frac
    if tag == 'wall_art':
        return
    for x in (0.5, 0.3, 0.7, 0.1, 0.9):
        for y in (0.5, 0.3, 0.7, 0.1, 0.9):
            yield rng.choice((0.0, pi / 2, pi, -pi / 2)), None, (x, y)


def furniture(program, scene, catalog, rng):
    w, d, h = scene['size']
    limit = np.array([w / 2, d / 2]) - 0.032
    blocked = []
    if 'door' in scene:
        width, height = scene['door']
        blocked.append(np.array([[-width / 2, -d / 2, 0], [width / 2, -d / 2 + 0.75, height]]))
    if 'window' in scene:
        width, height, sill = scene['window']
        blocked.append(np.array([[w / 2 - 0.08, -width / 2, sill], [w / 2, width / 2, sill + height]]))
    placed = []
    for tag, count in program.furniture:
        pool = [i for i in catalog.items if tag in i.tags and i.fixed]
        if not pool:
            raise ValueError(f'{program.name}: no eligible furniture for {tag}')
        for n in range(count):
            rng.shuffle(pool)
            pool.sort(key=lambda item: sum(p.item.ref == item.ref for p in placed))
            anchor = next(
                (
                    p
                    for p in placed
                    if (tag == 'chair' and 'desk' in p.item.tags)
                    or (tag == 'coffee_tables' and 'sofa' in p.item.tags)
                ),
                None,
            )
            options = list(candidates(tag, rng))
            if anchor:
                f = rotation(anchor.quat)[:2, :2] @ rotation(yaw(FRONT[anchor.item.front]))[:2, 0]
                facing = np.arctan2(-f[1], -f[0])
                options.insert(0, (facing, 'paired', None))
            for angle, wall, frac in options:
                for item in pool:
                    front = FRONT[item.front] if item.front != 'none' else pi / 2
                    q = yaw(angle - front)
                    box, sweep = bounds(item.bounds, q), bounds(item.swept, q)
                    edge = limit + 0.03 if item.category == 'wall_mounted' else limit
                    lo, hi = -edge - sweep[0, :2], edge - sweep[1, :2]
                    if (lo > hi).any():
                        continue
                    if wall == 'paired':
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
                        xy[axis] = (hi if wall in (0, 2) else lo)[axis]
                    z = -box[0, 2] if item.category != 'wall_mounted' else 1.64 - box.mean(0)[2]
                    pos = np.array([*xy, z])
                    space = sweep + pos
                    if (
                        (xy < lo - 1e-7).any()
                        or (xy > hi + 1e-7).any()
                        or space[1, 2] > h
                        or z + box[0, 2] < 0
                        or any(not separated(space, b, 0.02) for b in blocked)
                        or any(not separated(space, p.clearance, program.walkway) for p in placed)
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
        if not set(p.item.tags) & {'table', 'cabinet', 'desk', 'countertop'}:
            continue
        size = np.ptp(p.bounds, axis=0)
        center = p.bounds.mean(0)
        center[2] = p.bounds[1, 2]
        # Inset to avoid support edges and cabinet handles.
        size[:2] -= 0.05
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
            'entity': name,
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
                if tag in ('monitor', 'microwave', 'toaster') and (
                    not owner or ('desk' if tag == 'monitor' else 'cabinet') not in owner.item.tags
                ):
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
                    # This display has its screen on -Y in the package frame.
                    if tag == 'monitor' and '/objects/simready/computer_monitor_office_a01@0.1.0#' in item.ref:
                        q = quat_product(owner.quat, yaw(pi / 2))
                    box, sweep = bounds(item.bounds, q), bounds(item.swept, q)
                    freedom = size - np.ptp(box[:, :2], axis=0)
                    if np.min(freedom) < 0:
                        continue
                    for attempt in range(20):
                        offset = np.array([rng.uniform(-0.4, 0.4) for _ in range(2)]) * freedom
                        if tag == 'monitor' and attempt == 0:
                            offset = -rotation(owner.quat)[:2, 0] * freedom * 0.32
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
