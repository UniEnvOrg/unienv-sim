"""Unitree R1-D: offline authoring checks plus opt-in package acceptance."""
import json
import os
import tomllib
from contextlib import closing
from pathlib import Path

import numpy as np
import pytest
from unienv_sim import Pose, SceneSpec, make_env, make_world
from unienv_sim.assets.overrides import ActuatorOverride, AssetOverrides, JointOverride
from unienv_sim.conformance.scenes import initialize
from unienv_sim.state import fields
from unienv_sim_collection.embodiments import ARMS, R1D_PARK, R1D_SLOTS, Embodiment, assemble, r1d
from unienv_sim_collection.embodiments._profiles import (
    A50_ADAPTERS, ARM_EEF_SEATS, BODY_GROUPS, EEFS, EEF_SEATS, R1D_ID, R1D_SEAT_OVERLAPS, R1D_SUPPORTED_EEFS,
)


PART = f"robots/parts/arms/{R1D_ID}"
RECIPE = f"robots/assembled/{R1D_ID}__dex3"
STAGES = ("lift_stage1_joint", "lift_stage2_joint")
packages = pytest.mark.skipif(not os.getenv("UNIENV_SIM_TEST_R1D"), reason="requires R1-D and Dex3 packages")


def test_r1d_profiles_match_packages():
    library = Path(__file__).resolve().parents[3] / "library"
    body = tomllib.loads((library / PART / "package.toml").read_text())
    recipe = tomllib.loads((library / RECIPE / "package.toml").read_text())["composition"]
    assert set(EEFS) == set(R1D_SUPPORTED_EEFS) | R1D_SEAT_OVERLAPS.keys() | A50_ADAPTERS.keys()
    assert set(R1D_SLOTS) == {0, 1, 12, 13, *range(15, 31)}
    assert BODY_GROUPS[R1D_ID]["lift"].joints == STAGES
    assert BODY_GROUPS[R1D_ID]["lift"].coupled
    for side, start, arm, mount in zip(("left", "right"), (15, 22), ARMS[R1D_ID], recipe["mounts"], strict=True):
        assert arm.flange == "a50_assumed" and arm.flange_frame == mount["at"] == f"flange_{side}"
        assert arm.joints == tuple(R1D_SLOTS[i] for i in range(start, start + 7))
        assert list(arm.joints) == body["controllers"][f"{side}_arm"]["joints"]
        assert len(R1D_PARK[side]) == 7
        frame = body["interface"]["frames"][arm.flange_frame]
        assert frame["pose"][:3] == [.0485, -.003 if side == "left" else .003, .020]
        seat = ARM_EEF_SEATS[R1D_ID, f"dex3_{side}"]
        assert seat.pose == Pose(quat=tuple(frame["pose"][3:]))
        assert mount["pose"] == {"position": list(seat.pose.position), "quat": list(seat.pose.quat)}
        prefix = mount["prefix"]
        assert mount["exclude"] == [[frame["link"], prefix + link] for link in seat.exclude]
        assert not seat.overrides
        assert recipe["parts"]["eef_" + side].endswith(f"dex3_{side}@0.5.0")
    assert "overrides" not in recipe


def test_r1d_unsupported_modes():
    with pytest.raises(ValueError, match="mobile-base"):
        r1d(lock_wheels=False)
    for height in (-.001, .841, float("nan")):
        with pytest.raises(ValueError, match="lift_height"):
            r1d(lift_height=height)


@packages
def test_r1d_assembly_and_seat_precedence():
    recipe = Embodiment.from_assembled(RECIPE + "@0.5.0")
    default = r1d()
    assert default.arms == recipe.arms and default.eefs == recipe.eefs
    assert default.frames == recipe.frames == {"left": "left_tcp", "right": "right_tcp"}
    assert set(default.groups) == {"head", "torso"}
    assert recipe.groups["lift"].coupled
    override = AssetOverrides(actuators={"left_g_thumb_0": ActuatorOverride(kp=3.5)},
                              joints={"re:lift_stage[12]_joint": JointOverride(default_position=.1)})
    one = assemble(PART + "@0.1.2", {"left": "robots/parts/eefs/dex3_left@^0.5"}, overrides=override)
    assert one.frames == {"left": "left_tcp", "right": "flange_right"}
    drive = next(a for a in one.asset.ir.actuators if a.joint == "left_g_thumb_0")
    assert (drive.kp, drive.kd) == (3.5, .1)
    assert [one.asset.ir.keyframes["home"][j] for j in STAGES] == [.1, .1]


@packages
def test_r1d_ucma_franka_overlap():
    # UCMA's open-home reproduction pins 0.2.1, unlike the short name (^0.4).
    case = json.loads((Path(__file__).parent / "data/r1d_franka_overlap.json").read_text())
    depth_mm = -1000 * min(row["wrist_yaw_visual_m"] for row in case["open_home"].values())
    for hand in (case["hand"], "franka_hand"):
        with pytest.raises(ValueError, match="franka_hand.*overlap.*R1-D") as error:
            r1d(left=hand, right=hand, lift_height=case["lift_height_m"])
        assert f"{depth_mm:.2f} mm" in str(error.value)
    pose = Pose((0., 0., .03))
    custom = assemble(case["body"], {"left": case["hand"]}, eef_poses={"left": pose})
    assert custom.asset.composition.mounts[0].pose == pose


# Three largest wrist norms per side in the 200 evenly sampled R1-A7-D
# bare IK sweep rows at .375 m lift, .250 m setback. Controller order, rad.
_A7_EXTREMES = {
    "left": (  # rows 1002, 702, 618
        (-1.1625657, 0.5952846, -0.9513203, 0.0138306, -1.9199000, 0.5236000, 0.7555601),
        (-1.0463085, 0.8079332, -0.9018383, -0.3007264, -1.9199000, 0.5236000, 0.7081200),
        (-0.5104732, 1.7298182, -0.6423989, 0.0804758, 1.7291816, -0.5117401, 1.0909592),
    ),
    "right": (  # rows 390, 1086, 846
        (-0.1136290, -0.8025932, -0.2702814, -0.4582297, -1.4692850, 0.5059418, 1.5708000),
        (-1.6331031, -0.3754398, 1.5439634, 0.5805659, -1.7757726, -0.4642018, -1.1180417),
        (-0.5891426, -1.4631319, 0.4968611, 0.3384508, -1.9199000, -0.5236000, -0.3470545),
    ),
}


@pytest.mark.parametrize("eef", R1D_SUPPORTED_EEFS)
def test_r1d_supported_seat(eef, tmp_path):
    """Check both wrists without downloading parts or stepping dynamics."""
    mj = pytest.importorskip("mujoco")
    assets = pytest.importorskip("unienv_sim_assets")
    try:
        body = assets.load(PART + "@^0.1", offline=True)
        version = {"dex3": "0.5", "sharpa_wave": "0.2"}.get(eef.rsplit("_", 1)[0], "0.1")
        hand = assets.load(f"robots/parts/eefs/{eef}@^{version}", offline=True)
    except (assets.PackageNotFound, assets.GatedAccessRequired, assets.LicensePolicyError) as exc:
        pytest.skip(str(exc))
    robot = assemble(body, {"left": hand, "right": hand})
    # Export both roles together so visuals follow their joints in mj_forward.
    model = mj.MjModel.from_xml_path(str(robot.asset.export("mjcf", tmp_path).path))
    data = mj.MjData(model)
    names = [model.body(i).name for i in model.geom_bodyid]
    visual = set(np.flatnonzero(model.geom_group == 0))
    collision = set(np.flatnonzero(model.geom_contype | model.geom_conaffinity))
    seat = ARM_EEF_SEATS.get((R1D_ID, eef)) or EEF_SEATS[eef]
    mounts = {m.child: m for m in robot.asset.composition.mounts}
    for side, rows in _A7_EXTREMES.items():
        mj.mj_resetDataKeyframe(model, data, model.key("home").id)
        joints = [model.jnt_qposadr[model.joint(j).id] for j in robot.arms[side].joints]
        tool = {i for i, link in enumerate(names) if link.startswith(f"{side}_g_")}
        arm = {i for i, link in enumerate(names) if link.startswith(f"{side}_")} - tool
        mount = mounts[f"eef_{side}"]
        assert mount.at == robot.flanges[side] == f"flange_{side}" and mount.pose == seat.pose
        assert robot.frames[side] == f"{side}_tcp"
        assert arm & collision and tool & collision and tool & visual
        # PBR splits a link into multiple finishes. Require the same links as
        # the source package, not one visual geom per moving joint.
        expected = {link.name for link in body.ir.links if link.name.startswith(f"{side}_") and link.visuals}
        assert expected and {names[i] for i in arm & visual} == expected
        neutral = (*rows[0][:4], 0., 0., 0.)
        for q in (data.qpos[joints], neutral, *rows):
            data.qpos[joints] = q
            mj.mj_forward(model, data)
            for contact in data.contact:
                pair = set(contact.geom)
                assert not (contact.efc_address >= 0 and pair & arm and pair & tool), (side, q, contact)
            gap, wrist, link = min((mj.mj_geomDistance(model, data, i, j, .1, None), names[i], names[j])
                                   for i in arm & visual for j in tool & visual)
            assert gap >= 0, (side, q, wrist, link, gap)

    # Check open-tool park endpoints at both lift limits, not a motion plan.
    mj.mj_resetDataKeyframe(model, data, model.key("home").id)
    for side, q in R1D_PARK.items():
        joints = [model.joint(j).id for j in robot.arms[side].joints]
        assert np.all(model.jnt_range[joints, 0] < q) and np.all(q < model.jnt_range[joints, 1])
        data.qpos[model.jnt_qposadr[joints]] = q
    tools = {i for i, link in enumerate(names) if link.startswith(("left_g_", "right_g_"))}
    chassis = {i for i, link in enumerate(names) if not link.startswith(("left_", "right_"))}
    for height in (0., .84):
        for stage in STAGES:
            data.joint(stage).qpos[:] = height / 2
        mj.mj_forward(model, data)
        for group in (visual, set(np.flatnonzero(model.geom_group == 3))):
            gap, link, body = min((mj.mj_geomDistance(model, data, i, j, .01, None), names[i], names[j])
                                  for i in tools & group for j in chassis & group)
            assert gap >= .005, (height, link, body, gap)


@packages
def test_r1d_unlocked_shared_command():
    robot = r1d(lift_height=.42, lock_lift=False)
    world = make_world(SceneSpec(.01), physics="mujoco", device="cpu", seed=1)
    handle = robot.attach(world)
    with make_env(world, handle.nodes(action="joint", observe=()), direct_return=False) as env:
        env.reset()
        assert env.action_space["robot_lift"].shape == (1, 1)
        ir = world.asset_ir("robot")
        slides = [i for i, j in enumerate(ir.movable_joints) if j.name in STAGES]
        drives = [i for i, a in enumerate(ir.actuators) if a.joint in STAGES]
        # Before the first lift command, hold the authored home even under gravity.
        for _ in range(10):
            env.step({})
        np.testing.assert_allclose(world.state()["robot"][fields.ACTUATOR_TARGET_POS][0, drives], [.21, .21])
        for i in range(100):
            env.step({"robot_lift": np.array([[.4]], np.float32)})
            row = world.state()["robot"]
            target = row[fields.ACTUATOR_TARGET_POS][0, drives]
            np.testing.assert_allclose(target, [.21 + .0004 * (i + 1)] * 2, atol=2e-6)
            first, second = row[fields.JOINT_POS][0, slides]
            assert abs(first - second) < .001


@packages
@pytest.mark.parametrize("height", [0., .42, .84])
@pytest.mark.parametrize("hands", [False, True])
def test_r1d_locked_reach(height, hands):
    """Ten seconds with gravity, two synchronous reaches, default wheel and slide locks."""
    mj = pytest.importorskip("mujoco")
    robot = r1d(lift_height=height) if hands else r1d(None, None, lift_height=height)
    with closing(make_world(SceneSpec(.002), physics="mujoco", device="cpu", seed=1)) as world:
        robot.attach(world)
        initialize(world)
        model, (data,) = world.native
        assert model.opt.timestep == .002 and model.opt.gravity[2] < -9.8 and data.ncon == 0
        names = [model.joint(i).name.split(":")[-1] for i in range(model.njnt)]
        slides = [names.index(j) for j in STAGES]
        wheels = [i for i, j in enumerate(names) if "caster" in j or "Wheel" in j]
        arms = [names.index(j) for arm in robot.arms.values() for j in arm.joints]
        assert len(wheels) == 10 and len(arms) == 14
        body = next(i for i in range(model.nbody) if model.body(i).name.endswith(":pelvis_link"))
        np.testing.assert_allclose(data.xpos[body], [.05922, 0., .315 + height], atol=1e-6)
        home = data.qpos.copy()
        np.testing.assert_allclose(home[slides], [height / 2] * 2, atol=1e-6)
        drives = model.actuator_trnid[:, 0]
        np.testing.assert_allclose(data.ctrl, home[drives], atol=1e-6)
        delta = np.zeros_like(home)
        for side in robot.arms:
            delta[names.index(f"{side}_shoulder_pitch_joint")] = -.45
            delta[names.index(f"{side}_elbow_joint")] = .35
        for step in range(5000):
            goal = home + delta * (.5 - .5 * np.cos(step * 2 * np.pi / 2500))
            data.ctrl[:] = goal[drives]
            mj.mj_step(model, data)
            error = np.abs(data.qpos - goal)
            assert error[slides].sum() <= .001
            assert error[wheels].max() <= np.deg2rad(.1)
            assert error[arms].max() <= np.deg2rad(2)
