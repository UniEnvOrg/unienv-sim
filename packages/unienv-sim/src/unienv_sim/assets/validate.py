"""Simulator-independent consistency checks for the asset IR."""

from collections import Counter, defaultdict
from math import isfinite, isnan
from pathlib import Path
from typing import Optional

import numpy as np

from .convert import Diagnostic
from .ir import AssetIR, Inertial, Mesh, SCALAR_JOINT_TYPES, find_scene_base


def validate_ir(ir: AssetIR, *, source: Optional[Path] = None) -> tuple[Diagnostic, ...]:
    """Return all IR defects without mutating the asset.

    Names are scoped by element kind (URDF and MJCF permit a joint and a link to
    share a name). Missing inertial means a massless link, not a zero-mass tensor.
    """
    if source is None and ir.provenance:
        source = Path(ir.provenance.source_path)
    base = source.parent if source is not None else Path.cwd()
    diagnostics: list[Diagnostic] = []

    def error(code, message, element, hint, item=None):
        diagnostics.append(Diagnostic.at("error", code, message, getattr(item, "source", None),
                                         file=str(source) if source is not None else None, element=element, hint=hint))

    def names(items, path):
        counts = Counter(x.name for x in items)
        for item in items:
            name, n = item.name, counts[item.name]
            if not name or n > 1:
                error("INVALID_NAME" if not name else "DUPLICATE_NAME", f"{n} elements named {name!r}",
                      f"{path}[{name!r}]", "Use distinct nonempty names in this namespace.", item)
        return counts.keys()

    links = names(ir.links, "link")
    joints = names(ir.joints, "joint")
    for kind, items in (("frame", ir.frames), ("actuator", (*ir.actuators, *ir.fixed_sum_drives, *ir.spatial_tendon_drives)),
                        ("loop", ir.loop_closures), ("tendon", ir.tendons)):
        names(items, kind)

    def ref(name, allowed, kind, element, item=None):
        if name not in allowed:
            error("UNKNOWN_REFERENCE", f"unknown {kind} {name!r}", element, f"Reference an existing {kind} name.", item)
            return False
        return True

    if ir.frozen_joints:
        fixed = {j.name for j in ir.joints if j.type == 'fixed'}
        for name, q in ir.frozen_joints.items():
            if name not in fixed or not isfinite(q):
                error("JOINT_FREEZE_INVALID", "a frozen coordinate must be finite and refer to a fixed joint",
                      f"frozen_joints[{name!r}]", "Use JointOverride(fixed=True) to bake a scalar joint.")
    children = defaultdict(list)
    parents = Counter()
    for j in ir.joints:
        element = f"joint[{j.name!r}]"
        parent_ok = ref(j.parent, links, "link", element, j)
        child_ok = ref(j.child, links, "link", element, j)
        if parent_ok and child_ok:
            children[j.parent].append(j.child)
            parents[j.child] += 1
        if not all(isfinite(a) for a in j.axis) or not any(j.axis):
            error("JOINT_AXIS_INVALID", "axis must be finite and nonzero", element, "Specify a direction vector.", j)
        if not isinstance(j.friction_hold, bool) or (j.friction_hold and j.type not in SCALAR_JOINT_TYPES):
            error("JOINT_FRICTION_HOLD_INVALID", "friction_hold requires a boolean on a scalar DoF", element,
                  "Set friction_hold only on revolute, continuous or prismatic joints.", j)
        if (not isfinite(j.stiffness) or j.stiffness < 0. or not isfinite(j.springref)
                or (j.stiffness or j.springref) and j.type not in SCALAR_JOINT_TYPES):
            error("JOINT_SPRING_INVALID", "joint springs need a scalar DoF, finite rest and finite nonnegative stiffness",
                  element, "Specify stiffness and springref in SI units on a revolute, continuous or prismatic joint.", j)
        if j.limits and (isnan(j.limits.lower) or isnan(j.limits.upper) or j.limits.lower > j.limits.upper):
            error("JOINT_LIMIT_INVERTED", "lower limit must not exceed upper limit", element, "Correct the joint range.", j)

    if ir.scene_base is not None:
        wrapper = find_scene_base(ir.root, ir.links, ir.joints)
        if wrapper is None or wrapper[0].name != ir.scene_base:
            error("SCENE_BASE_INVALID", f"{ir.scene_base!r} is not the unique scene placement joint",
                  "scene_base", "Use a free joint directly below an inertialess root; all other branches must be fixed.")

    roots = [name for name in links if not parents[name]]
    if roots != [ir.root]:
        error("TREE_ROOT_INVALID", f"expected one root {ir.root!r}, found {roots!r}", "links",
              "Connect all branches to exactly one root and declare it as AssetIR.root.")
    for name, n in parents.items():
        if n > 1:
            error("TREE_MULTIPLE_PARENTS", f"link {name!r} has {n} incoming joints", f"link[{name!r}]",
                  "Use one parent joint per link; express the other connections as loop closures.")
    seen = set()
    todo = [ir.root] if ir.root in links else []
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo.extend(children[name])
    if links - seen:
        error("TREE_DISCONNECTED", f"links unreachable from the root: {sorted(links - seen)!r}", "links",
              "Connect all links to the root; remove any cycles.")

    def file_exists(path, code, element, item=None):
        try:
            bound = getattr(ir, "_bundle_paths", {}).get(path)
            exists = (bound if bound is not None else base / path).is_file()
        except (OSError, ValueError):
            exists = False
        if not exists:
            error(code, f"file not found: {path!r}", element, "Fix the path relative to the asset or restore the file.", item)

    fixed_children = {j.child for j in ir.joints if j.type == 'fixed'}
    for link in ir.links:
        path = f"link[{link.name!r}]"
        if link.fixed_massless and (link.inertial is not None or link.name not in fixed_children):
            error('INERTIA_FIXED_MASSLESS', 'only a child of a fixed joint without an inertial may be explicitly massless',
                  path, 'Remove the marker or supply a fixed joint and omit the inertial.', link)
        if link.inertial is not None:
            i = link.inertial
            if not isfinite(i.mass) or i.mass <= 0:
                error("MASS_INVALID", f"mass must be finite and positive; got {i.mass!r} kg", path, "Set a positive mass or omit a massless inertial.", link)
            problem = _tensor_problem(i)
            if problem == "INERTIA_NOT_POSITIVE_DEFINITE":
                error(problem, f"inertia is not positive definite; tensor components {i.inertia!r}", path,
                      "Supply a physical inertia tensor about the center of mass.", link)
            elif problem:
                error(problem, f"largest principal moment exceeds the sum of the other two; tensor components {i.inertia!r}", path,
                      "Recompute inertia from the mass distribution in the link.", link)
        for slug, geoms in (("visual", link.visuals), ("collision", link.collisions)):
            names(geoms, f"{path}/{slug}")
            for geom in geoms:
                element = f"{path}/{slug}[{geom.name!r}]"
                if isinstance(geom.geometry, Mesh):
                    file_exists(geom.geometry.path, "MESH_NOT_FOUND", element, geom)
                if slug == "visual" and geom.material is not None:
                    m = geom.material
                    for texture in (m.base_color_texture, m.metallic_roughness_texture, m.normal_texture,
                                    m.occlusion_texture, m.emissive_texture, m.metallic_texture,
                                    m.roughness_texture, m.opacity_texture):
                        if texture is not None:
                            file_exists(texture, "TEXTURE_NOT_FOUND", element, m if m.source else geom)
                if slug == "collision":
                    for group in geom.groups:
                        ref(group, ir.collision_filter.groups, "collision group", element, geom)
    if ir.deformable_rest is not None:
        file_exists(ir.deformable_rest, "MESH_NOT_FOUND", "deformable_rest")

    for frame in ir.frames:
        ref(frame.link, links, "link", f"frame[{frame.name!r}]", frame)
    for actuator in ir.actuators:
        ref(actuator.joint, joints, "joint", f"actuator[{actuator.name!r}]", actuator)
    def equality_parameters(constraint, element):
        p = constraint.solver_parameters
        if p is not None and (len(p.solref) != 2 or len(p.solimp) != 5 or
                              not all(isfinite(v) for v in (*p.solref, *p.solimp))):
            error("INVALID_EQUALITY_TUNING", "expected finite solref (2 values) and solimp (5 values)",
                  element, "Use the native MJCF equality reference and impedance convention.", constraint)

    for coupling in ir.couplings:
        element = f"coupling[{coupling.follower!r}]"
        equality_parameters(coupling, element)
        ref(coupling.follower, joints, "joint", element, coupling)
        if coupling.leader is not None:
            ref(coupling.leader, joints, "joint", element, coupling)
    for loop in ir.loop_closures:
        equality_parameters(loop, f"loop[{loop.name!r}]")
        for name in (loop.link_a, loop.link_b):
            ref(name, links, "link", f"loop[{loop.name!r}]", loop)
    for tendon in ir.tendons:
        for joint, _ in tendon.joints:
            ref(joint, joints, "joint", f"tendon[{tendon.name!r}]", tendon)
    fixed_tendons = {t.name:t for t in ir.tendons}
    scalar_joints = {j.name for j in ir.joints if j.type in SCALAR_JOINT_TYPES}
    for drive in ir.fixed_sum_drives:
        element = f'actuator[{drive.name!r}]'
        for name, _ in drive.terms:
            ref(name, scalar_joints, 'scalar joint', element, drive)
        if ref(drive.tendon, fixed_tendons, 'fixed tendon', element, drive):
            if dict(drive.terms) != fixed_tendons[drive.tendon].joint_terms():
                error('FIXED_SUM_TERMS', 'drive terms must match its fixed tendon', element,
                      'Author exactly the same named joints and coefficients.', drive)
    sites = {f.name for f in ir.frames}
    for drive in ir.spatial_tendon_drives:
        element = f'actuator[{drive.name!r}]'
        for wrap in drive.route:
            if wrap.kind == 'site':
                ref(wrap.name, sites, 'site', element, drive)
            if wrap.side_site is not None:
                ref(wrap.side_site, sites, 'side site', element, drive)
    filt = ir.collision_filter
    for group, members in filt.groups.items():
        for name in members:
            ref(name, links, "link", f"collision_filter/groups[{group!r}]")
    for a, b in filt.exclude_pairs:
        for name in (a, b):
            ref(name, links, "link", "collision_filter/exclude_pairs")
    for a, b in filt.group_exclusions:
        for name in (a, b):
            ref(name, filt.groups, "collision group", "collision_filter/group_exclusions")
    return tuple(diagnostics)


def _tensor_problem(i: Inertial) -> Optional[str]:
    xx, yy, zz, xy, xz, yz = i.inertia
    tensor = np.array([[xx, xy, xz], [xy, yy, yz], [xz, yz, zz]], dtype=float)
    scale = np.abs(tensor).max()
    try:
        moments = np.linalg.eigvalsh(tensor / scale) if isfinite(scale) and scale > 0 else None
    except np.linalg.LinAlgError:
        moments = None
    if moments is None or moments[0] <= 0:
        return "INERTIA_NOT_POSITIVE_DEFINITE"
    if moments[2] > moments[0] + moments[1] + 1e-10 * moments[2]:
        return "INERTIA_TRIANGLE_VIOLATION"
    return None
