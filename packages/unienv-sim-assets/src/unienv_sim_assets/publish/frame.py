"""G13 canonical frame measurements. This code never changes an asset's orientation."""
from math import cos, radians
import re
from types import SimpleNamespace

import numpy as np
from scipy.spatial import ConvexHull, QhullError, cKDTree

from unienv_sim.assets._kinematics import matrix, quaternion
from unienv_sim.assets.exporters._mesh import geometry, MeshMemo
from unienv_sim.assets.ir import Mesh, Plane
from unienv_sim.state.kinematics import link_pose_map

NO_FRAME = {"hdri", "texture", "layout"}
ROBOTS = {"arm", "assembled"}
OBJECTS = {"object", "fixture"}
# Broad sanity ranges (metres), not scale-calibration targets.
SIZE = {"eef": (.025, 1.), "arm": (.15, 5.), "assembled": (.15, 12.), "mount": (.005, 8.),
        "base": (.02, 8.), "object": (.005, 4.), "fixture": (.025, 8.), "scene": (.1, 100.)}
HEIGHT = .001
ANGLE = cos(radians(15))
MIRROR = np.array([1., -1., 1.])


def required(version):
    return version.major >= 1 and version.minor == version.patch == 0


def row(status, detail, **measurements):
    return {"status": status, "detail": detail, **measurements}


def result(ok, detail, **measurements):
    return row("passed" if ok else "failed", detail, **measurements)


def _axis(value):
    if value in (None, "none"):
        return None
    return np.eye(3)["xyz".index(value[-1])] * (1 if value[0] == "+" else -1)


def _vector(x):
    return np.asarray(x).round(8).tolist()


def _unit(x):
    length = np.linalg.norm(x)
    return x / length if length > 1e-10 else None


def _direction(x):
    i = int(np.argmax(np.abs(x)))
    return ("+" if x[i] >= 0 else "-") + "xyz"[i]


def _declared(kind, declaration):
    defaults = ({"approach": "+z", "open": "+y"} if kind == "eef" else
                {"up": "+z", "front": "+x", "origin": "base"})
    if missing := defaults.keys() - declaration.keys():
        return defaults, row("missing", "[frame] declaration required: " + ", ".join(sorted(missing)))
    pairs = (("approach", "open"),) if kind == "eef" else (("up", "front"),)
    if any(declaration[b] != "none" and declaration[a][-1] == declaration[b][-1] for a, b in pairs):
        return defaults, row("failed", "Declared frame directions must be perpendicular")
    if set(declaration) & {"side", "mirror", "pads"} and kind != "eef":
        return defaults, row("failed", "Pad and mirror fields apply only to end effectors")
    deviations = [key for key, val in defaults.items() if declaration[key] != val
                  and not (key == "front" and declaration[key] == "none" and kind in OBJECTS | ROBOTS)]
    if deviations:
        return defaults, row("deviation" if declaration.get("reason") else "failed",
                             "Nonstandard declared " + ", ".join(deviations), reason=declaration.get("reason"))
    return defaults, row("passed", "Required frame fields declare the convention")


def _home_name(ir):
    return next((name for name in ("home", ir.default_keyframe) if name in ir.keyframes), None)


def _home(ir):
    return link_pose_map(ir, ir.keyframes.get(_home_name(ir), {}))


def _new_clouds(ir, poses):
    out = SimpleNamespace(ir=ir, meshes=MeshMemo(), loss=lambda *args: None,
                          fail=lambda code, message, **kwargs: ValueError(f"{code}: {message}"))
    all_points, visual, collisions = {}, {}, {}
    for link in ir.links:
        for geoms, target in ((link.collisions, collisions), (link.visuals, visual)):
            for geom in geoms:
                if isinstance(geom.geometry, Plane) and not all(geom.geometry.size):
                    continue
                pose = matrix(poses[link.name]) @ matrix(geom.origin)
                points = [np.asarray(mesh.vertices) @ pose[:3, :3].T + pose[:3, 3]
                          for mesh in geometry(out, geom.geometry)]
                if points:
                    target.setdefault(link.name, []).extend(points)
        if points := collisions.get(link.name) or visual.get(link.name):
            all_points[link.name] = np.concatenate(points)
    return {name: np.concatenate(points) for name, points in collisions.items()}, all_points


def _orientation(ir, asset):
    bad = []
    poses = [(j.name, j.origin) for j in ir.joints] + [(f.name, f.origin) for f in ir.frames]
    if asset.interface:
        poses.extend((name, f.origin) for name, f in asset.interface.frames.items())
    if asset.composition:
        poses.extend((m.child, m.pose) for m in asset.composition.mounts)
    for link in ir.links:
        for g in (*link.collisions, *link.visuals):
            poses.append((f"{link.name}/{g.name}", g.origin))
            if isinstance(g.geometry, Mesh):
                scale = np.asarray(g.geometry.scale)
                if not np.all(np.isfinite(scale) & (scale > 0)):
                    bad.append(f"{link.name}/{g.name}: mesh scale must be positive and finite")
                poses.append((g.name + ":mesh reference", g.geometry.reference))
    for name, pose in poses:
        if not np.isfinite((*pose.position, *pose.quat)).all() or abs(np.linalg.norm(pose.quat) - 1) > 1e-4:
            bad.append(f"{name}: invalid translation or non-unit rotation quaternion")
    return result(not bad, "Finite proper rotations and positive scales in the canonical IR", invalid=bad)


def _mass_center(ir, poses, points):
    mass = [(link.inertial.mass, matrix(poses[link.name]) @ [*link.inertial.com, 1])
            for link in ir.links if link.inertial and link.inertial.mass > 0]
    if mass:
        return np.average([p[:3] for _, p in mass], axis=0, weights=[m for m, _ in mass]), "inertial"
    from trimesh import Trimesh

    hull = ConvexHull(points)
    mesh = Trimesh(points, hull.simplices, process=True)
    mesh.fix_normals()
    return mesh.center_mass, "uniform_collision_hull"


def _stable(ir, poses, points):
    """Test the authored resting surface; lowest COM is diagnostic only."""
    try:
        hull = ConvexHull(points)
        center, center_source = _mass_center(ir, poses, points)
    except QhullError:
        return row("inconclusive", "Collision hull has no volume"), None
    length = float(np.max(np.ptp(points, axis=0)))
    epsilon = min(1e-4, length * 1e-3)
    margin = min(HEIGHT, length * .01)
    floor = float(points[:, 2].min())
    support = points[points[:, 2] <= floor + epsilon, :2]
    try:
        polygon = ConvexHull(support).equations
        clearance = float(-(polygon[:, :2] @ center[:2] + polygon[:, 2]).max())
    except QhullError:
        clearance = None  # point or line contact cannot support a static rest with margin
    stable = clearance is not None and clearance >= margin and center[2] > floor
    evidence = {"center_source": center_source, "support_margin_m": round(margin, 8),
                "support_clearance_m": round(clearance, 8) if clearance is not None else None,
                "support_band_m": round(epsilon, 8), "com_m": _vector(center)}

    planes = np.unique(hull.equations.round(9), axis=0)
    normals, offsets = planes[:, :3], planes[:, 3]
    distances = -(normals @ center + offsets)
    best = None
    best_up = None
    for i in np.argsort(distances, kind="stable"):
        normal, distance = normals[i], distances[i]
        if distance <= 0:
            continue
        if best is not None and distance > best + max(HEIGHT, best * .05):
            break
        projected = center + distance * normal
        # Project other supporting plane normals into the candidate face.
        # Coplanar/parallel planes provide no edge and do not bound clearance.
        cross = np.linalg.norm(np.cross(normals, normal), axis=1)
        edges = cross > 1e-7
        margins = -(normals[edges] @ projected + offsets[edges]) / cross[edges]
        if len(margins) and np.all(margins >= margin):
            if best is None:
                best = float(distance)
                best_up = -normal
            elif -normal[2] > best_up[2]:
                best_up = -normal
    if best is not None:
        evidence["lowest_stable_pose"] = {"com_height_m": round(best, 8), "up": _vector(best_up)}
    up = _axis("+z") if stable else best_up
    return result(stable, "Authored +Z rest pose has COM inside its support polygon with margin", **evidence), up


def _frames(ir, asset, poses):
    frames = {f.name: f for f in ir.frames}
    if asset.interface:
        frames.update(asset.interface.frames)
    return {name: matrix(poses[f.link]) @ matrix(f.origin) for name, f in frames.items()}


def _robot(ir, points, poses, frames, declaration):
    checks = {}
    # Skip virtual fixed wrappers such as MJCF's world/base. Stop at the
    # first collision-bearing level rather than counting elevated fixed tools.
    base_links = []
    level = {ir.root}
    while level:
        base_links = sorted(level.intersection(points))
        if base_links:
            break
        level = {j.child for j in ir.joints if j.parent in level and j.type == "fixed"}
    if base_links:
        z = min(float(points[name][:, 2].min()) for name in base_links)
        checks["origin"] = result(abs(z) <= HEIGHT, "Home base minimum z within 1 mm of the origin",
                                  min_z_m=round(z, 8), links=base_links)
    else:
        checks["origin"] = row("inconclusive", "No collision bounds on the static base chain")
    # A bare arm ends at its flange; prefer TCPs when the assembly exports them.
    ends = [(n, frame[:3, 3]) for n, frame in frames.items() if n == "tcp" or n.startswith("tcp_")]
    if not ends:
        ends = [(n, frame[:3, 3]) for n, frame in frames.items() if n == "flange" or n.startswith("flange_")]
    positions = [pose.position for pose in poses.values()]
    root_z = poses[ir.root].position[2]
    rise = max(z for _, _, z in positions) - root_z
    if ends:
        rise = max(rise, max(p[2] for _, p in ends) - root_z)
    checks["up"] = result(rise > HEIGHT, "Home chain rises above the root in +Z", rise_m=round(rise, 8))
    front = None
    if declaration.get("front") == "none":
        checks["front"] = row("human", "Declared rotational symmetry must be confirmed on the frame sheet")
    elif _home_name(ir) is None:
        checks["front"] = row("inconclusive", "No authored home keyframe; the default joint coordinates are not evidence")
    elif not ends:
        checks["front"] = row("inconclusive", "No authored home TCP or flange frame")
    else:
        # Evaluate sided stations relative to their respective declared base if present;
        # otherwise the mirrored pair's mean tests front without penalising arm spacing.
        xy = np.array([p[:2] for _, p in ends])
        front = _unit(np.r_[xy.mean(0), 0.])
        fac = np.tan(radians(15))
        ok = front is not None and front[0] >= ANGLE and all(x > HEIGHT and abs(y) <= x * fac + HEIGHT for x, y in xy)
        if len(ends) >= 2 and all(n.endswith(("_left", "_right")) for n, _ in ends):
            ok = front is not None and front[0] >= ANGLE and bool(np.all(xy[:, 0] > HEIGHT))
        checks["front"] = result(ok, "Home TCP (or bare flange) looks along +X within 15 degrees in XY",
                                  home_keyframe=_home_name(ir), endpoints={n: _vector(p) for n, p in ends})
    return checks, front


def _pad_points(clouds, frames, pads):
    if not pads:
        pads = [name for name in clouds if re.search(r"pad|finger|fingertip|distal|(?:_|^)tip(?:_|$)", name, re.I)]
        if len(pads) > 2:
            tips = [n for n in pads if re.search(r"pad|distal|tip", n, re.I)]
            if len(tips) >= 2:
                pads = tips
    return {name: clouds[name].mean(0) if name in clouds else frames[name][:3, 3]
            for name in pads if name in clouds or name in frames}, pads


def _eef(clouds, frames, declaration, pad_hints):
    checks = {}
    mount = frames.get("mount")
    if mount is None:
        return {key: row("inconclusive", "No authored mount frame") for key in ("mount", "approach", "open")}, None, None
    center = mount[:3, 3]
    checks["mount"] = result(mount[2, 2] >= ANGLE, "Mount +Z aligns with canonical +Z within 15 degrees",
                             z_axis=_vector(mount[:3, 2]), origin_m=_vector(center))
    explicit = declaration.get("pads")
    pads, requested = _pad_points(clouds, frames, explicit or pad_hints)
    if len(pads) < 2 or len(pads) != len(requested):
        for key in ("approach", "open"):
            checks[key] = row("inconclusive", "Need at least two canonical pad centres", pads=list(pads), requested=list(requested))
        return checks, None, None
    points = np.array(list(pads.values()))
    approach = _unit(points.mean(0) - center)
    approach_ok = approach is not None and approach[2] >= ANGLE and np.dot(approach, mount[:3, 2]) >= ANGLE
    checks["approach"] = result(approach_ok, "Mount-to-pad centroid points out of the flange along +Z",
                                 axis=_vector(approach) if approach is not None else None,
                                 pads={name: _vector(p) for name,p in pads.items()})
    _, spread, axes = np.linalg.svd(points - points.mean(0), full_matrices=False)
    if spread[0] < HEIGHT or (len(points) > 2 and spread[1] / spread[0] > .8):
        checks["open"] = row("inconclusive", "Pad geometry has no distinct opening axis")
        opening = None
    else:
        signed = explicit is not None and len(points) == 2
        opening = _unit(points[1] - points[0]) if signed else axes[0] * (1 if axes[0, 1] >= 0 else -1)
        checks["open"] = result(opening[1] >= ANGLE, "Pad separation aligns with +Y within 15 degrees",
                                 axis=_vector(opening), signed=signed)
        if not signed and checks["open"]["status"] == "passed":
            checks["open"] = row("inconclusive", "Opening line aligns with Y; declare an ordered pair to establish its sign",
                                 axis=_vector(opening), signed=False)
    return checks, approach, opening


def _mirror(points, peer, declaration, inferred_side=None, inferred_peer=None):
    side = declaration.get("side", inferred_side)
    if not side:
        return row("not_applicable", "No mirrored side declared")
    ref = declaration.get("mirror", inferred_peer)
    if not ref or peer is None:
        return row("inconclusive", "An exact mirror peer is needed to verify reflection")
    try:
        asset, other, pin = peer(ref)
    except (OSError, ValueError, LookupError) as exc:
        return row("inconclusive", "Mirror peer unavailable: " + str(exc), peer=ref)
    if (other or {}).get("side") not in {"left", "right"} - {side}:
        return row("failed", "Mirror peer must declare the opposite side", peer=ref)
    if not asset.interface or asset.interface.role != "eef" or _orientation(asset.ir, asset)["status"] != "passed":
        return row("failed", "Mirror peer needs a valid EEF interface and proper transforms", peer=ref)
    collisions, _ = _new_clouds(asset.ir, _home(asset.ir))
    if not points or not collisions:
        return row("inconclusive", "Both sides need collision geometry", peer=ref)
    a = np.concatenate(list(points.values())) * MIRROR
    b = np.concatenate(list(collisions.values()))
    # A symmetric nearest-vertex distance is conservative when tessellations differ.
    distance = max(float(cKDTree(a).query(b)[0].max()), float(cKDTree(b).query(a)[0].max()))
    limit = max(HEIGHT, max(np.max(np.ptp(a, axis=0)), np.max(np.ptp(b, axis=0))) * .02)
    return result(distance <= limit, "Home collision geometry reflects across the canonical XZ plane",
                  peer=pin, max_distance_m=round(distance, 8), tolerance_m=round(limit, 8))


def _suggest(up, front=None, opening=None):
    if up is None:
        return None
    z = _unit(up)
    if opening is not None:
        x = _unit(np.cross(opening, z))
    else:
        f = front if front is not None else np.array([1., 0., 0.])
        x = _unit(f - np.dot(f, z) * z)
        if x is None:
            f = np.array([0., 1., 0.])
            x = _unit(f - np.dot(f, z) * z)
    if x is None:
        return None
    y = np.cross(z, x)
    return _vector(quaternion(np.stack((x, y, z))))


def inspect(asset, kind, declaration=None, *, peer=None, pad_hints=(), mirror_hint=None):
    """Measure an already loaded asset. Missing data is explicit, never an implicit pass."""
    if kind in NO_FRAME:
        return {"outcome": "not_applicable", "declared": declaration, "inferred": {}, "checks": {},
                "suggested_root_rotation_wxyz": None}
    declaration = declaration or {}
    expected, declared = _declared(kind, declaration)
    checks = {"declaration": declared, "transforms": _orientation(asset.ir, asset)}
    findings = {"declared": declaration or None, "expected": expected, "inferred": {}, "checks": checks}
    up = front = opening = None
    if checks["transforms"]["status"] == "passed":
        ir = asset.ir
        poses = _home(ir)
        frames = _frames(ir, asset, poses)
        collision, all_points = _new_clouds(ir, poses)
        if all_points:
            points = np.concatenate(list(all_points.values()))
            size = np.ptp(points, axis=0)
            findings["bounds_m"] = [_vector(points.min(0)), _vector(points.max(0))]
            low, high = SIZE[kind]
            checks["size"] = result(low <= size.max() <= high, "Maximum home extent within category sanity range",
                                    dimensions_m=_vector(size), range_m=[low, high])
        elif kind == "mount" and not any(link.collisions or link.visuals for link in ir.links):
            checks["size"] = row("not_applicable", "Geometry-free mount")
        else:
            checks["size"] = row("inconclusive", "No finite geometry to measure")
        if kind == "eef":
            rows, up, opening = _eef(all_points, frames, declaration, pad_hints)
            checks.update(rows)
        elif kind in ROBOTS:
            rows, front = _robot(ir, collision, poses, frames, declaration)
            checks.update(rows)
            if rows["up"]["status"] == "passed":
                up = _axis("+z")
        elif kind in OBJECTS:
            checks["front"] = row("human", "Object front is reviewed on the frame sheet, not inferred from shape")
            if collision:
                points = np.concatenate(list(collision.values()))
                minimum, maximum = points.min(0), points.max(0)
                center = (minimum + maximum) / 2
                checks["origin"] = result(abs(minimum[2]) <= HEIGHT and np.all(np.abs(center[:2]) <= .05 * (maximum - minimum)[:2]),
                                          "Collision bounds rest at z=0 ±1 mm and are XY-centred within 5% of full extents",
                                          bottom_z_m=round(minimum[2], 8), center_xy_m=_vector(center[:2]))
                checks["up"], up = _stable(ir, poses, points)
            else:
                for key in ("origin", "up"):
                    checks[key] = row("inconclusive", "No finite collision geometry")
        else:
            checks["up"] = row("human", "Confirm mount, base or scene up on the frame sheet")
            checks["origin"] = row("human", "Confirm the authored mounting or floor origin on the frame sheet")
            checks["front"] = row("human", "Confirm the authored front on the frame sheet")
        if (datum := declaration.get("origin")) not in (None, "base") and declaration.get("reason") and "origin" in checks:
            standard = checks["origin"]
            checks["origin"] = row("deviation", f"Authored origin is the {datum!r} datum, not the resting surface",
                                   reason=declaration["reason"], standard_check=standard)
        checks["mirror"] = _mirror(collision, peer, declaration, *(mirror_hint or (None, None)))
    observations = {"approach" if kind == "eef" else "up": up,
                    **({"open": opening} if kind == "eef" else {"front": front})}
    findings["inferred"] = {key: {"nearest_axis": _direction(vec), "vector": _vector(vec)}
                            for key, vec in observations.items() if vec is not None}
    suggestion = _suggest(up, front=front, opening=opening)
    # An unknown robot up/EEF opening is not a complete fit, even if one axis is known.
    if kind == "eef" and opening is None or kind in ROBOTS and front is None and declaration.get("front") != "none":
        suggestion = None
    statuses = {r["status"] for r in checks.values()}
    # Keep passes stable: a sub-tolerance orientation is not a recommendation to rotate.
    oriented = ("mount", "approach", "open") if kind == "eef" else ("up", "front")
    if suggestion is not None and not any(checks.get(key, {}).get("status") == "failed" for key in oriented):
        suggestion = [1., 0., 0., 0.]
    findings["suggested_root_rotation_wxyz"] = suggestion
    findings["outcome"] = next((s for s in ("failed", "deviation", "missing", "inconclusive") if s in statuses), "passed")
    return findings
