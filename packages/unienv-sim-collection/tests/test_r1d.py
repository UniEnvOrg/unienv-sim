"""Unitree R1-D: offline authoring checks plus opt-in package acceptance."""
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
from unienv_sim_collection.embodiments._profiles import ARM_EEF_SEATS, BODY_GROUPS, R1D_ID


PART = f"robots/parts/arms/{R1D_ID}"
RECIPE = f"robots/assembled/{R1D_ID}__dex3"
STAGES = ("lift_stage1_joint", "lift_stage2_joint")
packages = pytest.mark.skipif(not os.getenv("UNIENV_SIM_TEST_R1D"), reason="requires R1-D and Dex3 packages")


def test_r1d_profiles_match_packages():
    library = Path(__file__).resolve().parents[3] / "library"
    body = tomllib.loads((library / PART / "package.toml").read_text())
    recipe = tomllib.loads((library / RECIPE / "package.toml").read_text())["composition"]
    assert set(R1D_SLOTS) == {0, 1, 12, 13, *range(15, 31)}
    assert BODY_GROUPS[R1D_ID]["lift"].joints == STAGES
    assert BODY_GROUPS[R1D_ID]["lift"].coupled
    drives = {}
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
        drives.update({prefix + name: override for name, override in seat.overrides.items()})
    assert AssetOverrides(actuators=drives) == AssetOverrides.from_dict(recipe["overrides"])


def test_r1d_unsupported_modes():
    with pytest.raises(ValueError, match="mobile-base"):
        r1d(lock_wheels=False)
    for height in (-.001, .841, float("nan")):
        with pytest.raises(ValueError, match="lift_height"):
            r1d(lift_height=height)


@packages
def test_r1d_assembly_and_seat_precedence():
    recipe = Embodiment.from_assembled(RECIPE + "@0.1.0")
    default = r1d()
    assert default.arms == recipe.arms and default.eefs == recipe.eefs
    assert default.frames == recipe.frames == {"left": "left_tcp", "right": "right_tcp"}
    assert set(default.groups) == {"head", "torso"}
    assert recipe.groups["lift"].coupled
    override = AssetOverrides(actuators={"left_g_thumb_0": ActuatorOverride(kp=3.5)},
                              joints={"re:lift_stage[12]_joint": JointOverride(default_position=.1)})
    one = assemble(PART + "@0.1.0", {"left": "robots/parts/eefs/dex3_left@^0.1"}, overrides=override)
    assert one.frames == {"left": "left_tcp", "right": "flange_right"}
    drive = next(a for a in one.asset.ir.actuators if a.joint == "left_g_thumb_0")
    assert (drive.kp, drive.kd) == (3.5, .1)
    assert [one.asset.ir.keyframes["home"][j] for j in STAGES] == [.1, .1]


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
