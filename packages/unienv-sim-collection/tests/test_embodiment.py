"""B7 acceptance for the authored FR3 and Franka Hand (no network or bundled meshes)."""
import json
import os
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Pose, SceneSpec, make_env, make_world
from unienv_sim.conformance.controllers import errors
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.controllers import NumpyDampedLeastSquaresIK
from unienv_sim.scene import PhysicsSpec
from unienv_sim.state import fields
from unienv_sim_collection.embodiments import Embodiment, assemble


def _staged_parts(tmp_path):
    legacy = os.environ.get("UNIENV_SIM_LEGACY_GENESIS_ROBOTS")
    if not legacy:
        pytest.skip("set UNIENV_SIM_LEGACY_GENESIS_ROBOTS to the legacy checkout's collection assets/robots")
    legacy = Path(legacy).resolve()
    # Stage only new package metadata. Read the unmodified e8d0530 MJCFs and
    # their meshes in place, via links in the test workspace (no publication).
    refs = {}
    for name, directory, model, role, frames in (
        ("fr3", "franka_fr3_arm", "fr3_arm.xml", "arm", {
            "flange": {"link": "fr3_link7", "origin": {"position": [0, 0, .107],
                        "quat": [.9238795325112867, 0, 0, -.3826834323650898]}}}),
        ("franka_hand", "eef", "hand.xml", "eef", {
            "mount": {"link": "hand"}, "tcp": {"link": "hand", "origin": {"position": [0, 0, .1114]}}}),
    ):
        part = tmp_path / directory
        part.mkdir()
        # Copy the tiny XML so the manifest's source does not escape its root.
        (part / model).write_bytes((legacy / directory / model).read_bytes())
        (part / "manifest.json").write_text(json.dumps({"name": name, "sources": {"*": model},
            "interface": {"role": role, "frames": frames}, "package": {"id": f"robots/parts/{role}s/{name}"}}))
        refs[role] = part
    for directory in ("franka_fr3", "franka_emika_panda"):
        (tmp_path / directory).symlink_to(legacy / directory, target_is_directory=True)
    return refs


@pytest.mark.b7
def test_fr3_franka_hand(collection_backend, tmp_path, record_property):
    refs = _staged_parts(tmp_path)
    # Compare ad hoc assembly with loading the equivalent sources-only package.
    adhoc = assemble(refs["arm"], refs["eef"])
    assembled = tmp_path / "assembled"
    assembled.mkdir()
    recipe = adhoc.asset.to_dict()
    (assembled / "composition.json").write_text(json.dumps(recipe))
    (assembled / "manifest.json").write_text(json.dumps({"composition": "composition.json"}))
    emb = Embodiment.from_assembled(assembled)
    assert emb.arms == adhoc.arms and emb.eefs == adhoc.eefs and emb.frames == adhoc.frames
    assert emb.arms["arm"].reference_speed == .4

    # Match the 25 mm control-validation circle. This is an API test: turn off
    # gravity to isolate tracking from the documented PD gravity residual.
    spec = SceneSpec(.02, physics=PhysicsSpec(gravity=(0., 0., 0.)))
    device = None if collection_backend == "mujoco" else "cuda:0"
    world = make_world(spec, physics=collection_backend, num_envs=2, device=device)
    with closing(world):
        handle = emb.attach(world)
        assert min(handle.footprint().half) > 0
        env = make_env(world, handle.nodes(solver=NumpyDampedLeastSquaresIK()), render_mode=None, direct_return=False)
        with env:
            _, obs, _ = env.reset()
            xp = env.backend
            entity, grip = handle.entity, emb.eefs["arm"].gripper
            realized = world.physics_assets[entity].composition
            record_property("realization", realized.realization)
            record_property("realization_reason", realized.reason)
            ir = world.asset_ir(entity)
            indices = {j.name: i for i, j in enumerate(ir.movable_joints)}  # all scalar on this robot
            gripper_ids = [indices[j] for j in grip.joints]
            home = np.array([0, 0, 0, -1.57079, 0, 1.57079, -.7853, .04, .04])
            def home_q():
                return np.array(xp.to_numpy(world.state()[entity][fields.JOINT_POS]))

            np.testing.assert_allclose(home_q(), np.broadcast_to(home, (2, 9)), atol=3e-5)

            def pose(observation):
                tcp = observation[entity + "_tcp"]
                return np.concatenate([xp.to_numpy(tcp[k])[:, 0] for k in ("position", "orientation")], axis=-1)

            start = pose(obs).copy()
            def step(target, grip_command):
                action = {entity + "_arm": target, entity + "_gripper": np.asarray(grip_command).reshape(2, 1)}
                return env.step({
                    key: xp.asarray(value, device=env.device, dtype=env.action_space[key].dtype)
                    for key, value in action.items()})[0]

            max_position = max_rotation = 0.
            for angle in np.linspace(0, 2 * np.pi, 36):
                target = start.copy()
                target[:, :3] += .025 * np.array([np.sin(angle), 1 - np.cos(angle), 0.])
                for _ in range(12):
                    obs = step(target, [grip.open] * 2)
                p, r = errors(pose(obs), target)
                max_position, max_rotation = max(max_position, float(p.max())), max(max_rotation, float(r.max()))
            record_property("circle_m", max_position)
            record_property("circle_rad", max_rotation)

            for command, widths in (([grip.open, 0.], [.08, .04]), ([grip.close, 0.], [0., .04])):
                for _ in range(45):
                    step(start, command)
                measured = home_q()[:, gripper_ids].sum(axis=1)
                record_property("widths_open_m" if command[0] == grip.open else "widths_closed_m", measured.tolist())
                np.testing.assert_allclose(measured, widths, atol=.001)
            before = home_q()
            mask = xp.asarray([True, False], dtype=xp.default_boolean_dtype, device=env.device)
            env.reset(mask=mask)
            np.testing.assert_allclose(home_q()[0], home, atol=3e-5)
            np.testing.assert_array_equal(home_q()[1], before[1])
            assert max_position <= .001 and max_rotation <= .01, (max_position, max_rotation)


@pytest.mark.b7
def test_fr3_gravity_compensation(collection_backend, tmp_path, record_property):
    parts = _staged_parts(tmp_path)
    robot = assemble(parts["arm"], parts["eef"])
    uncompensated = replace(robot, name="uncompensated")
    compensated = replace(robot, name="compensated")
    # Keep scene gravity on and build both robots in the same environment,
    # separated enough to avoid contact. One entity's flag must not affect the other.
    device = None if collection_backend == "mujoco" else "cuda:0"
    # Avoid compiling unused contact pairs between the two separated robots on MJX.
    options = {"option": {"disableflags": ["contact"]}} if collection_backend == "mjx" else None
    world = make_world(SceneSpec(.02), physics=collection_backend, device=device, options=options)
    with closing(world):
        uncompensated.attach(world)
        compensated.attach(world, base_pose=Pose((2., 0., 0.)), disable_gravity=True)
        initialize(world, seed=0)
        initial, drift, arm_ids = {}, {}, {}
        arm_joints = set(robot.arms["arm"].joints)
        for name in (uncompensated.name, compensated.name):
            ir = world.asset_ir(name)
            initial[name] = host(world.state()[name][fields.JOINT_POS]).copy()
            drift[name] = 0.
            indices = {j.name: i for i, j in enumerate(ir.movable_joints)}
            position = [a.joint for a in ir.actuators if a.kind == "position"]
            assert arm_joints <= set(position)
            arm_ids[name] = [indices[j] for j in robot.arms["arm"].joints]
            world.set_actuator_targets(name, "position", initial[name][:, [indices[j] for j in position]])
        ticks = round(.2 / world.world_timestep)
        record_property("hold_ticks", ticks)
        record_property("tick_s", world.world_timestep)
        for _ in range(ticks):
            world.step()
            state = world.state()
            for name, q0 in initial.items():
                ids = arm_ids[name]
                error = abs(host(state[name][fields.JOINT_POS])[:, ids] - q0[:, ids]).max()
                assert np.isfinite(error), f"Nonfinite joint positions for {name}"
                drift[name] = max(drift[name], float(error))
        for name, radians in drift.items():
            record_property(f"{name}_max_arm_drift_rad", radians)
        assert drift["uncompensated"] > 1e-4, drift
        assert drift["compensated"] < .2 * drift["uncompensated"], drift
