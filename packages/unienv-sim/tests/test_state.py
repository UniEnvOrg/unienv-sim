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


def test_fk_revolute_pivot_and_scalar_reference_in_rotated_joint_frame():
    rt = np.sqrt(.5)
    ir = AssetIR("hinge", "base", (Link("base"), Link("child")), (
        Joint("hinge", "revolute", "base", "child", origin=Pose((0, 1, 0), (rt, 0, 0, rt)),
              axis=(0, 0, 2), default_position=.4, pivot=(2, 0, 0)),
    ))
    q = [[.4], [.4 + np.pi / 2]]
    links = body_poses_from_joints(ir, [[10, 0, 0, 1, 0, 0, 0]] * 2, q)
    np.testing.assert_allclose(links[:, 1, :3], [[10, 1, 0], [12, 3, 0]], atol=1e-7)
    np.testing.assert_allclose(links[:, 1, 3:], [[rt, 0, 0, rt], [0, 0, 0, 1]], atol=1e-7)


def test_fk_prismatic_reference_and_translational_pivot_cancellation():
    rt = np.sqrt(.5)
    ir = AssetIR("slider", "base", (Link("base"), Link("child")), (
        Joint("slide", "prismatic", "base", "child", origin=Pose((1, 2, 3), (rt, 0, 0, rt)),
              axis=(0, 3, 0), default_position=.75, pivot=(4, 2, 0)),
    ))
    links = body_poses_from_joints(ir, [[0, 0, 0, 1, 0, 0, 0]] * 2, [[.75], [1.75]])
    np.testing.assert_allclose(links[:, 1, :3], [[1, 2, 3], [0, 2, 3]], atol=1e-7)
    np.testing.assert_allclose(links[:, 1, 3:], [[rt, 0, 0, rt]] * 2, atol=1e-7)


def test_fk_spherical_pivot_is_independent_of_geometry_reference_pose():
    from unienv_sim.assets import Ellipsoid, Mesh, VisualGeom

    rt = np.sqrt(.5)
    visual = (VisualGeom("mesh", Mesh("not_loaded.glb", reference=Pose((20, 0, 0)))),
              VisualGeom("ellipsoid", Ellipsoid((1, 2, 3))))
    ir = AssetIR("sphere", "base", (Link("base"), Link("child", visuals=visual)), (
        Joint("ball", "spherical", "base", "child", pivot=(.4, 0, 0)),
    ))
    links = body_poses_from_joints(ir, [[0, 0, 0, 1, 0, 0, 0]], [[rt, 0, 0, rt]])
    np.testing.assert_allclose(links[0, 1], [.4, -.4, 0, rt, 0, 0, rt], atol=1e-7)


def test_fk_planar_coordinates_pivot_and_joint_slices():
    from unienv_sim.state.kinematics import link_pose_map

    ir = AssetIR("plane", "base", (Link("base"), Link("plane"), Link("tip")), (
        Joint("planar", "planar", "base", "plane", axis=(0, 0, 2), pivot=(1, 0, 0)),
        Joint("slider", "prismatic", "plane", "tip", axis=(1, 0, 0), default_position=-.5),
    ))
    rt = np.sqrt(.5)
    root = [[0, 0, 0, 1, 0, 0, 0]] * 2
    links = body_poses_from_joints(ir, root, [[0, 0, 0, -.5], [2, 3, np.pi / 2, 0]])
    np.testing.assert_allclose(links[:, 1, :3], [[0, 0, 0], [-2, 1, 0]], atol=1e-7)
    np.testing.assert_allclose(links[1, -1], [-2, 1.5, 0, rt, 0, 0, rt], atol=1e-7)
    assert link_pose_map(ir)["tip"] == Pose()
    space = entity_state_space(ir, 2)
    validate_metadata(space)
    assert space["joint_pos"].shape == space["joint_vel"].shape == (2, 4)
    assert space["joint_pos"].metadata["joint_slices"] == {"planar": [0, 3, 0, 3], "slider": [3, 1, 3, 1]}
    assert space["joint_pos"].metadata["units"] == ("m", "m", "rad", "m")
    assert space["joint_vel"].metadata["units"] == ("m/s", "m/s", "rad/s", "m/s")
    assert "joint_rotation" not in space["joint_pos"].metadata
