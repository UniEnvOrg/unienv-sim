"""Optional robot work cells. All dimensions are in metres, robot forward is +X."""

from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from hashlib import sha256
from math import atan2, isfinite, pi
from tempfile import TemporaryDirectory

import numpy as np
from unienv_sim.assets.importers.primitives import rotation
from unienv_sim_collection.scenes.table import TableRecipe

from ._keep_out import (
    DUAL_HOME_CONFLICTS as DUAL_HOME_CONFLICTS,
    Box as Box,
    Capsule as Capsule,
    Cylinder as Cylinder,
    KeepOut,
    PartKeepOut as PartKeepOut,
    check_dual_eefs as check_dual_eefs,
    decode,
    ucma_zed_rail as ucma_zed_rail,
)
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
class Mount:
    """Arm position and yaw in the workstation base frame.

    ``park_q`` is an optional idle pose in controller joint order (radians).
    """

    name: str
    xy: tuple[float, float]
    yaw: float
    park_q: tuple[float, ...] | None = None

    def __post_init__(self):
        _pair(self.xy)
        if not isinstance(self.name, str) or not self.name.strip() or not isfinite(self.yaw):
            raise ValueError('Invalid workstation mount')
        if self.park_q is not None and (
            not self.park_q or any(type(q) not in (int, float) or not isfinite(q) for q in self.park_q)
        ):
            raise ValueError('Invalid workstation park_q')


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
    table_probability: float = 0.0
    table_size_range: tuple[tuple[float, float], tuple[float, float]] | None = None
    table_height_range: tuple[float, float] | None = None
    mounts: tuple[Mount, ...] = ()
    keep_out: tuple[KeepOut, ...] = ()
    flush_neighbors: float | None = None  # counter clearance tolerance in metres

    def __post_init__(self):
        if self.flush_neighbors is not None and (
            type(self.flush_neighbors) not in (float, int)
            or not isfinite(self.flush_neighbors) or self.flush_neighbors < 0
        ):
            raise ValueError('Expected a finite non-negative flush_neighbors tolerance')
        if not isinstance(self.keep_out, tuple) or any(not isinstance(v, KeepOut) for v in self.keep_out):
            raise ValueError('Expected a tuple of keep_out volumes')
        if len({m.name for m in self.mounts}) != len(self.mounts):
            raise ValueError('Workstation mount names must be unique')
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
            or set(self.surface_kinds) - {'counter', 'desk', 'dining_table', 'bed', 'coffee_table'}
        ):
            raise ValueError('Invalid workstation specification')
        if self.fallback_table and self.fallback_table.archetype is not None:
            raise ValueError('Choose detailed tables at build_room(table_recipes=...), not in fallback_table')
        if self.fallback_table and (
            self.fallback_table.size[2] != self.calibrated_surface_height
            or self.fallback_table.material is not None
        ):
            raise ValueError('Fallback requires a calibrated, default-material TableRecipe')

        if not isinstance(self.table_probability, (float, int)) or not 0 <= self.table_probability <= 1:
            raise ValueError('Table probability must be in [0, 1]')
        if self.table_size_range is not None:
            for interval, minimum in zip(self.table_size_range, self.min_free, strict=True):
                _pair(interval, ordered=True)
                if interval[0] < minimum + .05 - 1e-9:
                    raise ValueError('Table must exceed the free rectangle by at least 5 cm on each axis')
        if self.table_height_range is not None:
            _pair(self.table_height_range, ordered=True)
            if self.table_height_range[0] <= 0:
                raise ValueError('Table heights must be positive')

    def report(self, *, keep_out=None):
        """Return sampled reach and clearance diagnostics, optionally trying a new fixture."""
        from ._station_search import report

        return report(self, keep_out)

    def _digest(self):
        data = asdict(self)
        # Omit optional extensions at their defaults to retain historical hashes.
        # Park geometry depends on support dimensions, not tuned_contact or visual details.
        if (table := data['fallback_table']) is not None:
            data['fallback_table'] = {k: table[k] for k in ('size', 'top', 'leg', 'material')}
        for name in (
            'table_probability', 'table_size_range', 'table_height_range', 'mounts', 'keep_out', 'flush_neighbors'
        ):
            if data[name] == self.__dataclass_fields__[name].default:
                del data[name]
        return sha256(canonical(data).encode()).hexdigest()

    @classmethod
    def from_dict(cls, data):
        table = data.get('fallback_table')
        sizes = data.get('table_size_range')
        heights = data.get('table_height_range')

        def mount(m):
            q = m.get('park_q')
            return Mount(**{**m, 'xy': tuple(m['xy']), 'park_q': None if q is None else tuple(q)})

        def volume(v):
            return WorkVolume(**{**v, 'x': tuple(v['x']), 'y': tuple(v['y']), 'z': tuple(map(tuple, v['z']))})

        return cls(
            **{
                **data,
                'footprint': tuple(map(tuple, data['footprint'])),
                'table_size_range': None if sizes is None else tuple(map(tuple, sizes)),
                'table_height_range': None if heights is None else tuple(heights),
                **{
                    k: tuple(data[k]) for k in ('surface_kinds', 'min_free', 'surface_height', 'base_z_range')
                },
                'swept': tuple(map(volume, data['swept'])),
                'approach': volume(data['approach']),
                'keep_out': tuple(decode(**k) for k in data.get('keep_out', ())),
                'mounts': tuple(map(mount, data.get('mounts', ()))),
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


_WORKTOPS = {'base_60', 'drawers_60', 'countertop'}
_COUNTERS = _WORKTOPS | {'corner_120', 'sink_80', 'dishwasher_under_counter'}


def _surfaces(kind, placed):
    if kind != 'counter':
        tag = 'coffee_tables' if kind == 'coffee_table' else kind
        for p in placed:
            if tag not in p.item.tags:
                continue
            if kind == 'bed':
                foot = _front(p)
                side = np.array([-foot[1], foot[0]])
                directions = (foot, side, -side)
            elif kind == 'desk':
                directions = (_front(p),)
            else:
                directions = ([1, 0], [-1, 0], [0, 1], [0, -1])
            for front in directions:
                yield [p], np.array(front)
        return
    # Join only coplanar, contiguous worktops on the same run. Never span
    # a sink, a corner, the gap between two runs or an appliance.
    pieces = [p for p in placed if _WORKTOPS.intersection(p.item.tags)]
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
                if not recipe.tuned_contact:
                    surface['tuned_contact'] = False
                yield box, front, surface


@lru_cache(maxsize=8)
def _bed_collision(ref):
    """A private collision-only model in the pinned asset's local coordinates."""
    import mujoco
    from unienv_sim_assets import load

    asset = load(ref, offline=True)
    with TemporaryDirectory() as directory:
        path = asset.export('mjcf', directory, role='physics').path
        model = mujoco.MjModel.from_xml_path(str(path))
    # mj_ray ignores transparent geoms. The exporter hides all collision shapes.
    model.geom_rgba[:, 3] = 1
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    # Only report authored solver settings, not automatic restitution mapping.
    authored = {
        g.name: g.contact.backends.get('mujoco', {}) for link in asset.ir.links for g in link.collisions
    }
    return model, data, authored


@lru_cache(maxsize=512)
def _bed_top(ref, rect):
    import mujoco

    model, data, authored = _bed_collision(ref)
    (x0, y0), (x1, y1) = rect
    start = model.stat.center[2] + model.stat.extent + 1.0
    down = np.array([0.0, 0.0, -1.0])
    hit = np.empty(1, np.int32)
    heights = []
    names = []

    def centres(a, b):
        n = max(1, int(np.ceil((b - a) / 0.05 - 1e-9)))
        return np.linspace(a + 0.025, b - 0.025, n) if n > 1 else [(a + b) / 2]

    for x in centres(x0, x1):
        for y in centres(y0, y1):
            distance = mujoco.mj_ray(model, data, np.array([x, y, start]), down, None, True, -1, hit)
            if distance < 0:
                return None
            heights.append(start - distance)
            names.append(model.geom(hit[0]).name.split('_', 2)[-1])
    # Ignore narrow drops at the rails, but not isolated raised posts.
    low, h = np.percentile(heights, [10, 90])
    if h - low > 0.04 or max(heights) - h > 0.08:
        return None
    delta = np.abs(heights - h)
    fraction = float(np.mean(delta <= 0.02))
    contact = authored.get(names[np.argmin(delta)], {})
    defaults = {'solref': (0.02, 1.0), 'solimp': (0.9, 0.95, 0.001, 0.5, 2.0)}
    softness = {
        key: list(contact[key])
        for key, default in defaults.items()
        if key in contact and not np.allclose(contact[key], default)
    }
    return float(h), softness, fraction


@lru_cache(maxsize=32)
def _counter_boxes(ref, initial_open):
    """Exact package-local collision boxes at the layout's joint positions.

    The fitted modules use orthogonal boxes. Don't grant an exemption on
    the strength of an approximate envelope for a different construction.
    """
    from unienv_sim import Pose
    from unienv_sim.assets import Box as CollisionBox
    from unienv_sim.assets.importers.primitives import compose_pose
    from unienv_sim.state.kinematics import link_pose_map
    from unienv_sim_assets import load
    from unienv_sim_assets.layout import Placement

    ir = load(ref, offline=True).ir
    positions = Placement('counter', ref, Pose(), 0., dict(initial_open)).initial_positions(ir)
    poses = link_pose_map(ir, positions)
    boxes = []
    for link in ir.links:
        for collision in link.collisions:
            if not isinstance(collision.geometry, CollisionBox):
                return None
            pose = compose_pose(poses[link.name], collision.origin)
            axes = abs(rotation(pose.quat))
            if not np.allclose(axes, axes.round(), atol=1e-7, rtol=0.):
                return None
            boxes.append((pose.position, axes @ collision.geometry.size / 2))
    return np.asarray(boxes) if boxes else None


def _flush_neighbor(piece, run, front, swept, tolerance):
    if not piece.item.fixed or not _COUNTERS.intersection(piece.item.tags):
        return False
    axis = int(np.argmax(abs(front)))
    along = 1 - axis
    end = int(front[axis] > 0)
    side = int(piece.bounds[0, along] >= run[1, along] - 1e-6)
    seam = run[side, along]
    gap = (piece.bounds[1 - side, along] - seam) * (1 if side else -1)
    if not -1e-6 <= gap <= SEAM + 1e-6:
        return False
    boxes = _counter_boxes(piece.item.ref, tuple(sorted((piece.initial_open or {}).items())))
    axes = rotation(piece.quat)
    if boxes is None or not np.allclose(axes, axes.round(), atol=1e-7, rtol=0.):
        return False
    centers = boxes[:, 0] @ axes.T + piece.position
    radii = boxes[:, 1] @ abs(axes.T)
    lo, hi = centers - radii, centers + radii
    # The L-shaped corner has two different front edges. Only the top at
    # this seam must match the run; the whole-piece AABB has neither edge.
    h = run[1, 2]
    at_seam = abs((lo, hi)[1 - side][:, along] - seam) <= SEAM + 1e-6
    tops = at_seam & (abs(hi[:, 2] - h) <= tolerance + 1e-7)
    if not tops.any():
        return False
    face = (lo, hi)[end][tops, axis] * front[axis]
    if abs(face.max() - run[end, axis] * front[axis]) > .020 + 1e-7:
        return False
    # Test the union of the actual swept footprints, not their enclosing
    # rectangle. A tap outside the sweep must not disqualify the whole sink.
    high = hi[:, 2] > h + tolerance + 1e-7
    for lower, upper in zip(lo[high, :2], hi[high, :2]):
        if any(np.all((lower < b[1, :2]) & (upper > b[0, :2])) for b in swept):
            return False
    return True


def _candidate(spec, scene, blocked, placed, box, front, support, table=None, shift=0.0, bed=None, counter=False):
    side = np.array([-front[1], front[0]])
    width, depth = spec.min_free
    span = np.ptp(box[:, :2], axis=0)
    if span @ abs(side) < width or span @ abs(front) < depth:
        return None
    edge = box.mean(0)[:2] + front * (span @ abs(front)) / 2 + side * shift
    edge_points = [edge + side * width / 2, edge - side * width / 2]

    def rectangle(depth):
        return np.array([*edge_points, *(p - front * depth for p in reversed(edge_points))])

    h = box[1, 2]
    if bed is not None:
        # The headboard sets the AABB height. Measure the actual free patch.
        local = (rectangle(depth) - bed.position[:2]) @ rotation(bed.quat)[:2, :2]
        rect = tuple(map(tuple, np.round([local.min(0), local.max(0)], 9)))
        measured = _bed_top(bed.item.ref, rect)
        if measured is None:
            return None
        height, softness, fraction = measured
        h = height + bed.position[2]
    z = spec.calibrated_base_z + (h - spec.calibrated_surface_height)
    # Only furniture uses the requested height unions. Dedicated tables
    # use the calibrated offset; factories check their stand travel.
    if not table and not (
        spec.surface_height[0] <= h <= spec.surface_height[1]
        and spec.base_z_range[0] <= z <= spec.base_z_range[1]
    ):
        return None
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
    free = rectangle(depth)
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
    neighbors = []
    run = None
    if counter and spec.flush_neighbors is not None:
        # A long run may have been trimmed to just the actual supports.
        bounds = np.concatenate([p.bounds for p in placed if p.name in support])
        run = np.array([bounds.min(0), bounds.max(0)])
    for p in placed:
        if p.name in support or all(separated(p.clearance, b, 0.0) for b in blocks):
            continue
        if (
            run is not None
            and separated(p.clearance, foot, 0.)
            and separated(p.clearance, clear, 0.)
            and _flush_neighbor(p, run, front, swept, spec.flush_neighbors)
        ):
            neighbors.append(p.name)
            continue
        if set(p.item.tags) & {'wall_60', 'dining_chair', 'chair'} or (
            'rug' in p.item.tags and any(not separated(p.clearance, b, 0.0) for b in (foot, approach, *swept))
        ):
            removed.append(p.name)
        else:
            return None
    heading = atan2(*axes[0, ::-1])
    row = {
        'mode': 'table' if table else 'furniture',
        'surface': table or support[len(support) // 2],
        'supports': support,
        'top': {'z': h, 'edge': np.array(edge_points).tolist(), 'free': free.tolist()},
        'base': {'pose': [*origin, z, *yaw(heading)], 'z': z},
        'footprint': footprint.tolist(),
        'swept': [b.tolist() for b in clipped],
        'approach': approach.tolist(),
        'spec_sha256': spec._digest(),
    }
    if spec.flush_neighbors is not None:
        row['flush_neighbors'] = neighbors
    if bed is not None:
        row['surface_support_fraction'] = fraction
        row['surface_compliance'] = {
            'modelled': bool(softness),
            'material_class': bed.item.material,
            **softness,
        }
    if spec.mounts:
        row['mounts'] = [
            {
                'name': m.name,
                'pose': [*(m.xy @ axes + origin), z, *yaw(heading + m.yaw)],
                'park_q': None if m.park_q is None else list(m.park_q),
            }
            for m in spec.mounts
        ]
    if clip:
        row['clip'] = clip
    return Reservation(row, blocks, removed)


def _dedicated(spec, scene, blocked, placed, rng, *, first):
    recipe = spec.fallback_table
    width, depth, height = recipe.size
    sampled = False
    if spec.table_probability and spec.table_size_range is not None:
        width, depth = (round(rng.uniform(*r), 3) for r in spec.table_size_range)
        sampled = True
    if spec.table_probability and spec.table_height_range is not None:
        height = round(rng.uniform(*spec.table_height_range), 3)
        sampled = True
    if sampled:
        recipe = replace(recipe, size=(width, depth, height))
    for box, front, table in _tables(recipe, scene, rng):
        result = _candidate(spec, scene, blocked, placed, box, front, [], table)
        if result:
            if first or sampled:
                result.row['random_table'] = True
            return result
    return None


def reserve(spec, scene, blocked, placed, rng):
    # One table draw per attempt. At p=0 keep the exact legacy RNG stream.
    first = bool(spec.fallback_table and spec.table_probability and rng.random() < spec.table_probability)
    if first:
        result = _dedicated(spec, scene, blocked, placed, rng, first=True)
        if result:
            return result
    for kind in spec.surface_kinds:
        for pieces, front in _surfaces(kind, placed):
            all_bounds = np.concatenate([p.bounds for p in pieces])
            box = np.array([all_bounds.min(0), all_bounds.max(0)])
            # Try the centre first, then slide the entire free rectangle
            # to either end (e.g. alongside a sink or a refrigerator).
            slack = (np.ptp(box[:, :2], axis=0) @ abs(front[::-1]) - spec.min_free[0]) / 2
            for shift in (0.0, slack, -slack) if slack > 0 else (0.0,):
                result = _candidate(
                    spec,
                    scene,
                    blocked,
                    placed,
                    box,
                    front,
                    [p.name for p in pieces],
                    shift=shift,
                    bed=pieces[0] if kind == 'bed' else None,
                    counter=kind == 'counter',
                )
                if result:
                    return result
    if spec.fallback_table and not first:
        result = _dedicated(spec, scene, blocked, placed, rng, first=False)
        if result:
            return result
    if spec.required:
        raise NoFit('No clear workstation')
    return None


def _main():
    import argparse
    import json
    from pathlib import Path

    from unienv_sim_collection import embodiments

    parser = argparse.ArgumentParser(description='Workstation swept volume and reach arbitration (metres)')
    parser.add_argument('command', choices=['report'])
    parser.add_argument('factory', type=lambda name: name.removesuffix('_workstation'),
                        choices=['marvin_ccs_696', 'ur5e', 'xarm7', 'gen3', 'iiwa14'])
    parser.add_argument('--dual', action='store_true')
    fixture = parser.add_mutually_exclusive_group()
    fixture.add_argument('--ucma', action='store_true', help='UCMA ZED 2i dual rail fixture')
    fixture.add_argument('--keep-out', type=Path, help='JSON array of keep-out rows')
    args = parser.parse_args()
    if args.ucma and not args.dual or args.dual and args.factory == 'marvin_ccs_696':
        parser.error('UCMA needs a dual station; Marvin has no dual option')
    volumes = ucma_zed_rail(args.factory) if args.ucma else ()
    if args.keep_out:
        volumes = tuple(decode(**k) for k in json.loads(args.keep_out.read_text()))
    options = {'dual': True} if args.dual else {}
    spec = getattr(embodiments, args.factory + '_workstation')(keep_out=volumes, **options)
    print(canonical(spec.report()))


if __name__ == '__main__':
    _main()
