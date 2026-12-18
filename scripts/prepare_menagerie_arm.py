"""Rebuild a bare arm's local intake files from a pinned Menagerie checkout.

Example (from the repo root, upstream contains universal_robots_ur5e/):
    python scripts/prepare_menagerie_arm.py universal_robots_ur5e --upstream /path/to/mujoco_menagerie --intake intake
    unienv-sim-assets stage robots/parts/arms/universal_robots_ur5e --intake intake --out staging --repo public

For kuka_iiwa_14, also place RobotLocomotion/models' iiwa_description/
next to kuka_iiwa_14/ under --upstream (see package.toml for both pins).

No network access. Each package.toml pins every input, including edited meshes.
Only [files] are packaged; untouched upstream files are fetched by stage.
"""
from argparse import ArgumentParser
from dataclasses import dataclass
from hashlib import sha256
import json
from math import radians
from pathlib import Path
from xml.etree import ElementTree as ET

from unienv_sim_assets.spec import read_spec


LIBRARY = Path(__file__).resolve().parents[1] / "library" / "robots/parts/arms"
REV = "c78175e250ba36b0c131b8886bdce64eb77bb22a"
DRAKE_MODELS_REV = "da07bdf71c42d8b37055de871fe83811c4d9a42d"


@dataclass(frozen=True)
class Recipe:
    limits_deg: tuple[tuple[float, float], ...]
    home_pan: float | None = None
    max_torque: tuple[float, ...] | None = None
    armature: tuple[float, ...] | None = None
    base_z: float | None = None
    visual_material: str | None = None
    exclude_pair: tuple[str, str] | None = None
    visual_hulls: tuple[str, ...] = ()


_TURN = (-360, 360)
RECIPES = {
    "universal_robots_ur5e": Recipe((_TURN, _TURN, (-180, 180), _TURN, _TURN, _TURN),
                                    home_pan=2.8756846814886012, visual_hulls=("wrist_2_link", "wrist_3_link")),
    "ufactory_xarm7": Recipe(
        (_TURN, (-117, 116), _TURN, (-6, 225), _TURN, (-97, 180), _TURN),
        max_torque=(163.2, 163.2, 81.6, 81.6, 81.6, 30.6, 30.6),
        base_z=0.0,
    ),
    "kinova_gen3_7dof": Recipe(
        (_TURN, (-128.9, 128.9), _TURN, (-147.8, 147.8), _TURN, (-120.3, 120.3), _TURN),
        max_torque=(54, 54, 54, 54, 34, 34, 34),
        visual_material="gen3_finish",
        exclude_pair=("base_link", "shoulder_link"),
    ),
    "kuka_iiwa_14": Recipe(
        ((-170, 170), (-120, 120), (-170, 170), (-120, 120), (-170, 170), (-120, 120), (-175, 175)),
        max_torque=(320, 320, 176, 176, 110, 40, 40),
        visual_hulls=("link7",),
        # Drake rotor inertia reflected through the reduction (see attribution).
        armature=(3.38176, 3.38176, 3.38176, 3.38176, 1.321, 1.16224, 1.16224),
    ),
}


def digest(data):
    return sha256(data).hexdigest()


def checked(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"SHA-256 mismatch for pinned input {path}")
    return data


def clean_obj(data):
    # Only OBJs explicitly included as edited inputs have dangling material
    # references. Their mesh-scoped MJCF materials are authoritative.
    kept = [line for line in data.splitlines(keepends=True)
            if line.split(maxsplit=1)[:1] not in ([b"mtllib"], [b"usemtl"])]
    cleaned = b"".join(kept)
    if cleaned == data:
        raise ValueError("Unmodified meshes must stay external")
    return cleaned


def derive_xml(data, recipe, spec):
    doc = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    compiler = doc.find("compiler")
    if compiler.get("angle") != "radian" or doc.find("tendon") is not None or doc.find("equality") is not None:
        raise ValueError("Expected a bare uncoupled arm in radians")
    meshdir = compiler.attrib.pop("meshdir")
    for mesh in doc.findall("./asset/mesh"):
        path = f"{meshdir}/{mesh.attrib['file']}"
        if path not in spec.attribution["input_sha256"]:
            raise ValueError(f"Unpinned mesh: {path}")
        mesh.set("file", path)

    if recipe.base_z is not None:
        root, = doc.findall("./worldbody/body")
        x, y, _ = root.attrib["pos"].split()
        root.set("pos", f"{x} {y} {recipe.base_z}")

    for key in doc.findall("./keyframe/key"):
        qpos = key.attrib["qpos"].split()
        if "ctrl" in key.attrib:
            if list(map(float, key.attrib.pop("ctrl").split())) != list(map(float, qpos)):
                raise ValueError(f"Cannot derive keyframe targets from qpos: {key.get('name')}")
        if recipe.home_pan is not None and key.get("name") == "home":
            qpos[0] = str(recipe.home_pan)
            key.set("qpos", " ".join(qpos))

    names = spec.controllers["arm"]["joints"]
    armatures = recipe.armature if recipe.armature is not None else (None,) * len(names)
    for name, limits, drive, armature in zip(names, recipe.limits_deg, doc.find("actuator"), armatures, strict=True):
        joint, = doc.findall(f"./worldbody//joint[@name='{name}']")
        if drive.get("joint") != name:
            raise ValueError(f"Unexpected actuator order at {name}")
        interval = " ".join(str(radians(v)) for v in limits)
        if armature is not None:
            joint.set("armature", str(armature))
        joint.set("range", interval)
        drive.set("ctrlrange", interval)

    if recipe.max_torque is not None:
        for drive, torque in zip(doc.find("actuator"), recipe.max_torque, strict=True):
            drive.set("forcerange", f"{-torque} {torque}")

    if recipe.exclude_pair is not None:
        # A static base is welded to world and misses MuJoCo's automatic
        # adjacent-link filter. Its hull otherwise locks Gen3 joint 1.
        base, shoulder = recipe.exclude_pair
        ET.SubElement(ET.SubElement(doc, "contact"), "exclude", body1=base, body2=shoulder)

    for link in recipe.visual_hulls:
        # Use each visual mesh's convex hull instead of oversized wrist proxies.
        wrist, = doc.findall(f".//body[@name='{link}']")
        proxies = [g for g in wrist.findall("geom") if g.get("class") in {"collision", "eef_collision"}]
        visuals = wrist.findall("geom[@class='visual']")
        if not proxies or not visuals:
            raise ValueError(f"Expected visual meshes and collision proxies on {link}")
        start = list(wrist).index(proxies[0])
        for proxy in proxies:
            wrist.remove(proxy)
        for i, visual in enumerate(visuals):
            wrist.insert(start + i, ET.Element("geom", {"class": "collision", "type": "mesh",
                                                       "mesh": visual.attrib["mesh"]}))

    if recipe.visual_material is not None:
        # Gen3 declares a single RGBA on its visual default, not an asset
        # material. Promote it for PBR, leaving the collision default alone.
        visual, = doc.findall("./default/default[@class='visual']/geom")
        ET.SubElement(doc.find("asset"), "material", name=recipe.visual_material, rgba=visual.attrib.pop("rgba"))
        visual.set("material", recipe.visual_material)

    return doc


def prepare(arm, upstream, intake):
    spec = read_spec(LIBRARY / arm / "package.toml")
    source, *additional = spec.external
    notice = None
    if source.rev != REV or source.url != "github:google-deepmind/mujoco_menagerie":
        raise ValueError("Wrong Menagerie pin")
    xml = spec.sources["*"]
    hashes = spec.attribution["input_sha256"]
    # visual/ holds generated files, not additional upstream dependencies.
    local_inputs = [name for name in spec.files if not name.startswith("visual/")]
    paths = {name: upstream / source.path / name for name in (*local_inputs, *source.include)}
    if arm == "kuka_iiwa_14":
        notice, = additional
        if notice.rev != DRAKE_MODELS_REV or notice.url != "github:RobotLocomotion/models":
            raise ValueError("Wrong Drake models pin")
        for name in notice.include:
            paths[name] = upstream / notice.path / name
    elif additional:
        raise ValueError("Unexpected additional external source")
    if hashes.keys() != paths.keys() or hashes[xml] != spec.attribution["source_sha256"]:
        raise ValueError("Expected one input pin per file")
    inputs = {name: checked(paths[name], pin) for name, pin in hashes.items()}
    doc = derive_xml(inputs[xml], RECIPES[arm], spec)
    outputs = {}
    if arm == "kinova_gen3_7dof":
        from _gen3_visuals import apply_finish

        outputs.update(apply_finish(doc, inputs))
    if arm == "ufactory_xarm7":
        from _arm_finishes import apply_finishes
        ET.SubElement(doc.find("asset"), "material", name="collar")
        apply_finishes(doc, inputs, outputs, r1=False)
    for name, row in spec.attribution["materials"].items():
        material, = doc.findall(f"./asset/material[@name='{name}']")
        for field in ("metallic", "roughness"):
            material.set(field, str(row[field]))
        for field in ("rgba", "specular", "shininess"):
            if field in row:
                material.set(field, str(row[field]))
    ET.indent(doc, space="  ")
    outputs[xml] = ET.tostring(doc, encoding="utf-8") + b"\n"
    for name in local_inputs:
        if name.endswith(".obj"):
            outputs[name] = clean_obj(inputs[name])
    if set(outputs) != set(spec.files) or set(outputs) != set(spec.attribution["modified"]):
        raise ValueError("Derived output inventory differs from package declaration")

    root = intake / spec.id
    root.mkdir(parents=True, exist_ok=False)
    for name, data in outputs.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    record = {"id": spec.id, "version": str(spec.version), "revision": REV, "upstream": source.path,
              "inputs": hashes, "edits": spec.attribution["text"],
              "outputs": {name: digest(data) for name, data in outputs.items()}}
    if notice is not None:
        record["notices"] = {"url": notice.url, "revision": notice.rev, "upstream": notice.path,
                             "files": notice.include}
    (root / "provenance.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return root


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=RECIPES)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--intake", type=Path, required=True)
    args = parser.parse_args()
    print(prepare(args.arm, args.upstream, args.intake))
