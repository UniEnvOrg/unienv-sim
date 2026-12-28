"""Pinned Marvin hand recipes and their portable controls."""
import os
from pathlib import Path
import tomllib

import pytest

from unienv_sim_collection.embodiments import EEFS, marvin_ccs_696, marvin_ccs_696_command_latency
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
    assert data["version"] == {"dex3": "0.7.0", "sharpa_wave": "0.5.0", "wuji2": "0.5.0"}.get(family, "0.4.0")
    if family in {"dex3", "sharpa_wave"}:
        version = "0.5.0" if family == "dex3" else "0.3.0"
        assert PARTS[family][1] == f"{family}_right@^{version}"
    assert data["licenses"]["**"] == "LicenseRef-Tianji-Marvin"
    recipe = data["composition"]
    assert "overrides" not in recipe
    assert recipe["parts"]["body"].endswith("-nc/robots/assembled/marvin_ccs_696_dual@0.2.0")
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
            assert all(actuators[j].kp == 20000. for j in control.joints)
    assert len(ir.couplings) == {"franka_hand": 2, "shadow_hand": 8}.get(family, 0)


@pytest.mark.parametrize("family", ["wuji2", "dex3", "sharpa_wave", "shadow_hand"])
def test_marvin_palms_down_at_zero(family):
    if not os.getenv("UNIENV_SIM_TEST_MARVIN_HANDS"):
        pytest.skip("requires the Marvin and dexterous hand packages in the asset cache")
    from unienv_sim.assets._kinematics import matrix
    from unienv_sim.state.kinematics import link_pose_map

    ir = marvin_ccs_696(family, family).asset.ir
    poses = link_pose_map(ir, {joint.name: 0. for joint in ir.movable_joints})
    for side, sign in (("left", 1), ("right", -1)):
        # In the Marvin base frame the fingers extend laterally (+Z of the
        # hand) and flex down (+X of the hand), not toward the front.
        frame = next(f for f in ir.frames if f.name == f"{side}_palm")
        palm = matrix(poses[frame.link]) @ matrix(frame.origin)
        assert palm[:3, 2] == pytest.approx((0., sign, 0.), abs=2e-5)
        assert palm[:3, 0] == pytest.approx((0., 0., -1.), abs=2e-5)


def test_marvin_split_latency_matches_one_node(monkeypatch):
    if not os.getenv("UNIENV_SIM_TEST_MARVIN_HANDS"):
        pytest.skip("requires the exact NC Marvin recipe and public parts in the asset cache")
    pytest.importorskip("mujoco")
    import numpy as np
    from unienv_sim import SceneSpec, make_env, make_world
    from unienv_sim.nodes import ActuatorTargetNode, CommandLatency
    from unienv_sim.state import fields as f

    rig = marvin_ccs_696("wuji2", "wuji2", name="tianji")
    bus = {"delay_s": .011, "jitter": {"kind": "uniform", "width_s": .002}}
    specs = {"arms.left": bus, "arms.right": bus}

    def run(split):
        world = make_world(SceneSpec(.02), physics="mujoco", num_envs=2)
        handle = rig.attach(world, keyframe=None)
        entity = handle.entity
        if split:
            nodes = [marvin_ccs_696_command_latency(world, handle),
                     CommandLatency(world, entity, {"hands": .024}, embodiment=rig, name="hands")]
        else:
            nodes = [CommandLatency(world, entity, {**specs, "hands": .024}, embodiment=rig)]
        drive = ActuatorTargetNode(world, "drive", entity)
        trace = []
        with make_env(world, [drive, *nodes]) as env:
            env.reset(seed=73)
            stage = world.stage_targets

            def capture(selection, values, *, switch_tick):
                assert selection == (entity, "position", list(range(54)))
                trace.extend([values.copy(), switch_tick.copy()])
                stage(selection, values, switch_tick=switch_tick)

            monkeypatch.setattr(world, "stage_targets", capture)
            rng = np.random.default_rng(14)
            for _ in range(3):
                env.step(rng.uniform(-.05, .05, (2, 54)).astype(np.float32))
                trace.append(world.state()[entity][f.JOINT_POS].copy())
        assert len(trace) == 9
        return trace

    for actual, expected in zip(run(True), run(False), strict=True):
        np.testing.assert_array_equal(actual, expected)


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

    selector = "hf://UniEnvOrg/unienv-sim-assets-nc/robots/assembled/marvin_ccs_696_dual@^0.2.0"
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


def test_marvin_optional_command_latency(monkeypatch):
    if not os.getenv("UNIENV_SIM_TEST_MARVIN_HANDS"):
        pytest.skip("requires cached Marvin and Wuji2 packages")
    pytest.importorskip("mujoco")
    import numpy as np
    from unienv_sim import SceneSpec, make_env, make_world
    from unienv_sim.scene import PhysicsSpec
    from unienv_sim.state.fields import ACTUATOR_TARGET_POS

    # Pour's control rate and fine-contact physics timestep.
    dt = 1 / 15
    physics = PhysicsSpec(backends={"mujoco": {"adapter": {"timestep": dt / 68}}})
    rig = marvin_ccs_696()
    for enabled in (False, True):
        world = make_world(SceneSpec(dt, physics=physics), physics="mujoco", num_envs=2, seed=7)
        handle = rig.attach(world, disable_gravity=True)
        nodes = list(handle.nodes(action="joint", observe=("joints",)))
        if enabled:
            delay = marvin_ccs_696_command_latency(world, handle)
            assert delay.name == "marvin_ccs_696_arm_latency"
            nodes.append(delay)
        with make_env(world, nodes, direct_return=False) as env:
            env.reset(seed=7)
            old = world.state()[handle.entity][ACTUATOR_TARGET_POS].copy()
            trace = []
            step = world.step

            def capture():
                result = step()
                trace.append(world.state()[handle.entity][ACTUATOR_TARGET_POS].copy())
                return result

            monkeypatch.setattr(world._composed_world, "step", capture)
            env.step({k: np.full(env.action_space[k].shape, .1, np.float32) for k in env.action_space.keys()})
            assert len(trace) == 68
            if not enabled:
                assert handle.entity not in world.build_report().get("command_latency", {})
                np.testing.assert_array_equal(trace[0], trace[-1])
                continue
            arm_ticks = []
            # Scatter the node's columns into entity order; unclaimed hands switch immediately.
            expected = np.zeros_like(old, dtype=int)
            expected[:, list(delay.indices.values())] = delay.switch_tick
            np.testing.assert_array_equal(delay.switch_tick, np.ceil(delay.requested_s / world.world_timestep))
            np.testing.assert_array_equal(np.count_nonzero(expected, axis=1), 14)
            for side in ("left", "right"):
                ids = [i for i, a in enumerate(rig.asset.ir.actuators) if a.joint in rig.arms[side].joints]
                ticks = expected[:, ids]
                assert ticks.shape == (2, 7) and np.all(ticks == ticks[:, :1])
                assert np.all((ticks >= 10) & (ticks <= 14))
                arm_ticks.append(ticks)
            assert np.any(arm_ticks[0] != arm_ticks[1])
            for k, row in enumerate(trace):
                np.testing.assert_array_equal(row, np.where(expected <= k, trace[-1], old))
