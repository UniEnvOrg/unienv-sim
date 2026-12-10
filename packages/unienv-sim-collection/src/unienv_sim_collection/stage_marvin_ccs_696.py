"""Stage the hand-free Tianji Marvin CCS 696 parts and assembly from the audited legacy closure."""
from argparse import ArgumentParser
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
from math import sqrt
import os
from pathlib import Path
from xml.etree import ElementTree as ET

from unienv_sim import Pose
from unienv_sim.assets.ir import Frame
from unienv_sim.assets.composition import Mount, PartInterface
from unienv_sim.assets.importers.primitives import compose_pose, inverse

STAND = "robots/parts/mounts/marvin_ccs_696_stand"
_HISTORICAL_STAND = "robots/parts/mounts/tianji_stand"
BASE = "robots/parts/mounts/marvin_ccs_696_base"
ARM = {side: f"robots/parts/arms/marvin_ccs_696_{side}" for side in ("left", "right")}
DUAL = "robots/assembled/marvin_ccs_696_dual"
VERSION = "0.1.0"
LICENSE = "LicenseRef-Tianji-Marvin"
_SOURCES = Path(__file__).with_name("marvin_ccs_696-sources.json")
_PARITY = Path(__file__).with_name("marvin_ccs_696-parity.json")
_DISPLAY = {
    STAND: {"name": "Tianji Marvin CCS 696 — Stand"},
    DUAL: {"name": "Tianji Marvin CCS 696 — Dual-arm robot"},
    BASE: {"name": "Tianji Marvin CCS 696 — Base mount"},
    **{key: {"name": f"Tianji Marvin CCS 696 — {side.capitalize()} arm"} for side, key in ARM.items()},
}
_FRAME_DATUMS = {
    STAND: ("mounting_plane", "The illustrative stand is authored at its top mounting plane; the floor is 0.87 m below it."),
    BASE: ("base_mount", "The datum is the metal base mount joining both arms, not a floor plane."),
    DUAL: ("base_mount", "The datum is the metal base mount joining both arms; the stand is a separate part."),
    **{key: ("shoulder_mount", "The arm preserves its vendor shoulder mounting datum and is installed on the Marvin base.")
       for key in ARM.values()},
}
_ARM_XML = {"left": "tianji_marvin_arms/tianji_marvin_base_left_arm.xml",
            "right": "tianji_marvin_arms/tianji_marvin_right_arm.xml"}
_STAND_XML = "tianji_marvin_stand/tianji_stand.xml"
_SHOULDER_CONTACT = (
    "The original Tianji dual MJCF excludes base/Link1_{label} at the shoulder. "
    "Preserve that adjacent exclusion as {side}_arm_mount/Link1_{label}."
)
# The vendor's base↔Link1 exclusions cover all three stationary housings.
# Each shoulder carries its own exclusion in the arm part; keep the other
# two housing pairs explicit in the assembly after the pose-preserving split.
_SHOULDER_EXCLUDES = {
    "left": (("base", "left_Link1_L"), ("right_right_arm_mount", "left_Link1_L")),
    "right": (("base", "right_Link1_R"), ("left_left_arm_mount", "right_Link1_R")),
}
# The runtime legacy arm controller uses these values, rather than the
# embedded source keyframe and lower drive gains found in its source models.
_HOME = {"left": (.2, -.963, 0., -.85, .356, 0., 0.),
         "right": (-.2, -.963, 0., -.85, -.356, 0., 0.)}
_KP = (2000., 2000., 1600., 1600., 800., 800., 800.)
_KD = (200., 200., 160., 160., 80., 80., 80.)


def _write(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


class _Legacy:
    def __init__(self, directory):
        self.root = directory.resolve()
        self.hashes = json.loads(_SOURCES.read_text(encoding="utf-8"))

    def read(self, name):
        data = (self.root / name).read_bytes()
        if sha256(data).hexdigest() != self.hashes[name]:
            raise ValueError(f"Marvin file differs from the approved source closure: {name}")
        return data

    def copy_xml(self, filename, doc, out):
        # Copy only the files referenced by the selected MJCF subtree's assets.
        for tag in doc.findall("asset/*"):
            if file := tag.get("file"):
                path = Path(filename).parent / file
                ref = (self.root / path).resolve().relative_to(self.root).as_posix()
                target = Path(file) if ".." not in Path(file).parts else Path("meshes") / path.name
                (out.parent / target).parent.mkdir(parents=True, exist_ok=True)
                (out.parent / target).write_bytes(self.read(ref))
                tag.set("file", target.as_posix())
        out.write_bytes(ET.tostring(doc, encoding="utf-8") + b"\n")


def _select_meshes(doc):
    names = {geom.get("mesh") for geom in doc.findall(".//worldbody//geom")}
    assets = doc.find("asset")
    for mesh in assets.findall("mesh"):
        if mesh.get("name") not in names:
            assets.remove(mesh)


def _pose(pos, quat):
    p, q = tuple(map(float, pos.split())), tuple(map(float, quat.split()))
    length = sqrt(sum(x*x for x in q))
    return Pose(p, tuple(x / length for x in q))


def _genesis_base_hull(folder, canonical):
    """Keep the central block's MJCF convex collider on standalone Genesis."""
    import trimesh

    doc = deepcopy(canonical)
    assets, body = doc.find("asset"), doc.find("./worldbody/body")
    geom, = body.findall("geom")
    source = assets.find(f"mesh[@name='{geom.get('mesh')}']")
    mesh_name, path = source.get("name") + "_collision_hull", Path(source.attrib["file"])
    hull = trimesh.load_mesh(folder / path).convex_hull
    hull_path = path.with_suffix(".hull.obj")
    (folder / hull_path).write_text(hull.export(file_type="obj"), encoding="utf-8")
    attrs = {"scale": source.attrib["scale"]} if "scale" in source.attrib else {}
    ET.SubElement(assets, "mesh", name=mesh_name, file=hull_path.as_posix(), **attrs)
    collision = deepcopy(geom)
    # Keep the original visual geom's computed inertia.
    collision.attrib.update(mesh=mesh_name, name="base_hull_0", group="3", mass="0")
    body.append(collision)
    geom.attrib.update(contype="0", conaffinity="0")
    file = "genesis.xml"
    (folder / file).write_bytes(ET.tostring(doc, encoding="utf-8") + b"\n")
    return file


def _part(folder, key, kind, sources, interface, *, variants=None):
    manifest = dict(name=key.rsplit("/", 1)[1], sources=sources, interface=asdict(interface))
    _package(folder, key, kind, manifest, variants=variants)


def _package(folder, key, kind, manifest, *, variants=None):
    (folder / "LICENSE-Tianji-Marvin").write_text(
        "Asset identifier: LicenseRef-Tianji-Marvin\n"
        "Tianji Marvin geometry is attributed to Tianji and distributed with permission\n"
        "from the Tianji lab collaboration, in the gated non-commercial collection.\n"
        "This notice is not an SPDX grant or a grant of commercial use.\n"
        "The illustrative stand was made by the UniEnv project.\n", encoding="utf-8")
    hashes = {p.relative_to(folder).as_posix(): sha256(p.read_bytes()).hexdigest()
              for p in sorted(folder.rglob("*")) if p.is_file()}
    _write(folder / "manifest.json", {**manifest, "hashes": hashes, "licenses": dict.fromkeys(hashes, LICENSE)})
    # Only the stand retains the same model bytes as the historical diagnostics.
    parity = json.loads(_PARITY.read_text(encoding="utf-8")) if key == STAND and _PARITY.is_file() else {}
    datum, reason = _FRAME_DATUMS[key]
    attribution = {"source": "Tianji Marvin CCS 696 via lab collaboration, UniEnv legacy collection",
                   "notice": "LICENSE-Tianji-Marvin"}
    for side, arm in ARM.items():
        if arm == key:
            attribution["shoulder_contact"] = _SHOULDER_CONTACT.format(side=side, label=side[0].upper())
    _write(folder / "package.json", {"id": key, "kind": kind, "version": VERSION, "licenses": {"**": LICENSE},
                                    "frame": {"up": "+z", "front": "+x", "origin": datum, "reason": reason},
                                    "attribution": attribution, "parity": parity.get(_HISTORICAL_STAND, {}),
                                    **({"metadata": _DISPLAY[key]} if key in _DISPLAY else {}),
                                    **({"variants": variants} if variants else {})})


def stage(legacy: Path, library: Path) -> Path:
    src = _Legacy(legacy)
    library.mkdir(parents=True)
    # Separate the fixed base shell from the legacy left-arm document.
    docs = {side: ET.fromstring(src.read(path)) for side, path in _ARM_XML.items()}
    left = docs["left"].find("./worldbody/body")
    shoulder = left.find("body")
    poses = {"left": _pose(shoulder.attrib.pop("pos"), shoulder.attrib.pop("quat"))}
    nums = {n.get("name"): n.get("data") for n in docs["right"].findall("./custom/numeric")}
    poses["right"] = _pose(nums["mount_pos"], nums["mount_quat"])
    left.remove(shoulder)
    shell = left.find("geom[@mesh='Base_L']")
    left.remove(shell)
    base = deepcopy(docs["left"])
    for key in ("actuator", "contact", "keyframe", "option", "default"):
        base.remove(base.find(key))
    _select_meshes(base)
    for geom in left.findall("geom"):
        left.remove(geom)
    left.set("name", "left_arm_mount")
    # Re-express the original base-relative pose in the FIXED mount frame.
    pose = compose_pose(inverse(poses["left"]), _pose(shell.attrib["pos"], shell.attrib["quat"]))
    shell.attrib.update(pos=" ".join(map(str, pose.position)), quat=" ".join(map(str, pose.quat)),
                        name="left_shoulder_shell")
    left.append(shell)
    left.append(shoulder)
    shoulder.find("geom[@mesh='Link1_L']").set("name", "left_shoulder_link1")
    contact = docs["left"].find("contact")
    contact.find("exclude[@body1='base'][@body2='Link1_L']").set("body1", "left_arm_mount")
    right = docs["right"]
    right.remove(right.find("custom"))
    # Base_R was a geom on the original combined base. The legacy split
    # rebased it under right_arm_mount but dropped the supplier's contact filter.
    right.find("./worldbody/body/geom[@mesh='Base_R']").set("name", "right_shoulder_shell")
    right.find("./worldbody/body/body/geom[@mesh='Link1_R']").set("name", "right_shoulder_link1")
    ET.SubElement(right.find("contact"), "exclude", body1="right_arm_mount", body2="Link1_R")
    for side, doc in docs.items():
        # Match the legacy Genesis arm controller's authored home, not q=0
        # or the old supplier keyframe. No difference to the mounting poses.
        doc.find("./keyframe/key[@name='home']").set("qpos", " ".join(map(str, _HOME[side])))

    stand = ET.fromstring(src.read(_STAND_XML))
    for key, doc, legacy_file, kind, frames in (
        (STAND, stand, _STAND_XML, "mount", {k: Frame(k, "stand") for k in ("parent", "child")}),
        (BASE, base, _ARM_XML["left"], "mount", {k: Frame(k, "base") for k in ("parent", "child_left", "child_right")}),
        *((key, docs[side], _ARM_XML[side], "arm", {"flange": Frame("flange", "Link7_" + side[0].upper())})
          for side, key in ARM.items()),
    ):
        folder = library / key
        folder.mkdir(parents=True)
        # Preserve the audited native model bytes. Asset IDs and recipe names
        # use the variant-qualified names, not the immutable MJCF model names.
        native_model = "tianji_stand" if key == STAND else key.rsplit("/", 1)[1].replace("marvin_ccs_696_", "marvin_")
        doc.set("model", native_model)
        _select_meshes(doc)
        src.copy_xml(legacy_file, doc, folder / "model.xml")
        if key == STAND:
            (folder / "SOURCE.txt").write_bytes(src.read("tianji_marvin_stand/SOURCE.txt"))
        sources, variants = {"*": "model.xml", "*:render": "model.xml"}, None
        if key == BASE:
            sources["genesis"] = {"file": _genesis_base_hull(folder, doc), "strict": False}
            variants = {"genesis": {"limit": "The default static Genesis route decomposes each concave visual mesh; "
                                             "the original MJCF uses one convex collider for the central block.",
                                    "generated": {"tool": "unienv_sim_collection.stage_marvin_ccs_696", "version": "2",
                                                  "params": {"hull": "full", "count": 1}}}}
        _part(folder, key, kind, sources, PartInterface(kind, frames), variants=variants)

    folder = library / DUAL
    folder.mkdir(parents=True)
    parts = {"base": BASE, **ARM}
    # Unique wrapper/link namespaces without renaming the arm's authored joint
    # names in the control profiles: the solver sees the mapped prefix once.
    mounts = []
    home, drives, frames, flanges = {}, {}, [], {}
    for side, key in ARM.items():
        prefix = f"{side}_"
        label = side[0].upper()
        frame = Frame(f"flange_{side}", f"{prefix}Link7_{label}")
        flanges[frame.name] = frame
        frames.append(frame)
        mounts.append(Mount(side, "base", f"child_{side}", poses[side], prefix, _SHOULDER_EXCLUDES[side]))
        for i, (q, kp, kd) in enumerate(zip(_HOME[side], _KP, _KD), 1):
            joint = f"{prefix}Joint{i}_{label}"
            home[joint] = q
            drives[joint] = {"kind": "position", "kp": kp, "kd": kd}
    _write(folder / "composition.json", {
        "composition": {"root": "base", "parts": {k: f"local://{value}@{VERSION}" for k, value in parts.items()},
                        "mounts": [asdict(m) for m in mounts], "frames": [asdict(f) for f in frames],
                        "interface": asdict(PartInterface("arm", flanges)), "keyframes": {"home": home}},
        "overrides": {"actuators": drives},
    })
    _package(folder, DUAL, "assembled", {"name": "marvin_ccs_696_dual", "composition": "composition.json"})
    return folder


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path, help="new local NC library directory")
    parser.add_argument("--legacy", type=Path, default=os.environ.get("UNIENV_SIM_LEGACY_GENESIS_ROBOTS"))
    args = parser.parse_args()
    if args.legacy is None:
        parser.error("set UNIENV_SIM_LEGACY_GENESIS_ROBOTS or pass --legacy")
    print(stage(args.legacy, args.library))
