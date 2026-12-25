"""Compute the minimum library version bump for two locally materialized assets."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields, is_dataclass, replace
from math import isclose, isfinite
from numbers import Real
from pathlib import Path
from struct import pack
from types import SimpleNamespace
from typing import Literal

from unienv_sim.assets import Asset, AssetError, AssetIR, Box, Mesh, Plane
from unienv_sim.assets._consistency import compare_cached
from unienv_sim.assets._kinematics import matrix
from unienv_sim.assets._rename import rename_ir
from unienv_sim.assets._resources import references, replace_ir, resource_files, resolve
from unienv_sim.assets.asset import _read
from unienv_sim.assets.composition import eligible_pairs
from unienv_sim.assets.ir import TriangleMesh, file_hash
from unienv_sim.assets.overrides import apply_overrides
from unienv_sim.assets.source_selection import comparison_source
from unienv_sim.errors import UnienvSimError
from unienv_sim.scene.alternatives import Alternatives

from .ref import Version


Bump = Literal["none", "revision", "minor", "major"]
_RANK = {"none": 0, "revision": 1, "minor": 2, "major": 3}
_PHYSICS_BACKENDS = {
    "mujoco": "unienv-sim-mujoco", "mjwarp": "unienv-sim-mjwarp", "mjx": "unienv-sim-mjx",
    "genesis": "unienv-sim-genesis",
    "isaaclab-newton": "unienv-sim-isaaclab", "ovphysx": "unienv-sim-isaaclab",
}


def release_bump(required: Bump, current: Version) -> Bump:
    """Translate a compatibility finding into a release bump for this version line.

    Before 1.0, a breaking change starts a new minor line, and a smaller
    change increments the patch (``revision``). This never promotes 0.x to 1.0.
    """
    if current.major == 0:
        return {"major": "minor", "minor": "revision"}.get(required, required)
    return required


class MissingBackendSpec(UnienvSimError):
    """A backend source selection cannot be certified without its adapter declaration."""


def _require_backend_specs(*assets):
    missing = {name: package for name, package in _PHYSICS_BACKENDS.items()
               if any(name not in asset._backends or asset._backends[name].physics is None for asset in assets)}
    if missing:
        need = ", ".join(f"{name} ({package})" for name, package in missing.items())
        raise MissingBackendSpec(f"Version comparison needs physics specs for {need}. Install unienv-sim-assets[publish].")


@dataclass(frozen=True)
class BumpTolerances:
    """SI distance/size bounds and relative volume/dynamics bounds; tighten only."""

    distance_m: float = .01
    distance_relative: float = .02
    volume_relative: float = .05
    dynamics_relative: float = .05

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if isinstance(value, bool) or not isinstance(value, Real) or not 0 <= value <= field.default:
                raise ValueError(f"{field.name} must be between 0 and {field.default}; tolerances can only tighten")


@dataclass(frozen=True)
class BumpFinding:
    """Evidence for one comparison, with option and old/new source tags."""

    required: Bump
    source_key: str
    option: str | int | None
    detail: str
    consumer: str | None = None
    previous_key: str | None = None
    previous_option: str | int | None = None


@dataclass(frozen=True)
class BumpReport:
    """Highest required rung and the findings that led to it."""

    required: Bump
    findings: tuple[BumpFinding, ...]
    # Count paired inline meshes omitted from content checks, per comparison.
    identical_meshes_skipped: int = 0


def _scalar_changes(a, b, fraction, path):
    """Walk portable dynamics records; treat None and zero as different."""
    if a == b:
        return
    if isinstance(a, Real) and isinstance(b, Real) and not isinstance(a, bool) and not isinstance(b, bool):
        delta, bound = abs(b - a), fraction * abs(a)
        within = (isfinite(a) and isfinite(b) and a != 0 and
                  (delta <= bound or isclose(delta, bound, rel_tol=1e-12)))
        yield ("revision" if within else "minor"), f"{path}: {a!r} → {b!r}"
    elif type(a) is type(b) and is_dataclass(a):
        for field in fields(a):
            if field.compare and field.name != "source":
                yield from _scalar_changes(getattr(a, field.name), getattr(b, field.name), fraction, f"{path}.{field.name}")
    elif isinstance(a, Mapping) and isinstance(b, Mapping):
        for key in sorted(a.keys() | b.keys()):
            yield from _scalar_changes(a.get(key), b.get(key), fraction, f"{path}.{key}")
    elif isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b):
        for i, (left, right) in enumerate(zip(a, b)):
            yield from _scalar_changes(left, right, fraction, f"{path}[{i}]")
    else:
        yield "minor", f"{path}: {a!r} → {b!r}"


def _kinematic_changes(a, b):
    import numpy as np

    yield from compare_cached(a, b, physics=False)
    for field in ("links", "joints"):
        if tuple(v.name for v in getattr(a, field)) != tuple(v.name for v in getattr(b, field)):
            yield f"ordered {field} changed"
    for j, k in zip(a.joints, b.joints):
        if j.name == k.name and (j.type != k.type or not np.allclose(j.axis, k.axis, rtol=1e-5, atol=1e-7)):
            yield f"{j.name}: joint type or axis changed"
    # Public frames and constraints also define the asset's kinematics.
    for field in ("frames", "couplings", "loop_closures"):
        order = (lambda x: x.follower) if field == "couplings" else (lambda x: x.name)
        def structural(ir):
            return sorted((replace(x, solver_parameters=None) if field != "frames" else x
                           for x in getattr(ir, field)), key=order)

        if structural(a) != structural(b):
            yield f"{field} changed"


def _dynamics_changes(a, b, tolerance):
    keys = ("damping", "friction", "armature", "default_position", "actuator_gravity_compensation", "stiffness", "springref")
    for before, after in zip(a.links, b.links):
        yield from _scalar_changes(before.inertial, after.inertial, tolerance, f"{before.name}.inertial")
        yield from _scalar_changes(before.gravity_compensation, after.gravity_compensation, tolerance,
                                   f"{before.name}.gravity_compensation")
        geoms = {g.name: g for g in after.collisions}
        for g in before.collisions:
            if g.name in geoms:
                h = geoms[g.name]
                yield from _scalar_changes(g.contact, h.contact, tolerance, f"{before.name}/{g.name}.contact")
    for j, k in zip(a.joints, b.joints):
        for key in keys:
            yield from _scalar_changes(getattr(j, key), getattr(k, key), tolerance, f"{j.name}.{key}")
        for key in ("effort", "velocity", "planning_velocity", "effort_range"):
            yield from _scalar_changes(getattr(j.limits, key, None), getattr(k.limits, key, None),
                                       tolerance, f"{j.name}.limits.{key}")
    for field in ("actuators", "tendons", "keyframes", "default_keyframe"):
        yield from _scalar_changes(getattr(a, field), getattr(b, field), tolerance, field)
    for field, identity in (("couplings", "follower"), ("loop_closures", "name")):
        old = {getattr(c, identity): c.solver_parameters for c in getattr(a, field)}
        new = {getattr(c, identity): c.solver_parameters for c in getattr(b, field)}
        for name in sorted(old.keys() & new.keys()):
            yield from _scalar_changes(old[name], new[name], tolerance, f"{field}.{name}.solver_parameters")
    if eligible_pairs(a) != eligible_pairs(b):
        yield "minor", "collision eligibility changed"


def _geometry_equal(a, b, g, h):
    if g.origin != h.origin or getattr(g, "mesh_approximation", None) != getattr(h, "mesh_approximation", None):
        return False
    x, y = g.geometry, h.geometry
    # Normals and UVs affect appearance, not the shape.
    if isinstance(x, TriangleMesh) and isinstance(y, TriangleMesh):
        return x.vertices == y.vertices and x.faces == y.faces
    if not (isinstance(x, Mesh) and isinstance(y, Mesh)):
        return x == y
    if replace(x, path=y.path) != y:
        return False

    return _resource_bytes(a, x.path) == _resource_bytes(b, y.path)


def _resource_bytes(ir, ref):
    return _file_bytes(resolve(ir, ref))


def _file_bytes(root):
    from os.path import relpath

    return {"" if path == root else relpath(path, root.parent): file_hash(file)
            for path, file in resource_files(root).items()}


def _mesh(ir, geom):
    from unienv_sim.assets.exporters._mesh import collision_mesh

    out = SimpleNamespace(ir=ir, fail=lambda code, message, **_: ValueError(f"{code}: {message}"))
    return collision_mesh(out, geom.geometry).apply_transform(matrix(geom.origin))


def _solid(ir, geom):
    import numpy as np

    # A tessellated curved primitive is not its exact surface or volume.
    if not isinstance(geom.geometry, (Box, Mesh, TriangleMesh)):
        raise ValueError("no certified polyhedral solid for this geometry")
    approximation = getattr(geom, "mesh_approximation", None)
    if approximation not in (None, "mesh", "convex_hull"):
        raise ValueError(f"cannot determine the effective {approximation} solid")
    mesh = _mesh(ir, geom)
    if approximation == "convex_hull":
        mesh = mesh.convex_hull
    # Rejoin exactly coincident render vertices, without rounding away gaps.
    vertices, remap = np.unique(mesh.vertices, axis=0, return_inverse=True)
    mesh.faces = remap[mesh.faces]
    mesh.vertices = vertices
    mesh.fix_normals()
    if not mesh.is_volume or not isfinite(mesh.volume):
        raise ValueError("mesh is not a watertight solid")
    return mesh


def _union(ir, geoms):
    parts = [_solid(ir, g) for g in geoms]
    if len(parts) == 1:
        return parts[0]

    from manifold3d import Manifold, Mesh64, OpType
    from trimesh import Trimesh

    # Keep input precision: trimesh's Manifold wrapper casts vertices to float32.
    solids = [Manifold(Mesh64(p.vertices, p.faces.astype("uint64"))) for p in parts]
    if any(s.is_empty() for s in solids):
        raise ValueError("Manifold rejected a component solid")
    result = Manifold.batch_boolean(solids, OpType.Add).to_mesh64()
    mesh = Trimesh(vertices=result.vert_properties, faces=result.tri_verts, process=False)
    if not mesh.is_volume or not isfinite(mesh.volume):
        raise ValueError("union is not a watertight solid")
    return mesh


def _surface_distance(a, b, bound):
    """Certify an upper bound on both directed distances or explain the refusal."""
    import numpy as np
    from trimesh.proximity import closest_point

    if np.array_equal(a.vertices, b.vertices) and np.array_equal(a.faces, b.faces):
        return 0.

    def directed(source, target):
        # Distance to a surface is 1-Lipschitz: throughout each triangle it
        # is at most d(center) plus the farthest vertex radius. Subdivide
        # only triangles whose upper bound still exceeds tolerance.
        pending = source.triangles
        upper, queries = 0., 0
        for _ in range(9):
            queries += len(pending)
            if queries > 250_000:
                break
            refine = []
            for start in range(0, len(pending), 128):
                tri = pending[start:start + 128]
                center = tri.mean(axis=1)
                distance = closest_point(target, center)[1]
                if not np.isfinite(distance).all():
                    raise ValueError("nonfinite surface distance")
                if distance.max() - pad > bound:
                    raise ValueError(f"Hausdorff sample {distance.max():.6g} m exceeds {bound:.6g} m")
                limits = distance + np.linalg.norm(tri - center[:, None], axis=-1).max(axis=1) + pad
                near = limits <= bound
                upper = max(upper, float(limits[near].max(initial=0.)))
                if not near.all():
                    refine.append(tri[~near])
            if not refine:
                return upper
            x, y, z = np.concatenate(refine).transpose(1, 0, 2)
            xy, yz, zx = (x + y) / 2, (y + z) / 2, (z + x) / 2
            pending = np.stack((x, xy, zx, xy, y, yz, zx, yz, z, xy, yz, zx), axis=1).reshape(-1, 3, 3)
        raise ValueError(f"Hausdorff upper bound ≤ {bound:.6g} m not established")

    pad = 32 * np.finfo(float).eps * max(bound, np.abs(a.vertices).max(), np.abs(b.vertices).max())
    return max(directed(a, b), directed(b, a))


def _shapes(a, b, old, new, tolerance, *, merge, bound):
    names = f"{[g.name for g in old]} → {[g.name for g in new]}"
    if not old or not new:
        return False, f"{names}: empty versus nonempty geometry"
    try:
        u, v = (_union(a, old), _union(b, new)) if merge else (_solid(a, old[0]), _solid(b, new[0]))
        volume = abs(v.volume - u.volume) / u.volume
        if volume > tolerance.volume_relative and not isclose(volume, tolerance.volume_relative, rel_tol=1e-12):
            return False, f"{names}: relative volume change {volume:.6g} > {tolerance.volume_relative:.6g}"
        distance = _surface_distance(u, v, bound)
        return True, (f"{names}: Hausdorff upper bound {distance:.6g} m (limit {bound:.6g} m), "
                      f"relative volume change {volume:.6g}")
    except (OSError, ValueError, ImportError, RuntimeError) as exc:
        return False, f"{'union unverified' if merge else 'shape unverified'} for {names}: {exc}"


def _link_size(ir, geoms):
    import numpy as np

    bounds = [_mesh(ir, g).bounds for g in geoms if not isinstance(g.geometry, Plane)]
    if not bounds:
        return 0.
    lows, highs = np.asarray(bounds).transpose(1, 0, 2)
    return float(np.max(highs.max(axis=0) - lows.min(axis=0)))


def _geometry_changes(a, b, tolerance, *, physics):
    left, right = ({link.name: link for link in ir.links} for ir in (a, b))
    for name in sorted(left.keys() | right.keys()):
        before, after = left.get(name), right.get(name)
        if before is None or after is None:
            if (before or after).visuals:
                yield "minor", f"{name}: visual link added or removed"
            continue  # Physics link identity is covered by the kinematics check.
        geoms = (*before.collisions, *before.visuals) if physics else before.visuals
        bound = None

        def compare(old, new, *, merge):
            nonlocal bound
            if bound is None:
                try:
                    bound = max(tolerance.distance_m, tolerance.distance_relative * _link_size(a, geoms))
                except (OSError, ValueError, ImportError):
                    bound = tolerance.distance_m  # No evidence to widen the absolute bound.
            return _shapes(a, b, old, new, tolerance, merge=merge, bound=bound)

        for field in (("collisions", "visuals") if physics else ("visuals",)):
            old, new = getattr(before, field), getattr(after, field)
            structure = tuple(g.name for g in old) != tuple(g.name for g in new)
            if structure and field == "visuals":
                yield "minor", f"{name}: ordered visual elements changed"
                continue
            element_changes = []
            if not structure:
                for g, h in zip(old, new):
                    try:
                        same = _geometry_equal(a, b, g, h)
                    except (OSError, ValueError):
                        same = False
                    if same:
                        if field == "visuals" and g.material != h.material:
                            element_changes.append(("revision", f"{name}/{g.name}: material changed"))
                        continue
                    near, detail = compare((g,), (h,), merge=False)
                    element_changes.append(("revision" if near else "minor", f"{name}/{g.name}: {detail}"))
            if field == "collisions" and (structure or any(rung == "minor" for rung, _ in element_changes)):
                near, detail = compare(old, new, merge=True)
                cause = "ordered collision elements changed" if structure else "per-element collision tolerance not met or unverified"
                yield ("minor" if near else "major"), f"{name}: {cause}; {detail}"
            else:
                yield from element_changes


def _same_stream(x, y):
    """Compare inline arrays in place, preserving type, nesting and signed zero."""
    if type(x) is not type(y):
        return False
    if type(x) is tuple:
        return len(x) == len(y) and all(map(_same_stream, x, y))
    if type(x) is float:
        return isfinite(x) and pack("d", x) == pack("d", y)
    return type(x) is int and x == y


def _hash_views(a, b):
    """Cancel identical inline payloads at corresponding positions for paired hashes only.

    Avoid expanding millions of identical coordinates into canonical JSON. Keep
    all references and materials, and use the full IR for actual shape checks.
    """
    # Render hashes discard links without visuals. Only cancel payloads at
    # positions that will still correspond after that projection.
    if tuple(bool(link.visuals) for link in a.links) != tuple(bool(link.visuals) for link in b.links):
        return (a, b), 0
    common = set()
    for i, (old, new) in enumerate(zip(a.links, b.links)):
        for kind in ("visuals", "collisions"):
            for j, (g, h) in enumerate(zip(getattr(old, kind), getattr(new, kind))):
                x, y = g.geometry, h.geometry
                if (type(x) is type(y) is TriangleMesh and g.origin == h.origin and
                        getattr(g, "mesh_approximation", None) == getattr(h, "mesh_approximation", None) and
                        all(_same_stream(getattr(x, f.name), getattr(y, f.name)) for f in fields(x))):
                    common.add((i, kind, j))

    def compact(ir):
        if not common:
            return ir
        links = []
        for i, link in enumerate(ir.links):
            changes = {}
            for kind in ("visuals", "collisions"):
                changes[kind] = tuple(replace(g, geometry=TriangleMesh((), ())) if (i, kind, j) in common else g
                                      for j, g in enumerate(getattr(link, kind)))
            links.append(replace(link, **changes))
        return replace_ir(ir, links=tuple(links))

    return (compact(a), compact(b)), len(common)


def _content(ir, *, physics):
    if not physics:
        # Render-only sources may move joints or change mass without a physics
        # bump. Preserve the link-local visual geometry and texture closure.
        ir = replace_ir(ir, name="visual", root="", joints=(), actuators=(), frames=(), couplings=(),
                        loop_closures=(), tendons=(), keyframes={}, default_keyframe=None, deformable_rest=None,
                        links=tuple(replace(link, inertial=None, collisions=()) for link in ir.links if link.visuals),
                        collision_filter=type(ir.collision_filter)())
    # The IR hash ignores parser metadata. Also inspect side files of all
    # referenced geometry (e.g. buffers beside a glTF).
    return ir.content_hash(), tuple(_resource_bytes(ir, ref) for ref in sorted(references(ir)))


@dataclass(frozen=True)
class _Source:
    ir: AssetIR
    key: str | None = None
    option: str | int | None = None
    paths: tuple[tuple[tuple[str, ...], Path], ...] = ()

    def native_bytes(self):
        return {part: _file_bytes(path) for part, path in self.paths}


def _changes(old, new, tolerance, views, *, physics):
    a, b = old.ir, new.ir
    same = _content(views[0], physics=physics) == _content(views[1], physics=physics)
    if same:
        if old.native_bytes() != new.native_bytes():
            yield "revision", "native-only change, not compared"
        return
    if physics and (kinematics := tuple(_kinematic_changes(a, b))):
        yield from (("major", change) for change in kinematics)
        return
    changes = list(_geometry_changes(a, b, tolerance, physics=physics))
    if physics:
        changes.extend(_dynamics_changes(a, b, tolerance.dynamics_relative))
    yield from changes or (("revision", "asset content changed within the compatibility bounds"),)


def _options(asset, key):
    value = asset.sources[key]
    if isinstance(value, Alternatives):
        return {(o.name if o.name is not None else o.priority): o.value for o in value.options}
    return {None: value}


def _canonical(asset):
    value = asset.sources.get(asset._canonical)
    paths = (((), asset._canonical_path),) if asset._canonical_path is not None else ()
    if not isinstance(value, Alternatives):
        return _Source(asset.ir, asset._canonical, paths=paths)
    index = value.index(asset._canonical_option) if asset._canonical_option is not None else value.ranked()[0]
    option = value.options[index]
    return _Source(asset.ir, asset._canonical, option.name if option.name is not None else option.priority, paths)


def _effective(asset, handle, canonical):
    if handle.source_key is None and asset.composition is None:
        return canonical
    handle.prepare()
    report = handle.provenance
    option = report.selection.option if report is not None and handle.ranked else None
    tag = (option.name if option.name is not None else option.priority) if option else None
    if (composition := handle.composition) is not None and composition.realization == "supplied":
        # selected_part_ir() can describe the graft even when the adapter
        # consumes a separately authored, composed file instead.
        if report is None or report.selection.value is None:
            raise ValueError("supplied composition has no selected input path")
        return _literal(asset, handle.source_key, tag, report.selection.value,
                        expected=composition.ir, render_only=handle.role == "render")
    return _Source(handle.selected_part_ir(), handle.source_key, tag, tuple(_input_paths(handle)))


def _input_paths(handle, part=()):
    report = handle.provenance
    # A converted ranked selection records the original input in its report.
    path = report.selection.value if report is not None and handle.ranked else handle.input_path
    if path is not None:
        yield part, path  # A supplied composite consumes this file instead of its parts.
    elif handle.composition is not None:
        for name, child in sorted(handle.composition.parts.items()):
            yield from _input_paths(child, (*part, name))


def _literal(asset, key, option, path, *, expected=None, render_only=False):
    path = Path(path).resolve()
    ir = _read(path, cached=True, mesh=asset.mesh_options).ir
    joints, bodies = asset._joint_map.get(key, {}), asset._body_map.get(key, {})
    if expected is not None:
        ir, joints = comparison_source(expected, ir, joints, bodies, render_only=render_only)
    ir = rename_ir(ir, joints, bodies)
    return _Source(apply_overrides(ir, asset.overrides)[0], key, option, (((), path),))


def _same_except_inertials(a, b):
    def stripped(ir):
        links = tuple(replace(link, inertial=None) for link in ir.links)
        return replace_ir(ir, links=links).content_hash()

    try:
        return stripped(a) == stripped(b)
    except (OSError, ValueError):
        # Leave unavailable sources to the normal per-consumer diagnostics.
        return False


def required_bump(old: Asset, new: Asset, *, tolerances: BumpTolerances = BumpTolerances()) -> BumpReport:
    """Compare canonical IR, effective physics variants, and shared literal source options.

    Expects already materialized assets; performs no network access and opens
    no simulator worlds. A source or solid union that cannot be verified is
    named in a major finding, not treated as evidence of compatibility. Use
    ``release_bump`` to apply the version line's release-numbering policy.
    """
    findings, seen = [], set()
    canonical_views, skipped = None, 0
    a, b = _canonical(old), _canonical(new)

    def compare(before, after, *, consumer=None, physics=True):
        nonlocal canonical_views, skipped
        canonical = before is a and after is b
        key = after.key or before.key or "*"
        try:
            before = replace(before, ir=old._at_package_size(before.ir))
            after = replace(after, ir=new._at_package_size(after.ir))
            if canonical and canonical_views is not None:
                views = canonical_views
            else:
                views, count = _hash_views(before.ir, after.ir)
                skipped += count
                if canonical:
                    canonical_views = views
            for rung, detail in _changes(before, after, tolerances, views, physics=physics):
                findings.append(BumpFinding(rung, key, after.option, detail, consumer, before.key, before.option))
        except (OSError, ValueError) as exc:
            findings.append(BumpFinding("major" if physics else "minor", key, after.option,
                                        f"source unverified: {exc}", consumer, before.key, before.option))
        if (before.key, before.option) == (after.key, after.option):
            seen.add((after.key, after.option, physics))

    use_backends = any(asset.sources or asset.composition is not None for asset in (old, new))
    if use_backends:
        _require_backend_specs(old, new)
    compare(a, b)
    for key in sorted(old.sources.keys() ^ new.sources.keys()):
        findings.append(BumpFinding("revision", key, None, "source key added" if key in new.sources else "source key removed"))

    standalone = old.composition is None and new.composition is None
    same_render = use_backends and standalone and canonical_views is not None and _same_except_inertials(*canonical_views)
    render_findings = None

    def compare_consumer(backend, role, variant=None):
        nonlocal render_findings
        handles = (old.handle(backend, role, variant=variant), new.handle(backend, role, variant=variant))
        keys = tuple(h.source_key for h in handles)
        physics = role == "physics"
        consumer = backend if physics else f"{backend}.{variant}" if variant else f"{backend}:render"
        if standalone and all(
                key is None or (key == canonical.key and not handle.ranked and
                                not asset._joint_map.get(key) and not asset._body_map.get(key))
                for key, canonical, handle, asset in zip(keys, (a, b), handles, (old, new))):
            if physics or keys == (None, None):
                return  # Both select the canonical representations already compared.
            if same_render:
                # These consumers would all prepare the same render inputs (possibly
                # exporting large textures). Compare once, retaining per-consumer
                # findings, including native-only changes not reflected in the IR.
                if render_findings is None:
                    start = len(findings)
                    compare(a, b, consumer=consumer, physics=False)
                    render_findings = findings[start:]
                else:
                    findings.extend(replace(row, consumer=consumer) for row in render_findings)
                return
        try:
            compare(_effective(old, handles[0], a), _effective(new, handles[1], b), consumer=consumer, physics=physics)
        except (AssetError, OSError, ImportError, ValueError) as exc:
            findings.append(BumpFinding("major" if physics else "minor", keys[1] or keys[0] or "*", None,
                                        f"effective source unverified: {exc}", consumer, keys[0]))

    for backend in (_PHYSICS_BACKENDS if use_backends else ()):
        compare_consumer(backend, "physics")
        renders = tuple(render for asset in (old, new) if (render := asset._backends[backend].render) is not None)
        if renders:
            compare_consumer(backend, "render")
            for variant in sorted({v for render in renders for v in render.capabilities.renderers}):
                compare_consumer(backend, "render", variant)

    for key in sorted(old.sources.keys() & new.sources.keys()):
        oa, ob = _options(old, key), _options(new, key)
        physics = not (key.endswith(":render") or "." in key)
        if isinstance(old.sources[key], Alternatives) and isinstance(new.sources[key], Alternatives):
            left, right = (asset.sources[key] for asset in (old, new))
            def config(alts):
                return alts.select, alts.fallback, alts.overrides, tuple((o.name, o.priority) for o in alts.options)

            if config(left) != config(right):
                findings.append(BumpFinding("revision", key, None, "ranked source selection policy changed"))
        for option in sorted(oa.keys() | ob.keys(), key=repr):
            if option not in oa or option not in ob:
                findings.append(BumpFinding("revision", key, option, "ranked source option added or removed"))
            elif (key, option, physics) not in seen:
                try:
                    compare(_literal(old, key, option, oa[option]), _literal(new, key, option, ob[option]), physics=physics)
                except (AssetError, OSError, ImportError, ValueError) as exc:
                    findings.append(BumpFinding("major" if physics else "minor", key, option, f"source option unverified: {exc}"))
    return BumpReport(max((f.required for f in findings), default="none", key=_RANK.__getitem__),
                      tuple(findings), skipped)
