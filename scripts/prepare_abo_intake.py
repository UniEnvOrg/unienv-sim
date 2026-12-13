"""ABO source selection, atlas and winding pass for the legacy GLB-to-OBJ converter.

Run before staging the public visual, not on authored collision meshes. Keep the
original input immutable and include the returned fields in package provenance.
"""

import json
import struct
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np
import trimesh

# Zero-based connected components in first-face order. An open surface has no
# signed interior; never infer a correction from its contribution to volume.
OVERRIDES = (
    {
        "asin": "B073P18X3G",
        "component": 1,
        "action": "flip",
        "sha256": "a5f818071d5e635ce28a871a0397dd7a76ef1e404b68d96c08ea38715cb15080",
        "reason": "The inset print quad faces into the frame (+Y); backface culling hides the tile.",
    },
)


@dataclass(frozen=True)
class SourceDesign:
    """Identity of a scan, independent of filenames, listing IDs and wrappers.

    Hash the source indices, vertex attributes (including UVs and normals),
    primitive modes and node transforms for mesh_key. For finish_key include
    every referenced texture payload and its role, and material parameters.
    """

    mesh_key: str
    finish_key: str
    extents_m: tuple[float, float, float]

    def relation(
        self, peer: "SourceDesign", *, published: bool, same_design: bool
    ) -> str:
        """Classify a candidate against one peer, not a product-line name.

        Keep just one duplicate and at most three finishes per identical mesh,
        including published ones. Only defer a different mesh as a size variant
        of an independently identified, published design. A title token or
        similar dimensions alone wrongly group e.g. bookcases with dressers.
        """
        if self.mesh_key == peer.mesh_key:
            return "duplicate" if self.finish_key == peer.finish_key else "colour"
        if (
            published
            and same_design
            and all(
                abs(a - b) < max(0.035, 0.045 * a)
                for a, b in zip(self.extents_m, peer.extents_m, strict=True)
            )
        ):
            return "size"
        return "separate"


def prepare_atlas_glb(payload: bytes) -> bytes:
    """Elide explicit identity factors before flattening a multi-material GLB.

    Pass the result to the legacy OBJ converter, retaining the original bytes
    for attribution. Trimesh 5.2.1 packs PBR factors as bytes, then multiplies
    atlas pixels by 255 instead of 1. Omitting glTF's exact default prevents
    overflow without changing the material. Inspect JSON before quantization:
    a near-white tint must not be mistaken for identity. Keep BIN (geometry,
    UVs, textures) and any subsequent chunks byte-for-byte.
    """
    magic, version, size, length, kind = struct.unpack_from("<4sIII4s", payload)
    if (magic, version, size, kind) != (b"glTF", 2, len(payload), b"JSON"):
        raise ValueError("Expected a glTF 2 binary with a JSON first chunk")
    end = 20 + length
    document = json.loads(payload[20:end])
    used = {
        primitive["material"]
        for mesh in document["meshes"]
        for primitive in mesh["primitives"]
        if "material" in primitive
    }
    if len(used) < 2:
        return payload
    changed = False
    for index in used:
        pbr = document["materials"][index].get("pbrMetallicRoughness", {})
        if "baseColorTexture" in pbr and pbr.get("baseColorFactor") == [1, 1, 1, 1]:
            del pbr["baseColorFactor"]
            changed = True
    if not changed:
        return payload
    data = json.dumps(document, separators=(",", ":")).encode()
    data += b" " * (-len(data) % 4)
    header = struct.pack(
        "<4sIII4s", magic, version, size - length + len(data), len(data), kind
    )
    return header + data + payload[end:]


def _vertex_links_are_cycles(mesh):
    """Require one fan per vertex, given opposite paired manifold edges."""
    links = [{} for _ in mesh.vertices]
    for a, b, c in mesh.faces:
        links[a][b] = c
        links[b][c] = a
        links[c][a] = b
    for link in links:
        if len(link) < 3:
            return False
        start = next(iter(link))
        here = start
        while here in link:
            here = link.pop(here)
        if here != start or link:
            return False
    return True


def components(vertices, faces):
    """Yield face indices, welded mesh, and topology for each connected part."""
    # Exact positional seams only. Never snap thin sheets together or write
    # welded indices back: the original UV seams are intentional.
    xyz, indices = np.unique(vertices, axis=0, return_inverse=True)
    welded = indices.reshape(-1)[faces]
    mesh = trimesh.Trimesh(xyz, welded, process=False)
    groups = trimesh.graph.connected_components(mesh.edges, nodes=np.arange(len(xyz)))
    labels = np.empty(len(xyz), dtype=int)
    for label, group in enumerate(groups):
        labels[group] = label
    labels = labels[welded[:, 0]]
    order = np.argsort(labels, kind="stable")
    batches = np.split(order, np.flatnonzero(np.diff(labels[order])) + 1)
    for ids in sorted(batches, key=lambda batch: batch[0]):
        part = trimesh.Trimesh(xyz, welded[ids], process=False)
        part.remove_unreferenced_vertices()
        # Edge counts alone miss two otherwise closed solids sharing a vertex.
        closed = (
            part.is_watertight
            and part.is_winding_consistent
            and part.nondegenerate_faces().all()
            and _vertex_links_are_cycles(part)
        )
        yield ids, part, bool(closed)


def convert_visual(asin: str, source: Path, destination: Path) -> dict:
    """Preserve OBJ corner attributes and flip only reviewed or inverted parts.

    Report untouched open/non-manifold components separately from any
    explicit hash-pinned exceptions, which have recorded override reasons.
    """
    payload = source.read_bytes()
    digest = sha256(payload).hexdigest()
    lines = payload.decode().splitlines(keepends=True)
    vertices, normals, faces, locations = [], [], [], []
    for i, line in enumerate(lines):
        tokens = line.split()
        if not tokens:
            continue
        if tokens[0] in ("v", "vn"):
            (vertices if tokens[0] == "v" else normals).append(
                [float(x) for x in tokens[1:4]]
            )
        elif tokens[0] == "f":
            if len(tokens) != 4:
                raise ValueError("Expected triangulated ABO OBJ")
            locations.append(i)
            faces.append([int(t.split("/")[0]) - 1 for t in tokens[1:]])
    if not faces or np.min(faces) < 0 or np.max(faces) >= len(vertices):
        raise ValueError("Expected valid, positive ABO OBJ indices")
    overrides = {o["component"]: o for o in OVERRIDES if o["asin"] == asin}
    flipped, skipped, extra_normals, reasons = [], [], {}, []
    for component, (ids, mesh, closed) in enumerate(
        components(vertices, np.array(faces))
    ):
        override = overrides.pop(component, None)
        if override:
            if override["sha256"] != digest or override["action"] != "flip":
                raise ValueError(f"{asin}: review override against changed visual")
            reasons.append(override["reason"])
        elif not closed:
            skipped.append(component)
            continue
        elif mesh.volume >= 0:
            continue
        flipped.append(component)
        for face in ids:
            idx = locations[face]
            corners = []
            for token in reversed(lines[idx].split()[1:]):
                values = token.split("/")
                if len(values) == 3 and values[2]:
                    normal = int(values[2])
                    if not 1 <= normal <= len(normals):
                        raise ValueError("Invalid ABO OBJ normal index")
                    # A different unmodified surface can share this normal.
                    new = extra_normals.setdefault(
                        normal, len(normals) + len(extra_normals) + 1
                    )
                    values[2] = str(new)
                corners.append("/".join(values))
            lines[idx] = "f " + " ".join(corners) + "\n"
    if overrides:
        raise ValueError(f"{asin}: missing reviewed component")
    if extra_normals:
        if any(line.split()[:1] == ["vn"] for line in lines[locations[0] :]):
            raise ValueError("Expected ABO OBJ normals before faces")
        lines[locations[0] : locations[0]] = [
            "vn " + " ".join(str(-x) for x in normals[k - 1]) + "\n"
            for k in extra_normals
        ]
    with destination.open("xb") as file:
        file.write("".join(lines).encode())
    return {
        "winding_flipped": bool(flipped),
        "flipped_components": flipped,
        "open_or_nonmanifold_components": skipped,
        "override_reasons": reasons,
        "original_obj_sha256": digest,
    }
