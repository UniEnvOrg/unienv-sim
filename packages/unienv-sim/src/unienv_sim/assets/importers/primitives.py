"""Diagnostics, line-preserving XML reading, and transform helpers."""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.parsers import expat

import numpy as np

from ...scene.spec import Pose
from ..convert import AssetError, Diagnostic, ImportResult, LossEntry, LossReport
from ..ir import Provenance, SourceLocation, file_hash


@dataclass(frozen=True)
class Location:
    element: str
    line: int | None = None
    file: str | None = None
    column: int | None = None

    def source(self, fallback=None):
        return SourceLocation(self.file or fallback, self.line, self.column, self.element or None)


def read_xml(path, data=None):
    """ElementTree with Expat line numbers; no DTDs or external entity resolution."""
    builder = ET.TreeBuilder()
    parser = expat.ParserCreate()
    locations = {}
    parents = []
    siblings = [Counter()]

    def start(tag, attrs):
        element = builder.start(tag, attrs)
        key = (tag, attrs.get("name"))
        siblings[-1][key] += 1
        n = siblings[-1][key]
        suffix = f"[@name={attrs['name']!r}]" if "name" in attrs else ""
        if parents and (not suffix or n > 1):
            suffix += f"[{n}]"
        location = (parents[-1] + "/" if parents else "") + tag + suffix
        parents.append(location)
        siblings.append(Counter())
        locations[element] = Location(location, parser.CurrentLineNumber, str(path), parser.CurrentColumnNumber + 1)

    def end(tag):
        builder.end(tag)
        parents.pop()
        siblings.pop()

    def doctype(*_):
        raise ValueError("DOCTYPE is not supported in asset XML")

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = builder.data
    parser.StartDoctypeDeclHandler = doctype
    if data is not None:
        parser.Parse(data, True)
    else:
        with path.open("rb") as file:
            parser.ParseFile(file)
    return builder.close(), locations


class Findings:
    def __init__(self, path):
        self.path = Path(path).absolute()
        self.diagnostics = []
        self.losses = []

    def source(self, loc):
        return (loc or Location("")).source(str(self.path))

    def add(self, severity, code, message, loc, hint, *, native=()):
        self.diagnostics.append(Diagnostic.at(severity, code, message, self.source(loc), hint=hint, native=native))

    def loss(self, code, feature, message, loc, hint, *, action="dropped", native=(), collision_exact=None):
        self.add("warning", code, message, loc, hint, native=native)
        self.losses.append(LossEntry(feature, loc.element if loc else "", action, message,
                                     collision_exact=collision_exact))

    def check(self):
        if any(d.severity == "error" for d in self.diagnostics):
            raise AssetError(f"Cannot import {self.path.name}", tuple(self.diagnostics))

    def provenance(self, fmt, importer, version):
        return Provenance(str(self.path), fmt, file_hash(self.path), importer, version)

    def result(self, ir):
        self.check()
        return ImportResult(ir, tuple(self.diagnostics), LossReport(tuple(self.losses)))


def vec(array):
    return tuple(map(float, array))


def conjugate(quat):
    w, x, y, z = quat
    return w, -x, -y, -z


def quat_product(a, b):
    w, x, y, z = a
    p, q, r, s = b
    return vec((w*p-x*q-y*r-z*s, w*q+x*p+y*s-z*r, w*r-x*s+y*p+z*q, w*s+x*r-y*q+z*p))


def rotation(quat):
    w, x, y, z = quat
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                     [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])


def compose_pose(a, b):
    return Pose(vec(np.asarray(a.position) + rotation(a.quat) @ b.position), quat_product(a.quat, b.quat))


def inverse(pose):
    q = conjugate(pose.quat)
    return Pose(vec(-(rotation(q) @ pose.position)), q)


def tensor_components(matrix):
    return vec([matrix[i, j] for i, j in ((0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2))])


def name_for(preferred, used, next_suffix=None):
    name, i = preferred, next_suffix.get(preferred, 2) if next_suffix is not None else 2
    while name in used:
        name = f"{preferred}_{i}"
        i += 1
    used.add(name)
    if next_suffix is not None:
        next_suffix[preferred] = i
    return name


def solid_mesh(mesh):
    """Get positive volume without turning consistently wound cavities into solids."""
    from scipy.spatial import QhullError

    def signed_volume(value):
        with np.errstate(invalid="ignore", divide="ignore"):
            return float(value.volume)

    closed = mesh.is_watertight and mesh.is_winding_consistent
    volume = signed_volume(mesh)
    changed = None
    if not closed:
        mesh = mesh.copy()
        mesh.fix_normals(multibody=True)
        corrected = signed_volume(mesh)
        if not np.isclose(corrected, volume, rtol=1e-12, atol=0., equal_nan=True):
            changed = f"winding repair changed signed collision volume from {volume:.9g} to {corrected:.9g} m³"
        volume = corrected
        closed = mesh.is_watertight and mesh.is_winding_consistent
    if closed:
        if not np.isfinite(volume) or volume == 0.:
            return None, False, changed
        if volume < 0.:
            # Reverse the entire solid, not each connected component: cavity
            # shells must retain the opposite sign from their outer shells.
            mesh = mesh.copy()
            mesh.invert()
            inversion = f"winding repair inverted the whole mesh (signed collision volume {volume:.9g} to {-volume:.9g} m³)"
            changed = f"{changed}; {inversion}" if changed else inversion
        return mesh, False, changed
    points = mesh.vertices[mesh.referenced_vertices]
    if len(points) < 4 or np.linalg.matrix_rank(points - points[0]) < 3:
        return None, False, changed
    try:
        hull = mesh.convex_hull
    except QhullError:
        return None, False, changed
    volume = signed_volume(hull)
    return (hull, True, changed) if np.isfinite(volume) and volume > 0. else (None, False, changed)
