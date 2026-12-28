"""Keep the hosted scalar finishes consistent across native EEF sources."""
from pathlib import Path
import tomllib
from xml.etree import ElementTree as ET

import pytest

from unienv_sim.assets._mujoco_material import classic_metal


_EEFS = Path(__file__).resolve().parents[3] / "library/robots/parts/eefs"
_WUJI2_VARIANTS = {
    f"{family}_{variant}{side}": (27, bare_mass) if not variant else (48, bare_mass + .0958)
    for family, bare_mass in (("wuji2", .6923284), ("wuji2_3", .6874))
    for variant in ("", "cover_", "glove_") for side in ("left", "right")
}
_HOSTED_MJCF = (
    "allegro_right", "aloha_gripper", "dex3_left", "dex3_right", "franka_hand", "leap_v1_right",
    "robotiq_2f85", "shadow_dexee", "shadow_dexee_pd", "shadow_hand_left", "shadow_hand_right",
    "sharpa_wave_left", "sharpa_wave_right", "tetheria_aero_hand_open_left",
    "tetheria_aero_hand_open_right", "umi_gripper", *_WUJI2_VARIANTS,
)


@pytest.mark.parametrize("name", _HOSTED_MJCF)
def test_eef_materials_match_attribution(name):
    root = _EEFS / name
    spec = tomllib.loads((root / "package.toml").read_text())
    attribution = spec["attribution"]
    assert attribution["material_reference"].startswith("https://")
    finishes = attribution["materials"]
    for source in spec["sources"].values():
        path = source if isinstance(source, str) else source["file"]
        model = ET.parse(root / path)
        trees = [model, *(ET.parse(root / node.attrib["file"]) for node in model.iter("include"))]
        materials = {m.attrib["name"]: m for tree in trees for m in tree.iter("material") if "name" in m.attrib}
        for key, finish in finishes.items():
            mat = materials[key].attrib
            assert list(map(float, mat["rgba"].split())) == finish["base_color_linear"]
            metal, rough = float(mat["metallic"]), float(mat["roughness"])
            assert (metal, rough) == (finish["metallic"], finish["roughness"])
            if metal:
                legacy = tuple(float(mat[attr]) for attr in ("specular", "shininess", "reflectance"))
                assert legacy == pytest.approx(classic_metal(metal, rough)[1:], abs=1e-6)
        # A geom RGBA can override the named material on import. In particular,
        # ALOHA's rail must not inherit the black colour of its visual class.
        defaults = {
            node.attrib["class"]: geom.attrib
            for tree in trees for node in tree.iter("default")
            if "class" in node.attrib and (geom := node.find("geom")) is not None
        }
        for tree in trees:
            for geom in tree.iter("geom"):
                attrs = defaults.get(geom.get("class"), {}) | geom.attrib
                key = attrs.get("material")
                if attrs.get("group") == "5" and attrs.get("rgba") == "0 0 0 0":
                    # Sharpa retains two non-contact originals for their mass integrals.
                    assert name.startswith("sharpa_wave_") and float(attrs["mass"]) > 0
                    assert attrs["contype"] == attrs["conaffinity"] == "0"
                    continue
                if key in finishes and "rgba" in attrs:
                    assert list(map(float, attrs["rgba"].split())) == finishes[key]["base_color_linear"]


@pytest.mark.parametrize("name", _WUJI2_VARIANTS)
def test_wuji2_appearance_includes_vendor_bodies(name):
    # Cover and Glove are distinct physical models, not repaints of Bare.
    model = ET.parse(_EEFS / name / f"{name}.xml")
    inertials = model.findall(".//body/inertial")
    count, mass = _WUJI2_VARIANTS[name]
    assert len(inertials) == count
    assert sum(float(i.attrib["mass"]) for i in inertials) == pytest.approx(mass)
    nails = model.findall(".//geom[@material='graphite_nail']")
    assert len(nails) == (5 if name.startswith(("wuji2_3_cover_", "wuji2_3_glove_")) else 0)
    assert len(model.findall("./actuator/position")) == 20
