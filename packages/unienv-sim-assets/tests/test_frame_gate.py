"""Synthetic canonical IR fixtures for build-time G13 and G14 measurements."""
import pytest

from dataclasses import replace

from unienv_sim import Asset, Pose
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Frame, Inertial, Joint, Link, Mesh
from unienv_sim.assets.composition import PartInterface
from unienv_sim_assets.publish import frame


def object_asset(shape, origin):
    return Asset(AssetIR("object", "base", (Link("base", collisions=(CollisionGeom("hull", shape, origin),)),)))


def test_upright_rest_can_pass_even_when_a_lower_com_pose_exists():
    a = object_asset(Box((.08, .02, .08)), Pose((0, 0, .04)))
    g = frame.inspect(a, "object", {"up": "+z", "front": "+x", "origin": "base"})
    assert g["checks"]["origin"]["status"] == "passed"
    assert g["checks"]["front"]["status"] == "human"
    up = g["checks"]["up"]
    assert up["status"] == "passed" and up["support_clearance_m"] > up["support_margin_m"]
    assert up["lowest_stable_pose"]["up"][2] == 0
    assert up["lowest_stable_pose"]["com_height_m"] < up["com_m"][2]
    assert g["inferred"]["up"]["nearest_axis"] == "+z"
    assert g["suggested_root_rotation_wxyz"] == [1., 0., 0., 0.]


def test_com_outside_support_fails_upright_rest():
    support = CollisionGeom("foot", Box((.02, .02, .04)), Pose((0, 0, .02)))
    a = Asset(AssetIR("object", "base", (Link("base", Inertial(1, com=(.011, 0., .02)), collisions=(support,)),)))
    finding = frame.inspect(a, "object")["checks"]["up"]
    assert finding["status"] == "failed" and finding["support_clearance_m"] < 0


@pytest.mark.parametrize("lift, width, status", [(.0001, .05, "passed"),  # slightly uneven base
                                                 (.0003, .05, "failed"),  # leans beyond the band
                                                 (.0001, .005, "failed")])  # narrow blade edge
def test_near_floor_recheck_limits_depth_and_angle(lift, width, status):
    feet = tuple(CollisionGeom(str(i), Box((.02, width, .01)), Pose((x, 0., .005 + i * lift)))
                 for i, x in enumerate((-.04, .04)))
    a = Asset(AssetIR("feet", "base", (Link("base", Inertial(1., com=(0., 0., .01)), collisions=feet),)))
    checks = frame.inspect(a, "object")["checks"]
    up = checks["up"]
    assert checks["origin"]["status"] == "passed"
    assert up["status"] == status
    assert up["support_clearance_m"] == -.03 and up["support_band_m"] == 1e-8
    assert up["near_floor_band_m"] == .0002
    if lift > .0002:
        assert up["near_floor_clearance_m"] == -.03
    else:
        assert up["near_floor_clearance_m"] == width / 2
        assert (up["near_floor_angle_deg"] <= .5) == (status == "passed")


def test_front_uses_robot_home_and_never_reference_joint_values():
    from math import pi

    base = Link("base", collisions=(CollisionGeom("base", Box((.15, .15, .1)), Pose((0, 0, -.05))),))
    links = (base, Link("wrist"))
    joint = Joint("turn", "continuous", "base", "wrist", Pose((0, 0, .24)))
    frames = (Frame("tcp", "wrist", Pose((0, .24, 0))),)
    declaration = {"up": "+z", "front": "+x", "origin": "mounting_plane", "reason": "Mounting hardware extends below the datum."}
    no_home = Asset(AssetIR("arm", "base", links, (joint,), frames))
    with_home = Asset(AssetIR("arm", "base", links, (joint,), frames, keyframes={"home": {"turn": -pi / 2}}))
    assert frame.inspect(no_home, "arm", declaration)["checks"]["front"]["status"] == "inconclusive"
    g = frame.inspect(with_home, "arm", declaration)
    assert g["checks"]["front"]["status"] == "passed" and g["checks"]["front"]["home_keyframe"] == "home"
    assert g["checks"]["origin"]["status"] == "deviation"
    assert g["checks"]["origin"]["standard_check"]["status"] == "failed"
    assert g["outcome"] == "deviation"


def test_negative_mesh_scale_is_reported_without_loading_the_mesh():
    a = object_asset(Mesh("not-on-disk.obj", (-1., 1., 1.)), Pose())
    g = frame.inspect(a, "object")
    assert g["checks"]["transforms"]["status"] == "failed"
    assert "mesh scale" in g["checks"]["transforms"]["invalid"][0]
    assert g["suggested_root_rotation_wxyz"] is None


def hand(offset=0., *, home=False):
    def attachment(name, y):
        return Frame(name, "base", Pose((offset, y, .075)))
    points = {"negative_pad": attachment("negative_pad", -.02), "positive_pad": attachment("positive_pad", .02)}
    ir = object_asset(Box((.025, .05, .075)), Pose((offset, 0, .0375))).ir
    a = Asset(replace(ir, keyframes={"home": {}})) if home else Asset(ir)
    a._interface = PartInterface("eef", {"mount": Frame("mount", "base"), "tcp": Frame("tcp", "base"), **points})
    return a


def test_eef_checks_signed_pads_and_mirrored_peer():
    a = hand()
    declared = {"approach": "+z", "open": "+y", "pads": ["negative_pad", "positive_pad"],
                "side": "left", "mirror": "robots/parts/eefs/test_right@0.1.0"}

    def peer(asset):
        return lambda ref: (asset, {"side": "right", "open": "-y", "pads": ["positive_pad", "negative_pad"]}, ref)

    good = frame.inspect(a, "eef", declared, peer=peer(hand()))
    assert good["outcome"] == "passed" and good["checks"]["open"]["signed"]
    assert good["checks"]["mirror"]["status"] == "passed"
    bad = frame.inspect(a, "eef", {**declared, "pads": list(reversed(declared["pads"]))}, peer=peer(hand(.02)))
    assert bad["checks"]["open"]["status"] == "failed"
    assert bad["checks"]["mirror"]["status"] == "failed"
    inferred = frame.inspect(a, "eef", {k: v for k, v in declared.items() if k != "pads"}, pad_hints=declared["pads"])
    assert inferred["checks"]["open"]["status"] == "inconclusive"
    assert inferred["checks"]["mirror"]["status"] == "inconclusive"


def test_dexterous_pads_define_approach_separately_from_palm_to_thumb_opening():
    from unienv_sim_assets.spec import _frame

    a = hand(home=True)
    a._interface = PartInterface("eef", {
        **a.interface.frames,
        "palm_centre": Frame("palm_centre", "base", Pose((0, 0, .03))),
        "thumb_tip": Frame("thumb_tip", "base", Pose((.04, 0, .03))),
    })
    declared = _frame({"approach": "+z", "open": "+x", "pads": ["negative_pad", "positive_pad"],
                       "palm": "palm_centre", "thumb": "thumb_tip"})
    good = frame.inspect(a, "eef", declared)
    assert good["outcome"] == "passed"
    assert good["inferred"]["approach"]["nearest_axis"] == "+z"
    assert good["inferred"]["open"]["nearest_axis"] == "+x"
    assert frame.inspect(a, "eef", {**declared, "open": "+y"})["checks"]["open"]["status"] == "failed"


def test_support_edge_is_inconclusive_even_if_a_different_face_is_stable():
    from scipy.spatial import ConvexHull
    from unienv_sim.assets.ir import TriangleMesh

    vertices = tuple((x + .06 - 3*z, y, z) for z in (0., .04) for x in (-.05, .05) for y in (-.05, .05))
    mesh = TriangleMesh(vertices, tuple(map(tuple, ConvexHull(vertices).simplices)))
    a = Asset(AssetIR("edge", "base", (Link("base", Inertial(1., com=(.01, 0., .01)), collisions=(CollisionGeom("h", mesh),)),)))
    finding = frame.inspect(a, "object")["checks"]["up"]
    assert finding["status"] == "inconclusive" and finding["support_clearance_m"] == 0
    assert 0 < finding["lowest_stable_pose"]["up"][2] < 1


def test_robot_uses_every_sided_tcp_before_falling_back_to_flanges():
    frames = (Frame("left_tcp", "base", Pose((-.4, .15, .3))), Frame("right_tcp", "base", Pose((.4, -.15, .3))),
              Frame("flange_left", "base", Pose((.4, .15, .3))), Frame("flange_right", "base", Pose((.4, -.15, .3))))
    a = Asset(AssetIR("sided", "base", (Link("base"),), frames=frames, keyframes={"home": {}}))
    finding = frame.inspect(a, "assembled")["checks"]["front"]
    assert finding["status"] == "failed" and set(finding["endpoints"]) == {"left_tcp", "right_tcp"}


def test_dexterous_open_uses_home_rotation_in_mount_coordinates():
    from math import pi, sqrt

    root, thumb = Link("base"), Link("thumb_tip")
    palm = Link("palm", collisions=(CollisionGeom("palm", Box((.04, .04, .02))),))
    joints = (Joint("wrist", "fixed", "base", "palm"), Joint("thumb_joint", "continuous", "palm", "thumb_tip"))
    frames = (Frame("mount", "base", Pose(quat=(sqrt(.5), 0, 0, sqrt(.5)))),
              Frame("thumb_end", "thumb_tip", Pose((.05, 0, 0))))
    a = Asset(AssetIR("allegro_right", "base", (root, palm, thumb), joints, frames,
                      keyframes={"home": {"thumb_joint": pi}}))
    declared = {"approach": "+z", "open": "+y", "palm": "palm", "thumb": "thumb_end"}
    finding = frame.inspect(a, "eef", declared)["checks"]["open"]
    assert finding["status"] == "passed" and finding["palm_to_thumb_m"] == [0., .05, 0.]
    assert frame.inspect(a, "eef", {**declared, "open": "-y"})["checks"]["open"]["status"] == "failed"
    assert frame.inspect(a, "eef", {"approach": "+z", "open": "+y"})["checks"]["open"]["status"] == "inconclusive"



def test_software_frame_sheet_has_geometry_in_every_panel(tmp_path):
    from ctypes.util import find_library
    import pytest
    from unienv_sim_assets.publish import frame_sheet

    if not find_library("OSMesa"):
        pytest.skip("software frame sheet fixture needs libOSMesa")
    pytest.importorskip("OpenGL")
    plane = Asset(AssetIR("empty", "base", (Link("base"),)))
    a = object_asset(Box((.04, .04, .04)), Pose((0, 0, .02)))
    preview = tmp_path / "preview.png"
    frame_sheet.generate(a, frame.inspect(a, "object"), tmp_path, preview, title="Collision-only preview")
    assert preview.is_file()
    work = tmp_path / "empty"
    work.mkdir()
    with pytest.raises(ValueError, match="no visible geometry pixels"):
        frame_sheet.generate(plane, frame.inspect(plane, "mount"), work, work / "empty.png", title="Empty preview")


def test_vendor_gripper_axes_need_no_convention_exception():
    from math import sqrt

    a = hand()
    a._interface = PartInterface("eef", {**a.interface.frames,
        "mount": Frame("mount", "base", Pose(quat=(sqrt(.5), 0, sqrt(.5), 0)))})
    declared = {"approach": "-x", "open": "+y", "pads": ["negative_pad", "positive_pad"]}
    g = frame.inspect(a, "eef", declared)
    assert g["outcome"] == "passed" and g["suggested_root_rotation_wxyz"] is None
    assert frame.inspect(a, "eef", {**declared, "approach": "+z"})["checks"]["approach"]["status"] == "failed"


def test_near_floor_vertices_do_not_support_an_off_center_single_contact():
    from scipy.spatial import ConvexHull
    from unienv_sim.assets.ir import TriangleMesh

    vertices = tuple((x, y, z) for z in (.000075, .100075) for x in (-.05, .05) for y in (-.05, .05)) + ((-.04, 0, 0),)
    mesh = TriangleMesh(vertices, tuple(map(tuple, ConvexHull(vertices).simplices)))
    a = Asset(AssetIR("foot", "base", (Link("base", Inertial(1., com=(0, 0, .05)), collisions=(CollisionGeom("h", mesh),)),)))
    finding = frame.inspect(a, "object")["checks"]["up"]
    assert finding["status"] == "inconclusive" and finding["contact_points"] == 1
    assert "near_floor_band_m" not in finding


@pytest.mark.parametrize("deployed,status", [({"turn": 3.141592653589793, "second": 0.}, "failed"),
                                               ({}, "inconclusive"), ({"turn": 0.}, "inconclusive")])
def test_declared_home_wins_and_must_cover_every_movable_joint(deployed, status):
    links = (Link("base"), Link("wrist"), Link("tool"))
    joints = (Joint("turn", "continuous", "base", "wrist", Pose((0, 0, .2))),
              Joint("second", "continuous", "wrist", "tool"))
    a = Asset(AssetIR("arm", "base", links, joints, (Frame("tcp", "tool", Pose((.25, 0, 0))),),
                      keyframes={"home": {"turn": 0., "second": 0.}, "deployed_home": deployed},
                      default_keyframe="deployed_home"))
    finding = frame.inspect(a, "arm")["checks"]["front"]
    assert finding["status"] == status
    if status == "failed":
        assert finding["home_keyframe"] == "deployed_home" and finding["endpoints"]["tcp"][0] == -.25


def test_offset_palm_link_uses_geometry_not_link_origin():
    palm = Link("palm", collisions=(CollisionGeom("palm", Box((.04, .04, .02)), Pose((0, -.06, 0))),))
    a = Asset(AssetIR("hand", "base", (Link("base"), palm),
                      (Joint("weld", "fixed", "base", "palm", Pose((0, .04, .08))),),
                      (Frame("mount", "base"), Frame("thumb_tip", "base", Pose((0, .01, .08)))), keyframes={"home": {}}))
    declared = {"approach": "+z", "open": "-y", "palm": "palm", "thumb": "thumb_tip"}
    finding = frame.inspect(a, "eef", declared)["checks"]["open"]
    assert finding["status"] == "failed" and finding["nearest_axis"] == "+y"
    assert finding["palm_center_source"] == "palm_geometry_bounds" and finding["palm_to_thumb_m"] == [0., .03, 0.]


def test_mirror_measures_peer_landmarks_even_when_peer_declares_reflected_axis():
    left, right = hand(home=True), hand(home=True)
    mount = left.interface.frames["mount"]
    declaration = {"approach": "+z", "open": "+y", "palm": "palm_centre", "thumb": "thumb_tip", "side": "left",
                   "mirror": "robots/parts/eefs/test_right@0.1.0"}
    for asset in (left, right):
        asset._interface = PartInterface("eef", {**asset.interface.frames, "mount": mount,
            "palm_centre": Frame("palm_centre", "base", Pose((0, 0, .075))),
            "thumb_tip": Frame("thumb_tip", "base", Pose((0, .025, .075)))})
    right_declared = {**declaration, "side": "right", "open": "-y", "mirror": "robots/parts/eefs/test_left@0.1.0"}
    g = frame.inspect(left, "eef", declaration, peer=lambda ref: (right, right_declared, ref))
    mirror = g["checks"]["mirror"]
    assert g["checks"]["open"]["status"] == "passed" and mirror["status"] == "failed"
    assert mirror["expected_peer_open"] == "-y" and mirror["observed_peer_open"] == "+y"


@pytest.mark.parametrize("roll", [0., 3.141592653589793 / 32])
def test_cylinder_side_support_is_a_line_independent_of_mesh_axial_roll(roll):
    from math import cos, pi, sin
    from unienv_sim.assets.ir import Cylinder

    c, s = cos(pi / 4), sin(pi / 4)
    a, b = cos(roll / 2), sin(roll / 2)
    sideways = object_asset(Cylinder(.05, .1), Pose((0., 0., .05), (c*a, s*a, -s*b, c*b)))
    standing = object_asset(Cylinder(.05, .1), Pose((0., 0., .05)))
    check = frame.inspect(sideways, "object")["checks"]["up"]
    assert check["status"] == "inconclusive" and check["contact_points"] == 2
    assert frame.inspect(standing, "object")["checks"]["up"]["status"] == "passed"


def test_out_of_limit_home_is_not_evidence_of_front():
    from unienv_sim.assets.ir import JointLimits

    links = (Link("base"), Link("wrist"))
    joint = Joint("turn", "revolute", "base", "wrist", Pose((0, 0, .2)), limits=JointLimits(2.8, 3.15))
    a = Asset(AssetIR("arm", "base", links, (joint,), (Frame("tcp", "wrist", Pose((.25, 0, 0))),),
                      keyframes={"home": {"turn": 0.}}))
    finding = frame.inspect(a, "arm")["checks"]["front"]
    assert finding["status"] == "inconclusive" and finding["invalid"] == {"turn": {"range": [2.8, 3.15], "position": 0.}}


@pytest.mark.parametrize("angle", [0., 3.141592653589793 / 4])
def test_asymmetric_palm_bounds_are_measured_in_mount_coordinates(angle):
    from math import cos, sin
    from scipy.spatial import ConvexHull
    from unienv_sim.assets.ir import TriangleMesh

    points = tuple((x, y, z) for x, y in ((0, 0), (.1, 0), (0, .1)) for z in (-.01, .01))
    mesh = TriangleMesh(points, tuple(map(tuple, ConvexHull(points).simplices)))
    palm = Link("palm", collisions=(CollisionGeom("palm", mesh),))
    rotation = Pose(quat=(cos(angle / 2), 0, 0, sin(angle / 2)))
    a = Asset(AssetIR("hand", "base", (Link("base"), palm), (Joint("weld", "fixed", "base", "palm", rotation),),
                      (Frame("mount", "palm"), Frame("thumb_tip", "palm", Pose((.04, .046, 0)))), keyframes={"home": {}}))
    declaration = {"approach": "+z", "open": "-x", "palm": "palm", "thumb": "thumb_tip"}
    finding = frame.inspect(a, "eef", declaration)["checks"]["open"]
    assert finding["status"] == "passed" and finding["palm_to_thumb_m"] == [-.01, -.004, 0.]
    assert frame.inspect(a, "eef", {**declaration, "open": "+y"})["checks"]["open"]["status"] == "failed"


def test_object_origin_uses_same_analytic_floor_as_primitive_support():
    from scipy.spatial.transform import Rotation
    from unienv_sim.assets.ir import Sphere

    feet = tuple(CollisionGeom(f"foot_{i}", Sphere(.25), Pose((x, y, .248), tuple(
        Rotation.from_euler("xyz", (2., angle, 0.), degrees=True).as_quat(scalar_first=True))))
        for i, (x, y, angle) in enumerate(((-.25, -.2, 6.), (.25, -.2, 8.), (0., .2, 12.))))
    a = Asset(AssetIR("three_foot", "base", (Link("base", Inertial(1., (0., 0., .248)), collisions=feet),)))
    evidence = frame.inspect(a, "object", {"up": "+z", "front": "+x", "origin": "base"})
    checks = evidence["checks"]
    assert evidence["outcome"] == "failed"
    assert checks["up"]["status"] == "passed" and checks["origin"]["status"] == "failed"
    assert checks["up"]["bottom_z_m"] == checks["origin"]["bottom_z_m"] == -.002


@pytest.mark.parametrize(("location", "quat", "mate", "status"), [
    ((0, 0, 0), (1, 0, 0, 0), "adapter_child", "passed"),
    ((0, 0, 0), (0, 0, 0, 1), "adapter_child", "passed"),  # deliberate tool clocking
    ((.002, 0, 0), (1, 0, 0, 0), "adapter_child", "failed"),
    ((0, 0, .002), (1, 0, 0, 0), "adapter_child", "failed"),
    ((0, 0, 0), (0, 1, 0, 0), "adapter_child", "failed"),
    ((0, 0, 0), (1, 0, 0, 0), "absent", "failed"),
])
def test_assembled_mount_landmarks_require_a_common_face(location, quat, mate, status):
    from unienv_sim_assets.spec import _frame

    base = Link("base", collisions=(CollisionGeom("base", Box((.2, .2, .1)), Pose((0, 0, .05))),))
    links = (base, Link("adapter"), Link("wrist"))
    joints = (Joint("adapter_mount", "fixed", "base", "adapter", Pose((.4, 0, .3))),
              Joint("wrist_mount", "fixed", "adapter", "wrist", Pose((0, 0, .05))))
    frames = (Frame("adapter_child", "adapter", Pose((0, 0, .05))),
              Frame("eef_mount_face", "wrist", Pose(location, quat)), Frame("tcp", "wrist"))
    declaration = _frame({"up": "+z", "front": "+x", "origin": "base", "mount_face": "eef_mount_face", "mount_to": mate})
    finding = frame.inspect(Asset(AssetIR("pair", "base", links, joints, frames, keyframes={"home": {}})), "assembled", declaration)
    assert finding["checks"]["mount_face"]["status"] == status
    assert finding["outcome"] == status


def test_camera_g13_checks_modes_and_stereo_baseline():
    a = object_asset(Box((.03, .02, .015)), Pose())
    a._interface = PartInterface("camera", {"left": Frame("left", "base"),
                                            "right": Frame("right", "base", Pose((.018, 0, 0)))})
    mode = {"name": "hd", "resolution": [1280, 720], "fps": 30, "fx_fy_cx_cy": [600, 600, 639.5, 359.5],
            "distortion": {"model": "none", "coefficients": []}, "source": "Synthetic test"}
    stereo = {"left": "left", "right": "right", "baseline_m": .018, "source": "Synthetic test"}
    data = {"camera": {"optical_axes": "right_down_forward", "stereo": stereo,
                       "sensors": {name: {"frame": name, "default_mode": "hd", "modes": [mode]}
                                   for name in ("left", "right")}}}

    def inspect():
        return frame.inspect(a, "camera", {"up": "+z", "front": "+x", "origin": "base"}, metadata=data)

    assert inspect()["outcome"] == "passed"
    stereo["baseline_m"] = .12
    assert "m apart" in inspect()["checks"]["camera"]["detail"]
    stereo["baseline_m"] = .018
    mode["distortion"]["coefficients"] = [1.]
    assert inspect()["outcome"] == "failed"


def test_camera_mode_angle_and_mask(tmp_path):
    from types import SimpleNamespace

    from PIL import Image

    from unienv_sim_assets.publish.camera import calibration

    asset = object_asset(Box((.03, .02, .015)), Pose())
    asset._interface = PartInterface('camera', {'eye': Frame('eye', 'base')})
    asset._manifest = SimpleNamespace(path=tmp_path / 'manifest.json')
    lens = {'model': 'equidistant', 'coefficients': [0.] * 4, 'max_angle': 95., 'mask': 'mask.png'}
    mode = {'name': 'raw', 'resolution': [8, 6], 'fps': 30, 'fx_fy_cx_cy': [4., 4., 3.5, 2.5],
            'distortion': lens, 'source': 'Synthetic test'}
    data = {'optical_axes': 'right_down_forward',
            'sensors': {'left': {'frame': 'eye', 'default_mode': 'raw', 'modes': [mode]}}}
    with pytest.raises(ValueError, match='mask'):
        calibration(asset, {}, data)
    for fmt, size in [('L', (6, 8)), ('RGB', (8, 6))]:
        Image.new(fmt, size).save(tmp_path / 'mask.png')
        with pytest.raises(ValueError, match='PNG'):
            calibration(asset, {}, data)
    for fmt in ('L', '1'):
        Image.new(fmt, (8, 6)).save(tmp_path / 'mask.png')
        calibration(asset, {}, data)
    for angle in (False, 0, 181, float('nan'), float('inf')):
        lens['max_angle'] = angle
        with pytest.raises(ValueError, match='max_angle'):
            calibration(asset, {}, data)


def test_flange_datum_uses_the_whole_fixed_component_but_not_moving_links():
    from unienv_sim.assets import Cylinder, Sphere, VisualGeom

    # Local +Z points along link +X. Walk up from the datum to the visual,
    # then down a different fixed joint to find the offending collider.
    visual = VisualGeom("face", Box((.08, .1, .1)))
    proxy = CollisionGeom("proxy", Cylinder(.021, .1))
    far = Sphere(.5)
    links = (Link("parent", visuals=(visual,)), Link("tip"), Link("tool", collisions=(proxy,)),
             Link("moving", visuals=(VisualGeom("far", far),), collisions=(CollisionGeom("far", far),)))
    joints = (Joint("datum", "fixed", "parent", "tip", Pose((.01, 0, 0))),
              Joint("weld", "fixed", "parent", "tool", Pose((.02, 0, 0))),
              Joint("turn", "continuous", "tip", "moving"))
    flange = Frame("flange_left", "tip", Pose((.005, 0, 0), (.5 ** .5, 0, .5 ** .5, 0)))
    asset = Asset(AssetIR("arm", "parent", links, joints))
    assert frame.flange_colliders(asset) is None
    asset._interface = PartInterface("arm", {flange.name: flange})
    row, = frame.flange_colliders(asset)["colliders"]
    assert (row["frame"], row["link"], row["geom"]) == ("flange_left", "tool", "proxy")
    assert row["visual_max_z_m"] == pytest.approx(.025)
    assert row["overshoot_m"] == pytest.approx(.001)


def test_flange_with_only_collision_geometry_cannot_be_certified():
    asset = object_asset(Box((.1, .1, .1)), Pose())
    asset._interface = PartInterface("arm", {"flange": Frame("flange", "base")})
    with pytest.raises(ValueError, match="No visual geometry"):
        frame.flange_colliders(asset)


@pytest.mark.parametrize("axis,pivot_x,coaxial", [
    ((0., 0., -1.), .01, True),       # antiparallel, offset pivot on flange axis
    ((0., 0., 1.), .0100009, True),   # within 1 μm
    ((0., 0., 1.), .0100011, False),
    ((0., 1., 0.), .01, False),
])
def test_pre_flange_follows_welds_and_checks_child_frame_pivot(axis, pivot_x, coaxial):
    from unienv_sim.assets import Sphere, VisualGeom

    links = (Link("root", collisions=(CollisionGeom("proxy", Sphere(.02)),)),
             Link("parent", visuals=(VisualGeom("shell", Sphere(.015)),)),
             Link("child"), Link("tip", visuals=(VisualGeom("tool", Sphere(.1)),)))
    joints = (Joint("p", "fixed", "root", "parent"),
              Joint("turn", "continuous", "parent", "child", Pose((0, 0, .02)),
                    axis=axis, pivot=(pivot_x, 0, 0), default_position=.2),
              Joint("c", "fixed", "child", "tip", Pose((.01, 0, 0))))
    asset = Asset(AssetIR("arm", "root", links, joints))
    asset._interface = PartInterface("arm", {"flange": Frame("flange", "tip")})
    evidence = frame.flange_colliders(asset)
    assert evidence["pre_flange"]["flange"] == {"joint": "turn", "status": "coaxial" if coaxial else "not coaxial"}
    if coaxial:
        row, = evidence["colliders"]
        assert row["component"] == "pre-flange" and row["link"] == "root"
        assert row["overshoot_m"] == pytest.approx(.005) and row["status"] == "failed"
    else:
        assert not evidence["colliders"]
