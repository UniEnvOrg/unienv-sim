import json

from unienv_sim import CameraSpec, Choice, Fixed, Intrinsics, ObjectSpec, Pose, RobotSpec, SceneSpec, Uniform
from unienv_sim.assets import (
    AssetIR, AssetOverrides, Capsule, Cylinder, GeomOverride, Joint, JointLimits, Link, LinkOverride, VisualGeom,
)


def test_scene_and_override_roundtrip():
    overrides = AssetOverrides(links={"link": LinkOverride(mass=Uniform(1, 2))}, geoms={
        "link/a": GeomOverride(geometry=Capsule(.2, .5)),
        "link/b": GeomOverride(geometry=Cylinder(.2, .5)),
    })
    scene = SceneSpec(.03, robots=[RobotSpec("arm", {"*": "arm.urdf"},
                                           initial_joint_positions={"ball": Fixed((1, 0, 0, 0))}, overrides=overrides)],
                      objects=[ObjectSpec("obj", "obj.glb", pose=Choice([Pose(), Pose((1, 2, 3))]), overrides=overrides)],
                      cameras=[CameraSpec("front", (80, 60), Intrinsics(50, 50, 40, 30))])
    doc = json.loads(json.dumps(scene.to_dict(), allow_nan=False))
    decoded = SceneSpec.from_dict(doc)
    assert decoded.to_dict() == doc
    assert decoded.robots[0].asset == {"*": "arm.urdf"}
    assert decoded.robots[0].initial_joint_positions["ball"].value == (1, 0, 0, 0)
    assert isinstance(decoded.robots[0].overrides.geoms["link/a"].geometry, Capsule)
    assert isinstance(decoded.objects[0].overrides.geoms["link/b"].geometry, Cylinder)
    assert isinstance(decoded.cameras[0].intrinsics, Intrinsics)
    patch = json.loads(json.dumps(overrides.to_dict()))
    assert AssetOverrides.from_dict(patch).to_dict() == patch
    assert patch["geoms"]["link/b"]["geometry"]["_type"] == "Cylinder"


def test_ir_geometry_union_and_unbounded_limits_are_lossless():
    ir = AssetIR("asset", "base", (Link("base", visuals=(VisualGeom("a", Capsule(.2, .5)),
                                                        VisualGeom("b", Cylinder(.2, .5)))), Link("child")),
                 (Joint("joint", "continuous", "base", "child", limits=JointLimits(-float("inf"), float("inf"))),))
    doc = json.loads(json.dumps(ir.to_dict(), allow_nan=False))
    assert AssetIR.from_dict(doc) == ir
