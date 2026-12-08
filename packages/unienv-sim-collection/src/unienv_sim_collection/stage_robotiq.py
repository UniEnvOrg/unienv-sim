"""Stage the local FR3 × Robotiq pilot from an existing legacy checkout; no downloads."""
from argparse import ArgumentParser
from dataclasses import asdict
from hashlib import sha256
import json
from math import degrees
from pathlib import Path
from shutil import copyfile
from xml.etree import ElementTree as ET

from unienv_sim import Asset, Pose
from unienv_sim.assets import Frame
from unienv_sim.assets._resources import resource_files
from unienv_sim.assets.composition import Composition, CompositionMismatch, Mount

FR3 = "robots/parts/arms/fr3_legacy_local"
ROBOTIQ = "robots/parts/eefs/robotiq_2f85"
ASSEMBLY = "robots/assembled/fr3__robotiq_2f85"
_VERSION = "0.1.0"
_LOCAL_LICENCE = "LicenseRef-Legacy-Local-Only"


def _json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _package(path, package_id, kind, **metadata):
    _json(path / "package.json", {"id": package_id, "version": _VERSION, "kind": kind,
                                 "licenses": {"**": _LOCAL_LICENCE}, **metadata})


def _provenance(legacy, relative):
    return {"source": relative, "source_sha256": sha256((legacy / relative).read_bytes()).hexdigest()}


def _part(root, legacy, package_id, role, relative, frames):
    source, directory = legacy / relative, root / package_id
    directory.mkdir(parents=True)
    model = ET.parse(source)
    for path, file in resource_files(source).items():
        if path == source or (file.suffix.lower() == ".mtl" and not file.exists()):
            continue  # Legacy MJCF supplies its own materials; some OBJ MTLs are absent.
        dst = directory / "assets" / path.relative_to(legacy)
        file.relative_to(legacy)  # Do not stage dependencies outside the named legacy root.
        dst.parent.mkdir(parents=True, exist_ok=True)
        copyfile(file, dst)
    for item in model.findall("./asset/*[@file]"):
        file = (source.parent / item.get("file")).resolve()
        item.set("file", (Path("assets") / file.relative_to(legacy)).as_posix())
    if role == "eef":
        for item in model.iter():
            for key, value in item.attrib.items():
                if value.startswith("g_"):
                    item.set(key, value[2:])  # The assembly supplies the `g_` namespace.
        # Named equalities survive prefixing and strict C9 read-back.
        for item in model.findall("./equality/connect"):
            item.set("name", f"{item.get('body1').partition('_')[0]}_four_bar")
    model.write(directory / "model.xml", encoding="utf-8")
    sources = {"*": "model.xml"}
    metadata = {"attribution": _provenance(legacy, relative)}
    if role == "eef":
        _mjx_hulls(model, directory)
        sources["mjx"] = {"file": "model_mjx.xml", "strict": False}
        metadata["variants"] = {"mjx": {
            "limit": "Reduce the Robotiq collision mesh hulls to make MJX contact processing tractable; visuals and dynamics are unchanged.",
            "generated": {"tool": "unienv_sim_collection.stage_robotiq", "version": "1",
                          "params": {"fibonacci_directions": 48, "axis_directions": 6, "max_vertices": 54}},
        }}
    _package(directory, package_id, role, **metadata)
    _json(directory / "manifest.json", {"name": package_id.rsplit("/", 1)[1], "sources": sources,
                                        "interface": {"role": role, "frames": frames}})
    part = Asset.load(directory)
    if role == "eef":
        _require_robotiq_closure(part.ir)
    return part


def _require_robotiq_closure(ir):
    expected = {(f"{side}_four_bar", f"{side}_follower", f"{side}_coupler", "point") for side in ("left", "right")}
    actual = {(c.name, c.link_a, c.link_b, c.kind) for c in ir.loop_closures}
    drivers = {(c.follower, c.leader, c.multiplier, c.offset) for c in ir.couplings}
    if actual != expected or drivers != {("right_driver_joint", "left_driver_joint", 1., 0.)}:
        raise CompositionMismatch("Robotiq 2F-85 requires both four-bar point closures and the 1:1 driver equality")


def _mjx_hulls(model, directory):
    import mujoco as mj
    import numpy as np
    from scipy.spatial import ConvexHull
    import trimesh

    native = mj.MjModel.from_xml_path(str(directory / "model.xml"))
    geoms = model.findall("./worldbody//geom")
    if len(geoms) != native.ngeom:
        raise ValueError("Robotiq MJCF geom layout differs from the legacy fixture")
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
            hull = trimesh.Trimesh(vertices=vertices, faces=ConvexHull(vertices).simplices)
            hull.fix_normals()
            file = f"mjx/{name}.stl"
            hull.export(directory / file)
            variants[name] = name + "_mjx"
            ET.SubElement(asset, "mesh", {**item.attrib, "name": variants[name], "file": file})
        geom.set("mesh", variants[name])
    model.write(directory / "model_mjx.xml", encoding="utf-8")


def _isaac_usd(asset, directory):
    """Stage a supplied Physics USD; author the driver equality on its joint prims."""
    from pxr import Sdf, Usd, UsdPhysics

    path = asset.export("usd", directory / "isaac", role="physics").path
    stage = Usd.Stage.Open(str(path))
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
    return path.relative_to(directory).as_posix()


def stage(legacy: Path, root: Path) -> Path:
    """Populate an unused local library root and return the staged assembly directory."""
    legacy, root = legacy.resolve(strict=True), root.resolve()
    provenance = _provenance(legacy, "franka_fr3_robotiq_2f85/fr3_robotiq_2f85.xml")
    root.mkdir(parents=True)
    arm = _part(root, legacy, FR3, "arm", "franka_fr3_arm/fr3_arm.xml",
                {"flange": {"link": "fr3_link7", "pose": [0, 0, .107, 1, 0, 0, 0]}})
    hand = _part(root, legacy, ROBOTIQ, "eef", "eef/robotiq_2f85.xml",
                 {"mount": {"link": "fr3_flange"}, "tcp": {"link": "base", "pose": [0, 0, .159, 1, 0, 0, 0]}})
    mount = Mount("eef_arm", "body", "flange", prefix="g_", exclude=(("fr3_link7", "g_base"),))
    frame = Frame("tcp", "g_base", Pose((0, 0, .159)))
    recipe = Composition("body", {"body": arm, "eef_arm": hand}, (mount,), (frame,))
    name = ASSEMBLY.rsplit("/", 1)[1]
    directory = root / ASSEMBLY
    directory.mkdir(parents=True)
    usd = _isaac_usd(Asset.compose(recipe, name=name), directory)
    _package(directory, ASSEMBLY, "assembled", attribution=provenance)
    _json(directory / "composition.json", {"root": recipe.root, "parts": {
        "body": f"local://{FR3}@{_VERSION}", "eef_arm": f"local://{ROBOTIQ}@{_VERSION}",
    }, "mounts": [asdict(mount)], "frames": [asdict(frame)]})
    _json(directory / "manifest.json", {"name": name, "composition": "composition.json", "sources": {
        f"{backend}:physics": usd for backend in ("isaaclab", "isaaclab-newton", "ovphysx")}})
    return directory


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("legacy", type=Path, help="legacy collection assets/robots directory")
    parser.add_argument("root", type=Path, help="new local library root")
    args = parser.parse_args()
    print(stage(args.legacy, args.root))
