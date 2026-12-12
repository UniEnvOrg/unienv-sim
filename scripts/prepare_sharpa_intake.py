"""Rebuild Sharpa Wave colour subsets for ``stage --intake DIR``.

Pass the Menagerie ``sharpa_wave`` directory at the revision in package.toml,
or a resolved hand's package root, followed by the intake directory.

The checked-in bitmaps are per-triangle material assignments, not geometry.
They follow Sharpa's Wave 01 material_01 regions (see package attribution),
projected by nearest surface and normal onto the Menagerie visual meshes and
mirrored by triangle centroid. The five existing elastomer meshes need no split.
The source digests protect the triangle order. Each triangle is copied verbatim
into exactly one output. Neither collider meshes nor mass integrals use these
subsets.
"""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import struct
import zlib


def partition(mesh, assignment):
    if sha256(mesh).hexdigest() != assignment["sha256"]:
        raise ValueError("Expected the pinned Menagerie visual STL")
    count, = struct.unpack_from("<I", mesh, 80)
    bits = zlib.decompress(base64.b64decode(assignment["rubber"], validate=True))
    if len(mesh) != 84 + 50 * count or len(bits) != (count + 7) // 8:
        raise ValueError("Visual face count does not match the assignment")
    groups = (bytearray(), bytearray())
    for i in range(count):
        rubber = (bits[i // 8] >> (7 - i % 8)) & 1
        offset = 84 + 50 * i
        groups[rubber].extend(mesh[offset:offset + 50])
    for name, faces in zip(("silver", "rubber"), groups):
        yield name, struct.pack("<80sI", b"UniEnv visual face subset", len(faces) // 50) + faces


def prepare(source, intake, side):
    masks = json.loads(Path(__file__).with_name("sharpa_visual_faces.json").read_text())
    output = intake / f"sharpa_wave_{side}"
    output.mkdir(parents=True, exist_ok=True)
    for name, assignment in masks.items():
        if name.startswith(side + "_"):
            path = source / "assets" / side / name
            for material, data in partition(path.read_bytes(), assignment):
                (output / f"{path.stem}_{material}.stl").write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("intake", type=Path)
    parser.add_argument("--side", choices=("left", "right"), required=True)
    args = parser.parse_args()
    prepare(args.source, args.intake, args.side)
