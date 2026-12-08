"""Prepare only the declared local inputs for the A6 pilot packages (no publish)."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from xml.etree import ElementTree as ET

from unienv_sim_assets.spec import read_lock, read_spec


LIBRARY = Path(__file__).resolve().parents[1] / "library"
FR3 = "robots/parts/arms/fr3"
STUDIO = "hdri/studio_small_09"


def checked(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected input bytes: {path}")
    return data


def shade(source, materials, *, marvin_base):
    """Edit only MJCF material entries and the previously inline white base colour."""
    doc = ET.fromstring(source)
    seen = set()
    for material in doc.findall("./asset/material"):
        name = material.get("name")
        if name in materials:
            row = materials[name]
            material.set("metallic", str(row["metallic"]))
            material.set("roughness", str(row["roughness"]))
            seen.add(name)
    if seen != materials.keys():
        raise ValueError(f"Missing MJCF materials: {materials.keys() - seen}")
    if marvin_base:
        for geom in doc.findall(".//geom[@mesh='BASE_696']"):
            geom.set("material", "arm_white")
            geom.attrib.pop("rgba", None)
    ET.indent(doc, space="  ")
    return ET.tostring(doc, encoding="utf-8") + b"\n"


def prepare(out, *, fr3=None, marvin=None, hdri=None, tier=None, library=LIBRARY):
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
            is_nc = "LicenseRef-Tianji-Marvin" in spec.licenses.values()
            if tier is not None and is_nc != (tier == "nc"):
                continue
            locked = read_lock(authored.with_name("package.lock.json"))
            unshaded = spec.attribution.get("material_input_sha256", {})
            for name, source in spec.files.items():
                scheme, _, relative = source.partition(":")
                if scheme != "intake":
                    continue
                if spec.id == STUDIO:
                    if hdri is None:
                        with urlopen(spec.attribution["file"], timeout=30) as response:
                            data = response.read(8 * 1024 * 1024)
                    else:
                        data = hdri.read_bytes()
                    if sha256(data).hexdigest() != spec.attribution["sha256"]:
                        raise ValueError("Studio Small 09 differs from the pinned asset-card HDRI")
                else:
                    source_dir = fr3 if spec.id == FR3 else marvin
                    if source_dir is None:
                        flag = "--fr3-library" if spec.id == FR3 else "--marvin-library"
                        raise ValueError(f"{spec.id} requires {flag}")
                    incoming = source_dir / relative
                    data = checked(incoming, unshaded.get(name, locked.files[name]))
                    if name in unshaded:
                        data = shade(data, spec.attribution["materials"], marvin_base=spec.id.endswith("/marvin_base"))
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
    parser.add_argument("--marvin-library", type=Path, help="local E4 stage with the gated Marvin inputs")
    parser.add_argument("--hdri", type=Path, help="local copy of the pinned 2K HDRI (otherwise downloaded)")
    args = parser.parse_args()
    prepare(args.out, fr3=args.fr3_library, marvin=args.marvin_library, hdri=args.hdri, tier=args.repo)
