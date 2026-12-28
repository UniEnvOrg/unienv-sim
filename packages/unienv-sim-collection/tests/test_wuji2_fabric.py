"""Offline structural checks: fabric is never a physics variant."""
import tomllib
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

_ROBOTS = Path(__file__).resolve().parents[3] / "library/robots"


def _spec(folder):
    return tomllib.loads((folder / "package.toml").read_text())


def _physics(model):
    # Ignore visual-only geoms, compare every other attribute including defaults,
    # controls, inertials, exclusions, keyframes and referenced collision meshes.
    root = ET.fromstring(ET.tostring(model))
    del root.attrib["model"]
    for body in root.iter("body"):
        for geom in body.findall("geom[@group='2']"):
            assert all(geom.get(key) == "0" for key in ("density", "contype", "conaffinity"))
            body.remove(geom)
    used = {geom.get("mesh") for geom in root.iter("geom")}
    asset = root.find("asset")
    for item in list(asset):
        if item.tag != "mesh" or item.get("name") not in used:
            asset.remove(item)
    return ET.canonicalize(ET.tostring(root), strip_text=True)


@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("variant", ["fabric", "fabric_glove"])
def test_visual_only_wuji_variants(side, variant):
    name, padded = f"wuji2_{variant}_{side}", f"wuji2_glove_{side}"
    eefs = _ROBOTS / "parts/eefs"
    model = ET.parse(eefs / name / f"{name}.xml").getroot()
    original = ET.parse(eefs / padded / f"{padded}.xml").getroot()
    assert _physics(model) == _physics(original)
    spec = _spec(eefs / name)
    base = _spec(eefs / padded)
    for key in ("interface", "controllers"):
        assert spec[key] == base[key]
    arm = _ROBOTS / "assembled"
    actual = _spec(arm / f"fr3__{name}")["composition"]
    expected = _spec(arm / f"fr3__{padded}")["composition"]
    expected["parts"]["eef_arm"] = f"{spec['id']}@{spec['version']}"
    assert actual == expected

    split = variant == "fabric_glove"
    visuals = model.findall(".//body/geom[@group='2']")
    materials = [geom.get("material") for geom in visuals]
    assert materials.count("glove") == (21 if split else 0)
    assert materials.count("fabric") == (37 if split else 52)
    mount, = [g for g in visuals if g.get("mesh") == "mount"]
    assert mount.attrib == original.find(".//body/geom[@mesh='mount'][@group='2']").attrib
    assert set(materials) == ({"fabric", "mount_black", "glove"} if split else {"fabric", "mount_black"})
    textures = {t.get("name"): t.get("colorspace") for t in model.findall("asset/texture")}
    assert len(textures) == (6 if split else 3)
    for key in set(materials) - {"mount_black"}:
        layers = model.findall(f"asset/material[@name='{key}']/layer")
        assert {layer.get("role"): textures[layer.get("texture")] for layer in layers} == {
            "rgb": "sRGB", "normal": "linear", "orm": "linear",
        }
