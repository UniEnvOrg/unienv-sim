"""Compact JSON fragments for large, immutable inline triangle streams only."""

import json
import marshal
import os
import re
from collections import OrderedDict
from dataclasses import replace
from hashlib import sha256
from math import isfinite
from threading import Lock

from .ir import AssetIR, CollisionGeom, Link, TriangleMesh, VisualGeom


class _Fragments:
    """Process-local LRU. Retain neither IR objects nor their Python tuples."""

    def __init__(self, limit):
        self.limit = limit
        self.size = 0
        self.entries = OrderedDict()
        self.lock = Lock()

    def get(self, key):
        with self.lock:
            if key in self.entries:
                self.entries.move_to_end(key)
                return self.entries[key]

    def put(self, key, data):
        if len(data) > self.limit:
            return
        with self.lock:
            if key in self.entries:  # concurrent miss, same fragment
                return
            while self.size + len(data) > self.limit:
                self.size -= len(self.entries.popitem(last=False)[1])
            self.entries[key] = data
            self.size += len(data)


_cache = _Fragments(
    int(os.environ.get("UNIENV_SIM_FINGERPRINT_CACHE_BYTES", str(1 << 30)))
)


def _rows(rows, width):
    for row in rows:
        if type(row) is not tuple or len(row) != width:
            return False
        for x in row:
            if type(x) is not int and not (type(x) is float and isfinite(x)):
                return False
    return True


def _fragment(mesh, sort_keys):
    # Frozen annotations alone don't exclude lists, ndarrays or tuple subclasses.
    # A fixed-width row of plain numbers has exactly the same compact JSON as
    # the scene codec's corresponding list. Other values use the original codec.
    v, f, n, uv = mesh.vertices, mesh.faces, mesh.normals, mesh.texcoords
    if not all(type(rows) is tuple for rows in (v, f, n, uv)):
        return None
    # Approximate 64 KiB of scalar data, without walking small geometry.
    if 8 * (3 * len(v) + 3 * len(f) + 9 * len(n) + 6 * len(uv)) < 65536:
        return None
    if not _rows(v, 3) or not _rows(f, 3):
        return None
    for corners, width in ((n, 3), (uv, 2)):
        for face in corners:
            if type(face) is not tuple or len(face) != 3 or not _rows(face, width):
                return None

    # Tuple equality conflates +/-0.0 and 1/1.0. Marshal v2 preserves the
    # numeric representation without encoding object sharing. Never persisted
    # or decoded; the actual document still uses the ordinary JSON encoder.
    key = sha256(marshal.dumps((sort_keys, v, f, n, uv), 2)).digest()
    data = _cache.get(key)
    if data is None:
        # Field order also matters for unsorted host IR bundles.
        record = {
            "vertices": v,
            "faces": f,
            "normals": n,
            "texcoords": uv,
            "_type": "TriangleMesh",
        }
        data = json.dumps(
            record, sort_keys=sort_keys, separators=(",", ":"), allow_nan=False
        ).encode()
        _cache.put(key, data)
    return data


_TOKEN = "__unienv_mesh_fragment_"
_PATTERN = re.compile(rb'"__unienv_mesh_fragment_(\d+)"')


def document(ir, encode, *, sort_keys):
    """Encode the mutable remainder every time; splice numeric fragments once."""
    if _cache.limit <= 0 or type(ir) is not AssetIR or type(ir.links) is not tuple:
        return encode(ir)
    fragments = []
    links = {}
    for i, link in enumerate(ir.links):
        if type(link) is not Link:
            continue
        changes = {}
        for role, cls in (("visuals", VisualGeom), ("collisions", CollisionGeom)):
            geoms = getattr(link, role)
            if type(geoms) is not tuple:
                continue
            for j, geom in enumerate(geoms):
                if type(geom) is not cls or type(geom.geometry) is not TriangleMesh:
                    continue
                data = _fragment(geom.geometry, sort_keys)
                if data is not None:
                    if role not in changes:
                        changes[role] = list(geoms)
                    changes[role][j] = replace(
                        geom, geometry=f"{_TOKEN}{len(fragments)}"
                    )
                    fragments.append(data)
        if changes:
            links[i] = replace(
                link, **{role: tuple(items) for role, items in changes.items()}
            )
    if not fragments:
        return encode(ir)
    skeleton = replace(
        ir, links=tuple(links.get(i, link) for i, link in enumerate(ir.links))
    )
    data = encode(skeleton)
    # An arbitrary metadata string (including an escaped substring) may also
    # contain a token. Never substitute in that case.
    if data.count(_TOKEN.encode()) != len(fragments):
        return encode(ir)
    return _PATTERN.sub(lambda m: fragments[int(m[1])], data)
