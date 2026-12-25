"""G13 canonical frame and G14 flange measurements. This code never changes an asset's orientation."""
from math import cos, radians
import re
from types import SimpleNamespace

import numpy as np
from scipy.spatial import ConvexHull, QhullError, cKDTree

from unienv_sim.assets._kinematics import matrix, quaternion
from unienv_sim.assets.exporters._mesh import geometry, MeshMemo
from unienv_sim.assets.ir import Capsule, Cylinder, Ellipsoid, Mesh, Plane, Sphere
from unienv_sim.state.kinematics import link_pose_map

from . import camera

NO_FRAME = {"hdri", "texture", "material", "layout"}
ROBOTS = {"arm", "assembled"}
OBJECTS = {"object", "fixture"}
# Broad sanity ranges (metres), not scale-calibration targets.
SIZE = {"eef": (.025, 1.), "arm": (.15, 5.), "assembled": (.15, 12.), "mount": (.005, 8.),
        "camera": (.005, 1.), "base": (.02, 8.), "object": (.005, 4.), "fixture": (.025, 8.), "scene": (.1, 100.)}
HEIGHT = .001
ANGLE = cos(radians(15))
MIRROR = np.array([1., -1., 1.])
_CURVED = (Capsule, Cylinder, Ellipsoid, Sphere)

DEXTEROUS = {"allegro_right", "dex3_right", "leap_v1_right", "wuji2_left", "wuji2_right"}


def required(version):
    return version.major >= 1 and version.minor == version.patch == 0


def blocking(kind, version):
    return kind == "camera" or required(version)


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
    defaults = ({"approach": "authored mount-to-fingers direction", "open": "authored opening direction"} if kind == "eef" else
                {"up": "+z", "front": "+x", "origin": "base"})
    if missing := defaults.keys() - declaration.keys():
        return defaults, row("missing", "[frame] declaration required: " + ", ".join(sorted(missing)))
    if kind != "eef" and declaration["front"] != "none" and declaration["up"][-1] == declaration["front"][-1]:
        return defaults, row("failed", "Declared frame directions must be perpendicular")
    if set(declaration) & {"side", "mirror", "pads", "palm", "thumb"} and kind != "eef":
        return defaults, row("failed", "Pad, palm/thumb and mirror fields apply only to end effectors")
    if kind == "eef":
        return defaults, row("passed", "Required fields declare the vendor mount-frame axes")
    deviations = [key for key, val in defaults.items() if declaration[key] != val
                  and not (key == "front" and declaration[key] == "none" and kind in OBJECTS | ROBOTS)]
    if deviations:
        return defaults, row("deviation" if declaration.get("reason") else "failed",
                             "Nonstandard declared " + ", ".join(deviations), reason=declaration.get("reason"))
    return defaults, row("passed", "Required frame fields declare the convention")


def _home_status(ir):
    key = ir.default_keyframe or "home"
    positions = ir.keyframes.get(key)
    if positions is None or any(j.name not in positions for j in ir.movable_joints):
        return None, row("inconclusive", "No complete authored home keyframe; default joint coordinates are not evidence")
    invalid = {}
    for joint in ir.movable_joints:
        value = positions[joint.name]
        limits = joint.limits
        if not np.isfinite(value) or (limits and not limits.lower - 1e-9 <= value <= limits.upper + 1e-9):
            invalid[joint.name] = {"position": value if np.isfinite(value) else None,
                                   "range": [limits.lower, limits.upper] if limits else None}
    if invalid:
        return None, row("inconclusive", "Authored home contains out-of-limit or nonfinite joint positions",
                         home_keyframe=key, invalid=invalid)
    return key, None


def _home_name(ir):
    return _home_status(ir)[0]


def _home(ir):
    return link_pose_map(ir, ir.keyframes.get(_home_name(ir), {}))


def _mesh_context(ir):
    return SimpleNamespace(ir=ir, meshes=MeshMemo(), loss=lambda *args: None,
                          fail=lambda code, message, **kwargs: ValueError(f"{code}: {message}"))


def _new_clouds(ir, poses, *, skip_curved=False):
    out = _mesh_context(ir)
    all_points, visual, collisions = {}, {}, {}
    for link in ir.links:
        for geoms, target in ((link.collisions, collisions), (link.visuals, visual)):
            for geom in geoms:
                if (skip_curved and isinstance(geom.geometry, _CURVED)) or (
                        isinstance(geom.geometry, Plane) and not all(geom.geometry.size)):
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



def _primitive_contacts(shape, placement):
    """True ground support features of curved primitives, not tessellation vertices."""
    rotation, center = placement[:3, :3], placement[:3, 3]
    normal = -rotation[2]  # world down in the primitive's frame
    if isinstance(shape, Sphere):
        local = [normal * shape.radius]
    elif isinstance(shape, Ellipsoid):
        radii = np.asarray(shape.radii)
        local = [normal * radii**2 / np.linalg.norm(normal * radii)]
    else:
        component = normal[2]
        ends = (-shape.length / 2, shape.length / 2) if abs(component) < 1e-12 else (
            np.copysign(shape.length / 2, component),)
        if isinstance(shape, Capsule):
            local = [normal * shape.radius + (0., 0., end) for end in ends]
        elif np.linalg.norm(normal[:2]) < 1e-12:
            # The flat end is a disk. A conservative inscribed polygon uses
            # true disk contacts, independent of how the mesh is tessellated.
            angles = np.linspace(0., 2 * np.pi, 32, endpoint=False)
            end, = ends
            circle = (shape.radius * np.cos(angles), shape.radius * np.sin(angles),
                      np.full(len(angles), end * rotation[2, 2]))
            return center + np.column_stack(circle)
        else:
            xy = shape.radius * _unit(normal[:2])
            local = [(*xy, end) for end in ends]
    return np.asarray(local) @ rotation.T + center


def _fixed_component(ir, root):
    """A weld can be traversed in either direction."""
    edges = {link.name: [] for link in ir.links}
    for joint in ir.joints:
        if joint.type == "fixed":
            edges[joint.parent].append(joint.child)
            edges[joint.child].append(joint.parent)
    component = {root}
    pending = [root]
    while pending:
        for link in edges[pending.pop()]:
            if link not in component:
                component.add(link)
                pending.append(link)
    return component


def _max_z(out, shape, pose):
    if isinstance(shape, Plane):
        raise ValueError("Cannot certify a plane at an arm flange")
    if isinstance(shape, _CURVED):
        # Turn flange +Z into ground -Z for the analytic primitive support test.
        down = np.diag([1., -1., -1., 1.]) @ pose
        return -_primitive_contacts(shape, down)[:, 2].min()
    return max((np.asarray(mesh.vertices) @ pose[2, :3]).max() for mesh in geometry(out, shape)) + pose[2, 3]


_FLANGE_TOLERANCE = .0001
_PRE_FLANGE_BAND = .005


def _component_colliders(out, name, poses, component, role):
    links = [link for link in out.ir.links if link.name in component]

    def extent(link, geom):
        z = _max_z(out, geom.geometry, poses[link.name] @ matrix(geom.origin))
        if not np.isfinite(z):
            raise ValueError(f"Non-finite extent for {name}/{link.name}/{geom.name}")
        return float(z)

    if not any(link.collisions for link in links):
        return
    face = max((extent(link, g) for link in links for g in link.visuals), default=None)
    if face is None:
        raise ValueError(f"No visual geometry on the {role} component of {name}")
    for link in links:
        for geom in link.collisions:
            z = extent(link, geom)
            overshoot = max(0., z - face)
            status = "passed"
            if overshoot > _FLANGE_TOLERANCE + 1e-12:
                remote = role == "pre-flange" and z <= -_PRE_FLANGE_BAND
                status = "reported" if remote else "failed"
            yield {"frame": name, "component": role, "status": status, "link": link.name, "geom": geom.name,
                   "max_z_m": z, "visual_max_z_m": face, "overshoot_m": overshoot}


def _coaxial(joint, poses):
    if joint.type not in {"revolute", "continuous"}:
        return False
    # Both the axis and the (possibly off-origin) pivot are in the child frame.
    child = poses[joint.child]
    axis = _unit(child[:3, :3] @ joint.axis)
    pivot = child[:3, :3] @ joint.pivot + child[:3, 3]
    return abs(axis[2]) >= 1 - 1e-9 and np.linalg.norm(np.cross(pivot, axis)) <= 1e-6


def flange_colliders(asset):
    """G14: no collider more than 0.1 mm past its component's visual maximum along flange +Z.

    A flange may be a datum, not the face. Check its fixed component and,
    separately, the parent component across a coaxial terminal hinge. Such
    rotation preserves every point's flange Z, so joint zero suffices.
    Seats and adapters start at Z = 0. On the pre-flange component only,
    overshoot blocks release if the collider reaches Z > -5 mm (a buffer
    around the seat); farther back, report the excess without failing.
    """
    if asset is None or not asset.interface or asset.interface.role != "arm":
        return None
    ir = asset.ir
    out = _mesh_context(ir)
    frames = {f.name: f for f in ir.frames}
    frames.update(asset.interface.frames)
    zero = link_pose_map(ir, {j.name: 0. for j in ir.movable_joints if j.type in {"revolute", "continuous"}})
    rows, parents = [], {}
    for name, flange in frames.items():
        if name != "flange" and not name.startswith("flange_"):
            continue
        inverse = np.linalg.inv(matrix(zero[flange.link]) @ matrix(flange.origin))
        poses = {link: inverse @ matrix(pose) for link, pose in zero.items()}
        component = _fixed_component(ir, flange.link)
        rows.extend(_component_colliders(out, name, poses, component, "flange"))
        terminal = next((j for j in ir.movable_joints if j.child in component), None)
        if terminal is None:
            parents[name] = {"status": "no terminal joint"}
            continue
        coaxial = _coaxial(terminal, poses)
        parents[name] = {"joint": terminal.name, "status": "coaxial" if coaxial else "not coaxial"}
        if coaxial:
            parent = _fixed_component(ir, terminal.parent)
            rows.extend(_component_colliders(out, name, poses, parent, "pre-flange"))
    return {"tolerance_m": _FLANGE_TOLERANCE, "pre_flange_band_m": _PRE_FLANGE_BAND,
            "colliders": rows, "pre_flange": parents}


def _floor_contacts(ir, poses, points):
    curated = [(geom.geometry, matrix(poses[link.name]) @ matrix(geom.origin))
               for link in ir.links for geom in link.collisions if isinstance(geom.geometry, _CURVED)]
    if not curated:
        return points, False
    poly, _ = _new_clouds(ir, poses, skip_curved=True)
    return np.concatenate([*poly.values(), *(_primitive_contacts(shape, pose) for shape, pose in curated)]), True


def _clearance(polygon, center):
    planes = polygon.equations
    return float(-(planes[:, :2] @ center[:2] + planes[:, 2]).max())


def _near_floor(exact, floor, band, center, margin, evidence):
    # Project the lowest point at each XY; only vertices of the resulting
    # polygon count towards the depth, not high points inside the footprint.
    near = exact[exact[:, 2] <= floor + band]
    near = near[np.argsort(near[:, 2])]
    near = near[np.unique(near[:, :2], axis=0, return_index=True)[1]]
    try:
        polygon = ConvexHull(near[:, :2])
    except QhullError:
        return False
    clearance = _clearance(polygon, center)
    vertices = near[polygon.vertices]
    depth = float(vertices[:, 2].max() - floor)
    # The minimum width is attained perpendicular to some polygon edge.
    width = min(float(np.ptp(vertices[:, :2] @ normal)) for normal in polygon.equations[:, :2])
    angle = float(np.degrees(np.arctan2(depth, width)))
    evidence.update(near_floor_band_m=round(band, 8), near_floor_clearance_m=round(clearance, 8),
                    near_floor_depth_m=round(depth, 8), near_floor_width_m=round(width, 8),
                    near_floor_angle_deg=round(angle, 8))
    return clearance > margin and angle <= .5


def _stable(ir, poses, points, *, exact, floor, curved):
    """Test the authored resting surface; lowest COM is diagnostic only."""
    try:
        hull = ConvexHull(points)
        center, center_source = _mass_center(ir, poses, points)
    except QhullError:
        return row("inconclusive", "Collision hull has no volume"), None
    length = float(np.max(np.ptp(points, axis=0)))
    # First test coplanar contacts at mesh precision (10 nm).
    epsilon = max(1e-8, 32 * np.finfo(float).eps * float(np.abs(points).max()))
    margin = min(HEIGHT, length * .01)
    support = exact[exact[:, 2] <= floor + epsilon, :2]
    try:
        clearance = _clearance(ConvexHull(support), center)
    except QhullError:
        clearance = None  # point or line contact cannot support a static rest with margin
    stable = clearance is not None and clearance > margin and center[2] > floor
    evidence = {"center_source": center_source, "support_margin_m": round(margin, 8),
                "contact_points": len(np.unique(support, axis=0)), "bottom_z_m": round(floor, 8),
                "support_clearance_m": round(clearance, 8) if clearance is not None else None,
                "support_band_m": round(epsilon, 8), "com_m": _vector(center)}

    planes = np.unique(hull.equations.round(9), axis=0)
    normals, offsets = planes[:, :3], planes[:, 3]
    distances = -(normals @ center + offsets)
    best = None
    best_up = None
    candidates = () if curved else sorted(range(len(distances)), key=lambda i: (round(distances[i], 8), normals[i, 2]))
    for i in candidates:
        normal, distance = normals[i], distances[i]
        if distance <= 0:
            continue
        projected = center + distance * normal
        # Project other supporting plane normals into the candidate face.
        # Coplanar/parallel planes provide no edge and do not bound clearance.
        cross = np.linalg.norm(np.cross(normals, normal), axis=1)
        edges = cross > 1e-7
        margins = -(normals[edges] @ projected + offsets[edges]) / cross[edges]
        if len(margins) and np.all(margins > margin):
            best, best_up = float(distance), -normal
            break
    if best is not None:
        evidence["lowest_stable_pose"] = {"com_height_m": round(best, 8), "up": _vector(best_up)}
    if clearance is None or abs(clearance) <= margin:
        return row("inconclusive", "COM clearance or contact polygon is insufficient to establish a stable +Z rest",
                   **evidence), None
    if not stable and center[2] > floor:
        band = .002 * float(np.ptp(points[:, :2], axis=0).max())
        if _near_floor(exact, floor, band, center, margin, evidence):
            return result(True, "COM inside near-floor support with margin and angle at most 0.5°", **evidence), _axis("+z")
    up = _axis("+z") if stable else best_up
    return result(stable, "Authored +Z rest pose has COM strictly inside its support polygon with margin", **evidence), up


def _frames(ir, asset, poses):
    frames = {f.name: f for f in ir.frames}
    if asset.interface:
        frames.update(asset.interface.frames)
    return {name: matrix(poses[f.link]) @ matrix(f.origin) for name, f in frames.items()}


def _mount_face(kind, frames, declaration):
    name, target = declaration.get("mount_face"), declaration.get("mount_to")
    if kind not in {"eef", "assembled"} or not name or (kind == "assembled") != (target is not None) or name == target:
        return row("failed", "Declare one mount_face for an EEF, or distinct mount_face and mount_to for an assembly")
    if name not in frames or (target and target not in frames):
        return row("failed", "Declared mounting landmark is absent from the canonical frames")
    if not target:
        return row("human", "Review the mounting landmark against the vendor mating face (+Z into the hand)", frame=name)
    face, mate = frames[name], frames[target]
    delta = mate[:3, :3].T @ (face[:3, 3] - mate[:3, 3])
    dot = float(face[:3, 2] @ mate[:3, 2])
    return result(np.linalg.norm(delta) <= HEIGHT and dot >= cos(radians(1)),
                  "Mount-face datums coincide within 1 mm with aligned normals within 1 degree",
                  face=name, mate=target, offset_m=_vector(delta), normal_dot=round(dot, 8))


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
    ends = [(n, frame[:3, 3]) for n, frame in frames.items() if n == "tcp" or n.startswith("tcp_") or n.endswith("_tcp")]
    if not ends:
        ends = [(n, frame[:3, 3]) for n, frame in frames.items() if n == "flange" or n.startswith("flange_") or n.endswith("_flange")]
    positions = [pose.position for pose in poses.values()]
    root_z = poses[ir.root].position[2]
    rise = max(z for _, _, z in positions) - root_z
    if ends:
        rise = max(rise, max(p[2] for _, p in ends) - root_z)
    checks["up"] = result(rise > HEIGHT, "Home chain rises above the root in +Z", rise_m=round(rise, 8))
    front = None
    if declaration.get("front") == "none":
        checks["front"] = row("human", "Declared rotational symmetry must be confirmed on the frame sheet")
    elif invalid_home := _home_status(ir)[1]:
        checks["front"] = invalid_home
    elif not ends:
        checks["front"] = row("inconclusive", "No authored home TCP or flange frame")
    else:
        # Evaluate sided stations relative to their respective declared base if present;
        # otherwise the mirrored pair's mean tests front without penalising arm spacing.
        xy = np.array([p[:2] for _, p in ends])
        front = _unit(np.r_[xy.mean(0), 0.])
        fac = np.tan(radians(15))
        ok = front is not None and front[0] >= ANGLE and all(x > HEIGHT and abs(y) <= x * fac + HEIGHT for x, y in xy)
        stations = {n.split("_")[0] if n.startswith(("left_", "right_")) else n.rsplit("_", 1)[-1] for n, _ in ends}
        if stations == {"left", "right"}:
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


def _named_point(names, candidates):
    for level in candidates:
        if matches := set(level) & names:
            return next(iter(matches)) if len(matches) == 1 else None
    return None


def _hand_open(ir, poses, clouds, frames, mount, declaration, infer):
    home = _home_name(ir)
    if home is None:
        return row("inconclusive", "No complete authored home keyframe for palm-to-thumb direction"), None
    palm, thumb = declaration.get("palm"), declaration.get("thumb")
    names = poses.keys() | frames.keys()
    inferred = infer and not palm
    if inferred:
        geometric_names = ((frames.keys() - poses.keys()) & {"palm_center", "palm_centre", "palm_site"}
                           | clouds.keys() & {"palm", "leap_palm"})
        palm = _named_point(geometric_names, (("palm_center", "palm_centre"), ("palm", "leap_palm"), ("palm_site",)))
        thumb = _named_point(names, (("thumb_tip", "th_tip"), ("thumb_tip_sensor_frame",),
                                     ("thumb_distal", "th_distal", "th_ds")))
    if not palm or not thumb or palm == thumb or palm not in names or thumb not in names:
        return row("inconclusive", "Need distinct, unambiguous canonical palm-centre and thumb links or frames",
                   palm=palm, thumb=thumb, inferred=inferred, home_keyframe=home), None

    def point(name):
        return frames[name][:3, 3] if name in frames else np.asarray(poses[name].position)

    if palm in poses:
        if palm not in clouds:
            return row("inconclusive", "Palm link needs geometry or an explicitly named palm-centre frame",
                       palm=palm, thumb=thumb, home_keyframe=home, inferred=inferred), None
        points = (clouds[palm] - mount[:3, 3]) @ mount[:3, :3]
        center = (points.min(0) + points.max(0)) / 2
        source = "palm_geometry_bounds"
    else:
        center, source = mount[:3, :3].T @ (point(palm) - mount[:3, 3]), "palm_centre_frame"
    delta = mount[:3, :3].T @ (point(thumb) - mount[:3, 3]) - center
    opening = _unit(delta)
    evidence = dict(palm=palm, thumb=thumb, inferred=inferred, home_keyframe=home,
                    palm_center_source=source, palm_to_thumb_m=_vector(delta))
    if opening is None:
        return row("inconclusive", "Palm-centre and thumb coincide at home", **evidence), None
    nearest = _direction(opening)
    if np.isclose(*sorted(abs(opening))[-2:], rtol=0, atol=1e-8):
        return row("inconclusive", "Palm-to-thumb direction has no unique closest cardinal axis",
                   **evidence), None
    evidence.update(nearest_axis=nearest, declared_axis=declaration.get("open"))
    if "open" not in declaration or inferred:
        return row("inconclusive", "Measured for audit; declare the links and opening direction", **evidence), opening
    return result(nearest == declaration["open"], "Declared opening is the nearest palm-to-thumb cardinal axis in the mount frame",
                  **evidence), opening


def _eef(ir, poses, clouds, frames, declaration, pad_hints, dexterous, infer):
    checks = {}
    mount = frames.get("mount")
    if mount is None:
        return {key: row("inconclusive", "No authored mount frame") for key in ("mount", "approach", "open")}, None, None
    center = mount[:3, 3]
    axes = mount[:3, :3]
    checks["mount"] = row("passed", "Authored mount frame is present with a proper transform",
                          basis_in_root=[_vector(axis) for axis in axes.T], origin_m=_vector(center))
    if ir.movable_joints and (invalid_home := _home_status(ir)[1]):
        checks["approach"] = checks["open"] = invalid_home
        return checks, None, None
    if dexterous:
        checks["open"], opening = _hand_open(ir, poses, clouds, frames, mount, declaration, infer)
    explicit = declaration.get("pads")
    pads, requested = _pad_points(clouds, frames, explicit or pad_hints)
    if len(pads) < 2 or len(pads) != len(requested):
        missing = row("inconclusive", "Need at least two canonical pad centres", pads=list(pads), requested=list(requested))
        checks["approach"] = missing
        if not dexterous:
            checks["open"] = missing
        return checks, None, opening if dexterous else None
    points = (np.array(list(pads.values())) - center) @ axes
    approach = _unit(points.mean(0))
    axis = declaration.get("approach")
    approach_evidence = dict(axis=_vector(approach) if approach is not None else None,
                             pads_in_mount_m={name: _vector(p) for name, p in zip(pads, points)})
    if approach is None or axis is None:
        checks["approach"] = row("inconclusive", "Need a measured and declared mount-to-pad direction", **approach_evidence)
    else:
        checks["approach"] = result(np.dot(approach, _axis(axis)) >= ANGLE,
                                     "Mount-to-pad centroid aligns with declared approach within 15 degrees", **approach_evidence)
    if dexterous:
        return checks, approach, opening
    _, spread, axes = np.linalg.svd(points - points.mean(0), full_matrices=False)
    if spread[0] < HEIGHT or (len(points) > 2 and spread[1] / spread[0] > .8):
        checks["open"] = row("inconclusive", "Pad geometry has no distinct opening axis")
        opening = None
    else:
        signed = explicit is not None and len(points) == 2
        opening = _unit(points[1] - points[0]) if signed else axes[0] * (1 if axes[0, 1] >= 0 else -1)
        target = _axis(declaration.get("open"))
        if not signed or target is None:
            checks["open"] = row("inconclusive", "Declare the opening axis and ordered pads to verify its sign",
                                 axis=_vector(opening), signed=signed)
        else:
            checks["open"] = result(np.dot(opening, target) >= ANGLE, "Pad separation aligns with the declared axis within 15 degrees",
                                    axis=_vector(opening), signed=True)
    return checks, approach, opening


def _mirror(points, mount, peer, declaration, own_open, opening, inferred_side=None, inferred_peer=None):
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
    poses = _home(asset.ir)
    their_frames = _frames(asset.ir, asset, poses)
    their_mount = their_frames.get("mount")
    collisions, clouds = _new_clouds(asset.ir, poses)
    if not points or not collisions or mount is None or their_mount is None:
        return row("inconclusive", "Both sides need mount frames and collision geometry", peer=ref)
    evidence = {"peer": pin}
    audit = inferred_side is not None
    their_rows, _, their_open = _eef(asset.ir, poses, clouds, their_frames, other, (),
                                    "palm" in other or asset.ir.name in DEXTEROUS, audit)
    peer_check = their_rows["open"]
    def signed(check):
        return check and ("palm_to_thumb_m" in check or check.get("signed"))

    measured = signed(own_open) and signed(peer_check) and opening is not None and their_open is not None
    if measured:
        reflected = _direction(opening * MIRROR)
        observed = _direction(their_open)
        evidence.update(expected_peer_open=reflected, observed_peer_open=observed)
        if reflected != observed:
            return row("failed", "Measured opening directions do not reflect across XZ", **evidence)
    if not audit:
        failures = [name for name, check in (("own", own_open), ("peer", peer_check)) if check and check["status"] == "failed"]
        if failures:
            return row("failed", "Opening measurement disagrees with the declaration: " + ", ".join(failures), **evidence)
        if not measured or own_open["status"] != "passed" or peer_check["status"] != "passed":
            return row("inconclusive", "Both sides need verified signed opening measurements", **evidence)

    def local(clouds, m):
        return (np.concatenate(list(clouds.values())) - m[:3, 3]) @ m[:3, :3]

    a = local(points, mount) * MIRROR
    b = local(collisions, their_mount)
    # A symmetric nearest-vertex distance is conservative when tessellations differ.
    distance = max(float(cKDTree(a).query(b)[0].max()), float(cKDTree(b).query(a)[0].max()))
    limit = max(HEIGHT, max(np.max(np.ptp(a, axis=0)), np.max(np.ptp(b, axis=0))) * .02)
    distances = dict(max_distance_m=round(distance, 8), tolerance_m=round(limit, 8))
    if audit and not measured and distance <= limit:
        return row("inconclusive", "The collision geometry reflects, but the opening landmarks are insufficient",
                   **distances, **evidence)
    return result(distance <= limit, "Home collision geometry reflects across XZ in the declared mount frames",
                  **distances, **evidence)


def _suggest(up, front=None):
    if up is None:
        return None
    z = _unit(up)
    f = front if front is not None else np.array([1., 0., 0.])
    x = _unit(f - np.dot(f, z) * z)
    if x is None:
        f = np.array([0., 1., 0.])
        x = _unit(f - np.dot(f, z) * z)
    if x is None:
        return None
    y = np.cross(z, x)
    return _vector(quaternion(np.stack((x, y, z))))


def inspect(asset, kind, declaration=None, *, peer=None, pad_hints=(), mirror_hint=None, infer_hand_links=False,
            package_id=None, metadata=None):
    """Measure an already loaded asset. Missing data is explicit, never an implicit pass."""
    if kind in NO_FRAME:
        return {"outcome": "not_applicable", "declared": declaration, "inferred": {}, "checks": {},
                "suggested_root_rotation_wxyz": None}
    declaration = declaration or {}
    metadata = metadata or {}
    dexterous = kind == "eef" and ("palm" in declaration or asset.ir.name in DEXTEROUS or
                                   (package_id or "").rsplit("/", 1)[-1] in DEXTEROUS)
    expected, declared = _declared(kind, declaration)
    ir = asset.intrinsic_ir
    checks = {"declaration": declared, "transforms": _orientation(ir, asset)}
    findings = {"declared": declaration or None, "expected": expected, "inferred": {}, "checks": checks}
    up = front = opening = None
    if checks["transforms"]["status"] == "passed":
        poses = _home(ir)
        frames = _frames(ir, asset, poses)
        for key, action in (
                ("camera", lambda: camera.calibration(asset, frames, metadata.get("camera"))),
                ("camera_mount", lambda: camera.accessory(frames, metadata["camera_mount"]))):
            if (key == "camera" and kind != "camera") or (key == "camera_mount" and key not in metadata):
                continue
            try:
                measured = action()
            except ValueError as exc:
                checks[key] = row("failed", str(exc))
            else:
                checks[key] = row("passed", "Declared camera frames and metadata are consistent", **measured)
        if declaration.keys() & {"mount_face", "mount_to"}:
            checks["mount_face"] = _mount_face(kind, frames, declaration)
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
            rows, up, opening = _eef(ir, poses, all_points, frames, declaration, pad_hints, dexterous, infer_hand_links)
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
                exact, curved = _floor_contacts(ir, poses, points)
                floor = float(exact[:, 2].min())
                checks["origin"] = result(abs(floor) <= HEIGHT and np.all(np.abs(center[:2]) <= .05 * (maximum - minimum)[:2]),
                                          "Collision bounds rest at z=0 ±1 mm and are XY-centred within 5% of full extents",
                                          bottom_z_m=round(floor, 8), center_xy_m=_vector(center[:2]))
                checks["up"], up = _stable(ir, poses, points, exact=exact, floor=floor, curved=curved)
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
        checks["mirror"] = _mirror(collision, frames.get("mount"), peer, declaration, checks.get("open"), opening, *(mirror_hint or (None, None)))
    observations = {"approach" if kind == "eef" else "up": up,
                    **({"open": opening} if kind == "eef" else {"front": front})}
    findings["inferred"] = {key: {"nearest_axis": _direction(vec), "vector": _vector(vec)}
                            for key, vec in observations.items() if vec is not None}
    # Vendor EEF frames are intentional; never recommend a correction for them.
    suggestion = None if kind == "eef" else _suggest(up, front=front)
    if kind in ROBOTS and front is None and declaration.get("front") != "none":
        suggestion = None
    statuses = {r["status"] for r in checks.values()}
    # Keep passes stable: a sub-tolerance orientation is not a recommendation to rotate.
    oriented = ("up", "front")
    if suggestion is not None and not any(checks.get(key, {}).get("status") == "failed" for key in oriented):
        suggestion = [1., 0., 0., 0.]
    findings["suggested_root_rotation_wxyz"] = suggestion
    priority = ("missing", "failed", "inconclusive") if kind == "eef" else ("failed", "deviation", "missing", "inconclusive")
    findings["outcome"] = next((s for s in priority if s in statuses), "passed")
    return findings
