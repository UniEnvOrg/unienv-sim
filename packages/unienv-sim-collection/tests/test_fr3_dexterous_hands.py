"""Check the new FR3 hand recipes against a preloaded review cache (no Hub writes)."""
import os
from pathlib import Path
import tomllib

import numpy as np
import pytest

from unienv_sim.assets._kinematics import matrix
from unienv_sim.state.kinematics import link_pose_map
from unienv_sim_collection.embodiments import fr3


_HANDS = (
    ("shadow_dexee", 12, ("g_pad_left", "g_pad_right")),
    ("sharpa_wave_right", 22, ("g_pad_index", "g_pad_middle")),
    ("sharpa_wave_left", 22, ("g_pad_index", "g_pad_middle")),
    ("shadow_hand_left", 18, ("g_ff_distal", "g_mf_distal")),
    ("shadow_hand_right", 18, ("g_ff_distal", "g_mf_distal")),
    ("tetheria_aero_hand_open_right", 11, ("g_pad_index", "g_pad_middle")),
    ("tetheria_aero_hand_open_left", 11, ("g_pad_index", "g_pad_middle")),
    ("leap_v2_adv_right", 17, ("g_pad_index", "g_pad_middle")),
)
_LIBRARY = Path(__file__).resolve().parents[3] / "library/robots/assembled"


def _recipe(hand):
    return tomllib.loads((_LIBRARY / f"fr3__{hand}" / "package.toml").read_text())


@pytest.mark.parametrize("hand", [row[0] for row in _HANDS])
def test_recipe_tier_and_pins(hand):
    parts = _recipe(hand)["composition"]["parts"]
    public = "hf://UniEnvOrg/unienv-sim-assets"
    assert parts["body"] == f"{public}/robots/parts/arms/fr3@0.2.0"
    tier = public + "-nc" if hand == "leap_v2_adv_right" else public
    part = "shadow_dexee_pd" if hand == "shadow_dexee" else hand
    version = tomllib.loads((_LIBRARY.parent / "parts/eefs" / part / "package.toml").read_text())["version"]
    assert parts["eef_arm"] == f"{tier}/robots/parts/eefs/{part}@{version}"


@pytest.mark.parametrize("hand,count,pads", _HANDS)
def test_home_attachment_and_hand_control(hand, count, pads, monkeypatch):
    if not os.getenv("UNIENV_SIM_TEST_FR3_DEXTEROUS_HANDS"):
        pytest.skip("requires the preloaded FR3 dexterous hand recipes")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    embodiment = fr3(hand)
    ir = embodiment.asset.ir
    profile = embodiment.eefs["arm"].hand
    drives = {a.joint for a in ir.actuators if a.command_kind == "position" and a.joint.startswith("g_")}
    assert len(profile.joints) == count and set(profile.joints) == drives
    poses = link_pose_map(ir, ir.keyframes["home"])
    assert all(link in poses for link in profile.pads.values())
    frames = {f.name: matrix(poses[f.link]) @ matrix(f.origin) for f in ir.frames}
    flange, seat = frames["flange"], frames[_recipe(hand)["frame"]["mount_face"]]
    np.testing.assert_allclose(seat[:3, 3], flange[:3, 3], atol=1e-8)
    np.testing.assert_allclose(seat[:3, 2], flange[:3, 2], atol=1e-8)
    np.testing.assert_allclose(flange[:3, 2], [0, 0, -1], atol=1e-8)
    np.testing.assert_allclose(frames["tcp"], frames["g_tcp"], atol=1e-8)
    for name in pads:
        p = frames[name][:3, 3] if name in frames else poses[name].position
        assert p[2] < flange[2, 3] - .1
    if hand == "leap_v2_adv_right":
        joints = {j.name: j.child for j in ir.movable_joints}
        names = [f"g_{finger}_mcpf" for finger in ("index", "middle", "ring", "pinky")]
        tips = [profile.pads[finger] for finger in ("index", "middle", "ring", "pinky")]
        vectors = [np.asarray(poses[tip].position) - poses[joints[joint]].position
                   for joint, tip in zip(names, tips, strict=True)]
        mean = np.mean(vectors, axis=0)
        assert np.dot(mean / np.linalg.norm(mean), [0, 0, -1]) >= np.cos(np.deg2rad(2))


@pytest.mark.parametrize("family", ["allegro", "dex3", "leap_v1"])
def test_renamed_right_hand_recipe_and_control(family):
    from unienv_sim_collection.embodiments import EEFS

    hand = f"{family}_right"
    recipe = _recipe(hand)
    assert recipe["id"] == f"robots/assembled/fr3__{hand}"
    assert recipe["version"] == ("0.5.0" if family == "dex3" else "0.2.0")
    version = recipe["version"]
    assert recipe["composition"]["parts"]["eef_arm"] == f"robots/parts/eefs/{hand}@{version}"
    assert EEFS[hand].hand is not None and family not in EEFS


@pytest.mark.parametrize("family,minor,variant", [
    (family, minor, variant)
    for family, minor in (("wuji2", "0.3"), ("wuji2_3", "0.1"))
    for variant in ("", "cover_", "glove_")
] + [("wuji2", "0.1", "fabric_"), ("wuji2", "0.1", "fabric_glove_")])
@pytest.mark.parametrize("side", ["left", "right"])
def test_wuji_shortcuts_and_mount(family, minor, variant, side, monkeypatch):
    from unienv_sim_collection.embodiments import EEFS, Embodiment
    from unienv_sim_collection.embodiments._profiles import EEF_SEATS

    hand = f"{family}_{variant}{side}"
    recipe = _recipe(hand)
    monkeypatch.setattr(Embodiment, "from_assembled", lambda package, **kw: package)
    assert fr3(hand) == f"robots/assembled/fr3__{hand}@^{minor}"
    assert recipe["version"] == f"{minor}.0"
    part_minor = "0.4" if family == "wuji2" and not variant else minor
    assert recipe["composition"]["parts"]["eef_arm"] == f"robots/parts/eefs/{hand}@{part_minor}.0"
    mount, = recipe["composition"]["mounts"]
    assert mount["pose"]["quat"] == pytest.approx(EEF_SEATS[hand].pose.quat)
    assert mount["exclude"] == [["fr3_link7", "g_mount"]]
    assert family not in EEFS and len(EEFS[hand].hand.joints) == 20
