"""Prepare only the declared local inputs for the A6 pilot packages (no publish)."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from unienv_sim_assets.licenses import package_tier
from unienv_sim_assets.spec import read_lock, read_spec


LIBRARY = Path(__file__).resolve().parents[1] / "library"
FR3 = "robots/parts/arms/fr3"
ROBOTIQ_ASSEMBLY = "robots/assembled/fr3__robotiq_2f85"


def checked(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected input bytes: {path}")
    return data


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


def prepare(out, *, fr3=None, marvin_ccs_696=None, tier=None, library=LIBRARY):
    """Reproduce a locked intake from an E3 FR3 stage and an E4 NC stage."""
    out = out.resolve()
    if out.exists():
        raise ValueError(f"Use a new intake directory: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent, prefix=".a6-intake-") as temp:
        root = Path(temp) / "intake"
        root.mkdir()
        for authored in sorted(library.rglob("package.toml")):
            spec = read_spec(authored)
            if spec.id == ROBOTIQ_ASSEMBLY:
                continue  # Separate public intake: prepare_robotiq_intake.py.
            # This helper prepares only the A6 pilot intake, not every
            # later object/fixture that has its own intake workflow.
            robot = spec.id.rsplit("/", 1)[-1]
            if spec.id != FR3 and not (spec.id.startswith("robots/") and
                                      (robot.startswith("marvin_ccs_696_") or robot == "tianji_stand")):
                continue
            if tier is not None and package_tier(spec.licenses.values()) != tier:
                continue
            locked = read_lock(authored.with_name("package.lock.json"))
            unshaded = spec.attribution.get("material_input_sha256", {})
            for name, source in spec.files.items():
                scheme, _, relative = source.partition(":")
                if scheme != "intake":
                    continue
                source_dir = fr3 if spec.id == FR3 else marvin_ccs_696
                if source_dir is None:
                    flag = "--fr3-library" if spec.id == FR3 else "--marvin-ccs-696-library"
                    raise ValueError(f"{spec.id} requires {flag}")
                incoming = source_dir / relative
                data = checked(incoming, unshaded.get(name, locked.files[name]))
                if name in unshaded:
                    data = shade(data, spec.attribution["materials"])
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
    args = parser.parse_args()
    prepare(args.out, fr3=args.fr3_library, marvin_ccs_696=args.marvin_ccs_696_library, tier=args.repo)
