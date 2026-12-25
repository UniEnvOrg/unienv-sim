"""Build-time convex fitting. Meshes and hull vertices use metres in a common body
frame; quality distances and witness pairs are in millimetres. Requires [collider-fit].
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

import numpy as np
from scipy.spatial import ConvexHull, QhullError
from scipy.spatial.distance import cdist
from scipy.spatial.transform import Rotation

from ._collider_measure import Quality, Surface, hull_mesh, mesh_xml, numbers, ray_scene

if TYPE_CHECKING:
    from trimesh import Trimesh


@dataclass
class Part:
    """One owner. Recipe is its recorded CoACD keyword arguments (rung C)."""

    mesh: Trimesh
    recipe: dict = field(default_factory=dict)


@dataclass
class MassProperties:
    """Authored inertia, not inferred from the candidate. Quaternion is scalar-first."""

    mass: float
    center: np.ndarray
    inertia: np.ndarray
    axes: np.ndarray
    rotation: np.ndarray = field(default_factory=lambda: np.eye(3))
    balance_foot: bool = False
    upright: bool = False


@dataclass
class Trial:
    rung: str
    status: str
    quality: Quality | None = None
    options: dict = field(default_factory=dict)
    rest: dict = field(default_factory=dict)
    seconds: float = 0.0
    reason: str = ""


@dataclass
class Fit:
    """Pieces grouped in input part order. Rung A means keep the shipped shape."""

    pieces: list[list[np.ndarray]]
    chosen: Trial
    trials: list[Trial]

    @property
    def rung(self):
        return self.chosen.rung

    @property
    def quality(self):
        return self.chosen.quality


def measure(visual: Trimesh, pieces: list[np.ndarray]) -> Quality:
    """Score a flat collection of convex point sets against one visual mesh.

    Missing and excess are sampled two-way distances on surfaces reachable by
    an outside 3 mm probe. Gap is the largest link of a minimum spanning tree
    across pieces; openings are surviving fractions of clear through-rays.
    """
    if not pieces:
        raise ValueError("No pieces to measure")
    return Surface(visual).score([np.asarray(p, dtype=float) for p in pieces])


def _seed(points, cuts, limit):
    """Keep the support planes and four spread-out witnesses on each interface."""
    ids = np.unique([points.argmin(0), points.argmax(0)]).tolist()
    relative = points - points[ids[0]]
    while np.linalg.matrix_rank(relative[ids]) < 3:
        basis = relative[ids]
        residual = relative - (relative @ np.linalg.pinv(basis)) @ basis
        index = int(np.linalg.norm(residual, axis=1).argmax())
        if index in ids:
            raise ValueError("Degenerate seed")
        ids.append(index)
    shared = np.zeros(len(points), bool)
    for cut in sorted(cuts, key=len):
        shared[cut] = True
        used = np.intersect1d(ids, cut)
        if not len(used):
            first = cut[np.linalg.norm(points[cut] - points[cut].mean(0), axis=1).argmax()]
            ids.append(int(first))
            used = [first]
        distance = cdist(points[cut], points[used]).min(axis=1)
        for _ in range(min(4, len(cut)) - len(used)):
            index = int(cut[distance.argmax()])
            ids.append(index)
            distance = np.minimum(distance, np.linalg.norm(points[cut] - points[index], axis=1))
    if len(ids) > limit:
        raise ValueError("Vertex budget cannot preserve extrema and interfaces")
    distance = cdist(points, points[ids]).min(axis=1)
    distance[~shared] = 0
    while len(ids) < limit // 2 and distance.max() > 0:
        index = int(distance.argmax())
        ids.append(index)
        distance = np.minimum(distance, np.linalg.norm(points - points[index], axis=1))
    return ids


def _thin(points, cuts, limit):
    import trimesh

    if len(points) <= limit:
        return points
    ids = _seed(points, cuts, limit)
    while len(ids) < limit:
        cloud = points[ids]
        hull = ConvexHull(cloud)
        triangles = cloud[hull.simplices]
        planes = hull.equations
        # Closest point lies on a visible triangle or its boundary, not
        # necessarily on the plane with the largest signed distance.
        distance = np.full(len(points), np.inf)
        rows, faces = np.where((points @ planes[:, :3].T + planes[:, 3]) > 1e-9)
        for start in range(0, len(rows), 25000):
            batch = slice(start, start + 25000)
            indices = rows[batch]
            closest = trimesh.triangles.closest_point(triangles[faces[batch]], points[indices])
            np.minimum.at(distance, indices, np.linalg.norm(closest - points[indices], axis=1))
        distance[~np.isfinite(distance)] = 0
        distance[ids] = 0
        if distance.max() <= 0.1:
            break
        ids.append(int(distance.argmax()))
    return points[ids]


def _reduce(raw, limit=64, *, sole=None):
    """Detect common cuts in millimetres, return selected points in metres."""
    vertices = [np.unique(p[ConvexHull(p).vertices], axis=0) for p in raw]
    interfaces = [[] for _ in raw]
    for index, part in enumerate(vertices):
        scene = None
        for other, points in enumerate(vertices):
            if other == index or len(points) <= limit:
                continue
            if (points.min(0) > part.max(0) + 0.1).any() or (
                part.min(0) > points.max(0) + 0.1
            ).any():
                continue
            if scene is None:
                scene = ray_scene(hull_mesh(part)[0])
            near = np.flatnonzero(
                scene.compute_distance(points.astype("f"), nthreads=1).numpy() <= 0.1
            )
            if len(near):
                interfaces[other].append(near)
    if sole is not None:
        up, floor = sole
        for part, cuts in zip(vertices, interfaces):
            near = np.flatnonzero(part @ up <= floor + _SOLE_MM + 1e-6)
            if len(near):
                cuts.append(near)
    return [_thin(p, c, limit) * 0.001 for p, c in zip(vertices, interfaces)]


_SOLE_MM = 0.3


def base_clearance(pieces, body):
    """Signed COM clearance in mm; None when the near-floor polygon has no area."""
    points = np.vstack(pieces) @ body.rotation.T * 1000
    near = points[points[:, 2] <= points[:, 2].min() + _SOLE_MM, :2]
    try:
        planes = ConvexHull(near).equations
    except QhullError:
        return None
    center = (body.rotation @ body.center)[:2] * 1000
    return float(-(planes[:, :2] @ center + planes[:, 2]).max())


def _footprint_distance(points, piece):
    """Distance to projected polygon; break overlapping footprints by 3-D proximity."""
    hull = ConvexHull(piece[:, :2])
    edge = piece[hull.vertices, :2]
    delta = np.roll(edge, -1, axis=0) - edge
    offset = points[:, None, :2] - edge
    t = np.clip((offset * delta).sum(2) / (delta * delta).sum(1), 0, 1)
    distances = np.linalg.norm(offset - t[:, :, None] * delta, axis=2).min(1)
    planes = hull.equations
    inside = (points[:, :2] @ planes[:, :2].T + planes[:, 2]).max(1) <= 1e-9
    distances[inside] = 0
    return distances + 1e-6 * cdist(points, piece).min(1)


def restore_base(vertices, pieces, body):
    """Restore the visual sole of one free, upright body. Inputs/outputs are metres.

    Extend the hull with the nearest footprint. Keep
    the visual's actual Z values, not a flattened patch on a curved object.
    """
    up = body.rotation[2]
    heights = vertices @ up
    floor = heights.min()
    points = vertices[heights <= floor + _SOLE_MM / 1000]
    planes = [ConvexHull(p).equations for p in pieces]
    for start in range(0, len(points), 2048):
        batch = points[start : start + 2048]
        covered = np.zeros(len(batch), bool)
        for e in planes:
            covered |= (batch @ e[:, :3].T + e[:, 3]).max(1) <= 1e-8
        if not covered.all():
            break
    else:
        return pieces
    # Include *all* sole points. Clamping a protruding piece can expose
    # points that were inside the original hull.
    additions = [[] for _ in pieces]
    for start in range(0, len(points), 2048):
        batch = points[start : start + 2048]
        distance = [
            _footprint_distance(batch @ body.rotation.T, p @ body.rotation.T) for p in pieces
        ]
        owners = np.argmin(distance, axis=0)
        for i in np.unique(owners):
            additions[i].append(batch[owners == i])
    clouds = []
    changed = []
    for piece, extra in zip(pieces, additions):
        cloud = np.vstack([piece, *extra])
        below = np.maximum(0, floor - cloud @ up)
        changed.append(bool(extra) or below.max() > 1e-8)
        clouds.append((cloud + below[:, None] * up) * 1000)
    reduced = _reduce(clouds, sole=(up, floor * 1000))
    return [new if edit else old for old, new, edit in zip(pieces, reduced, changed)]


def reduce_hull(points: np.ndarray, limit: int = 64) -> np.ndarray:
    """Select source vertices without moving extrema. Refuse a budget too small to do that."""
    return _reduce([np.asarray(points, dtype=float) * 1000], limit)[0]


def reduce_pieces(pieces: list[np.ndarray]) -> list[np.ndarray]:
    """Reduce raw convex cuts together so neighbouring pieces retain their interfaces."""
    return _reduce([np.asarray(p, dtype=float) * 1000 for p in pieces])


def _cut(mesh, options, deadline):
    with TemporaryDirectory() as tmp:
        src = Path(tmp) / "mesh.npz"
        dest = Path(tmp) / "cuts.npz"
        np.savez(
            src,
            vertices=mesh.vertices,
            faces=mesh.faces.astype(np.int32),
            options=json.dumps(options),
        )
        command = [
            sys.executable,
            str(Path(__file__).with_name("_collider_coacd.py")),
            str(src),
            str(dest),
        ]
        try:
            result = subprocess.run(
                command,
                timeout=max(0.0, deadline - time.monotonic()),
                capture_output=True,
                check=False,
                env=dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1"),
            )
        except subprocess.TimeoutExpired as error:
            raise TimeoutError("CoACD timed out") from error
        if result.returncode:
            raise RuntimeError(
                f"CoACD exit {result.returncode}: {result.stderr[-500:].decode(errors='replace')}"
            )
        with np.load(dest) as cuts:
            if not 1 <= len(cuts.files) <= options["max_convex_hull"]:
                raise ValueError("Invalid CoACD piece count")
            return [cuts[key] for key in cuts.files]


def decompose(mesh: Trimesh, options: dict, *, seconds: float = 600) -> list[np.ndarray]:
    """One timed, undecimated CoACD run and joint reduction, for new intake."""
    return reduce_pieces(_cut(mesh, _recipe(options), time.monotonic() + seconds))


def _recipe(recorded):
    options = dict(recorded, decimate=False)
    options.pop("max_ch_vertex", None)
    if not options.get("max_convex_hull"):
        raise ValueError("Missing decomposition recipe")
    return options


def _allocate(counts, budget):
    ideal = np.asarray(counts, dtype=float) * budget / sum(counts)
    caps = np.maximum(1, np.floor(ideal).astype(int))
    while sum(caps) < budget:
        caps[(ideal - caps).argmax()] += 1
    while sum(caps) > budget:
        caps[np.where(caps > 1, caps - ideal, -np.inf).argmax()] -= 1
    return caps.tolist()


def _pilot(mesh, threshold, cap, *, handle=False):
    return {
        "threshold": threshold,
        "max_convex_hull": cap,
        "preprocess_mode": "off" if mesh.is_volume and (handle or mesh.body_count == 1) else "on",
        "preprocess_resolution": 100,
        "resolution": 3000,
        "decimate": False,
        "seed": 20261224,
        "mcts_nodes": 12,
        "mcts_iterations": 80,
        "mcts_max_depth": 3,
    }


def _generate(parts, counts, surface, trial, budget, deadline):
    """Generate unreduced cuts in mm and their owner indices before joint reduction."""
    import trimesh

    rung = trial.rung
    if rung == "R":
        from ._collider_rings import rings

        def handle(mesh, *, fine=False):
            options = _pilot(mesh, 0.02 if fine else 0.05, 10 if fine else 6, handle=True)
            trial.options.setdefault("handles", []).append(options)
            return _cut(mesh, options, deadline)

        return rings(
            surface,
            [p.mesh for p in parts],
            budget,
            handle,
            trial.options,
        )
    raw = []
    owners = []
    caps = _allocate(counts, budget)
    for index, part in enumerate(parts):
        mesh = part.mesh
        if rung == "F":
            v = np.asarray(mesh.vertices)
            cuts = [v[ConvexHull(v).vertices]]
        else:
            if rung == "C":
                options = _recipe(part.recipe)
                options["max_convex_hull"] = (
                    counts[index] if len(parts) > 1 else min(options["max_convex_hull"], budget)
                )
            else:
                mesh = trimesh.Trimesh(mesh.vertices.copy(), mesh.faces.copy(), process=False)
                mesh.merge_vertices(digits_vertex=6)
                mesh.update_faces(mesh.nondegenerate_faces())
                mesh.remove_unreferenced_vertices()
                options = _pilot(mesh, 0.05 if rung == "P" else 0.02, caps[index])
            trial.options.setdefault("parts", []).append(options)
            cuts = _cut(mesh, options, deadline)
        raw.extend(v * 1000 for v in cuts)
        owners.extend([index] * len(cuts))
    return raw, owners


def _drop_model(pieces, body, *, timestep, height):
    import mujoco as mj

    altitude = height - min((p @ body.rotation.T)[:, 2].min() for p in pieces)
    quat = np.roll(Rotation.from_matrix(body.rotation).as_quat(), 1)
    assets, geoms = mesh_xml(pieces)
    return mj.MjModel.from_xml_string(f'''<mujoco><option timestep="{timestep}"/>{assets}
        <worldbody><geom type="plane" size="1 1 .1"/><body pos="0 0 {altitude}" quat="{numbers(quat)}"><freejoint/>
        <inertial pos="{numbers(body.center)}" quat="{numbers(body.axes)}" mass="{float(body.mass)}" diaginertia="{numbers(body.inertia)}"/>
        {geoms}</body></worldbody></mujoco>''')


def _placement(pieces, body):
    """A body that has fallen over can still be perfectly still at six seconds."""
    import mujoco as mj

    model = _drop_model(pieces, body, timestep=0.001, height=0)
    results = []
    for height in (0, 1):
        data = mj.MjData(model)
        data.qpos[2] += height * 0.001
        mj.mj_step(model, data, nstep=1700)
        start = data.qpos.copy()
        mj.mj_step(model, data, nstep=300)
        q = data.qpos
        relative = np.empty(4)
        mj.mju_mulQuat(relative, q[3:], model.qpos0[3:] * [1, -1, -1, -1])
        tilt = np.degrees(np.arccos(np.clip(1 - 2 * float(relative[1:3] @ relative[1:3]), -1, 1)))
        settled = bool(
            data.ncon
            and not any(w.number for w in data.warning)
            and np.linalg.norm(data.qvel[:3]) < 0.01
            and np.linalg.norm(data.qvel[3:]) < 0.2
            and np.linalg.norm(q[:3] - start[:3]) < 0.003
            and abs(q[3:] @ start[3:]) > np.cos(np.radians(1.5))
        )
        results.append({"drop_mm": height, "tilt_deg": float(tilt), "settled": settled})
    return {"clearance_mm": base_clearance(pieces, body), "placement": results}


def _regression(source, candidate):
    if (source["clearance_mm"] or 0) > 0 and (candidate["clearance_mm"] or 0) <= 0:
        return "base_regressed"
    for before, after in zip(source["placement"], candidate["placement"]):
        if before["settled"] and (
            not after["settled"]
            or before["tilt_deg"] <= 1 < after["tilt_deg"]
            or after["tilt_deg"] > before["tilt_deg"] + 5
        ):
            return "placement_regressed"
    return None


def _rest(pieces, body):
    """Drop from 2 mm. Record drift in seconds 4–5 and 5–6 to identify slow rolls."""
    import mujoco as mj

    model = _drop_model(pieces, body, timestep=0.0005, height=0.002)
    data = mj.MjData(model)
    mj.mj_step(model, data, nstep=8000)
    drifts = []
    for _ in range(2):
        start = data.qpos.copy()
        drift = 0.0
        cosine = 1.0
        contacts = 0
        for _ in range(1000):
            mj.mj_step(model, data, nstep=2)
            drift = max(drift, np.linalg.norm(data.qpos[:3] - start[:3]))
            cosine = min(cosine, abs(data.qpos[3:] @ start[3:]))
            contacts += data.ncon
        drifts.append(float(1000 * drift))
    up = Rotation.from_quat(np.roll(data.qpos[3:], -1)).as_matrix()[2]
    return drifts, float(np.degrees(2 * np.arccos(cosine))), contacts, up


def _settled(pieces, raw, body):
    (previous, drift), angle, contacts, up = _rest(pieces, body)
    result = {"drift_mm": drift, "angular_deg": angle}
    control = 0.0
    try:
        (_, control), _, _, full_up = _rest([v[ConvexHull(v).vertices] * 0.001 for v in raw], body)
        result.update(
            control_mm=control,
            tilt_delta_deg=float(np.degrees(np.arccos(np.clip(up @ full_up, -1, 1)))),
        )
    except ValueError as error:
        result["control_error"] = str(error)
    result["settled"] = bool(
        contacts
        and (
            (drift <= 0.1 and angle <= 1)
            or (drift < 0.5 and drift <= previous + 0.001)
            or (control > 0 and drift <= 1.1 * control)
        )
    )
    return result


def _lost_opening(old, new):
    return any(a >= 0.8 > b for a, b in zip(old.openings, new.openings))


def _classify(q, old, target):
    gain = restored = old is None
    blocked = False
    if old is not None:
        # Allow a small transfer between directions only for a substantial
        # net improvement. Gaps and protected openings are independent.
        tolerance = 1.0 if old.worst - q.worst >= 2 else 0.3
        if (
            q.gap > old.gap + 0.3
            or q.missing > max(target, old.missing + tolerance)
            or q.excess > max(target, old.excess + tolerance)
        ):
            return "regression"
        gain = max(old.missing - q.missing, old.excess - q.excess, old.gap - q.gap) >= 1
        blocked = _lost_opening(old, q)
        restored = any(a < 0.8 <= b for a, b in zip(old.openings, q.openings))
    if (gain or restored) and min(q.openings, default=1) >= 0.8 and q.gap < 0.1:
        if q.worst <= target:
            return "target"
        if q.worst <= 4:
            return "documented"
    if (
        old is not None
        and gain
        and not blocked
        and (q.pieces <= old.pieces or old.worst - q.worst >= 2)
    ):
        return "improved, above limit"
    return "rejected"


def _rank(trial):
    return (
        trial.status == "improved, above limit",
        trial.quality.worst + 0.1 * trial.quality.pieces,
    )


def _trial(surface, parts, counts, body, trial, budget, seconds, old=None):
    deadline = time.monotonic() + seconds
    while True:
        raw, owners = _generate(parts, counts, surface, trial, budget, deadline)
        pieces = _reduce(raw)
        if body and body.balance_foot:
            from .support_foot import balance_support_foot

            balanced, report = balance_support_foot(
                [hull_mesh(v)[0] for v in pieces],
                surface.mesh.copy().apply_scale(0.001),
                body.center,
            )
            if not report["ok"] or len(balanced) != len(owners):
                raise ValueError("Support foot requires review")
            pieces = [v.vertices for v in balanced]
        if body and body.upright:
            pieces = restore_base(surface.mesh.vertices * 0.001, pieces, body)
        if time.monotonic() > deadline:
            raise TimeoutError("Generation timed out")
        if set(owners) != set(range(len(parts))):
            raise ValueError("Missing piece owner")
        if len(pieces) > budget or max(map(len, pieces)) > 64:
            raise ValueError("Hull budget exceeded")
        pieces = [p.astype("f").astype(float) for p in pieces]
        trial.quality = surface.score(pieces)
        opts = trial.options
        if not (
            trial.rung == "R"
            and old
            and opts.get("handles")
            and not opts.get("handle_retry")
            and _lost_opening(old, trial.quality)
        ):
            break
        # Quality is measured after reducing the pieces. Its through-rays
        # can regress even if a full-diameter finger still fits.
        indices = opts["passages"] or list(range(len(opts["handles"])))
        trial.options = {
            "handle_retry": indices,
            "retry_reason": "opening fraction",
            "coarse_openings": trial.quality.openings,
        }
        trial.quality = None
    if body:
        trial.rest = _settled(pieces, raw, body)
        if body.upright:
            trial.rest.update(_placement(pieces, body))
    trial.options["counts"] = [owners.count(j) for j in range(len(parts))]
    return [[p for p, owner in zip(pieces, owners) if owner == j] for j in range(len(parts))]


def fit(
    parts: list[Part | Trimesh],
    *,
    shipped: list[list[np.ndarray]] | None = None,
    mass_properties: MassProperties | None = None,
    max_pieces: int = 32,
    seconds: float = 600,
) -> Fit:
    """Try full hulls, recorded cuts, rings and two finer decompositions in order.

    Supply one group of shipped point sets per owner and mass_properties to
    check settling on CPU. Set mass_properties.upright only for a free
    object with a declared upright pose, to protect its base and compare
    placement against the shipped pieces. The first target (2 mm or 1.5% of the shortest
    side, whichever is larger) stops search. Rank eligible trials by worst
    error plus 0.1 mm per piece. Above-limit improvements require review.
    If no candidate passes and there is no shipped shape, raise ValueError.
    """
    import trimesh

    parts = [p if isinstance(p, Part) else Part(p) for p in parts]
    if not parts or max_pieces < 1 or not np.isfinite(seconds) or seconds <= 0:
        raise ValueError("Expected parts and positive budgets")
    counts = [len(group) for group in shipped] if shipped is not None else [1] * len(parts)
    if len(parts) != len(counts) or not all(counts):
        raise ValueError("Expected one nonempty group per part")
    budget = max(max_pieces, sum(counts)) if shipped and len(parts) > 1 else max_pieces
    if len(parts) > budget:
        raise ValueError("Too many owners for piece budget")
    visual = trimesh.util.concatenate([p.mesh for p in parts]) if len(parts) > 1 else parts[0].mesh
    surface = Surface(visual)
    target = max(2.0, 0.015 * surface.mesh.extents.min())
    old = surface.score([v for group in shipped for v in group]) if shipped else None
    trials = []
    best = None
    groups = None
    if old:
        trials.append(Trial("A", "kept", old))
        if mass_properties and mass_properties.upright:
            trials[0].rest = _placement([v for group in shipped for v in group], mass_properties)
    for rung in "FCR" if old and old.pieces >= 16 else "FCRPE":
        trial = Trial(rung, "failed")
        trials.append(trial)
        start = time.monotonic()
        try:
            candidate = _trial(surface, parts, counts, mass_properties, trial, budget, seconds, old)
        except (ValueError, RuntimeError, TimeoutError, QhullError) as error:
            trial.reason = str(error)
            trial.status = "timeout" if isinstance(error, TimeoutError) else "failed"
            continue
        finally:
            trial.seconds = time.monotonic() - start
        trial.status = (
            _classify(trial.quality, old, target)
            if trial.rest.get("settled", True)
            else "unsettled"
        )
        if old and mass_properties and mass_properties.upright:
            trial.status = _regression(trials[0].rest, trial.rest) or trial.status
        if trial.status not in ("target", "documented", "improved, above limit"):
            continue
        if best is None or _rank(trial) < _rank(best):
            best, groups = trial, candidate
        if trial.status == "target":
            break
    if best:
        return Fit(groups, best, trials)
    if old:
        return Fit(shipped, trials[0], trials)
    raise ValueError(
        "No acceptable collider: " + str([(t.rung, t.reason or t.status) for t in trials])
    )
