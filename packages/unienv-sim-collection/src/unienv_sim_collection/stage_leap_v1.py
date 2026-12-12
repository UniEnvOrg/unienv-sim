"""Stage the right LEAP v1 hand with a separately staged, audited FR3 arm (offline)."""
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

ARM = "robots/parts/arms/fr3"
HAND = "robots/parts/eefs/leap_v1_right"
ASSEMBLY = "robots/assembled/fr3__leap_v1_right"
VERSION = "0.1.0"
MENAGERIE = "https://github.com/google-deepmind/mujoco_menagerie"
MENAGERIE_REV = "98a70c569c4c1b6da467a20012f766ee1f8dc521"
# Identifies the shared FR3 stage's complete content-hash manifest, including
# model, geometry, interface and notices, not just a self-declared version.
ARM_MANIFEST_SHA256 = "726ffbfd76435bf92c2734a4c4274c021b3529b58dcaea82baed597bd9685345"
UNIENV_REV = "e8d053069f8bcec5f7e45d248f964576d9ae85f7"
VENDOR_PATH = "leap_hand"
LEGACY_MODEL = "unienv_genesis_collection/assets/robots/eef/leap_v1.xml"
LEGACY_SHA256 = "096fd38236eca4ec4ca4074324c7152f48ef9e25cdaa1ae09093332661262775"
PADS = tuple(EEFS["leap_v1_right"].hand.pads)
KP = 3.
KD = .1
_PARITY = Path(__file__).with_name("leap-v1-parity.json")
# These directives point to files absent from the pinned model folder.
# The authored MJCF supplies the materials; keep the original OBJ bytes.
_ABSENT_MTL = {f"assets/{name}.mtl" for name in (
    "mcp_joint", "pip", "dip", "fingertip", "thumb_pip", "thumb_dip", "thumb_fingertip",
)}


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
        ARM, VERSION, MENAGERIE_REV, MENAGERIE
    ):
        raise ValueError(f"LEAP v1 requires the audited Menagerie FR3 arm package at version {VERSION}")


def _stage_hand(folder, menagerie, legacy, parity):
    vendor = legacy / "unienv_genesis_collection/assets/robots" / VENDOR_PATH
    source = legacy / LEGACY_MODEL
    if sha256(source.read_bytes()).hexdigest() != LEGACY_SHA256:
        raise ValueError("LEAP v1 staging requires the audited right-hand UniEnv MJCF")
    folder.mkdir(parents=True)
    (folder / "assets").mkdir()
    doc = ET.parse(source)
    audit = {
        "menagerie": {"url": MENAGERIE, "rev": MENAGERIE_REV, "path": VENDOR_PATH, "files": {}},
        "unienv": {"rev": UNIENV_REV, "source": LEGACY_MODEL, "source_sha256": LEGACY_SHA256,
                   "builders": ["scripts/build_fr3_leap_v1_mjcf.py", "scripts/build_eef_mjcf.py"],
                   "modifications_license": "Apache-2.0",
                   "changes": "Legacy right-hand extraction, palm TCP and mount; rebased mesh paths and authored legacy controller damping."},
    }
    for upstream in ("LICENSE", "right_hand.xml", *(Path(e.get("file")).name for e in doc.findall("./asset/mesh"))):
        rel = f"assets/{upstream}" if upstream.endswith(".obj") else upstream
        cached = vendor / rel
        key = f"{VENDOR_PATH}/{rel}"
        oid = _git(menagerie, "rev-parse", f"{MENAGERIE_REV}:{key}").decode().strip()
        if _git(menagerie, "hash-object", str(cached.absolute())).decode().strip() != oid:
            raise ValueError(f"LEAP v1 input does not match the pinned vendor file: {key}")
        audit["menagerie"]["files"][key] = sha256(cached.read_bytes()).hexdigest()
        if upstream != "right_hand.xml":
            copyfile(cached, folder / ("LICENSE-Agarwal" if upstream == "LICENSE" else rel))
    for name in ("LICENSE", "NOTICE"):
        (folder / ("LICENSE-UniEnv" if name == "LICENSE" else name)).write_bytes(_git(legacy, "show", f"{UNIENV_REV}:{name}"))
    for mesh in doc.findall("./asset/mesh"):
        mesh.set("file", f"assets/{Path(mesh.get('file')).name}")
    # The legacy joint controller supplies .1, not the vendor MJCF default .01.
    # Author it natively so verbatim attach and converted physics agree.
    doc.find("./default/position").set("kv", str(KD))
    doc.getroot().insert(0, ET.Comment(f" UniEnv: right-hand extraction from {VENDOR_PATH}/right_hand.xml@{MENAGERIE_REV}. "))
    doc.getroot().insert(1, ET.Comment(f" UniEnv: normalize mesh paths and author legacy controller damping; modified from {LEGACY_MODEL}@{UNIENV_REV}. "))
    finishes = {"leap1_black": finish(0, .72, "Matte black structural covers and links."),
                "leap1_white": finish(0, .9, "Light matte fingertip contact surfaces.")}
    mjcf_materials(doc, folder, finishes)
    audit.update(material_attribution(finishes, "Retained colours from the pinned UniEnv right-hand LEAP v1 MJCF."))
    model = folder / "leap_v1.xml"
    model.write_bytes(ET.tostring(doc.getroot(), encoding="utf-8") + b"\n")
    resources = resource_files(model)
    required = set()
    for path_in_package, dep in resources.items():
        if not dep.is_relative_to(folder):
            raise ValueError(f"LEAP v1 dependency escapes the stage: {dep}")
        relative = path_in_package.relative_to(folder).as_posix()
        if dep.is_file():
            required.add(path_in_package)
        elif relative not in _ABSENT_MTL:
            raise ValueError(f"Missing LEAP v1 resource: {relative}")
    files = {*required, folder / "LICENSE-UniEnv", folder / "LICENSE-Agarwal", folder / "NOTICE"}
    licences = {f.relative_to(folder).as_posix(): "MIT" if (f in required and f.name != "pbr-materials.xml") or f.name == "LICENSE-Agarwal"
                else "Apache-2.0" for f in sorted(files)}
    hashes = {f.relative_to(folder).as_posix(): sha256(f.read_bytes()).hexdigest() for f in sorted(files)}
    # A release can resolve these originals directly; local staging still
    # copies them from the verified checkout and never touches the network.
    meshes = {key: digest for key, digest in hashes.items() if key.startswith("assets/")}
    external = pinned_files("menagerie-leap-v1", MENAGERIE, MENAGERIE_REV, VENDOR_PATH, meshes)
    _write(folder / "package.json", {"id": HAND, "kind": "eef", "version": VERSION, "licenses": licences,
                                     "external": [external], "attribution": audit, "parity": parity})
    _write(folder / "manifest.json", {"name": "leap_v1_right", "sources": {"*": model.name}, "licenses": licences, "hashes": hashes,
                                     "interface": {"role": "eef", "frames": {"mount": {"link": "leap_palm"}, "tcp": {"link": "palm"}}}})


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
    quat = (0., 1., 5.78353e-7, 0.)
    pose = Pose((.00707001, -.0224301, .0646), tuple(x / hypot(*quat) for x in quat))
    mount = Mount("eef_arm", "body", "flange", pose, "g_", (("fr3_link7", "g_leap_palm"), ("fr3_link6", "g_leap_palm")))
    _write(folder / "composition.json", {
        "composition": {"root": "body", "parts": {"body": f"local://{ARM}@{VERSION}", "eef_arm": f"local://{HAND}@{VERSION}"},
                        "mounts": [asdict(mount)], "frames": [asdict(Frame("tcp", "g_palm"))]},
    })
    for notice in ("LICENSE", "NOTICE"):
        src = "LICENSE-UniEnv" if notice == "LICENSE" else notice
        copyfile(root / HAND / src, folder / notice)
    files = ("composition.json", "LICENSE", "NOTICE")
    _write(folder / "manifest.json", {"name": "fr3__leap_v1_right", "composition": "composition.json",
                                     "licenses": {name: "Apache-2.0" for name in files},
                                     "hashes": {name: sha256((folder / name).read_bytes()).hexdigest() for name in files}})
    _write(folder / "package.json", {"id": ASSEMBLY, "kind": "assembled", "version": VERSION, "licenses": {"**": "Apache-2.0"},
                                     "attribution": {"parts": [ARM, HAND], "changes": "Legacy palm-to-flange mount, palm TCP and legacy position gains."},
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
