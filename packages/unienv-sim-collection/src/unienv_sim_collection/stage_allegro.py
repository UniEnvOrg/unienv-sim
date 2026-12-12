"""Stage audited Menagerie FR3 × Wonik Allegro packages from a local Git object store."""
from argparse import ArgumentParser
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
from shutil import copyfile
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from unienv_sim import Pose
from unienv_sim.assets import Frame
from unienv_sim.assets._resources import resource_files
from unienv_sim.assets.composition import Mount

from ._stage_materials import attribution as material_attribution, finish, mjcf_materials, pinned_files
from .embodiments._profiles import EEFS

MENAGERIE = "https://github.com/google-deepmind/mujoco_menagerie"
REV = "98a70c569c4c1b6da467a20012f766ee1f8dc521"
ARM = "robots/parts/arms/fr3"
HAND = "robots/parts/eefs/allegro_right"
ASSEMBLY = "robots/assembled/fr3__allegro_right"
VERSION = "0.1.0"
_PARITY = Path(__file__).with_name("allegro-parity.json")
JOINTS = EEFS["allegro_right"].hand.joints
PADS = tuple(EEFS["allegro_right"].hand.pads)
HAND_HOME = (0.,) * 12 + (.263, 0., 0., 0.)
FLANGE = Pose((0., 0., .107), (.9238795325112867, 0., 0., -.3826834323650898))
MOUNT = Pose((0., 0., .1))
# These upstream OBJ tags name no files at the pinned commit. The MJCF
# supplies its own materials; do not substitute external MTL files.
_ABSENT_MJCF_MATERIALS = {"assets/link1.mtl", "assets/link2.mtl", "assets/material.mtl"}


def _write(path, values):
    path.write_text(json.dumps(values, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _git(repo, *args):
    return subprocess.check_output(["git", "--no-replace-objects", "-C", str(repo), *args],
                                   env={**os.environ, "GIT_ALLOW_PROTOCOL": "", "GIT_NO_LAZY_FETCH": "1"})


def _extract(repo, path, scratch):
    """Materialize pinned blobs, not a mutable checkout or external fallback."""
    rows = _git(repo, "ls-tree", "-r", "-z", REV, "--", path).split(b"\0")
    for row in filter(None, rows):
        meta, raw_name = row.split(b"\t", 1)
        mode, kind, oid = meta.split()
        rel = PurePosixPath(raw_name.decode())
        if mode != b"100644" or kind != b"blob" or not rel.is_relative_to(path) or ".." in rel.parts:
            raise ValueError(f"Unexpected Menagerie input: {meta!r} {rel}")
        target = scratch / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_git(repo, "cat-file", "blob", oid.decode()))


def _package(path, package_id, kind, licences, attribution):
    metadata = {"id": package_id, "version": VERSION, "kind": kind, "licenses": licences,
                "attribution": attribution}
    parity = json.loads(_PARITY.read_text(encoding="utf-8"))
    metadata["parity"] = parity[package_id]
    if package_id == HAND:
        metadata["external"] = [pinned_files("menagerie-allegro", MENAGERIE, REV, attribution["path"],
                                             {k: v for k, v in attribution["source_sha256"].items() if k.startswith("assets/")})]
    if package_id == ARM:
        metadata["metadata"] = {"shared_coverage": parity["arm_shared_coverage"]}
    _write(path / "package.json", metadata)


def _copy_mesh(path, target, role):
    if role == "arm" and path.suffix == ".obj":
        lines = path.read_bytes().splitlines(keepends=True)
        missing = {Path(name).name.encode() for name in _ABSENT_MJCF_MATERIALS}
        retained = [line for line in lines if not (line.startswith(b"mtllib ") and line[7:].strip() in missing)]
        if retained != lines:
            note = f"# UniEnv: removed dangling mtllib reference (modified from {MENAGERIE}/franka_fr3/assets/{path.name}@{REV})\n"
            target.write_bytes(note.encode("ascii") + b"".join(retained))
            return True
    copyfile(path, target)
    return False


def _part(root, package_id, role, source, licence, frames):
    folder = root / package_id
    folder.mkdir(parents=True)
    title = "Franka FR3" if role == "arm" else "Wonik Allegro (right)"
    files = resource_files(source)
    for name in ("LICENSE", "NOTICE", "README.md"):
        if (note := source.parent / name).is_file() or name != "NOTICE":
            files[note] = note
    inputs, changed = {}, {}
    for name, path in sorted(files.items()):
        relative = name.relative_to(source.parent).as_posix()
        if not path.is_relative_to(source.parent):
            raise ValueError(f"Dependency escapes the audited {title} folder: {path}")
        if not path.is_file() and role == "arm" and relative in _ABSENT_MJCF_MATERIALS:
            continue
        target = folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if path != source and _copy_mesh(path, target, role):
            changed[relative] = "Removed dangling upstream mtllib directive; the MJCF supplies its own materials."
        inputs[relative] = sha256(path.read_bytes()).hexdigest()
    doc = ET.parse(source)
    # Keep staged mesh filenames root-relative. Native MJCF can use meshdir,
    # but portable conversion also reads the file paths compiled into the model.
    compiler = doc.find("compiler")
    meshdir = compiler.attrib.pop("meshdir", None)
    if meshdir:
        for mesh in doc.findall("./asset/mesh[@file]"):
            mesh.set("file", (PurePosixPath(meshdir) / mesh.get("file")).as_posix())
    materials = {}
    if role == "eef":
        finishes = {"black": finish(0, .64, "Dark matte housing and link covers."),
                    "white": finish(0, .9, "Light elastomer fingertip covers.")}
        mjcf_materials(doc, folder, finishes)
        materials = material_attribution(finishes, "Retained colours from the pinned Wonik Allegro Menagerie MJCF (BSD-2-Clause).")
        changed["pbr-materials.xml"] = "UniEnv metallic-roughness estimates; original material colours retained."
        palm = doc.find("./worldbody/body[@name='palm']")
        # The Menagerie visualization orientation is not the mounting frame.
        palm.attrib.pop("quat")
        ET.SubElement(ET.SubElement(doc.getroot(), "keyframe"), "key", name="home", qpos=" ".join(map(str, HAND_HOME)))
        doc.getroot().insert(0, ET.Comment(" UniEnv: use the legacy palm frame and home keyframe; geometry unchanged. "))
        filename = "allegro.xml"
    else:
        key = doc.find("./keyframe/key[@name='home']")
        # At home each native position actuator targets the corresponding
        # joint position. Core already does that on init; retain the qpos.
        if key.get("ctrl").split() != key.get("qpos").split():
            raise ValueError("The audited FR3 home drive targets must equal home qpos")
        del key.attrib["ctrl"]
        doc.getroot().insert(0, ET.Comment(" UniEnv: restore home controls from the identical home qpos. "))
        filename = "fr3_arm.xml"
    doc.write(folder / filename, encoding="utf-8")
    resources = resource_files(folder / filename)
    if any(not dep.is_relative_to(folder.resolve()) or not dep.is_file() for dep in resources.values()):
        raise ValueError(f"Staged {title} has an incomplete resource closure")
    changed[filename] = ("Root-relative mesh filenames, legacy palm orientation and home keyframe." if role == "eef"
                         else "Root-relative mesh filenames; retained home qpos and let core restore identical position actuator targets.")
    attribution = {"model": title, "url": MENAGERIE, "rev": REV, "path": source.parent.name,
                   "source_sha256": inputs, "changes": changed, **materials}
    owned = {filename, "pbr-materials.xml"} if materials else {filename}
    hashes = {name: sha256((folder / name).read_bytes()).hexdigest() for name in sorted((inputs.keys() - {source.name}) | owned)}
    licences = {name: "Apache-2.0" if name == "pbr-materials.xml" else licence for name in hashes}
    _package(folder, package_id, role, licences if package_id == HAND else {"**": licence}, attribution)
    _write(folder / "manifest.json", {"name": package_id.rsplit("/", 1)[1], "sources": {"*": filename},
                                     "interface": {"role": role, "frames": frames}, "hashes": hashes,
                                     "licenses": licences})


def stage(repo: Path, root: Path) -> Path:
    """Create a new local library. The audited Git blobs must already be present."""
    root.mkdir(parents=True)
    with TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        for model in ("franka_fr3", "wonik_allegro"):
            _extract(repo, model, scratch)
        _part(root, ARM, "arm", scratch / "franka_fr3/fr3.xml", "Apache-2.0",
              {"flange": {"link": "fr3_link7", "origin": asdict(FLANGE)}})
        _part(root, HAND, "eef", scratch / "wonik_allegro/right_hand.xml", "BSD-2-Clause",
              {"mount": {"link": "palm"}, "tcp": {"link": "palm"}})
    assembly = root / ASSEMBLY
    assembly.mkdir(parents=True)
    mount = Mount("eef_arm", "body", "flange", MOUNT, "g_", (("fr3_link7", "g_palm"),))
    _write(assembly / "composition.json", {
        "composition": {"root": "body", "parts": {"body": f"local://{ARM}@{VERSION}", "eef_arm": f"local://{HAND}@{VERSION}"},
                        "mounts": [asdict(mount)], "frames": [asdict(Frame("tcp", "g_palm"))]},
        "overrides": {"actuators": {f"g_{name}": {"kp": 3., "kd": .1} for name in JOINTS}},
    })
    _write(assembly / "manifest.json", {"name": "fr3__allegro_right", "composition": "composition.json"})
    _package(assembly, ASSEMBLY, "assembled", {"**": "Apache-2.0"}, {"parts": [ARM, HAND], "changes": "Mount at legacy 100 mm offset and tune hand drives to the legacy Kp=3, Kd=0.1."})
    return assembly


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("menagerie", type=Path, help=f"local Git checkout/object store containing {REV}")
    parser.add_argument("root", type=Path, help="new local library directory")
    args = parser.parse_args()
    print(stage(args.menagerie, args.root))
