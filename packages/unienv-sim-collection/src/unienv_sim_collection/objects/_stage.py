"""Stage a selection from the pinned legacy checkout into local A2 roots.

No network and no publication. Stage the local geometry and texture files
unchanged, adding finish layers and catalogue metadata beside them. The Jenga wrapper
also puts its scanned resting face on the Z-up ground plane.
"""
from __future__ import annotations

import argparse
import ast
from hashlib import sha256
import json
from pathlib import Path
import re
import shlex
import shutil
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from unienv_sim import Pose
from unienv_sim.assets._kinematics import matrix
from unienv_sim.assets._resources import resource_files
from unienv_sim_assets.licenses import package_tier

from .._stage_materials import attribution as material_attribution, finish, mjcf_materials, pinned_files
from .catalog import GRASPABLE

_GSO_REPO = "https://github.com/kevinzakka/mujoco_scanned_objects"
_GSO_REV = "6ff8d275cebfd5b47e49685e3cfbe64b20e49a3c"
_YCB_BOTTOM_DATUM = {"cracker_box", "hammer", "power_drill"}
_BASE_FRAME = {"up": "+z", "front": "+x", "origin": "base"}

_DATASETS = {
    "ycb": ("textured.obj", {"**": "MIT"}),
    "gso": ("model.obj", {"*.xml": "MIT", "LICENSE": "MIT", "material_0.mtl": "Apache-2.0", "**": "CC-BY-4.0"}),
    "abo": ("model.obj", {"**": "CC-BY-NC-4.0"}),
}


def _geometry(mesh):
    import numpy as np

    # The legacy bounds query is axis-aligned; express the same bounds as
    # center, full dimensions, identity rotation; legacy footprint_radius
    # is half of that box's local XY diagonal about its center.
    bounds = mesh.bounds
    extents = bounds[1] - bounds[0]
    return {"obb": [bounds.mean(axis=0).tolist(), extents.tolist(), [1., 0., 0., 0.]],
            "radius": float(np.linalg.norm(extents[:2]) / 2)}



def _bottom_center(geometry):
    offset = -geometry.bounds.mean(axis=0)
    offset[2] = -geometry.bounds[0, 2]
    geometry.apply_translation(offset)
    return offset


def _ycb_frame(path, geometry):
    # Legacy local URDF staging and the A4 MJCF wrappers expose the same
    # datum for these package IDs. Translate each origin without rotating it.
    import numpy as np

    offset = _bottom_center(geometry)
    doc = ElementTree.parse(path)
    link, = doc.findall("link")
    for item in link:
        if item.tag not in {"visual", "collision", "inertial"}:
            continue
        origin = item.find("origin")
        if origin is None:
            origin = ElementTree.SubElement(item, "origin")
        xyz = np.array(list(map(float, origin.get("xyz", "0 0 0").split())))
        origin.set("xyz", " ".join(f"{x:.12g}" for x in xyz + offset))
    doc.write(path, encoding="utf-8")


def _jenga_frame(path, geometry):
    """Set a stable scan face down using only the derived freejoint wrapper."""
    # The pinned collision hull's lowest stable face has outward normal
    # (0.99975864, -0.01877262, -0.01141321) in source coordinates.
    # Map its inward normal to +Z and the old long axis towards +X.
    quat = (0.71109918, 0.00659986, 0.70302904, 0.00667562)
    rotation = matrix(Pose(quat=quat))
    geometry.apply_transform(rotation)
    offset = _bottom_center(geometry)
    doc = ElementTree.parse(path)
    body = doc.find("./worldbody/body")
    geoms = body.findall("geom")
    if body.find("freejoint") is None or body.find("inertial") is not None or body.find("body") is not None or any(
            geom.attrib.keys() & {"pos", "quat", "euler", "axisangle", "xyaxes", "zaxis", "fromto"} for geom in geoms):
        raise ValueError("Unexpected Jenga source frame; recheck the pinned wrapper before applying its offset")
    for geom in geoms:
        geom.set("quat", " ".join(map(str, quat)))
        geom.set("pos", " ".join(f"{x:.12g}" for x in offset))
    doc.write(path, encoding="utf-8")


def _gso_masses(legacy):
    # Read literal constants from the pinned checkout without importing the
    # legacy simulator or duplicating its curated table.
    source = legacy / "unienv_genesis_collection/objects/hub_objects/gso_object.py"
    keys = ("GSO_MASSES", "GSO_MASS_DENSITY", "GSO_MASS_BOUNDS")
    literals = {}
    for node in ast.parse(source.read_text(encoding="utf-8")).body:
        targets = node.targets if isinstance(node, ast.Assign) else (node.target,) if isinstance(node, ast.AnnAssign) else ()
        for target in targets:
            if isinstance(target, ast.Name) and target.id in keys:
                literals[target.id] = ast.literal_eval(node.value)
    return tuple(literals[key] for key in keys)


def _scan_finish(collection, tags):
    tags = set(tags)
    if tags & {"fabric", "blanket", "curtain", "rug", "throw_pillow_covers", "stuffed_toys"}:
        return finish(0, .88, "Matte textile category in the source catalogue.")
    if tags & {"metal", "stainless_steel", "aluminum", "aluminium"}:
        return finish(.92, .42, "Explicit metal category in the source catalogue; estimated satin finish.")
    if tags & {"glass", "wine_glasses"}:
        return finish(0, .22, "Glass category in the source catalogue; preserve scan opacity, not simulated transmission.")
    return finish(0, {"gso": .72, "abo": .66}[collection],
                  "Catalogue dielectric default for a combined scan with no reliable material category or surface masks.")


def _scan_material(payload, model, collection, tags):
    row = _scan_finish(collection, tags)
    if collection == "gso":
        path = payload / model
        doc = ElementTree.parse(path)
        mjcf_materials(doc, payload, {"material_0": row})
        doc.write(path, encoding="utf-8")
        # The pinned GSO OBJ names material_0.mtl even when upstream does not
        # ship it. Bind the same authored PNG for consumers of the raw OBJ.
        mtl = payload / "material_0.mtl"
        if not mtl.exists():
            mtl.write_text(f"newmtl material_0\nKd 1 1 1\nmap_Kd texture.png\n"
                           f"Pm {row['metallic']}\nPr {row['roughness']}\n", encoding="utf-8")
        materials = {"material_0": row}
        color_source = "Retained Google Scanned Objects texture.png (Google LLC, CC-BY-4.0)."
    else:
        obj = payload / model
        # Rebind the OBJ to our separate MTL. Only material directives change;
        # vertex positions, normals, face groups and UVs stay byte-for-byte.
        lines = obj.read_bytes().splitlines(keepends=True)
        refs = [(i, line.strip().split(maxsplit=1)[1].decode("utf-8")) for i, line in enumerate(lines)
                if line.lstrip().startswith((b"mtllib ", b"mtllib\t"))]
        if len(refs) != 1:
            raise ValueError(f"Expected one material library in {obj.name}")
        idx, original = refs[0]
        source = payload / original
        if not source.resolve().is_relative_to(payload.resolve()):
            raise ValueError(f"Material library escapes ABO scan: {original}")
        mtl, materials = [], {}
        for line in source.read_text(encoding="utf-8").splitlines():
            tokens = shlex.split(line, comments=True)
            if not tokens:
                mtl.append(line)
                continue
            key, *args = tokens
            if key.lower() in {"pm", "pr", "map_pm", "map_pr"}:
                raise ValueError(f"Unexpected authored PBR in ABO input {original}; retain it explicitly")
            if key.lower() == "newmtl":
                # Trimesh retains quotes in OBJ names while core's MTL reader
                # strips them. Use the same simple, unquoted name on both sides.
                original_name = " ".join(args)
                name = f"scan_{len(materials)}"
                materials[original_name] = name
                line = f"newmtl {name}"
                mtl.extend((line, f"Pm {row['metallic']}", f"Pr {row['roughness']}"))
            else:
                mtl.append(line)
        if not materials:
            raise ValueError(f"No material definitions in ABO input {original}")
        layer = source.with_name("pbr-materials.mtl")
        layer.write_text("\n".join(mtl) + "\n", encoding="utf-8")
        lines[idx] = f"mtllib {layer.relative_to(payload).as_posix()}\n".encode("utf-8")
        for i, line in enumerate(lines):
            if line.lstrip().startswith((b"usemtl ", b"usemtl\t")):
                name = " ".join(shlex.split(line.decode("utf-8"), comments=True)[1:])
                if name not in materials:
                    raise ValueError(f"Unbound ABO material: {name}")
                lines[i] = f"usemtl {materials[name]}\n".encode("utf-8")
        obj.write_bytes(b"".join(lines))
        materials = dict.fromkeys(materials.values(), row)
        color_source = f"Retained base colour, map_Kd and UVs from the legacy ABO scan ({original}, CC-BY-NC-4.0)."
    return material_attribution(materials, color_source)


def stage_catalogue(legacy: Path, destination: Path, collection: str, ids: list[str]):
    """Stage named objects from an e8d0530 local checkout, preserving their licence tier."""
    if collection not in _DATASETS:
        raise ValueError(f"No local migration recipe for {collection!r}")
    import trimesh

    mesh, licenses = _DATASETS[collection]
    source = legacy / "unienv_genesis_collection/assets/objects" / collection
    catalogue = json.loads((source / "catalog.json").read_text(encoding="utf-8"))
    if collection != "ycb":
        labels = legacy / "scripts/data" / f"{collection}_graspable.json"
        graspable = set(json.loads(labels.read_text(encoding="utf-8")))
    if collection == "gso":
        curated, density, (low, high) = _gso_masses(legacy)
    for raw in ids:
        # Keep the legacy spelling when selecting the intake, but package IDs
        # in A2 are lowercase. Never let the name select a path outside intake.
        if raw not in catalogue or not re.fullmatch(r"[A-Za-z0-9_]+", raw):
            raise ValueError(f"Unknown {collection} object {raw!r}")
        incoming = source / raw
        id = f"objects/{collection}/{raw.lower()}"
        target = destination / id
        if target.exists():
            raise FileExistsError(f"Already staged: {target}")
        metadata = dict(catalogue[raw])
        metadata["graspable"] = GRASPABLE in metadata["tags"] if collection == "ycb" else raw in graspable
        model = {"ycb": f"{raw}.urdf", "gso": "model_freejoint.xml", "abo": mesh}[collection]
        if not (incoming / model).is_file():
            raise FileNotFoundError(incoming / model)
        paths = [incoming / mesh]
        if collection == "gso":
            mjcf = ElementTree.parse(incoming / model)
            hulls = {element.get("file") for element in mjcf.iter("mesh") if element.get("file")}
            paths = [incoming / name for name in sorted(hulls)
                     if Path(name).name.startswith("model_collision_")] or paths
        elif collection == "ycb" and raw in _YCB_BOTTOM_DATUM:
            paths = sorted(incoming.glob("textured_coacd_*.stl"))
            if not paths:
                raise ValueError(f"No collision meshes for the YCB datum: {raw}")
        geometry = trimesh.util.concatenate([trimesh.load(path, force="mesh") for path in paths])
        metadata.update(_geometry(geometry))
        if collection == "gso":
            metadata["mass"] = curated[raw] if raw in curated else min(max(float(geometry.volume) * density, low), high)
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".stage-", dir=target.parent) as staging:
            payload = Path(staging) / "package"
            shutil.copytree(incoming, payload)
            if (source / "LICENSE").is_file():
                shutil.copyfile(source / "LICENSE", payload / "LICENSE")
            record = {"id": id, "version": "0.1.0", "kind": "object", "metadata": metadata,
                      "tier": package_tier(licenses.values()), "licenses": licenses}
            if collection == "ycb" and raw in _YCB_BOTTOM_DATUM:
                _ycb_frame(payload / model, geometry)
                metadata.update(_geometry(geometry))
                record["frame"] = _BASE_FRAME
                record["attribution"] = {"modified": [model],
                    "frame": "UniEnv wrapper offset from collision bounds; unchanged orientation, texture and mesh bytes."}
            if collection != "ycb":
                record["attribution"] = _scan_material(payload, model, collection, metadata["tags"])
            if collection == "abo":
                record["attribution"].update(source="https://amazon-berkeley-objects.s3.amazonaws.com/index.html",
                                             source_id=raw, source_sha256=sha256((incoming / model).read_bytes()).hexdigest(),
                                             modified=[model, "pbr-materials.mtl"])
            if collection == "gso":
                if raw == "2_of_Jenga_Classic_Game":
                    _jenga_frame(payload / model, geometry)
                    record["frame"] = _BASE_FRAME
                    metadata.update(_geometry(geometry))
                    record["attribution"]["frame"] = (
                        "UniEnv freejoint wrapper: rotate a stable scan face to ground and translate the collision "
                        "AABB to bottom-centre. All source meshes and textures are unchanged.")
                files = {name: sha256((incoming / name).read_bytes()).hexdigest()
                         for path in resource_files(payload / model)
                         if (name := path.relative_to(payload).as_posix()).endswith((".obj", ".png"))}
                record["external"] = [pinned_files("gso-scan", _GSO_REPO, _GSO_REV, f"models/{raw}", files)]
                record["attribution"].update(source=f"{_GSO_REPO}/tree/{_GSO_REV}/models/{raw}",
                                             source_sha256=sha256((incoming / model).read_bytes()).hexdigest(),
                                             modified=[model, "pbr-materials.xml"])
            (payload / "package.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            (payload / "manifest.json").write_text(json.dumps({"sources": {"*": model}}, indent=2) + "\n", encoding="utf-8")
            payload.rename(target)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("legacy", type=Path, help="path to the pinned legacy checkout")
    p.add_argument("destination", type=Path, help="output local root (UNIENV_SIM_ASSETS_LOCAL)")
    p.add_argument("collection", choices=_DATASETS)
    p.add_argument("ids", nargs="+", help="legacy catalogue IDs, case-sensitive")
    args = p.parse_args()
    stage_catalogue(args.legacy, args.destination, args.collection, args.ids)


if __name__ == "__main__":
    main()
