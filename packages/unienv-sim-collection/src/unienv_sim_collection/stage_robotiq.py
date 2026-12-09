"""Stage the public Menagerie FR3 × Robotiq 2F-85 from pinned local inputs."""
import json
from argparse import ArgumentParser
from dataclasses import asdict
from hashlib import sha256
from math import degrees
from pathlib import Path
from shutil import copytree
from xml.etree import ElementTree as ET

from unienv_sim import Asset, Pose
from unienv_sim.assets import Frame
from unienv_sim.assets._resources import resource_files
from unienv_sim.assets.composition import Composition, CompositionMismatch, Mount
from unienv_sim.assets.manifest import read_manifest

from .stage_allegro import ARM as FR3
from .stage_allegro import MENAGERIE, REV, VERSION, _git

ROBOTIQ = "robots/parts/eefs/robotiq_2f85"
ASSEMBLY = "robots/assembled/fr3__robotiq_2f85"
CONTACT_OPTIONS = {"integrator": "implicitfast", "cone": "elliptic", "impratio": 10.}
ARM_MANIFEST_SHA256 = "ca47baa5c8bacf57617c9e7c43e596fc1795877a41f9cd949bdfafe7eda51a41"
VENDOR = "robotiq_2f85"
SOURCE = "2f85.xml"
BSD = "BSD-2-Clause"
APACHE = "Apache-2.0"
_PARITY = Path(__file__).with_name("robotiq-parity.json")
_NEWTON_PRELOAD = {"mjc:stiffness": .05, "mjc:springref": 2.62}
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
    if (meta["id"], meta["version"]) != (FR3, VERSION):
        raise ValueError("Robotiq requires the audited Menagerie FR3 arm package")
    if sha256((arm / "manifest.json").read_bytes()).hexdigest() != ARM_MANIFEST_SHA256:
        raise ValueError("The FR3 manifest does not match the audited Menagerie stage")
    read_manifest(arm)


def _hashes(folder, licenses):
    return {name: sha256((folder / name).read_bytes()).hexdigest() for name in licenses}


def _resources(folder, *models):
    resources = {p for model in models for p in resource_files(model).values()}
    if any(not p.is_relative_to(folder) or not p.is_file() for p in resources):
        raise ValueError("The Robotiq variant has an incomplete or out-of-package resource closure")
    return {p.relative_to(folder).as_posix() for p in resources}


def _hand(root, repo, parity):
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
    doc.write(model, encoding="utf-8")
    if _resources(folder, model) != {model.name, *meshes}:
        raise ValueError("Unexpected Menagerie Robotiq resource closure")
    _mjx_hulls(doc, folder)
    variant = folder / "model_mjx.xml"
    licenses = dict.fromkeys(sorted(_resources(folder, model, variant) | {"LICENSE-Robotiq"}), BSD)
    metadata = {"id": ROBOTIQ, "version": VERSION, "kind": "eef", "licenses": licenses, "parity": parity,
                "attribution": {"url": MENAGERIE, "rev": REV, "path": VENDOR, "designer": "Robotiq",
                                "copyright": "Copyright (c) 2013, ROS-Industrial", "notices": ["LICENSE-Robotiq"],
                                "source_sha256": {SOURCE: sha256(source).hexdigest(), "LICENSE": sha256(notice).hexdigest()},
                                "changes": author_note.strip(), "visual_materials": materials},
                "external": [{"name": "menagerie-robotiq-2f85", "url": MENAGERIE, "rev": REV, "path": VENDOR,
                              "mount": ".", "include": list(meshes), "files": meshes}],
                "variants": {"mjx": {"limit": "Reduce collision hulls for MJX contact processing; keep rendering and dynamics.",
                                     "generated": {"tool": "unienv_sim_collection.stage_robotiq", "version": "2",
                                                   "params": {"fibonacci_directions": 48, "axis_directions": 6,
                                                              "max_vertex_distance_m": .00075, "min_volume_ratio": .96}}}}}
    _json(folder / "package.json", metadata)
    _json(folder / "manifest.json", {"name": "robotiq_2f85", "licenses": licenses, "hashes": _hashes(folder, licenses),
                                     "sources": {"*": model.name, "mjx": {"file": variant.name, "strict": False}},
                                     "interface": {"role": "eef", "frames": {"mount": {"link": "base_mount"},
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


def _mjx_hulls(model, directory):
    import mujoco as mj
    import numpy as np
    import trimesh
    from scipy.spatial import ConvexHull

    native = mj.MjModel.from_xml_path(str(directory / "model.xml"))
    geoms = model.findall("./worldbody//geom")
    if len(geoms) != native.ngeom:
        raise ValueError("Robotiq MJCF geom layout differs from the audited model")
    asset = model.find("./asset")
    meshes = {item.get("name"): item for item in asset.findall("mesh")}
    grid = np.arange(48)
    phi = np.pi * (3 - np.sqrt(5)) * grid
    z = 1 - (2 * grid + 1) / len(grid)
    r = np.sqrt(1 - z*z)
    directions = np.vstack((np.column_stack((r*np.cos(phi), r*np.sin(phi), z)), np.eye(3), -np.eye(3)))
    variants = {}
    (directory / "mjx").mkdir()
    for i, geom in enumerate(geoms):
        if native.geom_type[i] != int(mj.mjtGeom.mjGEOM_MESH) or not (native.geom_contype[i] or native.geom_conaffinity[i]):
            continue
        name = geom.get("mesh")
        if name not in variants:
            item = meshes[name]
            points = trimesh.load_mesh(directory / item.get("file")).convex_hull.vertices
            # Keep support points from the original hull, not an enclosing box
            # (boxes made unintended contacts and stopped the fingers mid-travel).
            vertices = points[np.unique(np.argmax(points @ directions.T, axis=0))]
            original = ConvexHull(points)
            while True:
                simplified = ConvexHull(vertices)
                hull = trimesh.Trimesh(vertices=vertices, faces=simplified.simplices, process=False)
                hull.fix_normals()
                # The hull is inscribed. Convexity bounds the directed distance
                # from the original solid by its worst vertex distance.
                distances = trimesh.proximity.closest_point_naive(hull, points)[1]
                worst = int(np.argmax(distances))
                if distances[worst] * .001 < .00075 and simplified.volume > .96 * original.volume:
                    break
                point = points[worst]
                if np.any(np.all(vertices == point, axis=1)):
                    raise ValueError(f"Cannot certify simplified Robotiq hull {name!r}")
                vertices = np.vstack((vertices, point))
            file = f"mjx/{name}.obj"
            (directory / file).write_text(
                f"# UniEnv: simplified collision hull from {VENDOR}/{item.get('file')}@{REV}\n"
                + trimesh.exchange.obj.export_obj(hull), encoding="utf-8")
            variants[name] = name + "_mjx"
            ET.SubElement(asset, "mesh", {**item.attrib, "name": variants[name], "file": file})
        geom.set("mesh", variants[name])
    model.getroot().insert(1, ET.Comment(f" UniEnv: generated collision-only hulls from {VENDOR}/{SOURCE}@{REV} for MJX. "))
    model.write(directory / "model_mjx.xml", encoding="utf-8")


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
    # Newton's MuJoCo solver consumes these native DOF attributes, not a new
    # commanded actuator. Preserve the original spring law from MJCF that
    # portable IR cannot carry. The other two consumers keep the common USD.
    for side in ("left", "right"):
        knee = joints[f"g_{side}_spring_link_joint"]
        for attr, value in _NEWTON_PRELOAD.items():
            knee.CreateAttribute(attr, Sdf.ValueTypeNames.Float, custom=False).Set(value)
    layer = stage.GetRootLayer()
    layer.documentation += " Newton: preserve pinned MJCF knee preload using mjc:stiffness and mjc:springref."
    newton = path.with_name("asset_newton.usda")
    if not layer.Export(str(newton)):
        raise ValueError("Unable to export the Newton knee-preload source")
    return {f"{backend}:physics": model.relative_to(directory).as_posix() for backend, model in
            (("isaaclab", path), ("isaaclab-newton", newton), ("ovphysx", path))}


def stage(arm_library: Path, menagerie: Path, root: Path) -> Path:
    """Populate an unused local library with the public assembly and its parts."""
    arm_library, menagerie, root = (path.resolve() for path in (arm_library, menagerie, root))
    arm_path = arm_library / FR3 / VERSION / "tree"
    _audit_arm(arm_path)
    parity = json.loads(_PARITY.read_text(encoding="utf-8")) if _PARITY.is_file() else {}
    root.mkdir(parents=True)
    copytree(arm_path, root / FR3)
    arm = Asset.load(root / FR3)
    hand = _hand(root, menagerie, parity.get(ROBOTIQ, {}))
    # The audited FR3 flange has a -45 degree turn. Neutralize it for the
    # Menagerie base mount; retain the vendor's own base and pinch transforms.
    mount = Mount("eef_arm", "body", "flange", Pose((0., 0., 0.), (.9238795325112867, 0., 0., .3826834323650898)),
                  "g_", (("fr3_link7", "g_base_mount"), ("fr3_link7", "g_base")))
    tcp = hand.interface.frames["tcp"]
    frame = Frame("tcp", "g_" + tcp.link, tcp.origin)
    recipe = Composition("body", {"body": arm, "eef_arm": hand}, (mount,), (frame,))
    name = ASSEMBLY.rsplit("/", 1)[1]
    directory = root / ASSEMBLY
    directory.mkdir(parents=True)
    sources = _isaac_usd(Asset.compose(recipe, name=name), directory)
    _json(directory / "composition.json", {"root": recipe.root, "parts": {
        "body": f"local://{FR3}@{VERSION}", "eef_arm": f"local://{ROBOTIQ}@{VERSION}",
    }, "mounts": [asdict(mount)], "frames": [asdict(frame)]})
    (directory / "LICENSE-FR3").write_bytes((arm_path / "LICENSE").read_bytes())
    (directory / "LICENSE-Robotiq").write_bytes((root / ROBOTIQ / "LICENSE-Robotiq").read_bytes())
    # The combined USD derivative includes Apache-licensed FR3 geometry.
    # Distribute it under Apache-2.0 and retain the separate BSD notice for
    # the included Robotiq material, as BSD-2-Clause permits.
    licenses = {"composition.json": APACHE, "LICENSE-FR3": APACHE, "LICENSE-Robotiq": BSD,
                **dict.fromkeys(sorted(_resources(directory, *(directory / usd for usd in sources.values()))), APACHE)}
    _json(directory / "package.json", {"id": ASSEMBLY, "version": VERSION, "kind": "assembled", "licenses": licenses,
                                       "attribution": {"parts": [FR3, ROBOTIQ], "menagerie_rev": REV, "designer": "Robotiq",
                                                       "contact_options": CONTACT_OPTIONS,
                                                       "notices": ["LICENSE-FR3", "LICENSE-Robotiq"],
                                                       "native_realizations": {"isaaclab-newton:physics": {
                                                           "source": f"{VENDOR}/{SOURCE}@{REV}#default.spring_link",
                                                           "reason": "Retain knee preload omitted by portable IR",
                                                           "native_dof_attributes": _NEWTON_PRELOAD}}},
                                       "parity": parity.get(ASSEMBLY, {})})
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
