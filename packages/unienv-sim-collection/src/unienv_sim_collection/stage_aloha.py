"""Stage the ALOHA right ViperX gripper with a separately staged, audited FR3 arm (offline)."""
from argparse import ArgumentParser
from dataclasses import asdict
from hashlib import sha256
import json
from math import hypot
import os
from pathlib import Path
from shutil import copyfile, copytree
import subprocess
from xml.etree import ElementTree as ET

from unienv_sim import Pose
from unienv_sim.assets import Frame
from unienv_sim.assets._resources import resource_files
from unienv_sim.assets.composition import Mount
from unienv_sim.assets.manifest import read_manifest

from ._stage_materials import attribution as material_attribution, finish, mjcf_materials, pinned_files
from .embodiments._profiles import EEFS

MENAGERIE = "https://github.com/google-deepmind/mujoco_menagerie"
ARM = "robots/parts/arms/fr3"
HAND = "robots/parts/eefs/aloha_gripper"
ASSEMBLY = "robots/assembled/fr3__aloha_gripper"
VERSION = "0.1.0"
MENAGERIE_REV = "98a70c569c4c1b6da467a20012f766ee1f8dc521"
# Identifies the shared FR3 stage's complete content-hash manifest, including
# model, geometry, interface and notices, not just a self-declared version.
ARM_MANIFEST_SHA256 = "726ffbfd76435bf92c2734a4c4274c021b3529b58dcaea82baed597bd9685345"
UNIENV_REV = "e8d053069f8bcec5f7e45d248f964576d9ae85f7"
VENDOR_PATH = "aloha"
LEGACY_MODEL = "unienv_genesis_collection/assets/robots/eef/aloha.xml"
LEGACY_SHA256 = "17572ab28fb5db902502c9f835e16aa99a9359eb7fcbc774ea296e4fdbd116f8"
PADS = EEFS["aloha_gripper"].gripper.pads
_PARITY = Path(__file__).with_name("aloha-parity.json")


def _write(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _git(repo, *args):
    return subprocess.check_output(["git", "--no-replace-objects", "-C", str(repo), *args],
                                   env={**os.environ, "GIT_ALLOW_PROTOCOL": "", "GIT_NO_LAZY_FETCH": "1"})


def _check_arm(path):
    metadata = json.loads((path / "package.json").read_text(encoding="utf-8"))
    if sha256((path / "manifest.json").read_bytes()).hexdigest() != ARM_MANIFEST_SHA256:
        raise ValueError("The FR3 manifest does not match the audited Menagerie stage")
    read_manifest(path)  # Verify every file locked by the supplier manifest.
    if (metadata["id"], metadata["version"], metadata["attribution"]["rev"], metadata["attribution"].get("url")) != (
        ARM, VERSION, MENAGERIE_REV, "https://github.com/google-deepmind/mujoco_menagerie"
    ):
        raise ValueError(f"ALOHA requires the audited Menagerie FR3 arm package at version {VERSION}")


def _mjx_hulls(folder, doc):
    """Retain source support vertices until the replacement hull is within budget."""
    import numpy as np
    from scipy.spatial import ConvexHull
    import trimesh

    asset = doc.find("asset")
    meshes = {mesh.get("name"): mesh.get("file") for mesh in asset.findall("mesh")}
    grid = np.arange(32)
    phi = np.pi * (3 - np.sqrt(5)) * grid
    z = 1 - (2 * grid + 1) / len(grid)
    radius = np.sqrt(1 - z*z)
    directions = np.vstack((np.column_stack((radius*np.cos(phi), radius*np.sin(phi), z)), np.eye(3), -np.eye(3)))
    for pad in PADS:
        geom = doc.find(f"./worldbody/body/body[@name='{pad}']/geom[@class='aloha_collision']")
        name = geom.get("mesh")
        source = meshes[name]
        points = trimesh.load_mesh(folder / source).convex_hull.vertices
        original = ConvexHull(points)
        vertices = points[np.unique(np.argmax(points @ directions.T, axis=0))]
        while True:
            simplified = ConvexHull(vertices)
            hull = trimesh.Trimesh(vertices=vertices, faces=simplified.simplices, process=False)
            hull.fix_normals()
            # The reduced hull lies inside the original. Convexity of distance
            # to it bounds the error over the original by its vertex maximum.
            distances = trimesh.proximity.closest_point_naive(hull, points)[1]
            worst = int(np.argmax(distances))
            if distances[worst] < .00075 and simplified.volume > .96 * original.volume:
                break
            # The last comparison can only stall if the geometry tooling
            # could not certify the current hull; fail closed in that case.
            point = points[worst]
            if np.any(np.all(vertices == point, axis=1)):
                raise ValueError(f"Cannot simplify the ALOHA {pad} hull within the required bounds")
            vertices = np.vstack((vertices, point))
        file = f"mjx_{pad}.obj"
        (folder / file).write_text(
            f"# UniEnv: simplified collision convex hull from {VENDOR_PATH}/{source}@{MENAGERIE_REV}\n"
            + trimesh.exchange.obj.export_obj(hull), encoding="utf-8")
        ET.SubElement(asset, "mesh", name=f"{name}_mjx", file=file)
        geom.set("mesh", f"{name}_mjx")
    doc.getroot().insert(0, ET.Comment(f" UniEnv: simplified only the two finger collision hulls for MJX; modified from {LEGACY_MODEL}@{UNIENV_REV}. "))
    path = folder / "aloha_mjx.xml"
    path.write_bytes(ET.tostring(doc.getroot(), encoding="utf-8") + b"\n")
    return path


def _stage_hand(folder, menagerie, legacy, parity):
    vendor = legacy / "unienv_genesis_collection/assets/robots/aloha"
    source = legacy / LEGACY_MODEL
    if sha256(source.read_bytes()).hexdigest() != LEGACY_SHA256:
        raise ValueError("ALOHA staging requires the audited right-hand UniEnv MJCF")
    folder.mkdir(parents=True)
    (folder / "assets").mkdir()
    doc = ET.parse(source)
    audit = {
        "menagerie": {"url": "https://github.com/google-deepmind/mujoco_menagerie", "rev": MENAGERIE_REV, "path": VENDOR_PATH, "files": {}},
        "unienv": {"rev": UNIENV_REV, "source": LEGACY_MODEL, "source_sha256": LEGACY_SHA256,
                   "builders": ["scripts/build_fr3_aloha_mjcf.py", "scripts/build_eef_mjcf.py"],
                   "modifications_license": "Apache-2.0",
                   "changes": f"Right ViperX gripper extraction, legacy names and mount, rebased mesh paths; added base↔finger exclusions "
                              f"(not present upstream at {MENAGERIE_REV}); see baseline evidence in collection-matrix.json E3_aloha_gripper."},
    }
    for upstream in ("LICENSE", "aloha.xml", *(Path(e.get("file")).name for e in doc.findall("./asset/mesh"))):
        rel = f"assets/{upstream}" if upstream.endswith(".stl") else upstream
        cached = vendor / rel
        key = f"{VENDOR_PATH}/{rel}"
        oid = _git(menagerie, "rev-parse", f"{MENAGERIE_REV}:{key}").decode().strip()
        if _git(menagerie, "hash-object", str(cached.absolute())).decode().strip() != oid:
            raise ValueError(f"ALOHA input does not match the pinned vendor file: {key}")
        audit["menagerie"]["files"][key] = sha256(cached.read_bytes()).hexdigest()
        if upstream != "aloha.xml":
            copyfile(cached, folder / ("LICENSE-Trossen" if upstream == "LICENSE" else rel))
    for name in ("LICENSE", "NOTICE"):
        (folder / ("LICENSE-UniEnv" if name == "LICENSE" else name)).write_bytes(_git(legacy, "show", f"{UNIENV_REV}:{name}"))
    for mesh in doc.findall("./asset/mesh"):
        mesh.set("file", f"assets/{Path(mesh.get('file')).name}")
    doc.getroot().insert(0, ET.Comment(f" UniEnv: right-gripper extraction, modified from {VENDOR_PATH}/aloha.xml@{MENAGERIE_REV}; "))
    doc.getroot().insert(1, ET.Comment(f" UniEnv: normalize mesh filenames; modified from {LEGACY_MODEL}@{UNIENV_REV}. "))
    doc.getroot().insert(2, ET.Comment(f" UniEnv: added base↔finger exclusions (not present upstream at {MENAGERIE_REV}). "
                                      "See baseline evidence in docs/backends/data/collection-matrix.json, E3_aloha_gripper. "))
    contact = ET.SubElement(doc.getroot(), "contact")
    for pad in PADS:
        ET.SubElement(contact, "exclude", body1="gripper_base", body2=pad)
    finishes = {"aloha_black": finish(0, .52, "Black coated ViperX bracket and wrist hardware."),
                "aloha_camera": finish(0, .68, "Matte molded D405 camera housing (the mesh has no separate lens)."),
                "aloha_finger": finish(0, .8, "Matte custom finger surfaces, not exposed polished metal.")}
    assets = doc.find("asset")
    color = assets.find("material[@name='aloha_black']").attrib["rgba"]
    for name in ("aloha_camera", "aloha_finger"):
        ET.SubElement(assets, "material", name=name, rgba=color)
    for geom in doc.findall("./worldbody//geom[@class='aloha_visual']"):
        mesh = geom.attrib["mesh"]
        if mesh == "aloha_d405_solid":
            geom.set("material", "aloha_camera")
        elif mesh.startswith("aloha_vx300s_8_custom_finger_"):
            geom.set("material", "aloha_finger")
    mjcf_materials(doc, folder, finishes)
    audit.update(material_attribution(finishes, "Retained black from the pinned UniEnv ALOHA gripper MJCF (BSD-3-Clause derivative)."))
    path = folder / "aloha_gripper.xml"
    path.write_bytes(ET.tostring(doc.getroot(), encoding="utf-8") + b"\n")
    variant = _mjx_hulls(folder, doc)
    resources = resource_files(path) | resource_files(variant)
    if any(not dep.is_relative_to(folder) or not dep.is_file() for dep in resources.values()):
        raise ValueError("Staged ALOHA has an incomplete resource closure")
    files = {*resources, folder / "LICENSE-UniEnv", folder / "LICENSE-Trossen", folder / "NOTICE"}
    # Inherited BSD terms on the derivative XML; attribution and
    # LICENSE-UniEnv cover the Apache-licensed changes.
    licences = {f.relative_to(folder).as_posix(): "BSD-3-Clause" if (f in resources and f.name != "pbr-materials.xml") or f.name == "LICENSE-Trossen"
                else "Apache-2.0" for f in sorted(files)}
    hashes = {f.relative_to(folder).as_posix(): sha256(f.read_bytes()).hexdigest() for f in sorted(files)}
    meshes = {k: v for k, v in hashes.items() if k.startswith("assets/")}
    upstream = pinned_files("menagerie-aloha", MENAGERIE, MENAGERIE_REV, VENDOR_PATH, meshes)
    _write(folder / "package.json", {"id": HAND, "kind": "eef", "version": VERSION, "licenses": licences, "external": [upstream],
                                     "attribution": audit, "parity": parity,
                                     "variants": {"mjx": {
                                         "limit": "MJX-JAX finger mesh contacts remain engaged after the reopen command.",
                                         "generated": {"tool": "unienv_sim_collection.stage_aloha", "version": "1",
                                                       "params": {"seed_directions": 38, "max_vertex_distance_m": .00075,
                                                                  "min_volume_ratio": .96}}}}})
    _write(folder / "manifest.json", {"name": "aloha_gripper", "sources": {"*": path.name, "mjx": {"file": variant.name, "strict": False}},
                                     "licenses": licences, "hashes": hashes,
                                     "interface": {"role": "eef", "frames": {"mount": {"link": "gripper_base"}, "tcp": {"link": "palm"}}}})


def stage(arm_library: Path, menagerie: Path, legacy: Path, root: Path) -> Path:
    arm_library, menagerie, legacy, root = [p.resolve() for p in (arm_library, menagerie, legacy, root)]
    arm = arm_library / ARM
    _check_arm(arm)
    parity = json.loads(_PARITY.read_text(encoding="utf-8"))
    root.mkdir(parents=True)
    # The shared FR3 supplier is a verified package, not legacy geometry.
    copytree(arm, root / ARM)
    _stage_hand(root / HAND, menagerie, legacy, parity[HAND])
    folder = root / ASSEMBLY
    folder.mkdir(parents=True)
    # Preserve the legacy rotation, but normalize its rounded quaternion
    # before grafting so that USD and portable FK use the same transform.
    quat = (.707107, 0., 0., .707106)
    pose = Pose((.0034, 0., .0437), tuple(x / hypot(*quat) for x in quat))
    mount = Mount("eef_arm", "body", "flange", pose, "g_", (("fr3_link7", "g_gripper_base"), ("fr3_link6", "g_gripper_base")))
    _write(folder / "composition.json", {
        "composition": {"root": "body", "parts": {"body": f"local://{ARM}@{VERSION}", "eef_arm": f"local://{HAND}@{VERSION}"},
                        "mounts": [asdict(mount)], "frames": [asdict(Frame("tcp", "g_palm"))]},
    })
    for notice in ("LICENSE", "NOTICE"):
        src = "LICENSE-UniEnv" if notice == "LICENSE" else notice
        copyfile(root / HAND / src, folder / notice)
    files = ("composition.json", "LICENSE", "NOTICE")
    _write(folder / "manifest.json", {"name": "fr3__aloha_gripper", "composition": "composition.json",
                                     "licenses": {name: "Apache-2.0" for name in files},
                                     "hashes": {name: sha256((folder / name).read_bytes()).hexdigest() for name in files}})
    _write(folder / "package.json", {"id": ASSEMBLY, "kind": "assembled", "version": VERSION, "licenses": {"**": "Apache-2.0"},
                                     "attribution": {"parts": [ARM, HAND], "changes": "Legacy wrist-to-flange mount (unit quaternion), palm TCP and paired native position actuators."},
                                     "parity": parity[ASSEMBLY]})
    return folder


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("arm_library", type=Path, help="local library with the audited Menagerie FR3 package")
    parser.add_argument("menagerie", type=Path, help=f"local Menagerie Git object store containing {MENAGERIE_REV}")
    parser.add_argument("legacy", type=Path, help="unienv-genesis checkout containing the audited cached hand files")
    parser.add_argument("root", type=Path, help="new local library directory")
    args = parser.parse_args()
    print(stage(args.arm_library, args.menagerie, args.legacy, args.root))
