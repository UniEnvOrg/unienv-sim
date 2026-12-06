"""Diagnostics, line-preserving XML reading, and transform helpers."""

from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.parsers import expat

import numpy as np

from ...scene.spec import Pose
from ..convert import AssetError, Diagnostic, ImportResult, LossEntry, LossReport
from ..ir import Provenance, _file_hash


@dataclass(frozen=True)
class Location:
    element: str
    line: int | None = None
    file: str | None = None


def read_xml(path, data=None):
    """ElementTree with Expat line numbers; no DTDs or external entity resolution."""
    builder = ET.TreeBuilder()
    parser = expat.ParserCreate()
    locations = {}
    parents = []

    def start(tag, attrs):
        element = builder.start(tag, attrs)
        suffix = f"[@name={attrs['name']!r}]" if "name" in attrs else ""
        location = (parents[-1] + "/" if parents else "") + tag + suffix
        parents.append(location)
        locations[element] = Location(location, parser.CurrentLineNumber, str(path))

    def end(tag):
        builder.end(tag)
        parents.pop()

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

    def add(self, severity, code, message, loc, hint):
        loc = loc or Location("")
        self.diagnostics.append(Diagnostic(severity, code, message, loc.file or str(self.path),
                                           loc.line, loc.element or None, hint))

    def loss(self, code, feature, message, loc, hint, *, action="dropped"):
        self.add("warning", code, message, loc, hint)
        self.losses.append(LossEntry(feature, loc.element if loc else "", action, message))

    def check(self):
        if any(d.severity == "error" for d in self.diagnostics):
            raise AssetError(f"Cannot import {self.path.name}", tuple(self.diagnostics))

    def sidecar(self, sidecar):
        if sidecar is not None:
            self.loss("SIDECAR_UNSUPPORTED", "sidecar", f"sidecar {sidecar!s} was not applied", None,
                      "Author these properties in the source model; sidecar import is not implemented yet.")

    def provenance(self, fmt, importer, version):
        return Provenance(str(self.path), fmt, _file_hash(self.path), importer, version)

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


def compose(a, b):
    return Pose(vec(np.asarray(a.position) + rotation(a.quat) @ b.position), quat_product(a.quat, b.quat))


def inverse(pose):
    q = conjugate(pose.quat)
    return Pose(vec(-(rotation(q) @ pose.position)), q)


def tensor_components(matrix):
    return vec([matrix[i, j] for i, j in ((0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2))])


def name_for(preferred, used):
    name, i = preferred, 2
    while name in used:
        name = f"{preferred}_{i}"
        i += 1
    used.add(name)
    return name
