"""Offline checks for grasp-pad contact patches and hand selector generations."""
from pathlib import Path
import tomllib
from xml.etree import ElementTree as ET

import pytest
from unienv_sim_collection.embodiments import _FR3_MINOR, _HAND_MINOR


ROBOTS = Path(__file__).resolve().parents[3] / "library/robots"


def _recipe(path):
    return tomllib.loads((path / "package.toml").read_text())


@pytest.mark.parametrize("hand,minor", _HAND_MINOR.items())
def test_short_name_matches_contact_generation(hand, minor):
    part = _recipe(ROBOTS / "parts/eefs" / hand)
    assert part["version"].rsplit(".", 1)[0] == minor
    assert "pad_contact" in part["attribution"]
    recipe = ROBOTS / "assembled" / f"fr3__{hand}"
    if recipe.is_dir():
        assert _recipe(recipe)["version"].rsplit(".", 1)[0] == _FR3_MINOR[hand]


# (geom attribute, suffix, count, patch radius in mm, sliding friction).
# LEAP v2 Adv uses gated XML; its pad patch is checked at intake.
_FINGERS = {
    "allegro_right": [("class", "tip_collision", 4, 12, 1)],
    "franka_hand": [("class", f"fingertip_pad_collision_{i}", 2, 8.5, 1) for i in range(1, 6)],
    "leap_v1_right": [("class", "leap1_tip", 3, 11.07, .5), ("class", "leap1_thumb_tip", 1, 11.1, .5)],
    "robotiq_2f85": [("class", "pad_box1", 2, 11, .7), ("class", "pad_box2", 2, 11, .6)],
    "umi_gripper": [("name", "_finray_collision", 2, 12.6, 1)],
}
for side in ("left", "right"):
    _FINGERS[f"tetheria_aero_hand_open_{side}"] = [("name", "f_tip", 4, 5, .2), ("name", "th_tip", 1, 6, .2)]
    _FINGERS[f"dex3_{side}"] = [("name", "_distal_collision0", 3, 8.85, 1.3)]
    _FINGERS[f"shadow_hand_{side}"] = [("mesh", "_f_distal_pst", 4, 7.21, 1), ("mesh", "_th_distal_pst", 1, 8.93, 1)]
    _FINGERS[f"sharpa_wave_{side}"] = [
        ("name", f"{digit}_fingertip_collision", 1, 9.43065 if digit == "thumb" else 8.06303, 1)
        for digit in ("thumb", "index", "middle", "ring", "pinky")
    ]
    for variant in ("", "cover_", "glove_"):
        for family, thumb, finger in (("wuji2", 8.22, 6.51), ("wuji2_3", 9.21, 7.74)):
            _FINGERS[f"{family}_{variant}{side}"] = [
                ("mesh", f"{digit}_tip_sensor_frame", 1, thumb if digit == "thumb" else finger, 1)
                for digit in ("thumb", "index", "middle", "ring", "pinky")
            ]


@pytest.mark.parametrize("hand", _FINGERS)
def test_only_pad_geoms_resist_twist(hand):
    part = ROBOTS / "parts/eefs" / hand
    root = ET.parse(part / _recipe(part)["sources"]["*"])
    pads = root.findall(".//worldbody//geom[@condim='4']")
    rolling = .001 if hand.startswith("dex3_") else .0001
    for attr, suffix, count, radius, mu in _FINGERS[hand]:
        found = [g for g in pads if g.get(attr, "").endswith(suffix)]
        assert len(found) == count
        for geom in found:
            friction = tuple(map(float, geom.attrib["friction"].split()))
            assert friction == pytest.approx((mu, 2 * mu * radius / 3000, rolling), abs=5e-9)
            pads.remove(geom)
    assert not pads
