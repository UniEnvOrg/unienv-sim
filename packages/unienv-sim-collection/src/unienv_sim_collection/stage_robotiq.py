"""Stage the public Menagerie FR3 × Robotiq 2F-85 from pinned local inputs."""
import json
from argparse import ArgumentParser
from dataclasses import asdict
from hashlib import sha256
from math import degrees, pi
from pathlib import Path
from shutil import copytree
from xml.etree import ElementTree as ET

from unienv_sim import Asset, Pose
from unienv_sim.assets import Frame
from unienv_sim.assets._resources import native_source_hashes, resource_files
from unienv_sim.assets.composition import Composition, CompositionMismatch, Mount
from unienv_sim.assets.manifest import read_manifest

from .stage_allegro import ARM as FR3
from .stage_allegro import MENAGERIE, REV, _git

ROBOTIQ = "robots/parts/eefs/robotiq_2f85"
ASSEMBLY = "robots/assembled/fr3__robotiq_2f85"
CONTACT_OPTIONS = {"integrator": "implicitfast", "cone": "elliptic", "impratio": 10.}
VERSION = "0.2.0"
FR3_VERSION = "0.2.0"
# DROID RobotEnv.reset, droid-dataset/droid@33ae6a67, droid/robot_env.py:27,65–73.
DROID_ARM_HOME = dict(zip((f"fr3_joint{i}" for i in range(1, 8)),
                         (0., -pi / 5, 0., -4 * pi / 5, 0., 3 * pi / 5, 0.), strict=True))
ARM_MANIFEST_SHA256 = "c3dd584ca6386424c27cb71411dd52e5e828828b2a5798eb4b06ee50fe545bf8"
VENDOR = "robotiq_2f85"
SOURCE = "2f85.xml"
# Robot-side seating annulus in the pinned Menagerie base_mount.stl.
ROBOTIQ_MOUNT_FACE = Pose((0., 0., -.007))
BSD = "BSD-2-Clause"
APACHE = "Apache-2.0"
_FINISHES = {
    "metal": (.92, .40, "Satin metal."),
    "gray": (.90, .42, "Satin gray metal linkages and pad backing."),
    "black": (0., .72, "Matte black housing and linkage finish."),
    "silicone": (0., .92, "Matte elastomer contact pads."),
}


def _materials(doc):
    provenance = {}
    for name, (metallic, roughness, finish) in _FINISHES.items():
        material = doc.find(f"asset/material[@name='{name}']")
        for key, value in (("metallic", metallic), ("roughness", roughness)):
            material.attrib.setdefault(key, str(value))
        provenance[name] = {"source": f"Base colour from {VENDOR}/{SOURCE}@{REV}; UniEnv scalar finish estimate; no upstream texture.",
                            "finish": finish, "base_color": list(map(float, material.get("rgba").split())),
                            "metallic": float(material.get("metallic")), "roughness": float(material.get("roughness"))}
    for geom in doc.findall("worldbody//geom[@class='visual']"):
        if geom.get("mesh") == "silicone_pad":
            geom.set("material", "silicone")
        elif geom.get("mesh") == "pad":
            geom.attrib.setdefault("material", "gray")
    return provenance


def _json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _audit_arm(arm):
    meta = json.loads((arm / "package.json").read_text(encoding="utf-8"))
    if (meta["id"], meta["version"]) != (FR3, FR3_VERSION):
        raise ValueError("Robotiq requires the audited Menagerie FR3 arm package")
    if sha256((arm / "manifest.json").read_bytes()).hexdigest() != ARM_MANIFEST_SHA256:
        raise ValueError("The FR3 manifest does not match the audited Menagerie stage")
    read_manifest(arm)


def _hashes(folder, licenses):
    return {name: sha256((folder / name).read_bytes()).hexdigest() for name in licenses}


def _resources(folder, model):
    resources = set(resource_files(model).values())
    if any(not p.is_relative_to(folder) or not p.is_file() for p in resources):
        raise ValueError("The Robotiq source has an incomplete or out-of-package resource closure")
    return {p.relative_to(folder).as_posix() for p in resources}


def _hand(root, repo):
    folder = root / ROBOTIQ
    folder.mkdir(parents=True)
    (folder / "assets").mkdir()

    def upstream(path):
        return _git(repo, "show", f"{REV}:{VENDOR}/{path}")

    source = upstream(SOURCE)
    notice = upstream("LICENSE")
    (folder / "LICENSE-Robotiq").write_bytes(notice)
    doc = ET.ElementTree(ET.fromstring(source, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))))
    author_note = (f" UniEnv: modified from {VENDOR}/{SOURCE}@{REV}; root-relative mesh paths, named four-bar constraints, "
                   "E2 implicitfast, explicit compiled mount inertia, and visual-only PBR finishes. "
                   "Vendor mechanism and servo are unchanged. ")
    doc.getroot().insert(0, ET.Comment(author_note))
    compiler = doc.find("compiler")
    meshdir = compiler.attrib.pop("meshdir")
    meshes = {}
    for mesh in doc.findall("asset/mesh"):
        name = (Path(meshdir) / mesh.get("file")).as_posix()
        if Path(name).parent != Path("assets"):
            raise ValueError(f"Unexpected mesh in the pinned Robotiq model: {name}")
        data = upstream(name)
        (folder / name).write_bytes(data)
        meshes[name] = sha256(data).hexdigest()
        mesh.set("name", Path(name).stem)
        mesh.set("file", name)
    for eq in doc.findall("equality/connect"):
        eq.set("name", f"{eq.get('body1').partition('_')[0]}_four_bar")
    equality = doc.find("equality/joint")
    equality.set("name", "driver_equality")
    doc.find("option").set("integrator", CONTACT_OPTIONS["integrator"])
    materials = _materials(doc)
    model = folder / "model.xml"
    doc.write(model, encoding="utf-8")
    _freeze_mount_inertial(doc, model)
    doc.getroot().append(ET.Comment(" UniEnv: name the vendor's unchanged all-zero open qpos0. "))
    keys = ET.SubElement(doc.getroot(), "keyframe")
    ET.SubElement(keys, "key", name="home", qpos="0 0 0 0 0 0 0 0")
    doc.write(model, encoding="utf-8")
    resources = _resources(folder, model)
    if resources != {model.name, *meshes}:
        raise ValueError("Unexpected Menagerie Robotiq resource closure")
    licenses = dict.fromkeys(sorted(resources | {"LICENSE-Robotiq"}), BSD)
    metadata = {"id": ROBOTIQ, "version": VERSION, "kind": "eef", "licenses": licenses,
                "attribution": {"url": MENAGERIE, "rev": REV, "path": VENDOR, "designer": "Robotiq",
                                "copyright": "Copyright (c) 2013, ROS-Industrial", "notices": ["LICENSE-Robotiq"],
                                "source_sha256": {SOURCE: sha256(source).hexdigest(), "LICENSE": sha256(notice).hexdigest()},
                                "changes": author_note.strip(), "visual_materials": materials},
                "external": [{"name": "menagerie-robotiq-2f85", "url": MENAGERIE, "rev": REV, "path": VENDOR,
                              "mount": ".", "include": list(meshes), "files": meshes}]}
    _json(folder / "package.json", metadata)
    _json(folder / "manifest.json", {"name": "robotiq_2f85", "licenses": licenses, "hashes": _hashes(folder, licenses),
                                     "sources": {"*": model.name},
                                     "controllers": {"gripper": {"joints": ["left_driver_joint"],
                                         "open_targets": {"left_driver_joint": 0.}, "close_targets": {"left_driver_joint": .8}}},
                                     "interface": {"role": "eef", "frames": {"mount": {"link": "base_mount"},
                                                                             "mount_face": {"link": "base_mount",
                                                                                            "pose": [*ROBOTIQ_MOUNT_FACE.position,
                                                                                                     *ROBOTIQ_MOUNT_FACE.quat]},
                                                                             "tcp": {"link": "base", "pose": [0, 0, .145, 1, 0, 0, 0]}}}})
    part = Asset.load(folder)
    _require_robotiq_closure(part.ir)
    return part


def _require_robotiq_closure(ir):
    expected = {(f"{side}_four_bar", f"{side}_follower", f"{side}_coupler", "point") for side in ("left", "right")}
    actual = {(c.name, c.link_a, c.link_b, c.kind) for c in ir.loop_closures}
    drivers = {(c.follower, c.leader, c.multiplier, c.offset) for c in ir.couplings}
    if actual != expected or drivers != {("right_driver_joint", "left_driver_joint", 1., 0.)}:
        raise CompositionMismatch("Robotiq 2F-85 requires both four-bar point closures and the 1:1 driver equality")


def _freeze_mount_inertial(model, path):
    import mujoco as mj

    # Freeze the compiled vendor inertia, which otherwise depends on the
    # selected meshes and even changes when MjSpec attaches the native part.
    body = mj.MjModel.from_xml_path(str(path)).body("base_mount")

    def values(numbers):
        return " ".join(format(float(value), ".17g") for value in numbers)

    mount = model.find("./worldbody/body[@name='base_mount']")
    mount.insert(0, ET.Element("inertial", pos=values(body.ipos), quat=values(body.iquat),
                               mass=values(body.mass), diaginertia=values(body.inertia)))


def _isaac_usd(asset, directory):
    """Stage a supplied Physics USD; author the driver equality on its joint prims."""
    from pxr import Sdf, Usd, UsdPhysics

    path = asset.export("usd", directory / "isaac", role="physics").path
    stage = Usd.Stage.Open(str(path))
    stage.GetRootLayer().documentation = (
        f"UniEnv Physics USD derived from Menagerie franka_fr3 and {VENDOR}/{SOURCE}@{REV}. "
        "Preserves out-of-tree four-bar point joints and adds the 1:1 driver mimic schema. "
        "See LICENSE-FR3 and LICENSE-Robotiq for the underlying assets."
    )
    joints = {prim.GetDisplayName(): prim for prim in stage.Traverse() if prim.IsA(UsdPhysics.Joint)}
    for closure in asset.ir.loop_closures:
        joint = UsdPhysics.SphericalJoint(joints[closure.name])
        if not joint or not joint.GetExcludeFromArticulationAttr().Get():
            raise ValueError(f"Supplied USD must retain the out-of-tree point joint {closure.name!r}")
    for coupling in asset.ir.couplings:
        follower, leader = joints[coupling.follower], joints[coupling.leader]
        follower.AddAppliedSchema("NewtonMimicAPI")
        follower.CreateRelationship("newton:mimicJoint", custom=False).SetTargets([leader.GetPath()])
        offset = degrees(coupling.offset) if follower.IsA(UsdPhysics.RevoluteJoint) else coupling.offset
        follower.CreateAttribute("newton:mimicCoef0", Sdf.ValueTypeNames.Float, custom=False).Set(offset)
        follower.CreateAttribute("newton:mimicCoef1", Sdf.ValueTypeNames.Float, custom=False).Set(coupling.multiplier)
    stage.GetRootLayer().Save()
    # The core USD exporter now carries the canonical passive springs; all
    # three adapters can consume the same strict, supplied source.
    return path.relative_to(directory).as_posix()


def stage(arm_library: Path, menagerie: Path, root: Path) -> Path:
    """Populate an unused local library with the public assembly and its parts."""
    arm_library, menagerie, root = (path.resolve() for path in (arm_library, menagerie, root))
    arm_path = arm_library / FR3 / FR3_VERSION / "tree"
    _audit_arm(arm_path)
    root.mkdir(parents=True)
    copytree(arm_path, root / FR3)
    arm = Asset.load(root / FR3)
    hand = _hand(root, menagerie)
    # Clock the gripper as on the DROID platform: the opening axis (base_mount
    # +X) lies along fr3_link7 +Y, 90 degrees from the Franka Hand fingers. The
    # audited FR3 flange already has a -45 degree turn, so this is +135 degrees
    # about the flange Z. Retain the vendor's own base and pinch transforms.
    # The legacy pose put the coupling's 7 mm rear ring inside link7.
    mount = Mount("eef_arm", "body", "flange",
                  Pose((0., 0., -ROBOTIQ_MOUNT_FACE.position[2]), (.38268343236508984, 0., 0., .9238795325112867)),
                  "g_", (("fr3_link7", "g_base_mount"), ("fr3_link7", "g_base")))
    tcp = hand.interface.frames["tcp"]
    frame = Frame("tcp", "g_" + tcp.link, tcp.origin)
    home = {**DROID_ARM_HOME, **{f"g_{joint}": q for joint, q in hand.ir.keyframes["home"].items()}}
    recipe = Composition("body", {"body": arm, "eef_arm": hand}, (mount,), (frame,), keyframes={"home": home},
                         controllers={"arm": {"links": "tcp"}})
    name = ASSEMBLY.rsplit("/", 1)[1]
    directory = root / ASSEMBLY
    directory.mkdir(parents=True)
    usd = _isaac_usd(Asset.compose(recipe, name=name), directory)
    # Reproduce the published package, including its historical source key and digest.
    sources = {f"{backend}:physics": usd for backend in ("isaaclab", "isaaclab-newton", "ovphysx")}
    realization = {"tool": "unienv_sim_collection.stage_robotiq._isaac_usd", "version": "3",
                   "recipe": "Export the canonical Physics USD graft and declare its 1:1 driver using NewtonMimicAPI; "
                             "retain both out-of-tree point closures and the canonical scalar spring attributes.",
                   "author": "UniEnv", "license": APACHE, "files": native_source_hashes(directory / usd)}
    _json(directory / "composition.json", {"root": recipe.root, "parts": {
        "body": f"local://{FR3}@{FR3_VERSION}", "eef_arm": f"local://{ROBOTIQ}@{VERSION}",
    }, "mounts": [asdict(mount)], "frames": [asdict(frame)],
        "keyframes": recipe.keyframes, "controllers": recipe.controllers})
    (directory / "LICENSE-FR3").write_bytes((arm_path / "LICENSE").read_bytes())
    (directory / "LICENSE-Robotiq").write_bytes((root / ROBOTIQ / "LICENSE-Robotiq").read_bytes())
    # The combined USD derivative includes Apache-licensed FR3 geometry.
    # Distribute it under Apache-2.0 and retain the separate BSD notice for
    # the included Robotiq material, as BSD-2-Clause permits.
    licenses = {"composition.json": APACHE, "LICENSE-FR3": APACHE, "LICENSE-Robotiq": BSD,
                **dict.fromkeys(sorted(_resources(directory, directory / usd)), APACHE)}
    _json(directory / "package.json", {"id": ASSEMBLY, "version": VERSION, "kind": "assembled", "licenses": licenses,
                                       "attribution": {"parts": [FR3, ROBOTIQ], "menagerie_rev": REV, "designer": "Robotiq",
                                                       "contact_options": CONTACT_OPTIONS,
                                                       "notices": ["LICENSE-FR3", "LICENSE-Robotiq"],
                                                       "passive_springs": f"{VENDOR}/{SOURCE}@{REV}#default.spring_link"},
                                       "variants": {key: {"realization": realization} for key in sources},
                                       "frame": {"up": "+z", "front": "+x", "origin": "base",
                                                 "mount_face": "g_mount_face", "mount_to": "flange"}})
    _json(directory / "manifest.json", {"name": name, "composition": "composition.json", "licenses": licenses,
                                        "hashes": _hashes(directory, licenses), "sources": sources})
    return directory


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("arm_library", type=Path, help="local library with the audited Menagerie FR3 package")
    parser.add_argument("menagerie", type=Path, help=f"local Menagerie Git object store containing {REV}")
    parser.add_argument("root", type=Path, help="new local library root")
    args = parser.parse_args()
    print(stage(args.arm_library, args.menagerie, args.root))
