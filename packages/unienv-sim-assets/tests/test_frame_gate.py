"""Synthetic canonical IR fixtures for build-time G13 measurements."""
from unienv_sim import Asset, Pose
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Frame, Link, Mesh
from unienv_sim.assets.composition import PartInterface
from unienv_sim_assets.publish import frame


def object_asset(shape, origin):
    return Asset(AssetIR("object", "base", (Link("base", collisions=(CollisionGeom("hull", shape, origin),)),)))


def test_object_stability_infers_up_and_rotation_but_not_front():
    a = object_asset(Box((.08, .02, .08)), Pose((0, 0, .04)))
    g = frame.inspect(a, "object", {"up": "+z", "front": "+x", "origin": "base"})
    assert g["checks"]["origin"]["status"] == "passed"
    assert g["checks"]["front"]["status"] == "human"
    assert g["checks"]["up"]["status"] == "failed"
    assert g["inferred"]["up"]["nearest_axis"] in {"+y", "-y"}
    assert g["suggested_root_rotation_wxyz"] != [1., 0., 0., 0.]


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
