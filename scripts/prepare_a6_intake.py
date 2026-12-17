"""Prepare only the declared local inputs for the A6 pilot packages (no publish)."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from math import hypot
from pathlib import Path
from struct import Struct, pack, unpack_from
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from unienv_sim_assets.licenses import package_tier
from unienv_sim_assets.spec import read_lock, read_spec


LIBRARY = Path(__file__).resolve().parents[1] / "library"
FR3 = "robots/parts/arms/fr3"
STAND = "robots/parts/mounts/marvin_ccs_696_stand"
PEDESTAL = "robots/parts/mounts/marvin_ccs_696_pedestal"
HEAD_MOUNT = "robots/parts/mounts/marvin_ccs_696_head_mount"
ROBOTIQ_ASSEMBLY = "robots/assembled/fr3__robotiq_2f85"


def checked(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected input bytes: {path}")
    return data


def fit_marvin_arm(source, joints):
    """Apply the fitted drives and coupled wrist limits to a gated arm in controller order."""
    doc = ET.fromstring(source)
    kp = (360, 360, 325, 260, 170, 170, 110)
    kd = (29, 29, 16, 16, 6, 6, 6)
    armature = (.148, .148, .067, .067, .088, .088, .088)
    friction = (.430, .430, 0., 0., .281, .281, .281)
    if doc.find("compiler[@angle='radian']") is None or doc.find("tendon") is not None:
        raise ValueError("Expected an uncoupled Marvin arm in radians")
    # J1–4 used to share one default. Specify all seven explicitly instead.
    for default in doc.findall(".//default/joint"):
        for field in ("armature", "frictionloss", "damping"):
            default.attrib.pop(field, None)
    for name, p, d, inertia, loss in zip(joints, kp, kd, armature, friction, strict=True):
        joint, = doc.findall(f"./worldbody//joint[@name='{name}']")
        drive, = doc.findall(f"./actuator/position[@joint='{name}']")
        joint.attrib.update(armature=f"{inertia:.3f}", frictionloss=f"{loss:.3f}", damping="0")
        drive.attrib.update(kp=str(p), kv=str(d))
    tendons = ET.SubElement(doc, "tendon")
    for suffix, coef in (("a", "1.025"), ("b", "-1.025")):
        fixed = ET.SubElement(tendons, "fixed", name=f"wrist_env_{suffix}", limited="true", range="-1.9024 1.9024")
        ET.SubElement(fixed, "joint", joint=joints[5], coef=coef)
        ET.SubElement(fixed, "joint", joint=joints[6], coef="1")
    ET.indent(doc, space="  ")
    return ET.tostring(doc, encoding="utf-8") + b"\n"


def shade(source, materials):
    """Write visual factors only; a mesh-scoped entry can declare a new material."""
    doc = ET.fromstring(source)
    assets = doc.find("asset")
    for name, row in materials.items():
        material = assets.find(f"material[@name='{name}']")
        if meshes := row.get("meshes"):
            used = set()
            for geom in doc.findall("./worldbody//geom"):
                if geom.get("mesh") in meshes:
                    used.add(geom.get("mesh"))
                    geom.set("material", name)
                    geom.attrib.pop("rgba", None)  # MJCF geom rgba would override the material.
            if used != set(meshes):
                raise ValueError(f"Missing MJCF meshes for {name}: {set(meshes) - used}")
            if material is None:
                material = ET.SubElement(assets, "material", name=name)
        if material is None:
            raise ValueError(f"Missing MJCF material {name}")
        material.set("metallic", str(row["metallic"]))
        material.set("roughness", str(row["roughness"]))
        if "rgba" in row:
            material.set("rgba", " ".join(map(str, row["rgba"])))
    if any(row.get("meshes") for row in materials.values()):
        # The base's legacy arm_white is now unused. Do not report a stale
        # shade that another renderer may accidentally select by name.
        unused = assets.find("material[@name='arm_white']")
        if unused is not None and not doc.findall("./worldbody//geom[@material='arm_white']"):
            assets.remove(unused)
    ET.indent(doc, space="  ")
    return ET.tostring(doc, encoding="utf-8") + b"\n"


_STL_FACET = Struct("<12fH")


def split_wrist_stl(data, seam_y, seam_radius):
    """Partition original facets across the CAD edge loop, without recutting the surface."""
    count, = unpack_from("<I", data, 80)
    if len(data) != 84 + count * _STL_FACET.size:
        raise ValueError("Invalid binary wrist STL length")

    # Weld exactly coincident endpoints for connectivity only. Preserve the
    # original float32 vertices, normals and triangle order in the outputs.
    parents = list(range(count))

    def root(face):
        while face != parents[face]:
            parents[face] = parents[parents[face]]
            face = parents[face]
        return face

    def on_seam(v):
        x, y, z = v
        return abs(y - seam_y) < 1e-6 and seam_radius[0] < hypot(x, z) < seam_radius[1]

    seen, seam, distal = {}, defaultdict(list), []
    for face, facet in enumerate(_STL_FACET.iter_unpack(data[84:])):
        a, b, c = facet[3:6], facet[6:9], facet[9:12]
        distal.append(max(a[1], b[1], c[1]) <= seam_y + 1e-6)
        for u, v in ((a, b), (b, c), (c, a)):
            edge = tuple(sorted((u, v)))
            if on_seam(u) and on_seam(v):
                seam[edge].append(face)
            else:
                parents[root(face)] = root(seen.setdefault(edge, face))

    # The radial step is a complete edge loop. Its two incident faces must
    # land on different materials; the distal hardware follows the flange.
    proximal = {root(i) for i, is_distal in enumerate(distal) if not is_distal}
    is_flange = [root(i) not in proximal for i in range(count)]
    if (not seam or any(n != 2 for n in Counter(v for edge in seam for v in edge).values())
            or any(len(faces) != 2 or is_flange[faces[0]] == is_flange[faces[1]]
                   for faces in seam.values())):
        raise ValueError("Wrist material seam does not separate the CAD faces")

    def stl(selection, label):
        facets = [data[i:i + _STL_FACET.size]
                  for i, metal in zip(range(84, len(data), _STL_FACET.size), is_flange) if metal == selection]
        return label.ljust(80, b"\0") + pack("<I", len(facets)) + b"".join(facets)

    return stl(False, b"UniEnv wrist body"), stl(True, b"UniEnv tool flange")


def wrist_addons(source_dir, spec, locked):
    """Generate the two NC add-on meshes from the checked, unchanged collider."""
    row = spec.attribution.get("visual_flange_split")
    if not row:
        return {}
    name = f"meshes/{row['mesh']}.STL"
    data = checked(source_dir / spec.files[name].removeprefix("intake:"), locked.files[name])
    body, flange = split_wrist_stl(data, row["seam_y"], row["seam_radius"])
    return {f"visual/{row['mesh']}_{part}.STL": data for part, data in (("body", body), ("flange", flange))}


def split_wrist_visuals(source, mesh):
    doc = ET.fromstring(source)
    assets = doc.find("asset")
    body = doc.find(f"./worldbody//body[@name='{mesh}']")
    collider = body.find(f"geom[@mesh='{mesh}']")
    # Group 3 is collision-only. Do not change its mesh, pose or contact
    # attributes. The Link7 inertial element remains completely untouched.
    collider.set("group", "3")
    collider.attrib.pop("material", None)
    for part in ("body", "flange"):
        name = f"{mesh}_{part}"
        ET.SubElement(assets, "mesh", name=name, content_type="model/stl", file=f"visual/{name}.STL", inertia="shell")
        ET.SubElement(body, "geom", name=name, type="mesh", mesh=name, group="2", contype="0", conaffinity="0", mass="0")
    return ET.tostring(doc, encoding="utf-8")


def intake_files(source_dir, spec, locked, *, stand_dir=None, pedestal_dir=None):
    """Yield declared intake files after validating legacy inputs against their pins."""
    unshaded = spec.attribution.get("material_input_sha256", {})
    addons = wrist_addons(source_dir, spec, locked)
    mounts = {STAND: ("stand", stand_dir), PEDESTAL: ("pedestal", pedestal_dir),
              HEAD_MOUNT: ("head_mount", source_dir)}
    for name, source in spec.files.items():
        scheme, _, relative = source.partition(":")
        if scheme != "intake":
            continue
        if name in addons:
            data = addons[name]
        else:
            path = source_dir / relative
            # The NC stand and pedestal retain the E4 notice, not the E4 geometry.
            if spec.id in mounts and name != "LICENSE":
                kind, generated = mounts[spec.id]
                if generated is None:
                    raise ValueError(f"{spec.id} requires --{kind.replace('_', '-')}-dir from make_tianji_{kind}.py")
                path = generated / (f"tianji_{kind}.xml" if name == "model.xml" else name)
            data = checked(path, unshaded.get(name, locked.files[name]))
        if name in unshaded:
            if name == "model.xml" and addons:
                data = split_wrist_visuals(data, spec.attribution["visual_flange_split"]["mesh"])
            data = shade(data, spec.attribution["materials"])
        if name == "model.xml" and spec.id in ("robots/parts/arms/marvin_ccs_696_left",
                                                "robots/parts/arms/marvin_ccs_696_right"):
            data = fit_marvin_arm(data, spec.controllers["arm"]["joints"])
        yield name, relative, data


def prepare(out, *, fr3=None, marvin_ccs_696=None, stand_dir=None, pedestal_dir=None,
            head_mount_dir=None, tier=None, library=LIBRARY):
    """Reproduce the A6 pilot intake or one independent mount."""
    selection = None
    if head_mount_dir is not None:
        if tier == "nc" or any(path is not None for path in (fr3, marvin_ccs_696, stand_dir, pedestal_dir)):
            raise ValueError("--head-mount-dir selects only the public head mount, without any legacy inputs")
        selection = HEAD_MOUNT
    elif pedestal_dir is not None:
        if tier == "public" or fr3 is not None or stand_dir is not None:
            raise ValueError("--pedestal-dir selects only the NC pedestal, not the A6 pilot")
        selection = PEDESTAL
    out = out.resolve()
    if out.exists():
        raise ValueError(f"Use a new intake directory: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent, prefix=".a6-intake-") as temp:
        root = Path(temp) / "intake"
        root.mkdir()
        if selection:
            packages = [library / selection / "package.toml"]
        else:
            packages = sorted(library.rglob("package.toml"))
        for authored in packages:
            spec = read_spec(authored)
            if spec.id in (PEDESTAL, HEAD_MOUNT) and not selection:
                continue  # Not part of the original A6 pilot.
            if spec.id == ROBOTIQ_ASSEMBLY:
                continue  # Separate public intake: prepare_robotiq_intake.py.
            # This helper prepares only the A6 pilot intake, not every
            # later object/fixture that has its own intake workflow.
            robot = spec.id.rsplit("/", 1)[-1]
            if spec.id != FR3 and not (spec.id.startswith("robots/") and robot.startswith("marvin_ccs_696_")):
                continue
            if tier is not None and package_tier(spec.licenses.values()) != tier:
                continue
            locked = read_lock(authored.with_name("package.lock.json"))
            if spec.id == HEAD_MOUNT:
                source_dir, flag = head_mount_dir, "--head-mount-dir"
            elif spec.id == FR3:
                source_dir, flag = fr3, "--fr3-library"
            else:
                source_dir, flag = marvin_ccs_696, "--marvin-ccs-696-library"
            if source_dir is None:
                raise ValueError(f"{spec.id} requires {flag}")
            inputs = intake_files(source_dir, spec, locked, stand_dir=stand_dir, pedestal_dir=pedestal_dir)
            for name, relative, data in inputs:
                if sha256(data).hexdigest() != locked.files[name]:
                    raise ValueError(f"Generated intake differs from package lock: {relative}")
                dest = root / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
        root.rename(out)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--repo", choices=("public", "nc"), help="prepare only one tier (default: both)")
    parser.add_argument("--fr3-library", type=Path, help="local E3 stage with the pinned Menagerie FR3")
    parser.add_argument("--marvin-ccs-696-library", type=Path, help="local E4 stage with the gated Tianji Marvin CCS 696 inputs")
    parser.add_argument("--stand-dir", type=Path, help="measured stand from unienv-genesis make_tianji_stand.py")
    parser.add_argument("--pedestal-dir", type=Path, help="prepare only the NC pedestal from make_tianji_pedestal.py")
    parser.add_argument("--head-mount-dir", type=Path, help="prepare only the public bracket from make_tianji_head_mount.py")
    args = parser.parse_args()
    prepare(args.out, fr3=args.fr3_library, marvin_ccs_696=args.marvin_ccs_696_library,
            stand_dir=args.stand_dir, pedestal_dir=args.pedestal_dir, head_mount_dir=args.head_mount_dir, tier=args.repo)
