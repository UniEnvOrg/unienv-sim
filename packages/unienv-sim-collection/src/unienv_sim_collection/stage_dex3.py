"""Stage right Dex3-1 with a separately staged, audited FR3 arm (offline)."""
from argparse import ArgumentParser
from dataclasses import asdict
from hashlib import sha256
import json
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
HAND = "robots/parts/eefs/dex3_right"
ASSEMBLY = "robots/assembled/fr3__dex3_right"
VERSION = "0.1.0"
MENAGERIE_REV = "98a70c569c4c1b6da467a20012f766ee1f8dc521"
# Identifies the shared FR3 stage's complete content-hash manifest, including
# model, geometry, interface and notices, not just a self-declared version.
ARM_MANIFEST_SHA256 = "726ffbfd76435bf92c2734a4c4274c021b3529b58dcaea82baed597bd9685345"
UNITREE_REV = "de7f712acbe0b9dde77ca4e1c35183396c2a9b82"
UNIENV_REV = "e8d053069f8bcec5f7e45d248f964576d9ae85f7"
VENDOR_PATH = "robots/dexterous_hand_description/dex3_1"
LEGACY_MODEL = "unienv_genesis_collection/assets/robots/eef/dex3_right.xml"
LEGACY_SHA256 = "5f3f42b154849b3dfd1f181bb864865f080e48e381cd55c16fce40aaddd2144a"
JOINTS = EEFS["dex3_right"].hand.joints
PADS = tuple(EEFS["dex3_right"].hand.pads)
KP = (4., 4., 3., 5., 3., 5., 3.)
KD = (.1, .08, .05, .08, .05, .08, .05)
_PARITY = Path(__file__).with_name("dex3-parity.json")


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
        raise ValueError(f"Dex3 requires the audited Menagerie FR3 arm package at version {VERSION}")


def _stage_hand(folder, unitree, legacy):
    vendor = legacy / "unienv_genesis_collection/assets/robots/dex3_1"
    source = legacy / LEGACY_MODEL
    if sha256(source.read_bytes()).hexdigest() != LEGACY_SHA256:
        raise ValueError("Dex3 staging requires the audited right-hand UniEnv MJCF")
    folder.mkdir(parents=True)
    (folder / "meshes").mkdir()
    doc = ET.parse(source)
    audit = {
        "unitree": {"url": "https://github.com/unitreerobotics/unitree_ros", "rev": UNITREE_REV, "path": VENDOR_PATH, "files": {}},
        "unienv": {"rev": UNIENV_REV, "source": LEGACY_MODEL, "source_sha256": LEGACY_SHA256,
                   "builder": "scripts/build_fr3_dex3_mjcf.py", "changes": "Rebased mesh paths; replace legacy motor dispatch with position gains in the assembled recipe."},
    }
    for upstream in ("LICENSE", "dex3_1_r.urdf", *(Path(e.get("file")).name for e in doc.findall("./asset/mesh"))):
        rel = f"meshes/{upstream}" if upstream.endswith(".STL") else upstream
        cached = vendor / rel
        key = "LICENSE" if upstream == "LICENSE" else f"{VENDOR_PATH}/{rel}"
        oid = _git(unitree, "rev-parse", f"{UNITREE_REV}:{key}").decode().strip()
        if _git(unitree, "hash-object", str(cached.absolute())).decode().strip() != oid:
            raise ValueError(f"Dex3 input does not match the pinned vendor file: {key}")
        audit["unitree"]["files"][key] = sha256(cached.read_bytes()).hexdigest()
        if upstream != "dex3_1_r.urdf":
            copyfile(cached, folder / ("LICENSE-Unitree" if upstream == "LICENSE" else rel))
    for name in ("LICENSE", "NOTICE"):
        (folder / ("LICENSE-UniEnv" if name == "LICENSE" else name)).write_bytes(_git(legacy, "show", f"{UNIENV_REV}:{name}"))
    for mesh in doc.findall("./asset/mesh"):
        mesh.set("file", f"meshes/{Path(mesh.get('file')).name}")
    doc.getroot().insert(0, ET.Comment(f" UniEnv: normalize mesh filenames; modified from {LEGACY_MODEL}@{UNIENV_REV}. "))
    finishes = {"dex3_shell": finish(0, .63, "Low sheen dark-coated housing and finger links."),
                "dex3_fingertip": finish(0, .88, "Matte fingertip finish; each distal link is one undifferentiated mesh.")}
    assets = doc.find("asset")
    shades = {}
    for geom in doc.findall("./worldbody//geom[@group='2']"):
        name = "dex3_fingertip" if geom.attrib["mesh"].endswith("_distal") else "dex3_shell"
        rgba = geom.attrib["rgba"]
        if shades.setdefault(name, rgba) != rgba:
            raise ValueError(f"Unexpected source colour mismatch for {name}")
        geom.set("material", name)
    for name, rgba in shades.items():
        ET.SubElement(assets, "material", name=name, rgba=rgba)
    mjcf_materials(doc, folder, finishes)
    audit.update(material_attribution(finishes, "Retained per-geom colours from the pinned UniEnv Dex3-1 MJCF."))
    path = folder / "dex3.xml"
    doc.write(path, encoding="utf-8")
    resources = resource_files(path)
    if any(not dep.is_relative_to(folder) or not dep.is_file() for dep in resources.values()):
        raise ValueError("Staged Dex3 has an incomplete resource closure")
    files = {*resources, folder / "LICENSE-UniEnv", folder / "LICENSE-Unitree", folder / "NOTICE"}
    licences = {f.relative_to(folder).as_posix(): "BSD-3-Clause" if f.suffix == ".STL" or f.name == "LICENSE-Unitree"
                else "Apache-2.0" for f in sorted(files)}
    hashes = {f.relative_to(folder).as_posix(): sha256(f.read_bytes()).hexdigest() for f in sorted(files)}
    meshes = {k: v for k, v in hashes.items() if k.startswith("meshes/")}
    upstream = pinned_files("unitree-dex3", audit["unitree"]["url"], UNITREE_REV, VENDOR_PATH, meshes)
    _write(folder / "package.json", {"id": HAND, "kind": "eef", "version": VERSION, "licenses": licences, "external": [upstream],
                                     "attribution": audit, "parity": json.loads(_PARITY.read_text(encoding="utf-8"))["dex3_right"]})
    _write(folder / "manifest.json", {"name": "dex3_right", "sources": {"*": path.name}, "licenses": licences, "hashes": hashes,
                                     "interface": {"role": "eef", "frames": {"mount": {"link": "housing"}, "tcp": {"link": "palm"}}}})


def stage(arm_library: Path, unitree: Path, legacy: Path, root: Path) -> Path:
    arm_library, unitree, legacy, root = [p.resolve() for p in (arm_library, unitree, legacy, root)]
    arm = arm_library / ARM
    _check_arm(arm)
    root.mkdir(parents=True)
    # The shared FR3 supplier is a verified package, not legacy geometry.
    copytree(arm, root / ARM)
    _stage_hand(root / HAND, unitree, legacy)
    folder = root / ASSEMBLY
    folder.mkdir(parents=True)
    pose = Pose((-.04, 0., .025), (.707107, .707107, -1.3836e-7, -1.3836e-7))
    mount = Mount("eef_arm", "body", "flange", pose, "g_", (("fr3_link7", "g_housing"), ("fr3_link6", "g_housing")))
    _write(folder / "composition.json", {
        "composition": {"root": "body", "parts": {"body": f"local://{ARM}@{VERSION}", "eef_arm": f"local://{HAND}@{VERSION}"},
                        "mounts": [asdict(mount)], "frames": [asdict(Frame("tcp", "g_palm"))]},
        "overrides": {"actuators": {f"g_{name}": {"kind": "position", "kp": kp, "kd": kd}
                                   for name, kp, kd in zip(JOINTS, KP, KD)}},
    })
    for notice in ("LICENSE", "NOTICE"):
        src = "LICENSE-UniEnv" if notice == "LICENSE" else notice
        copyfile(root / HAND / src, folder / notice)
    files = ("composition.json", "LICENSE", "NOTICE")
    _write(folder / "manifest.json", {"name": "fr3__dex3_right", "composition": "composition.json",
                                     "licenses": {name: "Apache-2.0" for name in files},
                                     "hashes": {name: sha256((folder / name).read_bytes()).hexdigest() for name in files}})
    _write(folder / "package.json", {"id": ASSEMBLY, "kind": "assembled", "version": VERSION, "licenses": {"**": "Apache-2.0"},
                                     "attribution": {"parts": [ARM, HAND], "changes": "Legacy housing-to-flange mount, palm TCP and legacy position gains."},
                                     "parity": json.loads(_PARITY.read_text(encoding="utf-8"))["fr3__dex3_right"]})
    return folder


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("arm_library", type=Path, help="local library with the audited Menagerie FR3 package")
    parser.add_argument("unitree", type=Path, help=f"local Unitree Git object store containing {UNITREE_REV}")
    parser.add_argument("legacy", type=Path, help="unienv-genesis checkout containing the audited cached hand files")
    parser.add_argument("root", type=Path, help="new local library directory")
    args = parser.parse_args()
    print(stage(args.arm_library, args.unitree, args.legacy, args.root))
