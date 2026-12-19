"""Wall-mounted dressing in the baked shell frame. All lengths in metres."""

from dataclasses import asdict, dataclass
from functools import lru_cache
from math import pi

import numpy as np
from unienv_sim import Asset, Pose
from unienv_sim.assets import Box, PBRMaterial, VisualGeom
from unienv_sim.assets.importers.primitives import quat_product, rotation
from unienv_sim_assets import resolve, store
from unienv_sim_assets.layout import WALLS
from unienv_sim_collection.scenes._table_mesh import Mesh
from unienv_sim_collection.scenes.shell import WALL_THICKNESS

from ._dressing_fixtures import by_kind, fixture_visuals
from ._dressing_mesh import finish_mesh, skin
from .catalog import inspect, swept_bounds
from .dressing_palette import FINISHES
from .placement import SEAM, WALL_GAP, bounds, candidates, opening_space, separated, yaw
from .programs import PROGRAMS


def _box(center, size):
    return np.outer([-.5, .5], size) + center


@dataclass
class Reservations:
    station: list
    caller: list

    def reason(self, box):
        for reason, blocks in [('workstation', self.station), ('keep_out', self.caller)]:
            if any(not separated(box, b, 0.) for b in blocks):
                return reason
        return None

    def intersects(self, center, size):
        return self.reason(_box(center, size)) is not None


def reservations(recipe, keep_out):
    """Reconstruct workstation._candidate's blocks, not just arm sweeps.

    Sweeps clipped against the backing wall reserve exactly the same volume
    inside the shell. No candidate projects through the backing wall.
    """
    station, caller = [], []
    for row in (() if keep_out is None else keep_out):
        box = np.asarray(row, dtype=float)
        if box.shape != (2, 3) or not np.isfinite(box).all() or np.any(box[0] >= box[1]):
            raise ValueError('Expected finite, increasing keep_out (xyz_min, xyz_max) box')
        caller.append(box)
    for ws in getattr(recipe, 'workstations', ()):
        foot, free = np.asarray(ws.footprint), np.asarray(ws.top.free)
        station.append(np.array([[*foot.min(0), 0.], [*foot.max(0), ws.base.z]]))
        station.append(np.array([[*free.min(0), ws.top.z], [*free.max(0), recipe.shell.size[2]]]))
        for v in (*ws.swept, ws.approach):
            station.append(_box(v.pose.position, v.size))
        if ws.mode == 'table':
            table = ws.surface
            box = _box((0., 0., table.size[2]/2), table.size)
            station.append(bounds(box, table.pose.quat) + table.pose.position)
    return Reservations(station, caller)


def _xyz(wall, along, across, z):
    return (along, across, z) if WALLS[wall][0] == 0 else (across, along, z)


def _mount(shell, wall, u, z, depth=.0015):
    axis, sign = WALLS[wall]
    angle = {'north': 0., 'south': pi, 'west': pi/2, 'east': -pi/2}[wall]
    return Pose(_xyz(wall, u, sign * (shell.size[1-axis]/2 - depth), z), yaw(angle))


def _window(shell, choices):
    wall, u = shell.window_wall, shell.window_offset
    w, h, sill = shell.window
    z, inset = sill + h/2, -WALL_THICKNESS/2
    trim = None if choices['trim'] == 'wood' else choices['trim']
    frame = finish_mesh('window_frame', choices['materials']['trim'], trim)
    band = min(.043, min(w, h)/8)
    for side in (-1, 1):
        jamb = _mount(shell, wall, u + side*(w-band)/2, z, inset)
        frame.block(jamb.position, _xyz(wall, band, .068, h), radius=.002)
        rail = _mount(shell, wall, u, z + side*(h-band)/2, inset)
        frame.block(rail.position, _xyz(wall, w-2*band, .068, band), radius=.002)
    center = _mount(shell, wall, u, z, inset)
    frame.block(center.position, _xyz(wall, .032, .055, h-2*band), radius=.002)
    # The common USD/MJCF glass proxy has a .25 alpha floor per face.
    # Preserve the HDRI through the two interfaces (~.03 opacity each).
    glass = PBRMaterial('window_glass', base_color=(.95, .99, 1., .12), roughness=.025,
                        transmission=.97, ior=1.5, alpha_mode='blend')
    pane = VisualGeom('window_glass', Box((w-2*band, .004, h-2*band)), center, glass)
    return frame.visual(), pane


@dataclass
class _Piece:
    name: str
    tags: list
    box: np.ndarray
    sweep: np.ndarray
    front: np.ndarray


@lru_cache(maxsize=128)
def _item(ref, path):
    sidecar = store.read_json(path / store.SIDECAR)['sidecar']
    return inspect(ref, path, sidecar)


def _pieces(recipe):
    """Recover the actual placement boxes, including articulated door sweeps."""
    for p in recipe.placements:
        item = _item(p.ref, resolve(p.ref, offline=True).path)
        if item is None:
            raise ValueError(f'No reviewed placement bounds for {p.name}: {p.ref}')
        q = quat_product(yaw(p.yaw), p.pose.quat)
        yield _Piece(p.name, item.tags, bounds(item.bounds, q) + p.pose.position,
                     bounds(item.swept, q) + p.pose.position, rotation(q)[:, 0])


def _union(a, b):
    return np.array([np.minimum(a[0], b[0]), np.maximum(a[1], b[1])])


def _upper_clearance(entry):
    # Same conservative, all-joint-combinations G13 box as a physical upper,
    # transformed from the package's +X front to the mount's -Y front.
    path = resolve(entry.ref, offline=True).path
    home = store.read_json(path / store.SIDECAR)['sidecar']['frame_check']['bounds_m']
    swept = swept_bounds(Asset.load(path).ir, home)
    if swept is None:
        raise ValueError(f'No reviewed cabinet swing for {entry.ref}')
    return _union(bounds(np.subtract(swept, entry.mount), yaw(-pi/2)), entry.bounds)


def _cut(rect, obstruction):
    """Subtract a projected opening/appliance from an along-wall x height rect."""
    l, r, b, t = rect
    (x0, z0), (x1, z1) = obstruction
    a, c = max(l, x0), min(r, x1)
    if a >= c or z0 >= t or z1 <= b:
        yield rect
        return
    for patch in ((l, a, b, t), (c, r, b, t), (a, c, b, z0), (a, c, z1, t)):
        if patch[1] - patch[0] > 1e-6 and patch[3] - patch[2] > 1e-6:
            yield patch


_COUNTERS = {'base_60', 'drawers_60', 'sink_80', 'corner_120', 'sink_base'}
_TILE_FACE = .00025


def _runs(shell, pieces):
    for wall, (axis, sign) in WALLS.items():
        for p in pieces:
            if not _COUNTERS.intersection(p.tags):
                continue
            # Only true corner units wrap. A free end touching a second
            # wall is not by itself a return run.
            corner = 'corner_120' in p.tags
            if not corner and p.front[1-axis]*sign > -.999:
                continue
            gap = shell.size[1-axis]/2 - sign*p.box[int(sign > 0), 1-axis]
            if abs(gap) > WALL_GAP + 1e-6:
                continue
            lo, hi = p.box[:, axis]
            half = shell.size[axis]/2
            lo = -half if lo + half <= WALL_GAP + 1e-6 else lo - SEAM/2
            hi = half if half - hi <= WALL_GAP + 1e-6 else hi + SEAM/2
            # The sink rim sits 8 mm above its rear deck.
            top = p.box[1, 2] - (.008 if 'sink_80' in p.tags else 0.)
            yield wall, p, lo, hi, top


def exposed_wall(rect, wall, choices):
    """Tile replaces the paint, keeping both tile and edging within 0.5 mm."""
    patches = [rect]
    for band in (*choices.get('backsplash', ()), *choices.get('drops', ())):
        if 'rect' in band and band['wall'] == wall:
            l, r, b, t = band['rect']
            patches = [piece for p in patches for piece in _cut(p, ((l, b), (r, t)))]
    return patches


def _exposed(lo, hi, covered):
    for a, b in sorted(covered):
        if min(a, hi) - lo > .009:
            yield lo, min(a, hi)
        lo = max(lo, b)
        if lo >= hi:
            return
    if hi - lo > .009:
        yield lo, hi


def _edging(shell, patches):
    """9 mm satin metal profile on exposed edges, not at module seams."""
    metal = PBRMaterial('brushed_metal', (.65, .64, .60, 1.), metallic=.92, roughness=.38)
    edge = Mesh('backsplash_edge', metal, 10., (.5, .5))
    for wall, (axis, _) in WALLS.items():
        half = shell.size[axis]/2
        rects = [p['rect'] for p in patches if p['wall'] == wall]
        for lo, hi, bottom, top in rects:
            for x, side in ((lo, 1), (hi, -1)):
                if abs(x) >= half - .009 or hi - lo < .009:
                    continue  # wrapped corner
                covered = [(b, t) for l, r, b, t in rects if abs((r if side > 0 else l)-x) < 1e-6]
                for a, b in _exposed(bottom, top, covered):
                    pos = _mount(shell, wall, x+side*.0045, (a+b)/2, .0002)
                    edge.block(pos.position, _xyz(wall, .009, .0004, b-a), radius=.00008)
            if top-bottom >= .009:
                covered = [(l, r) for l, r, b, _ in rects if abs(b-top) < 1e-6]
                for a, b in _exposed(lo, hi, covered):
                    # Top cap sits just proud of the vertical returns.
                    pos = _mount(shell, wall, (a+b)/2, top-.0045, .00025)
                    edge.block(pos.position, _xyz(wall, b-a, .0005, .009), radius=.00008)
    return edge


class _Plan:
    def __init__(self, recipe, choices, rng, reserved):
        self.shell, self.choices, self.rng, self.reserved = recipe.shell, choices, rng, reserved
        self.pieces = list(_pieces(recipe))
        self.openings = [opening_space(asdict(self.shell), k) for k in ('door', 'window') if getattr(self.shell, k)]
        self.busy = [p.sweep for p in self.pieces]
        self.visuals = []
        self.outlet = rng.choice(by_kind('outlet'))
        self.walkway = getattr(PROGRAMS.get(recipe.generator['name'].split('/')[-1]), 'walkway', .48)
        choices.update(fixtures=[], drops=[], backsplash=[])

    def reason(self, box, *, gap=.02, ignore=None):
        if (abs(box[:, :2]) > np.array(self.shell.size[:2])/2 + 1e-6).any() or (
            box[0, 2] < 0. or box[1, 2] > self.shell.size[2]
        ):
            return 'shell'
        if reason := self.reserved.reason(box):
            return reason
        if any(not separated(box, b, .02) for b in self.openings):
            return 'opening'
        if any(not separated(box, b, gap) for b in self.busy if b is not ignore):
            return 'occupied'
        return None

    def place(self, entry, wall, u, z, *, depth=.0015, gap=.02, clearance=None, ignore=None, slot=None):
        pose = _mount(self.shell, wall, u, z, depth)
        box = bounds(entry.bounds if clearance is None else clearance, pose.quat) + pose.position
        kind = 'cabinet' if entry.kind == 'wall_cabinet' else entry.kind
        if reason := self.reason(box, gap=gap, ignore=ignore):
            if slot is not None:
                self.choices['drops'].append(dict(kind=kind, slot=slot, wall=wall, reason=reason))
            return False
        self.visuals.extend(fixture_visuals(entry, pose))
        self.busy.append(box)
        self.choices['fixtures'].append(dict(kind=kind, wall=wall, pose=asdict(pose), ref=entry.ref,
                                             clearance=box.tolist()))
        return True

    def kitchen(self, runs):
        ref = self.rng.choice(FINISHES['tile'])
        mesh = finish_mesh('backsplash', ref)
        self.choices['materials']['backsplash'] = ref
        # Match the fitted-run cabinet (including its 24 mm back gap).
        upper = by_kind('wall_cabinet')[0]
        sweep = _upper_clearance(upper)
        sites = []
        for wall, base, lo, hi, top in runs:
            axis, sign = WALLS[wall]
            face = sign*self.shell.size[1-axis]/2
            u = base.box[:, axis].mean()
            high = min(float(np.clip(1.45, top + .45, top + .60)), self.shell.size[2])
            cuts, portable = list(self.openings), []
            existing = False
            for p in self.pieces:
                gap = min(sign*(face - p.box[:, 1-axis]))
                if gap > .70:
                    continue
                if 'wall_60' in p.tags and p.box[0, axis] <= u <= p.box[1, axis]:
                    existing = True
                    high = p.box[0, 2]
                if {'refrigerator', 'pantry', 'wall_oven'}.intersection(p.tags):
                    cuts.append(p.box)
                if {'microwave', 'toaster', 'kettle'}.intersection(p.tags):
                    # Continue behind portable appliances; don't bury a socket
                    # there. Reject contact even with the .5 mm metal cap.
                    portable.append(p.box)
                    if (gap < .0005 and lo < p.box[1, axis] and hi > p.box[0, axis]
                            and top < p.box[1, 2] and high > p.box[0, 2]):
                        cuts.append(p.box)
                        rect = (*p.box[:, axis], *p.box[:, 2])
                        self.choices['drops'].append(dict(kind='backsplash', slot=base.name, wall=wall,
                                                          reason='appliance_contact', appliance=p.name, rect=rect))
            if not existing and 'corner_120' not in base.tags:
                if self.place(upper, wall, u, 1.45 + upper.back[2], depth=WALL_GAP-.001,
                              gap=0., clearance=sweep, slot=base.name):
                    high = 1.45
            if 'sink_80' in base.tags:
                # Keep the 51 mm foot on the 161 mm rear deck and at least
                # 20 mm clear of the 80 mm window opening reservation.
                gap = min(sign*(face - base.box[:, 1-axis]))
                self.place(by_kind('faucet')[0], wall, u, top, depth=gap+.108, ignore=base.sweep, slot=base.name)
            patches = [(lo, hi, top, high)]
            for box in cuts:
                if min(sign*(face - box[:, 1-axis])) <= .70:
                    patches = [piece for patch in patches for piece in _cut(patch, box[:, [axis, 2]])]
            for patch in patches:
                skin(mesh, axis, sign, face, *patch, depth=_TILE_FACE)
                self.choices['backsplash'].append(dict(wall=wall, slot=base.name, rect=patch))
            for box in portable:
                patches = [piece for patch in patches for piece in _cut(patch, box[:, [axis, 2]])]
            for a, b, z0, z1 in patches:
                if b-a > .24 and z0 < 1.02 and z1 > 1.18 and 'sink_80' not in base.tags:
                    sites.append((wall, (a+b)/2))
        if mesh.faces:
            self.visuals.append(mesh.visual())
            edge = _edging(self.shell, self.choices['backsplash'])
            if edge.faces:
                self.visuals.append(edge.visual())
        last = {}
        for wall, u in sorted(sites):
            if u - last.get(wall, -np.inf) >= .9 and self.place(self.outlet, wall, u, 1.1, depth=_TILE_FACE):
                last[wall] = u

    def electrical(self):
        shell = self.shell
        if shell.door:
            switch = self.rng.choice(by_kind('switch'))
            for side in (1, -1):
                u = shell.door_offset + side*(shell.door[0]/2 + .21)
                if self.place(switch, shell.door_wall, u, 1.2):
                    break
        # Keep the number of repeated inline meshes bounded.
        count = 0
        for wall in self.rng.sample(tuple(WALLS), len(WALLS)):
            axis = WALLS[wall][0]
            for frac in self.rng.sample([-.33, -.17, 0., .17, .33], 5):
                if self.place(self.outlet, wall, frac*shell.size[axis], .3, gap=.08):
                    count += 1
                    if count == 2:
                        return
                    break

    def positions(self, width):
        for _, index, frac in candidates('wall_art', self.rng):
            wall = ('north', 'west', 'east', 'south')[index]
            span = self.shell.size[WALLS[wall][0]] - width - .004
            if span > 0:
                yield wall, span*(frac-.5)

    def art(self, recipe):
        used = set(recipe.parts.values())
        options = [e for e in by_kind('art') if e.ref not in used]
        if not options:
            return
        entry = self.rng.choice(options)
        for wall, u in self.positions(entry.size[0]):
            if self.place(entry, wall, u, 1.64, gap=self.walkway):
                return

    def shelf(self):
        # Reserve board, brackets AND everything on the board as one box.
        width, top, depth = .76, 1.55, .205
        decor = self.rng.sample(by_kind('shelf_decor'), 3)
        for wall, u in self.positions(width):
            center = _mount(self.shell, wall, u, top+.05, depth/2)
            space = _box(center.position, _xyz(wall, width, depth, .5))
            if self.reason(space, gap=.12):
                continue
            ref = self.rng.choice(FINISHES['wood_trim'])
            shelf = finish_mesh('shelf', ref)
            board = _mount(self.shell, wall, u, top-.017, depth/2)
            shelf.block(board.position, _xyz(wall, width, depth, .034), radius=.002)
            for side in (-1, 1):
                brace = _mount(self.shell, wall, u + side*.27, top-.109, .022)
                shelf.block(brace.position, _xyz(wall, .038, .044, .15), radius=.002)
            self.visuals.append(shelf.visual())
            self.choices['fixtures'].append(dict(kind='shelf', wall=wall, ref=ref, clearance=space.tolist()))
            for i, entry in enumerate(decor):
                self.place(entry, wall, u + (i-1)*.24, top + entry.size[2]/2, depth=(depth-entry.size[1])/2)
            self.busy.append(space)
            return
        self.choices['drops'].append(dict(kind='shelf', reason='no_clearance'))


def furnish(recipe, choices, rng, reserved):
    plan = _Plan(recipe, choices, rng, reserved)
    if recipe.shell.window:
        plan.visuals.extend(_window(recipe.shell, choices))
    if runs := list(_runs(recipe.shell, plan.pieces)):
        plan.kitchen(runs)
    plan.electrical()
    plan.art(recipe)
    plan.shelf()
    return tuple(plan.visuals)
