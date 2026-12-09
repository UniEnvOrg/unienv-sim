"""B7: exercise the staged closed-chain 2F-85 through one normalized gripper action."""
import json
import os
import shutil
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
import pytest
from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.assets._kinematics import compose, matrix
from unienv_sim.assets.composition import CompositionMismatch
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.plugins import resolve_component
from unienv_sim.scene import PhysicsSpec
from unienv_sim.state import fields
from unienv_sim.state.kinematics import link_pose_map
from unienv_sim_collection.embodiments import Embodiment, GripperActionNode
from unienv_sim_collection.stage_robotiq import (
    ASSEMBLY,
    CONTACT_OPTIONS,
    DROID_ARM_HOME,
    FR3,
    ROBOTIQ,
    VERSION,
)

_ISAAC = {"isaaclab", "isaaclab-newton", "ovphysx"}


def _library():
    if not (staged := os.environ.get("UNIENV_SIM_E2_STAGED_LIBRARY")):
        pytest.skip("set UNIENV_SIM_E2_STAGED_LIBRARY to the staged public Menagerie FR3 and Robotiq")
    return Path(staged)


def _body_poses(world, entity, state, backend):
    if backend in _ISAAC:
        # Check actual solver poses, not generic tree FK which can mask loop errors.
        native = host(world.native_assets[entity].data.body_link_pose_w.torch)[0]
        return native[list(world.index[entity].native_body_ids)][:, [0, 1, 2, 6, 3, 4, 5]]
    return host(state[fields.BODY_POSE])[0]


def _geometry(world, entity, ir, state, backend):
    pose = _body_poses(world, entity, state, backend)
    links = {link.name: (link, matrix(Pose(tuple(pose[i, :3]), tuple(pose[i, 3:])))) for i, link in enumerate(ir.links)}
    base = links["g_base"][1]

    def pad(name):
        body, transform = links[name]
        center = np.mean([geom.origin.position for geom in body.collisions], axis=0)
        return (np.linalg.solve(base, transform) @ np.append(center, 1.))[:3]

    left, right = pad("g_left_pad"), pad("g_right_pad")
    residuals = [np.linalg.norm((links[c.link_a][1] @ matrix(c.anchor_a))[:3, 3] -
                                (links[c.link_b][1] @ matrix(c.anchor_b))[:3, 3]) for c in ir.loop_closures]
    symmetry = np.linalg.norm(left - right * (-1, -1, 1))
    return float(right[1] - left[1]), float(symmetry), float(max(residuals))


def _loaded_grasp(emb, backend, device, directory, record_property):
    # Start at a pre-grasp, with a freely falling 20 g payload in the opening.
    # The cube is not supported or moved by any other body or controller.
    local_pose = Pose((0., 0., .153))
    base = link_pose_map(emb.asset.ir)["g_base"]
    start = compose(base, local_pose)
    path = directory / "payload.xml"
    path.write_text('<mujoco><worldbody><body name="block"><geom name="cube" type="box" '
                    'size=".009 .019 .009" mass=".02" friction=".7 .005 .0001"/>'
                    '</body></worldbody></mujoco>', encoding="utf-8")
    world = make_world(SceneSpec(.02, objects=(ObjectSpec("payload", str(path), pose=start),),
                                 physics=PhysicsSpec(backends={backend: {"option": CONTACT_OPTIONS}})),
                       physics=backend, device=device)
    with closing(world):
        robot = emb.robot_spec()
        robot = replace(robot, initial_joint_positions={**robot.initial_joint_positions,
                        "g_left_driver_joint": .4, "g_right_driver_joint": .4})
        world.scene.add_robot(robot)
        entity = robot.name
        pads = ("g_left_pad", "g_right_pad")
        contact = resolve_component(backend, "Contact")(world, "loaded_pad_contact", entity, pads, partner=("payload", None))
        initialize(world, seed=0)
        contact.after_reload()
        drive = GripperActionNode(world, "grasp", entity, emb.eefs["arm"].gripper)
        drive.after_reload()
        drive.set_next_action([[1.]])
        drive.pre_environment_step(world.world_timestep)
        for _ in range(round(.25 / world.world_timestep)):
            world.step()
        settled = host(world.state()["payload"][fields.ROOT_POSE])[0, :3].copy()
        for _ in range(round(.2 / world.world_timestep)):
            world.step()
        state = world.state()
        forces = np.linalg.norm(host(contact.get_observation()["net_force"])[0], axis=1)
        position = host(state["payload"][fields.ROOT_POSE])[0, :3]
        displacement = np.linalg.norm(position - start.position)
        slip = np.linalg.norm(position - settled)
        gap = _geometry(world, entity, emb.asset.ir, state[entity], backend)[2]
        record_property("loaded_grasp", {"mass_g": 20, "pad_forces_n": forces.tolist(),
                                         "displacement_mm": 1e3 * float(displacement), "settled_slip_mm": 1e3 * float(slip),
                                         "closure_gap_mm": 1e3 * gap})
        assert np.min(forces) > .1 and displacement < .035 and slip < .002 and gap < .0007, (forces, displacement, slip, gap)


@pytest.mark.b7
def test_fr3_robotiq_four_bar(collection_backend, tmp_path, monkeypatch, record_property):
    library = _library()
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", str(library))
    monkeypatch.setenv("UNIENV_SIM_ASSETS_POLICY", "public-only")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    backend = collection_backend
    device = None if backend == "mujoco" else "cuda:0"
    if backend in _ISAAC:
        from unienv_sim_isaaclab._runtime import (
            prepare_kit_assets,
            prepare_newton_assets,
            prepare_ovphysx_assets,
        )

        if backend == "isaaclab":
            prepare_kit_assets(device=device)
        else:
            prepare_newton_assets()
            if backend == "ovphysx":
                prepare_ovphysx_assets()
    emb = Embodiment.from_assembled(f"local://{ASSEMBLY}@{VERSION}")
    assert emb.asset.composition.parts["body"].name == FR3.rsplit("/", 1)[1]
    hand = emb.asset.composition.parts["eef_arm"]
    assert {name: frame.link for name, frame in hand.interface.frames.items()} == {"mount": "base_mount", "mount_face": "base_mount", "tcp": "base"}
    robot = emb.asset.ir
    home = robot.keyframes["home"]
    assert {joint: home[joint] for joint in DROID_ARM_HOME} == DROID_ARM_HOME
    assert all(q == 0. for joint, q in home.items() if joint.startswith("g_"))
    poses = link_pose_map(robot, robot.keyframes.get(robot.default_keyframe or "home", {}))
    frames = {f.name: compose(poses[f.link], f.origin) for f in robot.frames}
    np.testing.assert_allclose(frames["g_mount_face"].position, frames["flange"].position, atol=1e-9)
    np.testing.assert_allclose(matrix(frames["g_mount_face"])[:3, 2], matrix(frames["flange"])[:3, 2], atol=1e-9)
    # DROID clocking: the opening axis (base_mount +X) lies along fr3_link7 +/-Y.
    opening = matrix(poses["fr3_link7"])[:3, :3].T @ matrix(poses["g_base_mount"])[:3, 0]
    np.testing.assert_allclose(np.abs(opening), [0., 1., 0.], atol=1e-9)
    drive, = hand.ir.actuators
    assert (drive.joint, drive.kp, drive.kd, drive.effort_limit) == ("left_driver_joint", 100., 10., 5.)
    assert drive.tendon == "split"
    assert next(a.tendon for a in robot.actuators if a.name == "g_fingers_actuator") == "g_split"
    assert {c.name for c in robot.loop_closures if c.kind == "point"} == {"g_left_four_bar", "g_right_four_bar"}
    assert len(robot.couplings) == 1
    spring_names = {f"g_{side}_spring_link_joint" for side in ("left", "right")}
    assert {j.name: (j.stiffness, j.springref) for j in robot.joints if j.stiffness} == dict.fromkeys(spring_names, (.05, 2.62))
    assert spring_names.isdisjoint(a.joint for a in robot.actuators)
    # Hold the solver timestep fixed against the pre-spring measurements.
    options = {"timestep": .002} if backend in ("genesis", "isaaclab-newton") else None
    native_options = {backend: {"option": CONTACT_OPTIONS}} if backend in ("mujoco", "mjwarp") else {}
    scene = SceneSpec(.02, physics=PhysicsSpec(gravity=(0., 0., 0.), backends=native_options))
    # OvPhysX's rigid replicator refuses the native USD's nested collision
    # groups for more than one environment. Keep the same supplied source.
    num_envs = 1 if backend == "ovphysx" else 2
    world = make_world(scene, physics=backend, device=device, options=options, num_envs=num_envs)
    with closing(world):
        handle = emb.attach(world)
        initialize(world, seed=0)
        selection = world.physics_assets[handle.entity]
        report = world.build_report()
        asset_report = report["assets"][f"{backend}:physics"][handle.entity]
        if native_options:
            option = report["native_options"]["physics"]["effective"]["option"]
            assert option["integrator"] == "implicitfast" and option["cone"] == "elliptic"
            assert option["impratio"] == pytest.approx(10.)
            record_property("native_options", {key: option[key] for key in CONTACT_OPTIONS})
        if backend == "mjx":
            option_losses = {row["subject_id"].rsplit("/", 1)[-1]: row["detail"] for row in report["decisions"]
                             if row["rule_id"] == "asset.physics_option.scene_owned"}
            assert option_losses == {"cone": "authored elliptic; scene pyramidal", "impratio": "authored 10.0; scene 1.0"}
        if backend == "mjx":
            decisions = asset_report["parts"]["eef_arm"]["decisions"]
            assert not any(row["rule_id"] == "asset.collision_variant" for row in decisions)
        if backend not in ("mujoco", "mjwarp", "mjx"):
            rule = "physics.genesis.joint_spring.drive" if backend == "genesis" else (
                "physics.isaac.joint_spring.native" if backend == "isaaclab-newton" else "physics.isaac.joint_spring.drive")
            spring_rows = [d for d in report["decisions"] if d["rule_id"] == rule]
            assert {d["subject_id"].rsplit("/", 1)[-1] for d in spring_rows} == spring_names
            record_property("spring_rule", rule)
        realization = selection.composition.realization
        record_property("realization", realization)
        part = selection.composition.parts["eef_arm"]
        if backend == "mjx":
            manifest = json.loads((library / ROBOTIQ / "manifest.json").read_text())
            package = json.loads((library / ROBOTIQ / "package.json").read_text())
            assert manifest["sources"] == {"*": "model.xml"} and "mjx" not in package.get("variants", {})
            assert not (library / ROBOTIQ / "model_mjx.xml").exists() and not (library / ROBOTIQ / "mjx").exists()
            assert part.source_key == "*" and part.input_path.name == "model.xml"
            record_property("source", "canonical model.xml")
        if backend in _ISAAC:
            assert realization == "supplied" and selection.provenance.native and selection.consistency.ok
            assert selection.input_path.name == "asset.usda"
        if backend == "isaaclab-newton":
            from newton.solvers import SolverMuJoCo

            model = world.native.physics_manager.get_model()
            native = model.mujoco
            driven = np.flatnonzero(native.actuator_trntype.numpy() == int(SolverMuJoCo.TrnType.TENDON))
            assert len(driven) == num_envs
            assert all(native.actuator_target_label[i].endswith("/UniEnvFixedTendon_0") for i in driven)
            np.testing.assert_allclose(native.actuator_gainprm.numpy()[driven, 0], .3137255)
            np.testing.assert_allclose(native.actuator_biasprm.numpy()[driven, 1:3], [[-100., -10.]] * num_envs)
            assert any(row["rule_id"] == "physics.isaac.tendon.drive" for row in report["decisions"])
        if backend in ("mujoco", "mjwarp", "mjx"):
            assert realization == "verbatim" and part.native and selection.consistency.ok

        profile = emb.eefs["arm"].gripper
        drive = GripperActionNode(world, "gripper", handle.entity, profile)
        drive.after_reload()

        def measure(action):
            drive.set_next_action([[action]] * num_envs)
            drive.pre_environment_step(world.world_timestep)
            for _ in range(round(.7 / world.world_timestep)):
                world.step()
            return _geometry(world, handle.entity, robot, world.state()[handle.entity], backend)

        def state_rows():
            state = world.state()[handle.entity]
            return {key: host(state[key]).copy() for key in (fields.JOINT_POS, fields.JOINT_VEL, fields.ACTUATOR_TARGET_POS)}

        home = state_rows()
        for reset in ("full", "masked"):
            # Start all envs away from home, so the reset cannot pass by
            # resetting no rows (or, for the two-row mask, by resetting both).
            measure(1.)
            before = state_rows()
            assert (np.max(abs(before[fields.JOINT_POS] - home[fields.JOINT_POS]), axis=1) > .1).all()
            mask = None if reset == "full" else np.arange(num_envs) == 0
            world.reset(seed=0, mask=mask)
            after = state_rows()
            for key, values in after.items():
                np.testing.assert_allclose(values if mask is None else values[mask],
                                           home[key] if mask is None else home[key][mask], atol=3e-5)
                if mask is not None:
                    np.testing.assert_array_equal(values[~mask], before[key][~mask])

            measurements = [measure(action) for action in (-1., -.5, 0., .5, 1., -1.)]
            assert np.isfinite(measurements).all()
            widths, symmetries, closure_errors = np.asarray(measurements).T
            record_property(f"post_{reset}_reset", json.dumps({
                "pad_centers_mm": (1000 * widths).tolist(),
                "worst_pad_symmetry_mm": 1000 * symmetries.max(), "worst_closure_mm": 1000 * closure_errors.max(),
            }))
            assert .087 < widths[0] < .094 and abs(widths[0] - widths[5]) < .003, widths
            assert (np.diff(widths[:5]) < 0).all(), widths
            if backend in ("mujoco", "mjwarp"):
                # The vendor pads contact at the stop. Keep the tighter E2
                # unloaded anchor bound everywhere but that loaded endpoint.
                assert np.max(np.delete(closure_errors, 4)) < .0001, closure_errors
            assert closure_errors.max() < .0007, closure_errors
            assert .002 < widths[4] < .010 and symmetries.max() < .0005, (widths, symmetries)

    if native_options:
        _loaded_grasp(emb, backend, device, tmp_path, record_property)
    if backend == "mjx":
        recorded = emb.asset.to_dict()
        broken = tmp_path / "missing-closure"
        shutil.copytree(library, broken)
        # Inject a bad alternate only in the scratch fixture. The shipped
        # package has no MJX variant, but selected-source and replay guards stay tested.
        variant = broken / ROBOTIQ / "missing_loop.xml"
        xml = ET.parse(variant.with_name("model.xml"))
        equality = xml.find("equality")
        equality.remove(equality.find("connect[@name='left_four_bar']"))
        xml.write(variant, encoding="utf-8")
        lock = variant.with_name("manifest.json")
        data = json.loads(lock.read_text())
        data["sources"]["mjx"] = {"file": variant.name, "strict": False}
        data["hashes"][variant.name] = sha256(variant.read_bytes()).hexdigest()
        data["licenses"][variant.name] = data["licenses"]["model.xml"]
        lock.write_text(json.dumps(data), encoding="utf-8")
        monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", str(broken))
        malformed = Embodiment.from_assembled(f"local://{ASSEMBLY}@{VERSION}")
        with closing(make_world(scene, physics=backend, device=device)) as world:
            malformed.attach(world)
            with pytest.raises(CompositionMismatch, match="left_four_bar"):
                initialize(world, seed=0)
        # Compatible replay keeps the same available source and warns instead
        # of substituting a source or changing the recorded state layout.
        replay = Asset.from_dict(recorded)
        handle = replay.handle(backend, "physics")
        with pytest.warns(UserWarning, match="left_four_bar.*replay physics differs from the recording"):
            selected = handle.composition
        assert selected.parts["eef_arm"].input_path == variant
        assert {c.name for c in selected.ir.loop_closures} == {"g_right_four_bar"}
