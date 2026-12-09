"""Synthetic canonical IR fixtures for build-time G13 measurements."""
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


def hand(offset=0.):
    def attachment(name, y):
        return Frame(name, "base", Pose((offset, y, .075)))
    points = {"negative_pad": attachment("negative_pad", -.02), "positive_pad": attachment("positive_pad", .02)}
    a = object_asset(Box((.025, .05, .075)), Pose((offset, 0, .0375)))
    a._interface = PartInterface("eef", {"mount": Frame("mount", "base"), "tcp": Frame("tcp", "base"), **points})
    return a


def test_eef_checks_signed_pads_and_mirrored_peer():
    a = hand()
    declared = {"approach": "+z", "open": "+y", "pads": ["negative_pad", "positive_pad"],
                "side": "left", "mirror": "robots/parts/eefs/test_right@0.1.0"}

    def peer(asset):
        return lambda ref: (asset, {"side": "right"}, ref)

    good = frame.inspect(a, "eef", declared, peer=peer(hand()))
    assert good["outcome"] == "passed" and good["checks"]["open"]["signed"]
    assert good["checks"]["mirror"]["status"] == "passed"
    bad = frame.inspect(a, "eef", {**declared, "pads": list(reversed(declared["pads"]))}, peer=peer(hand(.02)))
    assert bad["checks"]["open"]["status"] == "failed"
    assert bad["checks"]["mirror"]["status"] == "failed"
    inferred = frame.inspect(a, "eef", {k: v for k, v in declared.items() if k != "pads"}, pad_hints=declared["pads"])
    assert inferred["checks"]["open"]["status"] == "inconclusive"
    assert inferred["checks"]["mirror"]["status"] == "inconclusive"
