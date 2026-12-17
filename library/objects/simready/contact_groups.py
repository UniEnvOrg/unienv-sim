"""Offline SimReady intake: recover a source rejected by the C4 proximity weld.

Plan once in source coordinates. Apply each component to a fresh wrapper
before fixed-body contraction. Only visible triangle surfaces establish
contact; no physics guides, inferred hulls or bbox bridges.
"""
from collections import deque
from dataclasses import dataclass
from itertools import combinations
import re

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics

from library.objects.simready.assembly_recovery import _groups, _main, _weld_pair


@dataclass(frozen=True)
class Component:
    package_id: str
    removed: tuple[Sdf.Path, ...]
    welds: tuple[tuple[Sdf.Path, Sdf.Path], ...]
    offset: tuple[float, float, float] | None
    notes: tuple[str, ...]

    def apply(self, stage):
        """Mask non-members and return temporary joint paths for contraction."""
        for path in self.removed:
            stage.GetPrimAtPath(path).SetActive(False)
        if self.offset is not None:
            reorigin(stage, self.offset)
        cache = UsdGeom.XformCache()
        return tuple(_weld_pair(stage, cache, stage.GetPrimAtPath(a), stage.GetPrimAtPath(b))
                     for a, b in self.welds)


def reorigin(stage, offset):
    """Translate the entire surviving tree, never the vertices or COM alone."""
    root = UsdGeom.Xformable(stage.GetDefaultPrim())
    if not root or any(UsdGeom.Xformable(p).GetResetXformStack() for p in stage.Traverse()
                       if p != root.GetPrim() and p.IsA(UsdGeom.Xformable)):
        raise ValueError("Cannot re-origin a split tree with independent transforms")
    ops = root.GetOrderedXformOps()
    shift = root.AddTranslateOp(opSuffix="splitOrigin")
    shift.Set(-Gf.Vec3d(*offset))
    root.SetXformOpOrder([shift, *ops], root.GetResetXformStack())


def _triangles(prim, cache):
    mesh = UsdGeom.Mesh(prim)
    transform = np.asarray(cache.GetLocalToWorldTransform(prim))
    points = np.asarray(mesh.GetPointsAttr().Get()) @ transform[:3, :3] + transform[3, :3]
    if not np.isfinite(points).all():
        raise ValueError(f"Non-finite mesh: {prim.GetPath()}")
    # Hydra's fan, in authored order. Exclude authored holes and degenerate triangles.
    counts = np.asarray(mesh.GetFaceVertexCountsAttr().Get())
    indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get())
    start = counts.cumsum() - counts
    visible = ~np.isin(np.arange(len(counts)), mesh.GetHoleIndicesAttr().Get())
    for j in range(2, max(counts, default=0)):
        s = start[visible & (counts > j)]
        t = points[indices[np.column_stack((s, s + j - 1, s + j))]]
        normals = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        yield t[np.any(normals, axis=1)]


def _surfaces(prims, owner):
    cache = UsdGeom.XformCache()
    parts = {root: [] for root in owner.values()}
    for prim in prims:
        if not prim.IsA(UsdGeom.Gprim):
            continue
        image = UsdGeom.Imageable(prim)
        if image.ComputeVisibility() == 'invisible' or image.ComputePurpose() not in ('default', 'render'):
            continue
        root = next((owner[p] for p in reversed(prim.GetPath().GetPrefixes()) if p in owner), None)
        if root is None or not prim.IsA(UsdGeom.Mesh):
            raise ValueError(f"Expected a visual mesh under a rigid body: {prim.GetPath()}")
        parts[root].extend(_triangles(prim, cache))
    if not all(any(map(len, group)) for group in parts.values()):
        raise ValueError("Missing visible surface in a loose group")
    return {p: np.concatenate(group) for p, group in parts.items()}


def _bounds(t):
    return np.array([t.min(axis=(0, 1)), t.max(axis=(0, 1))])


def _gap(a, b):
    return np.linalg.norm(np.maximum(0, np.maximum(a[0] - b[1], b[0] - a[1])))


def _distance(a, b, best=np.inf):
    """Branch and bound on box clearance, then measure triangle pairs.

    Return the smaller of the true distance and the incumbent best. This
    avoids materializing the product of two potentially large meshes.
    """
    from igl import simplex_simplex_squared_distance  # offline libigl binding

    if len(b) > len(a):
        a, b = b, a
    if len(a) > 16:
        centres = a.mean(axis=1)
        axis = np.ptp(centres, axis=0).argmax()
        mid = len(a) // 2
        order = np.argpartition(centres[:, axis], mid)
        bounds = _bounds(b)
        halves = (a[order[:mid]], a[order[mid:]])
        for half in sorted(halves, key=lambda t: _gap(_bounds(t), bounds)):
            if _gap(_bounds(half), bounds) < best:
                best = _distance(half, b, best)
        return best
    low = a.min(axis=1)[:, None] - b.max(axis=1)
    high = b.min(axis=1) - a.max(axis=1)[:, None]
    gaps = np.linalg.norm(np.maximum(0, np.maximum(low, high)), axis=2)
    for index in gaps.argsort(axis=None):
        i, j = divmod(index, len(b))
        if gaps[i, j] >= best:
            break
        squared = simplex_simplex_squared_distance(a[i], b[j])[0]
        if not np.isfinite(squared) or squared < 0:
            raise ValueError("Invalid triangle-pair distance")
        best = min(best, np.sqrt(squared))
    return best


def _touching(a, b):
    return _distance(a, b, np.nextafter(.002, np.inf)) <= .002


def _sibling_id(original, name, used):
    stem = re.sub(r'_obj_\d+$', '', name)
    stem = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', stem)
    stem = re.sub(r'[^a-z0-9]+', '_', stem.lower()).strip('_')
    if not stem:
        raise ValueError("Empty split body name")
    prefix = candidate = f'{original}_{stem}'
    n = 1
    while candidate in used:
        n += 1
        candidate = f'{prefix}_{n}'
    return candidate


def _components(main, groups, edges):
    unseen = set(groups)
    while unseen:
        root = main if main in unseen else _main({p: groups[p] for p in unseen})
        unseen.remove(root)
        welds = []
        queue = deque([root])
        while queue:
            parent = queue.popleft()
            for child in sorted(unseen & edges[parent]):
                welds.append((parent, child))
                unseen.remove(child)
                queue.append(child)
        yield {root, *(child for _, child in welds)}, tuple(welds)


def contact_packages(stage, original, source):
    """Plan a failed C4 assembly only; the established C4 weld stays separate."""
    if not source or any(p in ('', '.', '..') for p in str(source).split('/')) or ':' in str(source) or '\\' in str(source):
        raise ValueError('Expected a root-relative source path')
    if UsdGeom.GetStageMetersPerUnit(stage) != 1 or UsdGeom.GetStageUpAxis(stage) != 'Z':
        raise ValueError('Expected a Z-up metre source')
    prims = list(stage.Traverse(Usd.TraverseInstanceProxies()))
    bodies = {p.GetPath(): p for p in prims if p.HasAPI(UsdPhysics.RigidBodyAPI)}
    joints = [UsdPhysics.Joint(p) for p in prims if p.IsA(UsdPhysics.Joint)
              and UsdPhysics.Joint(p).GetJointEnabledAttr().Get()]
    for joint in joints:
        if not joint.GetBody0Rel().GetForwardedTargets() or not joint.GetBody1Rel().GetForwardedTargets():
            raise ValueError(f'Cannot split a world-anchored joint: {joint.GetPath()}')
    groups = _groups(stage, bodies, joints)
    if len(groups) < 2:
        raise ValueError('Expected disconnected rigid bodies')
    owner = {p.GetPath(): root for root, group in groups.items() for p in group}
    if any(owner.get(parent, root) != root for path, root in owner.items() for parent in path.GetPrefixes()):
        raise ValueError('Cannot mask a nested loose group independently')
    main = _main(groups)
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), UsdGeom.Imageable.GetOrderedPurposeTokens())
    boxes = {}
    for path, group in groups.items():
        box = Gf.Range3d()
        for body in group:
            box.UnionWith(cache.ComputeWorldBound(body).ComputeAlignedRange())
        if box.IsEmpty():
            raise ValueError(f'Empty group bounds: {path}')
        boxes[path] = np.array([box.GetMin(), box.GetMax()])
    diag = np.linalg.norm(np.ptp(np.vstack(list(boxes.values())), axis=0))
    if all(_gap(boxes[main], box) <= .1 * diag for box in boxes.values()):
        raise ValueError('Not a loose-gap hold; use the existing weld rule')
    meshes = _surfaces(prims, owner)
    edges = {root: set() for root in groups}
    for a, b in combinations(sorted(groups), 2):
        if _touching(meshes[a], meshes[b]):
            edges[a].add(b)
            edges[b].add(a)
    plans = {}
    for members, welds in _components(main, groups, edges):
        inside = {p: [bodies[p]] for p in bodies if owner[p] in members}
        package = original
        if main not in members:
            package = _sibling_id(original, _main(inside).name, plans)
        plans[package] = members, welds, set(bodies) - inside.keys()
    distances = {}
    result = []
    for package, (members, welds, removed) in plans.items():
        notes = [f'{b.name} to {a.name}: contact-chain weld at authored pose (within 2 mm)'
                 for a, b in welds]
        for joint in joints:
            target, = joint.GetBody0Rel().GetForwardedTargets()
            if any(target.HasPrefix(p) for p in removed):
                removed.add(joint.GetPath())
        offset = None
        if len(plans) > 1:
            candidates = [(_gap(_bounds(meshes[a]), _bounds(meshes[b])), *sorted((a, b)))
                          for a in members for b in groups if b not in members]
            gap = np.inf
            for bound, a, b in sorted(candidates):
                if bound >= gap:
                    break
                if (a, b) not in distances:
                    distances[a, b] = _distance(meshes[a], meshes[b])
                gap = min(gap, distances[a, b])
            notes.append(f'Split from {source} ({original}): source authors {len(bodies)} separate rigid bodies '
                         f'with no joint between groups and a {1000*gap:.3f} mm air gap (nearest visual surfaces); '
                         'published as separate packages.')
            if package == original:
                notes.append('Split siblings: ' + ', '.join(list(plans)[1:]))
            else:
                lo, hi = _bounds(np.concatenate([meshes[p] for p in members]))
                offset = (float((lo[0]+hi[0])/2), float((lo[1]+hi[1])/2), float(lo[2]))
                notes.append(f'Re-origined to bottom-centre; source offset {offset} m')
        masks = tuple(sorted(q for q in removed if not any(p in removed for p in q.GetPrefixes()[:-1])))
        result.append(Component(package, masks, welds, offset, tuple(notes)))
    return result
