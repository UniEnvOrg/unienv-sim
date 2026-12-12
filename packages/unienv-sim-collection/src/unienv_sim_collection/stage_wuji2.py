"""Stage both bare Wuji Hand 2.2 sides with a separately staged, audited FR3 arm (offline)."""
import json
import os
import subprocess
from argparse import ArgumentParser
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from shutil import copyfile, copytree
from xml.etree import ElementTree as ET

from unienv_sim import Pose
from unienv_sim.assets import Frame
from unienv_sim.assets._resources import resource_files
from unienv_sim.assets.composition import Mount
from unienv_sim.assets.manifest import read_manifest

from .embodiments._profiles import EEFS

ARM = "robots/parts/arms/fr3"
ASSEMBLY = "robots/assembled/fr3__wuji2_right"
VERSION = "0.1.0"
MENAGERIE = "https://github.com/google-deepmind/mujoco_menagerie"
MENAGERIE_REV = "98a70c569c4c1b6da467a20012f766ee1f8dc521"
ARM_MANIFEST_SHA256 = "726ffbfd76435bf92c2734a4c4274c021b3529b58dcaea82baed597bd9685345"
VENDOR = "https://github.com/wuji-technology/wuji-description"
VENDOR_REV = "4feaeb69bac8e06325b090abfbb3d784a5a9194a"
VENDOR_PATH = "hand2/hand2_2/body"
UNIENV_REV = "e8d053069f8bcec5f7e45d248f964576d9ae85f7"
_LEGACY_DIR = "unienv_genesis_collection/assets/robots"
_LEGACY_SHA = {
    "left": "1a570905ae38547ace8f0227c74e896b74f40b28654551ace1470b0963bee650",
    "right": "50564a058b42bad41b469233293d019e2fa7a567f71bf3f457a1f624bb414492",
}
JOINTS = EEFS["wuji2_right"].hand.joints
PADS = tuple(EEFS["wuji2_right"].hand.pads)
GAINS = dict(zip(JOINTS, zip((2., 1.25, 1.2, 1.) + (3.5, .8, .9, .8) * 4,
                             (.05, .04, .03, .025) + (.06, .025, .025, .02) * 4)))
SIDES = {"right": "robots/parts/eefs/wuji2_right", "left": "robots/parts/eefs/wuji2_left"}
_PARITY = Path(__file__).with_name("wuji2-parity.json")
_FINISHES = {
    "matte_black": (0., .72, "Matte black plastic housing."),
    "metal_silver": (.92, .42, "Satin aluminium finger links."),
    "sensor_pad": (0., .92, "Matte sensor pad elastomer."),
    "mount_white": (0., .72, "Matte white plastic wrist mount."),
}


def _materials(doc, mount, vendor_xml):
    asset = doc.find("asset")
    authored = {}
    for name, (metallic, roughness, finish) in _FINISHES.items():
        if name == "mount_white":
            material = ET.SubElement(asset, "material", name=name, rgba=".9 .9 .88 1")
            geom = next(g for g in mount.findall("geom") if g.get("mesh") == "mount" and g.get("contype") == "0")
            geom.set("material", name)
            del geom.attrib["rgba"]
            source = "UniEnv scalar authoring for the white physical mount; no texture."
        else:
            material = asset.find(f"material[@name='{name}']")
            source = f"Base colour from {vendor_xml}@{VENDOR_REV}; UniEnv scalar finish estimate; no upstream texture."
        for key, value in (("metallic", metallic), ("roughness", roughness)):
            material.attrib.setdefault(key, str(value))
        authored[name] = {"source": source, "finish": finish, "base_color": list(map(float, material.get("rgba").split())),
                          "metallic": float(material.get("metallic")), "roughness": float(material.get("roughness"))}
    return authored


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
        raise ValueError(f"Wuji 2.2 requires the audited Menagerie FR3 arm package at version {VERSION}")


def _pinned(repo, path, upstream):
    oid = _git(repo, "rev-parse", f"{VENDOR_REV}:{upstream}").strip()
    if _git(repo, "hash-object", str(path)).strip() != oid:
        raise ValueError(f"Wuji 2.2 input does not match the pinned vendor blob: {upstream}")
    return sha256(path.read_bytes()).hexdigest()


def _stage_hand(root, upstream, legacy, side, parity):
    package_id = SIDES[side]
    folder, cache = root / package_id, legacy / _LEGACY_DIR / "wuji2_hand"
    legacy_path = f"{_LEGACY_DIR}/eef/wuji2_{side}.xml"
    source = legacy / legacy_path
    if sha256(source.read_bytes()).hexdigest() != _LEGACY_SHA[side]:
        raise ValueError(f"Wuji 2.2 staging requires the audited {side} UniEnv MJCF")
    vendor_xml = f"{VENDOR_PATH}/mjcf/{side}.xml"
    vendor_licence = _pinned(upstream, cache / "LICENSE", "LICENSE")
    vendor_model = cache / "mjcf" / f"{side}.xml"
    vendor_source = _pinned(upstream, vendor_model, vendor_xml)
    folder.mkdir(parents=True)
    copyfile(cache / "LICENSE", folder / "LICENSE-Wuji")
    for name in ("LICENSE", "NOTICE"):
        (folder / ("LICENSE-UniEnv" if name == "LICENSE" else name)).write_bytes(_git(legacy, "show", f"{UNIENV_REV}:{name}"))
    doc = ET.parse(source)
    vendor_mount_name = f"{side[0]}_mount"
    original_mount = ET.parse(vendor_model).find(f"./worldbody/body[@name='{vendor_mount_name}']/inertial")
    mount = doc.find("./worldbody/body[@name='mount']")
    if (original_mount is None or mount.find("inertial").attrib != original_mount.attrib
            or float(original_mount.get("mass")) <= 0):
        raise ValueError(f"The staged {side} wrist mount must retain the vendor inertial")
    mount_mesh = f"meshes/{side}/{vendor_mount_name}.STL"
    if not any(node.get("name") == "mount" and Path(node.get("file")).name == f"{vendor_mount_name}.STL"
               for node in doc.findall("./asset/mesh")):
        raise ValueError(f"The staged {side} wrist mount must use the pinned vendor mesh")
    meshes = {}
    for node in doc.findall("./asset/mesh"):
        relative = f"meshes/{side}/{Path(node.get('file')).name}"
        meshes[relative] = _pinned(upstream, cache / relative, f"{VENDOR_PATH}/{relative}")
        dest = folder / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        copyfile(cache / relative, dest)
        node.set("file", relative)
    # These gains were supplied by the legacy controller, not vendor defaults.
    # Preserve the original effort and position ranges; native and converted
    # routes should both load the same drives without runtime overrides.
    for actuator in doc.findall("./actuator/position"):
        kp, kd = GAINS[actuator.get("joint")]
        actuator.set("kp", str(kp))
        actuator.set("kv", str(kd))
    materials = _materials(doc, mount, vendor_xml)
    doc.getroot().insert(0, ET.Comment(f" UniEnv: mount/TCP and symmetric side naming from {vendor_xml}@{VENDOR_REV}. "))
    doc.getroot().insert(1, ET.Comment(f" UniEnv: normalize mesh paths, author legacy gains and PBR finishes; modified from {legacy_path}@{UNIENV_REV}. "))
    name = package_id.rsplit("/", 1)[1]
    model = folder / f"{name}.xml"
    model.write_bytes(ET.tostring(doc.getroot(), encoding="utf-8") + b"\n")
    # Exactly the audited 2.2 side. No cover, glove, folded or other model's payload.
    if set(resource_files(model).values()) != {model, *(folder / path for path in meshes)}:
        raise ValueError(f"Unexpected Wuji 2.2 {side} resource closure")
    authored = {model.name: "MIT", "LICENSE-Wuji": "MIT", "LICENSE-UniEnv": "Apache-2.0", "NOTICE": "Apache-2.0"}
    licenses = {**authored, **dict.fromkeys(meshes, "MIT")}
    hashes = {**{name: sha256((folder / name).read_bytes()).hexdigest() for name in authored}, **meshes}
    audit = {"url": VENDOR, "rev": VENDOR_REV, "model": vendor_xml, "side": side,
             "sha256": {vendor_xml: vendor_source, "LICENSE": vendor_licence},
             "frame_notes": "mount and tcp follow the physical wrist and palm with identity offsets. "
                            "The right wrist-relative TCP basis is the left rotated 180° about z.",
             "mount_inertial": {"source": f"{vendor_xml}@{VENDOR_REV}#body={vendor_mount_name}/inertial",
                               "mass_kg": float(original_mount.get("mass")), "collision_mesh": mount_mesh},
             "visual_materials": materials,
             "modifications": {"license": "Apache-2.0", "source": legacy_path, "rev": UNIENV_REV,
                               "sha256": _LEGACY_SHA[side], "builders": ["scripts/build_fr3_wuji2_mjcf.py", "scripts/build_eef_mjcf.py"],
                               "changes": "Named wrist mount and palm TCP; legacy position gains and root-relative mesh paths."}}
    external = {"name": f"wuji-2-2-{side}", "url": VENDOR, "rev": VENDOR_REV, "path": VENDOR_PATH,
                "mount": ".", "include": list(meshes), "files": meshes}
    _write(folder / "package.json", {"id": package_id, "kind": "eef", "version": VERSION, "licenses": licenses,
                                     "external": [external], "attribution": audit, "parity": parity})
    _write(folder / "manifest.json", {"name": name, "sources": {"*": model.name}, "licenses": licenses, "hashes": hashes,
                                     "interface": {"role": "eef", "frames": {"mount": {"link": "mount"}, "tcp": {"link": "palm"}}}})


def stage(arm_library: Path, upstream: Path, legacy: Path, root: Path) -> Path:
    arm_library, upstream, legacy, root = [p.resolve() for p in (arm_library, upstream, legacy, root)]
    arm = arm_library / ARM
    _check_arm(arm)
    parity = json.loads(_PARITY.read_text(encoding="utf-8"))
    root.mkdir(parents=True)
    copytree(arm, root / ARM)
    for side, key in SIDES.items():
        _stage_hand(root, upstream, legacy, side, parity[key])
    folder = root / ASSEMBLY
    folder.mkdir(parents=True)
    pose = Pose((-.0499999, 0., .023), (.5, .5, -.5, -.5))
    mount = Mount("eef_arm", "body", "flange", pose, "g_", (("fr3_link7", "g_mount"), ("fr3_link6", "g_mount")))
    _write(folder / "composition.json", {
        "composition": {"root": "body", "parts": {"body": f"local://{ARM}@{VERSION}", "eef_arm": f"local://{SIDES['right']}@{VERSION}"},
                        "mounts": [asdict(mount)], "frames": [asdict(Frame("tcp", "g_palm"))]},
    })
    for notice in ("LICENSE", "NOTICE"):
        src = "LICENSE-UniEnv" if notice == "LICENSE" else notice
        copyfile(root / SIDES["right"] / src, folder / notice)
    files = ("composition.json", "LICENSE", "NOTICE")
    _write(folder / "manifest.json", {"name": "fr3__wuji2_right", "composition": "composition.json",
                                     "licenses": {name: "Apache-2.0" for name in files},
                                     "hashes": {name: sha256((folder / name).read_bytes()).hexdigest() for name in files}})
    _write(folder / "package.json", {"id": ASSEMBLY, "kind": "assembled", "version": VERSION, "licenses": {"**": "Apache-2.0"},
                                     "attribution": {"parts": [ARM, SIDES["right"]], "changes": "Legacy right-side wrist pose on the audited FR3 flange."},
                                     "parity": parity[ASSEMBLY]})
    return folder


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("arm_library", type=Path, help="local library with the audited Menagerie FR3 package")
    parser.add_argument("upstream", type=Path, help=f"local Wuji vendor Git object store containing {VENDOR_REV}")
    parser.add_argument("legacy", type=Path, help="unienv-genesis checkout containing the audited Wuji 2.2 cached files")
    parser.add_argument("root", type=Path, help="new local library directory")
    args = parser.parse_args()
    print(stage(args.arm_library, args.upstream, args.legacy, args.root))
