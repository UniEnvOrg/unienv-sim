"""Pinned Marvin hand recipes and their portable controls."""
import os
from pathlib import Path
import tomllib

import pytest

from unienv_sim_collection.embodiments import EEFS, marvin_ccs_696
from unienv_sim_collection.embodiments._marvin import PARTS, wrist_pose


_FAMILIES = {"franka_hand": 2, "sharpa_wave": 22, "dex3": 7, "wuji2": 20, "shadow_hand": 18}
_PACKAGE_ROOT = Path(__file__).resolve().parents[3] / "library/robots/assembled"


@pytest.mark.parametrize("family", _FAMILIES)
def test_marvin_authored_pairing(family):
    for part in PARTS[family]:
        eef = EEFS[part.split("@")[0]]
        assert len((eef.hand or eef.gripper).joints) == _FAMILIES[family]
    path = _PACKAGE_ROOT / f"marvin_ccs_696_dual__{family}" / "package.toml"
    data = tomllib.loads(path.read_text())
    if family in {"dex3", "sharpa_wave"}:
        assert data["version"] == ("0.1.3" if family == "dex3" else "0.1.2")
        right_version = "0.1.1" if family == "dex3" else "0.1.0"
        assert PARTS[family][1] == f"{family}_right@^{right_version}"
    assert data["licenses"]["**"] == "LicenseRef-Tianji-Marvin"
    recipe = data["composition"]
    assert recipe["parts"]["body"].endswith("-nc/robots/assembled/marvin_ccs_696_dual@0.1.1")
    frames = {frame["name"]: (frame["link"], frame["origin"]) for frame in recipe["frames"]}
    for i, (side, mount) in enumerate(zip(("left", "right"), recipe["mounts"], strict=True)):
        part, caret = PARTS[family][i].split("@^")
        assert recipe["parts"][f"eef_{side}"].endswith(f"unienv-sim-assets/robots/parts/eefs/{part}@{caret}")
        assert mount["at"] == f"flange_{side}"
        assert tuple(mount["pose"]["position"]) == wrist_pose(family, side).position
        assert mount["pose"]["quat"] == pytest.approx(wrist_pose(family, side).quat)
        assert frames[f"{side}_palm"] == frames[f"{side}_tcp"]


@pytest.mark.parametrize("family", _FAMILIES)
def test_marvin_cached_rig_controls(family):
    if not os.getenv("UNIENV_SIM_TEST_MARVIN_HANDS"):
        pytest.skip("requires the exact NC Marvin recipes and public parts in the asset cache")
    rig = marvin_ccs_696(family, family, name="tianji")
    ir = rig.asset.ir
    assert set(rig.arms) == set(rig.eefs) == {"left", "right"}
    actuators = {drive.joint: drive for drive in ir.actuators}
    frames = {frame.name: (frame.link, frame.origin) for frame in ir.frames}
    exclusions = {frozenset(pair) for pair in ir.collision_filter.exclude_pairs}
    for side in ("left", "right"):
        assert rig.frames[side] == f"{side}_tcp"
        assert frames[f"{side}_palm"] == frames[f"{side}_tcp"]
        assert rig.flanges[side] == f"flange_{side}"
        assert len(rig.arms[side].joints) == 7
        eef = rig.eefs[side]
        control = eef.hand or eef.gripper
        assert len(control.joints) == _FAMILIES[family]
        assert all(actuators[j].kind == "position" for j in control.joints)
        assert tuple(drive.joint for drive in ir.actuators if drive.joint in control.joints) == control.joints
        hand = rig.asset.composition.parts[f"eef_{side}"]
        wrist = hand.interface.frames["mount"].link
        for i in (6, 7):
            assert frozenset((f"{side}_Link{i}_{side[0].upper()}", f"{side}_g_{wrist}")) in exclusions
        if eef.gripper:
            assert eef.gripper.scale == pytest.approx((-.02, -.02))
            assert eef.gripper.offset == pytest.approx((.02, .02))
            assert all(actuators[j].kp == 3000. for j in control.joints)
    assert len(ir.couplings) == {"franka_hand": 2, "shadow_hand": 8}.get(family, 0)


def test_marvin_mixed_and_bare_wrist():
    if not os.getenv("UNIENV_SIM_TEST_MARVIN_HANDS"):
        pytest.skip("requires the Marvin and EEF assets in the asset cache")
    rig = marvin_ccs_696(left="franka_hand", right="dex3")
    assert rig.eefs["left"].gripper is not None
    assert len(rig.eefs["right"].hand.joints) == 7
    passive = marvin_ccs_696(left="dex3", right=None)
    assert set(passive.eefs) == {"left"}
    assert passive.frames["right"] == "flange_right"
    assert len(passive.arms["right"].joints) == 7


def test_marvin_public_policy_keeps_nc_body_gated():
    from unienv_sim_assets import resolve
    from unienv_sim_assets.licenses import LicensePolicy, LicensePolicyError

    selector = "hf://UniEnvOrg/unienv-sim-assets-nc/robots/assembled/marvin_ccs_696_dual@^0.1.1"
    with pytest.raises(LicensePolicyError):
        resolve(selector, offline=True, policy=LicensePolicy(public_only=True))


@pytest.mark.parametrize(('part', 'approach', 'opening'), [
    ('sharpa_wave_left', '+z', '-y'), ('dex3_left', '+x', '-y'),
    ('shadow_hand_left', '+z', '-x'), ('shadow_hand_right', '+z', '+x'),
])
def test_marvin_public_hand_axes_match_canonical_geometry(part, approach, opening):
    if not os.getenv("UNIENV_SIM_TEST_MARVIN_HANDS"):
        pytest.skip("requires the audited public EEF packages in the asset cache")
    from unienv_sim.assets.manifest import read_local_package
    from unienv_sim_assets import load
    from unienv_sim_assets.publish.frame import inspect

    pid = f"robots/parts/eefs/{part}"
    version = tomllib.loads((_PACKAGE_ROOT.parent / "parts/eefs" / part / "package.toml").read_text())["version"]
    asset = load(f"hf://UniEnvOrg/unienv-sim-assets/{pid}@{version}")
    _, package = read_local_package(asset.manifest.path.parent)
    findings = inspect(asset, "eef", package["frame"], package_id=pid)
    assert findings["checks"]["approach"]["status"] == "passed", findings
    assert findings["checks"]["open"]["status"] == "passed", findings
    assert findings["inferred"]["approach"]["nearest_axis"] == approach
    assert findings["inferred"]["open"]["nearest_axis"] == opening
