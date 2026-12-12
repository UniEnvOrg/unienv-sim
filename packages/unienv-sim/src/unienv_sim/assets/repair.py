"""Opt-in repair of invalid explicit inertials from collision volumes."""

from dataclasses import replace
from math import isfinite, pi
from pathlib import Path

import numpy as np

from .convert import Diagnostic, native_exception
from .importers.primitives import rotation, tensor_components, vec
from .importers.urdf import mesh_properties, mesh_volume_properties, primitive_properties
from .ir import AssetIR, Ellipsoid, Inertial, Mesh, Plane, TriangleMesh
from .validate import _tensor_problem


def repair_inertia(ir: AssetIR) -> tuple[AssetIR, tuple[Diagnostic, ...]]:
    """Recompute invalid authored mass properties; leave other links untouched.

    Preserve positive authored mass. Otherwise assume 1000 kg/m³. Geometry is
    integrated at uniform density, including offsets via the parallel-axis
    theorem. Disconnected parts are integrated separately, not Boolean-unioned.
    Skip unusable collision pieces with a warning. If none has usable volume,
    leave the invalid value and report why; validation can still reject it.
    """
    from ._resources import replace_ir, resolve

    source = ir.provenance.source_path if ir.provenance else None
    base = Path(source).parent if source else Path.cwd()
    diagnostics, links = [], []
    mesh_cache = {}
    for link in ir.links:
        old = link.inertial
        if old is None or old.source != "file" or (isfinite(old.mass) and old.mass > 0 and not _tensor_problem(old)):
            links.append(link)
            continue
        element = f"link[{link.name!r}]/inertial"
        notes = []
        try:
            inertial, hull = inertia_from_collisions(link.collisions, base, mass=old.mass, mesh_cache=mesh_cache,
                                                     resource=lambda ref: resolve(ir, ref), notes=notes)
        except (ValueError, OSError) as exc:
            diagnostics.append(Diagnostic.at("warning", "INERTIA_REPAIR_SKIPPED", str(exc), link.source, file=source,
                                          native=native_exception("inertia integration", exc), element=element, hint="Author an explicit physical mass and inertia or supply a closed collision shape."))
            links.append(link)
            continue
        assumed = ("preserved authored mass" if old.mass > 0 and isfinite(old.mass) else "assumed density 1000 kg/m³")
        diagnostics.append(Diagnostic.at("warning", "INERTIA_REPAIRED",
                                      f"recomputed COM and inertia from collision volumes; {assumed}"
                                      + ("; used convex hull for non-volume mesh" if hull else "")
                                      + ("; " + "; ".join(notes) if notes else ""),
                                      link.source, file=source, element=element, hint="Supply corrected inertials in the source for reproducible dynamics."))
        links.append(replace(link, inertial=inertial))
    return replace_ir(ir, links=tuple(links)), tuple(diagnostics)


def derive_missing_inertia(ir, findings, *, density=1000., mass=None, skip=()):
    """Resolve unspecified physics once in the portable source, never on a solver step."""
    from ._resources import replace_ir, resolve
    from .importers.primitives import Location

    links = []
    mesh_cache = {}
    for link in ir.links:
        parts = link.collisions
        if (link.inertial is None and not link.fixed_massless and link.name not in skip
                and any(not isinstance(g.geometry, Plane) for g in parts)):
            src = link.source
            loc = Location(src.element_path or link.name, src.line, src.file, src.column) if src else Location(link.name)
            hint = 'Author mass and inertia explicitly, or supply solid collision geometry for a movable link.'
            notes = []
            try:
                inertial, hull = inertia_from_collisions(parts, findings.path.parent, mass=mass, density=density,
                                                         mesh_cache=mesh_cache, resource=lambda ref: resolve(ir, ref),
                                                         notes=notes)
            except ValueError as exc:
                findings.loss('COLLISION_INERTIA_UNAVAILABLE', 'derived_inertia', str(exc), loc, hint)
            else:
                assumed = f'at {density:g} kg/m³' if mass is None else f'using {mass:g} kg authored mass'
                findings.loss('COLLISION_INERTIA_DERIVED', 'derived_inertia',
                              f'computed mass, COM and tensor from collision volumes {assumed}'
                              + (' (convex hull for non-volume meshes)' if hull else '')
                              + ('; ' + '; '.join(notes) if notes else ''), loc, hint, action='approximated')
                link = replace(link, inertial=inertial)
        links.append(link)
    return replace_ir(ir, links=tuple(links)) if any(a is not b for a, b in zip(ir.links, links)) else ir


def inertia_from_collisions(collisions, base, *, mass=None, density=1000., densities=None, mesh_cache=None, resource=None, notes=None):
    """Integrate usable collision volumes in link coordinates, reporting approximations."""
    parts = []
    notes = [] if notes is None else notes
    hull = False
    cache = {} if mesh_cache is None else mesh_cache
    for geom in collisions:
        shape = geom.geometry
        if isinstance(shape, Plane):
            continue
        path = None
        used_hull = False
        changed = None
        try:
            if isinstance(shape, Mesh):
                path = resource(shape.path) if resource is not None else base / shape.path
                if shape not in cache:
                    cache[shape] = mesh_properties(path, shape.scale, shape.reference)
                m, c, I, used_hull, changed = cache[shape]
            elif isinstance(shape, TriangleMesh):
                import trimesh

                mesh = trimesh.Trimesh(vertices=shape.vertices, faces=shape.faces, process=True)
                m, c, I, used_hull, changed = mesh_volume_properties(mesh)
            elif isinstance(shape, Ellipsoid):
                a, b, c = shape.radii
                m = 1000 * (4/3) * pi * a*b*c
                I = m/5 * np.diag((b*b+c*c, a*a+c*c, a*a+b*b))
                c = np.zeros(3)
            else:
                m, I = primitive_properties(shape)
                c = np.zeros(3)
        except Exception as exc:
            ref = f" from {path}" if path is not None else ""
            notes.append(f"skipped collision {geom.name!r}{ref}: {exc}")
            continue
        if changed:
            notes.append(f"{geom.name!r}: {changed}")
        if not (isfinite(m) and m > 0 and np.isfinite(I).all() and np.isfinite(c).all()):
            notes.append(f"skipped collision {geom.name!r}: no usable positive volume")
            continue
        hull |= used_hull
        if densities is not None:
            factor = densities[geom.name] / 1000.
            m, I = m * factor, I * factor
        R = rotation(geom.origin.quat)
        parts.append((m, R @ c + geom.origin.position, R @ I @ R.T))
    if not parts:
        raise ValueError("no usable volumetric collision geometry" + ("; " + "; ".join(notes) if notes else ""))
    total = sum(m for m, _, _ in parts)
    com = sum(m * c for m, c, _ in parts) / total
    inertia = np.zeros((3, 3))
    for m, c, I in parts:
        delta = c - com
        inertia += I + m * (np.dot(delta, delta) * np.eye(3) - np.outer(delta, delta))
    actual = mass if mass is not None and isfinite(mass) and mass > 0 else total * (density / 1000.)
    output = Inertial(actual, vec(com), tensor_components(inertia * (actual / total)), "computed")
    if not np.isfinite(com).all() or not isfinite(actual) or actual <= 0 or _tensor_problem(output):
        raise ValueError("integrated mass properties are not finite and physical")
    return output, hull
