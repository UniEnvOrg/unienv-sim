from dataclasses import replace

import numpy as np
from unienv_interface.space import DictSpace
from unienv_interface.space.space_utils.metadata_utils import validate_metadata

from unienv_sim import Pose
from unienv_sim.assets import Actuator, AssetIR, Joint, Link
from unienv_sim.state import body_poses_from_joints, check_compatible, entity_state_space, select


def _ir():
    return AssetIR("arm", "base", (Link("base"), Link("a"), Link("b"), Link("tip")), (
        Joint("ball", "spherical", "base", "a", origin=Pose((0, 0, 1))),
        Joint("free", "floating", "a", "b"),
        Joint("slide", "prismatic", "b", "tip", axis=(1, 0, 0)),
    ), actuators=(Actuator("speed", "slide", "velocity"), Actuator("position", "slide", "position")))


def test_fk_spherical_and_floating_forward_kinematics():
    rt = np.sqrt(.5)
    q = np.array([[rt, 0, 0, rt, 1, 0, 0, 1, 0, 0, 0, .5],
                  [1, 0, 0, 0, 0, 1, 0, rt, 0, 0, rt, 1]])
    pose = body_poses_from_joints(_ir(), [[1, 2, 3, 1, 0, 0, 0]] * 2, q)
    assert pose.shape == (2, 4, 7)
    np.testing.assert_allclose(pose[:, -1, :3], [[1, 3.5, 4], [1, 4, 4]], atol=1e-7)
    np.testing.assert_allclose(pose[:, -1, 3:], [[rt, 0, 0, rt]] * 2, atol=1e-7)


def test_generalized_layout_actuation_and_compatibility():
    ir = _ir()
    a = entity_state_space(ir, 2, body_pose=True)
    b = entity_state_space(ir, 2)
    validate_metadata(a)
    assert a["joint_pos"].shape == (2, 12)
    assert a["joint_vel"].shape == (2, 10)
    assert a["joint_pos"].metadata["joint_slices"] == {"ball": [0, 4, 0, 3], "free": [4, 7, 3, 6], "slide": [11, 1, 9, 1]}
    assert a["joint_vel"].metadata["joint_frames"]["ball"] == "child"
    assert a["actuator_target_pos"].shape == (2, 2)
    assert a["actuator_target_pos"].metadata["actuator_names"] == ("speed", "position")
    assert a["actuator_target_pos"].metadata["actuator_joints"] == ("slide", "slide")
    top = DictSpace(a.backend, {"arm": a, "_native": a})
    assert check_compatible(top, DictSpace(b.backend, {"arm": b})).ok
    different = entity_state_space(replace(ir, actuators=tuple(reversed(ir.actuators))), 2)
    bad = check_compatible(top, DictSpace(b.backend, {"arm": different}))
    assert not bad.ok and any(m.key == "arm.actuator_effort" and m.kind == "metadata" for m in bad.mismatches)
    missing = check_compatible(top, DictSpace(b.backend, {}))
    assert [(m.key, m.kind) for m in missing.mismatches] == [("arm", "missing")]


def test_select_keeps_slot_membership_in_l0():
    a = np.zeros(1)
    state = {"slot.arm": {"active": a, "actuator_effort": a}, "_native": {"array": a}}
    assert select(state, "L0") == {"slot.arm": {"active": a}}
    assert select(state, include_native=True) == state
