"""Optional robot work cells. All dimensions are in metres, robot forward is +X."""

from dataclasses import asdict, dataclass
from hashlib import sha256
from math import atan2, isfinite, pi

import numpy as np
from unienv_sim.assets.importers.primitives import rotation
from unienv_sim_collection.scenes.table import TableRecipe

from .catalog import canonical
from .placement import FRONT, SEAM, WALL_GAP, NoFit, separated, yaw


def _pair(values, *, ordered=False):
    if len(values) != 2 or not all(map(isfinite, values)) or ordered and values[0] >= values[1]:
        raise ValueError(f'Invalid workstation dimensions {values}')


@dataclass(frozen=True)
class WorkVolume:
    """XY intervals in base coordinates; Z limits are (datum, signed offset)."""

    x: tuple[float, float]
    y: tuple[float, float]
    z: tuple[tuple[str, float], tuple[str, float]]
    clip_wall: bool = False

    def __post_init__(self):
        _pair(self.x, ordered=True)
        _pair(self.y, ordered=True)
        if (
            type(self.clip_wall) is not bool
            or len(self.z) != 2
            or any(r not in ('floor', 'surface', 'base') or not isfinite(v) for r, v in self.z)
        ):
            raise ValueError('Invalid workstation height reference or offset')


@dataclass(frozen=True)
class WorkstationSpec:
    footprint: tuple[tuple[float, float], ...]
    setback: float
    lateral: float
    swept: tuple[WorkVolume, ...]
    approach: WorkVolume
    surface_kinds: tuple[str, ...]
    surface_height: tuple[float, float]
    min_free: tuple[float, float]
    calibrated_surface_height: float
    calibrated_base_z: float
    base_z_range: tuple[float, float]
    fallback_table: TableRecipe | None = None
    required: bool = True

    def __post_init__(self):
        for p in self.footprint:
            _pair(p)
        for pair in (self.base_z_range, self.surface_height, self.min_free):
            _pair(pair)
        heights = (self.base_z_range, self.surface_height)
        if (
            len(self.footprint) < 3
            or not self.swept
            or type(self.required) is not bool
            or not isfinite(self.lateral)
            or any(lo > hi or lo <= 0 for lo, hi in heights)
            or any(
                not isfinite(v) or v <= 0
                for v in (
                    *self.min_free,
                    self.setback,
                    self.calibrated_surface_height,
                    self.calibrated_base_z,
                )
            )
            or set(self.surface_kinds) - {'counter', 'desk', 'dining_table'}
        ):
            raise ValueError('Invalid workstation specification')
        if self.fallback_table and (
            self.fallback_table.size[2] != self.calibrated_surface_height
            or self.fallback_table.material is not None
        ):
            raise ValueError('Fallback requires a calibrated, default-material TableRecipe')

    @classmethod
    def from_dict(cls, data):
        table = data.get('fallback_table')

        def volume(v):
            return WorkVolume(**{**v, 'x': tuple(v['x']), 'y': tuple(v['y']), 'z': tuple(map(tuple, v['z']))})

        return cls(
            **{
                **data,
                'footprint': tuple(map(tuple, data['footprint'])),
                **{
                    k: tuple(data[k]) for k in ('surface_kinds', 'min_free', 'surface_height', 'base_z_range')
                },
                'swept': tuple(map(volume, data['swept'])),
                'approach': volume(data['approach']),
                'fallback_table': None
                if table is None
                else TableRecipe(**{**table, 'size': tuple(table['size'])}),
            }
        )


@dataclass
class Reservation:
    """Attempt-local only. Never store temporary blockers on the shell or program."""

    row: dict
    blocks: list
    removed: list[str]


def _front(piece):
    return np.round(rotation(piece.quat)[:2, :2] @ rotation(yaw(FRONT[piece.item.front]))[:2, 0])


def _surfaces(kind, placed):
    if kind != 'counter':
        for p in placed:
            if kind not in p.item.tags:
                continue
            directions = [_front(p)] if kind == 'desk' else ([1, 0], [-1, 0], [0, 1], [0, -1])
            for front in directions:
                yield [p], np.array(front)
        return
    # Join only coplanar, contiguous worktops on the same run. Never span
    # a sink, a corner, the gap between two runs or an appliance.
    pieces = [p for p in placed if {'base_60', 'drawers_60', 'countertop'} & set(p.item.tags)]
    # Run assembly order may be increasing *or* decreasing in world XY.
    pieces.sort(key=lambda p: tuple(p.bounds[0, :2].round(6)))
    while pieces:
        run = [pieces.pop(0)]
        front = _front(run[0])
        axis = int(np.argmax(abs(front)))
        along = 1 - axis
        for p in sorted(pieces, key=lambda q: q.bounds[0, along]):
            if (
                np.array_equal(front, _front(p))
                and np.allclose(p.bounds[:, [axis, 2]], run[0].bounds[:, [axis, 2]])
                and abs(p.bounds[0, along] - run[-1].bounds[1, along]) <= SEAM + 1e-6
            ):
                run.append(p)
                pieces.remove(p)
        yield run, front


def _tables(recipe, scene, rng):
    width, depth, h = recipe.size
    half = np.array(scene['size'][:2]) / 2 - WALL_GAP
    fronts = [np.array(f) for f in ((0, 1), (0, -1), (1, 0), (-1, 0))]
    rng.shuffle(fronts)
    for inset in (0.0, 0.4, 0.85):
        for shift in (0.0, 0.58, -0.58, 1.0, -1.0):
            for front in fronts:
                side = np.array([-front[1], front[0]])
                extent = (abs(front) * depth + abs(side) * width) / 2
                center = (half - extent) * (side * shift - front) + inset * front
                box = np.array([[*(center - extent), 0.0], [*(center + extent), h]])
                surface = {
                    'name': 'workstation_table',
                    'size': recipe.size,
                    'top': recipe.top,
                    'leg': recipe.leg,
                    'pose': [*center, 0.0, *yaw(atan2(front[1], front[0]) + pi / 2)],
                }
                yield box, front, surface


def _candidate(spec, scene, blocked, placed, box, front, support, table=None, shift=0.0):
    h = box[1, 2]
    z = spec.calibrated_base_z + (h - spec.calibrated_surface_height)
    side = np.array([-front[1], front[0]])
    width, depth = spec.min_free
    span = np.ptp(box[:, :2], axis=0)
    if (
        not spec.surface_height[0] <= h <= spec.surface_height[1]
        or not spec.base_z_range[0] <= z <= spec.base_z_range[1]
        or span @ abs(side) < width
        or span @ abs(front) < depth
    ):
        return None
    edge = box.mean(0)[:2] + front * (span @ abs(front)) / 2 + side * shift
    origin = edge + spec.setback * front - spec.lateral * side
    axes = np.array([-front, -side])
    footprint = np.asarray(spec.footprint) @ axes + origin
    datum = {'floor': 0.0, 'surface': h, 'base': z}

    def volume(v):
        lo, hi = (datum[r] + offset for r, offset in v.z)
        if lo >= hi:
            raise ValueError('Empty workstation height interval')
        xy = np.column_stack((v.x, v.y)) @ axes + origin
        return np.array([[*xy.min(0), lo], [*xy.max(0), hi]])

    swept = [volume(v) for v in spec.swept]
    approach = volume(spec.approach)
    foot = np.array([[*footprint.min(0), 0.0], [*footprint.max(0), z]])
    if not separated(foot, box, 0.0) or not separated(approach, box, 0.0):
        return None
    # Only a wall backing the worktop may shorten forward reach. Keep the
    # original bounds for every collision check except against that wall.
    half = np.array(scene['size'][:2]) / 2
    forward = -front
    axis = int(np.argmax(abs(forward)))
    end = int(forward[axis] > 0)
    boundary = forward[axis] * half[axis]
    clipped = []
    clip = None
    for v, b in zip(spec.swept, swept):
        c = b.copy()
        if (
            v.clip_wall
            and support
            and abs(box[end, axis] - boundary) <= WALL_GAP + 1e-6
            and (b[end, axis] - boundary) * forward[axis] > 0
        ):
            c[end, axis] = boundary
            clip = {
                'wall': (('west', 'east'), ('south', 'north'))[axis][end],
                'depth_from_edge': abs(boundary - edge[axis]),
            }
        clipped.append(c)
    if clip:
        depth = min(span @ abs(front), clip['depth_from_edge'])
    edge_points = [edge + side * width / 2, edge - side * width / 2]
    free = np.array([*edge_points, *(p - front * depth for p in reversed(edge_points))])
    clear = np.array([[*free.min(0), h], [*free.max(0), scene['size'][2]]])
    if len(support) > 1:
        # Do not exempt all cabinets on a long run. Only those directly
        # under the reserved rectangle may have inaccessible doors.
        under = {
            p.name
            for p in placed
            if p.name in support
            and np.all(np.minimum(free.max(0), p.bounds[1, :2]) > np.maximum(free.min(0), p.bounds[0, :2]))
        }
        support = [name for name in support if name in under]
        if not support:
            return None
    blocks = [foot, *swept, approach, clear]
    if table:
        blocks.append(box)
    if any(
        (abs(b[:, :2]) > half + 1e-8).any() or b[0, 2] < 0 or b[1, 2] > scene['size'][2]
        for b in [foot, approach, clear, box, *clipped]
    ):
        return None
    if any(not separated(b, o, 0.0) for b in blocks for o in blocked):
        return None
    removed = []
    for p in placed:
        if p.name in support or all(separated(p.clearance, b, 0.0) for b in blocks):
            continue
        if set(p.item.tags) & {'wall_60', 'dining_chair', 'chair'}:
            removed.append(p.name)
        else:
            return None
    row = {
        'mode': 'table' if table else 'furniture',
        'surface': table or support[len(support) // 2],
        'supports': support,
        'top': {'z': h, 'edge': np.array(edge_points).tolist(), 'free': free.tolist()},
        'base': {'pose': [*origin, z, *yaw(atan2(*axes[0, ::-1]))], 'z': z},
        'footprint': footprint.tolist(),
        'swept': [b.tolist() for b in clipped],
        'approach': approach.tolist(),
        'spec_sha256': sha256(canonical(asdict(spec)).encode()).hexdigest(),
    }
    if clip:
        row['clip'] = clip
    return Reservation(row, blocks, removed)


def reserve(spec, scene, blocked, placed, rng):
    for kind in spec.surface_kinds:
        for pieces, front in _surfaces(kind, placed):
            all_bounds = np.concatenate([p.bounds for p in pieces])
            box = np.array([all_bounds.min(0), all_bounds.max(0)])
            # Try the centre first, then slide the entire free rectangle
            # to either end (e.g. alongside a sink or a refrigerator).
            slack = (np.ptp(box[:, :2], axis=0) @ abs(front[::-1]) - spec.min_free[0]) / 2
            for shift in (0.0, slack, -slack) if slack > 0 else (0.0,):
                result = _candidate(
                    spec, scene, blocked, placed, box, front, [p.name for p in pieces], shift=shift
                )
                if result:
                    return result
    if spec.fallback_table:
        for box, front, table in _tables(spec.fallback_table, scene, rng):
            result = _candidate(spec, scene, blocked, placed, box, front, [], table)
            if result:
                return result
    if spec.required:
        raise NoFit('No clear workstation')
    return None
