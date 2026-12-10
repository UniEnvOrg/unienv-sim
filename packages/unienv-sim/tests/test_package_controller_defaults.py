"""Package defaults, recipe priority and init-time overrides at the public API."""
import json
from dataclasses import replace

import pytest

from unienv_sim import Asset, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.assets.composition import Composition, Mount, PartInterface
from unienv_sim.assets.ir import Actuator, AssetIR, Frame, Joint, JointLimits, Link
from unienv_sim.controllers import EEFPoseController


def _part(path, role, frame_name, *, controllers, keyframes):
    path.mkdir()
    # Source declares keyframes, but controller defaults live in the manifest.
    joint = Joint("slide", "prismatic", "base", "tip", limits=JointLimits(-1., 1.))
    ir = AssetIR(role, "base", (Link("base"), Link("tip")), (joint,),
                 actuators=(Actuator("driver", "slide", "position", kp=50.),), keyframes=keyframes,
                 default_keyframe="home" if "home" in keyframes else None)
    from unienv_sim.assets.composition import at_default_keyframe

    ir = at_default_keyframe(ir)
    (path / "model.json").write_text(json.dumps(ir.to_dict()))
    frame = {"link": "tip" if role == "arm" else "base"}
    frames = {frame_name: frame, **({"tcp": {"link": "tip"}} if role == "eef" else {})}
    manifest = {"sources": {"*": "model.json"}, "interface": {"role": role, "frames": frames},
                "controllers": controllers}
    (path / "manifest.json").write_text(json.dumps(manifest))
    return Asset.load(path)


def test_named_recipe_overrides_and_explicit_controller_kwargs(tmp_path):
    pytest.importorskip("mink")
    arm = _part(tmp_path / "arm", "arm", "flange",
                controllers={"arm": {"links": "flange", "joints": ["slide"], "mode": "absolute",
                                     "frame": "base", "max_joint_speed": .2, "home_joint_speed": .3}},
                keyframes={"home": {"slide": .1}, "inspection": {"slide": .4}})
    gripper = _part(tmp_path / "eef", "eef", "mount",
                    controllers={"gripper": {"joints": ["slide"], "open_targets": {"slide": .4},
                                             "close_targets": {"slide": .1}, "max_joint_speed": {"slide": .2}}},
                    keyframes={"home": {"slide": .4}, "inspection": {"slide": .5}})
    assert arm.ir.default_keyframe == "home" and arm.ir.joints[0].default_position == .1
    assert arm.ir.content_hash() != replace(arm.ir, controllers={}).content_hash()
    recipe = Composition("body", {"body": arm, "jaw": gripper}, (Mount("jaw", "body", "flange", prefix="g_"),),
                         keyframes={"inspection": {"slide": .8}},
                         controllers={"arm": {"links": "g_tcp", "max_joint_speed": .5},
                                      "g_gripper": {"close_targets": {"g_slide": .2}}})
    asset = Asset.compose(recipe, name="robot")
    assert asset.ir.keyframes == {"home": {"slide": .1, "g_slide": .4}, "inspection": {"slide": .8, "g_slide": .5}}
    assert asset.ir.controllers["arm"] == {"links": "g_tcp", "joints": ["slide"], "mode": "absolute",
                                             "frame": "base", "max_joint_speed": .5, "home_joint_speed": .3}
    assert asset.ir.controllers["g_gripper"] == {"joints": ["g_slide"], "open_targets": {"g_slide": .4},
                                                   "close_targets": {"g_slide": .2}, "max_joint_speed": {"g_slide": .2}}
    assert Asset.from_dict(json.loads(json.dumps(asset.to_dict()))).ir.controllers == asset.ir.controllers
    assert AssetIR.from_dict(asset.ir.to_dict()).controllers == asset.ir.controllers
    world = make_world(SceneSpec(.02, robots=[RobotSpec("robot", asset)]), physics="reference", device="cpu")
    node = EEFPoseController.from_asset(world, "eef", "robot", controller="arm", frame="world", max_joint_speed=None)
    with make_env(world, [node]) as env:
        env.reset()
        meta = node.action_space.metadata
        assert meta["links"] == ("g_tcp",) and meta["frame"] == "world" and meta["mode"] == "absolute"
        assert "max_joint_speed" not in meta and meta["home_joint_speed"] == .3


def test_standalone_namespace_and_invalid_override(tmp_path):
    arm = _part(tmp_path / "arm", "arm", "flange", controllers={"arm": {"links": "flange", "joints": ["slide"]}},
                keyframes={})
    arm._interface = PartInterface("arm", {"flange": Frame("flange", "tip")})
    with pytest.raises(ValueError, match=r"arm\.links"):
        Asset.compose(Composition("body", {"body": arm}, (), controllers={"arm": {"links": "unknown"}}), name="bad")
    pytest.importorskip("mink")
    world = make_world(SceneSpec(.02, robots=[RobotSpec("robot", arm)]), physics="reference")
    node = EEFPoseController.from_asset(world, "arm", "robot")
    with make_env(world, [node]) as env:
        env.reset()
        assert node.action_space.metadata["links"] == ("flange",)
