"""Add crease-aware normals in place to triangulated visual OBJs without normals.

Run on the three material partitions of the Gen3 A50 adapter at 0.1.2:
    python scripts/add_obj_normals.py library/robots/parts/mounts/kinova_gen3_a50_adapter/*.obj
Only positive absolute vertex indices and optional texture indices are supported.
"""
# SPDX-License-Identifier: Apache-2.0

import re
from argparse import ArgumentParser
from pathlib import Path

import trimesh

from _mesh_normals import corner_normals


def add_normals(path):
    lines = path.read_bytes().splitlines(keepends=True)
    vertices, faces, rows = [], [], []
    for i, line in enumerate(lines):
        fields = line.partition(b"#")[0].split()
        if not fields:
            continue
        if fields[0] == b"v":
            vertices.append([float(x) for x in fields[1:4]])
        elif fields[0] == b"vn":
            raise ValueError(f"{path}: already has normals")
        elif fields[0] == b"f":
            if len(fields) != 4 or not all(re.fullmatch(rb"[1-9]\d*(/[1-9]\d*)?", x) for x in fields[1:]):
                raise ValueError(f"{path}:{i+1}: expected three v or v/vt indices")
            faces.append([int(x.partition(b"/")[0]) - 1 for x in fields[1:]])
            rows.append(i)
    if not faces or max(map(max, faces)) >= len(vertices):
        raise ValueError(f"{path}: missing faces or invalid vertex indices")
    mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
    normals = corner_normals(mesh).reshape(-1, 3)
    indices = iter(range(1, len(normals) + 1))

    def index(match):
        field = match.group()
        return field + (b"/" if b"/" in field else b"//") + str(next(indices)).encode()

    for row in rows:
        lines[row] = re.sub(rb"\d+(?:/\d+)?", index, lines[row], count=3)
    records = b"".join(b"vn %.9g %.9g %.9g\n" % tuple(n) for n in normals)
    lines.insert(rows[0], records)
    path.write_bytes(b"".join(lines))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("visuals", type=Path, nargs="+")
    for visual in parser.parse_args().visuals:
        add_normals(visual)
