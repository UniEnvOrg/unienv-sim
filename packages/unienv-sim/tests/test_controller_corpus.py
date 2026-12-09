"""Opt-in Menagerie trajectories on the kinematic backend, not a dynamics benchmark."""
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Asset, RobotSpec, SceneSpec, make_world
from unienv_sim._reference.backend import MemoryAsset
from unienv_sim.conformance.controllers import track_reference_trajectories
from unienv_sim.controllers import PyRokiIK
from unienv_sim.errors import SelectionError
from unienv_sim.state.layout import joint_slices


@pytest.mark.slow
@pytest.mark.parametrize("model,links,radius", [
    ("franka_emika_panda/panda.xml", ("hand",), .025),
    ("universal_robots_ur5e/ur5e.xml", ("attachment_site",), .025),
    ("universal_robots_ur10e/ur10e.xml", ("attachment_site",), .025),
    ("kinova_gen3/gen3.xml", ("pinch_site",), .025),
    ("ufactory_xarm7/xarm7.xml", ("link_tcp",), .025),
    ("unitree_z1/z1.xml", ("link06",), .025),
    ("aloha/scene.xml", ("left/gripper", "right/gripper"), .025),
    ("unitree_g1/g1.xml", ("left_wrist_yaw_link", "right_wrist_yaw_link"), .005),
])
def test_menagerie_track(model, links, radius):
    path = Path.home() / ".cache/unienv_sim/corpus/mujoco_menagerie" / model
    if not path.is_file():
        pytest.skip("Menagerie corpus not cached")
    mujoco = pytest.importorskip("mujoco")
    pytest.importorskip("pyroki")
    source = Asset.load(path)
    native = mujoco.MjModel.from_xml_path(str(path))
    start = {}
    widths = joint_slices(source.ir)
    for joint in source.ir.movable_joints:
        i = mujoco.mj_name2id(native, mujoco.mjtObj.mjOBJ_JOINT, joint.name)
        if i < 0:
            # The MJCF importer names anonymous joints; G1's free base is the only one here.
            assert joint.type == "floating" and native.jnt_type[0] == mujoco.mjtJoint.mjJNT_FREE
            i = 0
        adr = native.jnt_qposadr[i]
        width = widths[joint.name][1]
        q = native.key(0).qpos[adr:adr + width]
        if width == 1:
            q = float(q.item())
            if joint.limits:
                q = float(np.clip(q, joint.limits.lower + .005, joint.limits.upper - .005))
        else:
            q = tuple(q)
        start[joint.name] = q
    # Reference cannot simulate Panda's gripper tendon or the xArm gripper loop. Their selected
    # TCPs are upstream of those constraints: use the untouched rigid tree, omitting only them.
    asset = source
    if model.startswith(("franka_emika_panda/", "ufactory_xarm7/")):
        asset = MemoryAsset(replace(source.ir, tendons=(), loop_closures=()))
    elif model == "unitree_g1/g1.xml":
        # This kinematic test reads wrist poses, not the four native IMU channels.
        # Use only the rigid IR after checking that no other refusal is bypassed.
        with pytest.raises(SelectionError) as exc:
            source.handle("reference", "physics").prepare()
        refusals = sorted((item.rule_id, item.subject_id.rsplit("/", 1)[-1]) for item in exc.value.items)
        assert refusals == sorted(
            ("asset.sensor.dropped", f"{kind}[@name='imu-{body}-{signal}']")
            for body in ("torso", "pelvis")
            for kind, signal in (("gyro", "angular-velocity"), ("accelerometer", "linear-acceleration"))
        )
        asset = Asset(source.ir)
    scene = SceneSpec(.02, robots=[RobotSpec("arm", asset, initial_joint_positions=start)])
    track_reference_trajectories(make_world(scene, physics="reference", num_envs=2), "arm", links,
                                 solver=PyRokiIK(), radius=radius, samples=36)
