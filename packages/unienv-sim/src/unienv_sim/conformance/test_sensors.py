"""Analytic checks for every declared sensor implementation and backend."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Asset, AssetIR, ObjectSpec, Pose, RobotSpec, SceneSpec, make_env
from unienv_sim.assets.ir import Actuator, Box, CollisionGeom, Inertial, Joint, Link
from unienv_sim.nodes import (
    ForceTorqueNode,
    IMUNode,
    JointTorqueNode,
    RangeNode,
    TactileNode,
)
from unienv_sim.plugins import backends
from unienv_sim.state import fields as f

from .parity_evidence import claim
from .scenes import asset, host

MASS, G, ARM = 2., 9.81, .25
CASES = {"IMU": IMUNode, "ForceTorque": ForceTorqueNode, "JointTorque": JointTorqueNode,
         "Range": RangeNode, "Tactile": TactileNode}


def _inertia(mass=MASS, com=(0., 0., 0.)):
    return Inertial(mass, com, (.03, .03, .03, 0., 0., 0.))


def _block(name, size=None):
    shapes = () if size is None else (CollisionGeom("collision", Box(size)),)
    return Asset(AssetIR(name, name, (Link(name, _inertia(), collisions=shapes),)))


def _tree(kind):
    joint = Joint("pivot", kind, "base", "load", axis=(0., 1., 0.) if kind == "revolute" else (0., 0., 1.))
    com = (ARM, 0., 0.) if kind != "continuous" else (0., 0., 0.)
    links = (Link("base", _inertia()), Link("load", _inertia(com=com)))
    actuators = (Actuator("drive", "pivot", "position", kp=4000., kd=20.),) if kind == "revolute" else ()
    return Asset(AssetIR("rig", "base", links, (joint,), actuators=actuators))


def sensor_case(kind, backend=None):
    scene, params = _sensor_case(kind)
    if backend in {"isaaclab", "isaaclab-newton"} and kind == "ForceTorque":
        # Isaac binds an incoming joint wrench only at uncollapsed cuts. A
        # free horizontal axis keeps this fixture articulated without changing
        # its analytic gravity force or torque.
        robot = scene.robots[0]
        ir = robot.asset.ir
        joint = replace(ir.joints[0], type="prismatic", axis=(1., 0., 0.))
        scene = replace(scene, robots=(replace(robot, asset=Asset(replace(ir, joints=(joint,)))),))
        params["pose"] = Pose((.1, .2, 0.), (2**-.5, 0., 0., 2**-.5))
    if kind == "Range" and backend not in {"isaaclab", "isaaclab-newton"}:
        # MuJoCo-family native rangefinding requires verbatim MJCF collision
        # geoms rather than regenerated, invisible collision proxies.
        path = Path(__file__).with_name("fixtures") / "sensor-wall.xml"
        eye, wall = scene.objects
        scene = replace(scene, objects=(eye, replace(wall, asset=Asset.load({"*": path, "mujoco": path}))))
    if backend == "mjx" and kind in {"ForceTorque", "Range"}:
        # The JAX MJX solver requires a nonempty generalized state. A free,
        # collision-free body makes these otherwise static fixtures step-able.
        scene = replace(scene, objects=(*scene.objects, ObjectSpec("free", _block("free"))))
    return scene, params


def _sensor_case(kind):
    if kind == "Range":
        wall = asset("sensor-wall.xml")
        return SceneSpec(.01, objects=(ObjectSpec("eye", _block("eye"), fixed=True),
                                      ObjectSpec("wall", wall, Pose((2.1, 0., 0.)), fixed=True))), {
                                          "mount": ("eye", "eye"), "directions": [(1, 0, 0), (-1, 0, 0)]}
    if kind == "Tactile":
        return SceneSpec(.01, objects=(ObjectSpec("pad", _block("pad", (.8, .8, .1)), fixed=True),
                                      ObjectSpec("box", _block("box", (.14, .14, .14)), Pose((.18, .18, .122))))), {
                                          "mount": ("pad", "pad"), "pose": Pose((0., 0., .05)),
                                          "size": (.8, .8), "shape": (2, 2), "depth": .03}
    joint = {"IMU": "continuous", "ForceTorque": "fixed", "JointTorque": "revolute"}[kind]
    params = {"entity": "rig", "joints": ["pivot"]} if kind == "JointTorque" else {"mount": ("rig", "load")}
    return SceneSpec(.01, robots=(RobotSpec("rig", _tree(joint)),)), params


@pytest.fixture
def sensor_world(create_world, pytestconfig):
    from unienv_sim import HostConfig

    def create(scene, **kwargs):
        if pytestconfig.getoption("--host-sensors"):
            kwargs["physics_host"] = HostConfig(call_timeout=240.)
        return create_world(scene, **kwargs)

    return create


@pytest.mark.parametrize("kind", list(CASES))
@pytest.mark.parametrize("implementation", ["native", "derived"])
def test_sensor_analytics(sim_backend, physics, sensor_world, kind, implementation, record_property):
    if implementation == "native" and kind not in physics.overrides:
        pytest.skip("no native contract implementation declared")
    if implementation == "derived" and kind not in physics.capabilities.derived_sensors:
        pytest.skip("no derived contract implementation declared")
    scene, params = sensor_case(kind, sim_backend)
    world = sensor_world(scene, num_envs=2)
    impl = backends()[sim_backend].distribution if implementation == "native" else "generic"
    node = CASES[kind](world, "sensor", impl=impl, **params)
    env = make_env(world, [node])
    errors = {}

    def check(obs, key, target, atol):
        observed = host(obs[key])
        target = np.broadcast_to(target, observed.shape)
        assert observed.shape == node.observation_space[key].shape
        # Assert masks separately to avoid inf - inf in the error record.
        np.testing.assert_array_equal(np.isposinf(observed), np.isposinf(target))
        finite = np.isfinite(target)
        errors[key] = max(errors.get(key, 0.), float(np.max(abs(observed[finite] - target[finite]), initial=0)))
        record_property("sensor_errors", errors)
        np.testing.assert_allclose(observed, target, atol=atol, rtol=0)
        actual_metadata = node.observation_space[key].metadata
        assert actual_metadata["computed"] == implementation
        actual_items = actual_metadata.to_dict()["fallbacks"]
        expected_items = [item for item in world.build_report()["fallbacks"] if "sensor/sensor" in item["outputs"]]
        assert actual_items == expected_items
        rules = ["sensor.derived"] if implementation == "derived" else []
        if sim_backend == "genesis" and kind == "ForceTorque" and implementation == "derived":
            rules.append("physics.genesis.wrench")
        assert [item["rule_id"] for item in actual_items] == rules
        record_property("parity", [claim(f"{sim_backend}:physics", f"sensor.{kind}",
                                         "approximated" if implementation == "derived" else "native")])

    try:
        record_property("sensor_build", world.build_report())
        assert world.build_report()["sensors"]["sensor"]["computed"] == implementation
        env.reset()
        if kind == "IMU":
            obs = env.step(None)[0]
            check(obs, "specific_force", [0., 0., G], .02)
            check(obs, "orientation", [1., 0., 0., 0.], .001)
            world.write_state({"rig": {f.JOINT_VEL: world.backend.asarray([[1.75], [1.75]],
                                                                           dtype=world.backend.default_floating_dtype,
                                                                           device=world.device)}})
            obs = env.step(None)[0]
            check(obs, "angular_velocity", [0., 0., 1.75], .001)
            check(obs, "specific_force", [0., 0., G], .02)
        elif kind == "ForceTorque":
            rotated_mount = sim_backend in {"isaaclab", "isaaclab-newton"}
            target = ([0., 0., MASS * G, (.1 - ARM) * MASS * G, .2 * MASS * G, 0.] if rotated_mount
                      else [0., 0., MASS * G, 0., -MASS * G * ARM, 0.])
            check(env.step(None)[0], "wrench", target, .03)
            if rotated_mount:
                _, reset_obs, _ = env.reset(mask=np.array([False, True]))
                assert np.isnan(host(reset_obs["wrench"])).all()
                np.testing.assert_allclose(host(node.get_observation()["wrench"])[0], target, atol=.03)
                check(env.step(None)[0], "wrench", target, .03)
        elif kind == "JointTorque":
            for _ in range(100):
                obs = env.step(None)[0]
            check(obs, "effort", [-MASS * G * ARM], .06)
        elif kind == "Range":
            check(env.step(None)[0], "range", [2., np.inf], .001)
        else:
            for _ in range(100):
                obs = env.step(None)[0]
            check(obs, "pressure", [[0., 0.], [0., MASS * G / .16]], 2.5)
    finally:
        env.close()


def test_native_sensor_scene_recording(sensor_world, physics, sim_backend):
    import json

    from unienv_sim import NativeElement
    from unienv_sim.nodes import sensor_from_config

    if "IMU" not in physics.overrides:
        pytest.skip("native IMU is not declared")
    path = Path(__file__).with_name("fixtures") / "sensor-wall.xml"
    scene = SceneSpec(.01)
    world = sensor_world(scene)
    world.scene.add_object(ObjectSpec("wall", asset(path.name), fixed=True), owner="task")
    if sim_backend == "mjx":
        world.scene.add_object(ObjectSpec("free", str(path.with_name("box.urdf")), Pose((4., 0., 0.))), owner="task")
    world.scene.add(NativeElement("foreign", "foreign-backend", "opaque", {"_tuple": [1]}), owner="other")
    node = IMUNode(world, "imu", mount=("wall", "wall"))
    env = make_env(world, [node])
    try:
        record = json.loads(json.dumps({"scene": world.scene.to_dict(), "build": world.build_report()}, allow_nan=False))
        provenance = record["scene"]["owners"]
        assert provenance["wall"] == "task"
        rows = record["build"]["native_elements"]
        assert rows["foreign"]["status"] == "ignored"
        assert all(row["status"] == "built" and row["owner"] == "imu" for key, row in rows.items() if key != "foreign")
        env.step(None)
        original = host(node.get_observation()["specific_force"]).copy()
    finally:
        env.close()
    replay = sensor_world(SceneSpec.from_dict(record["scene"]))
    recreated = sensor_from_config(replay, "imu", record["build"]["sensors"]["imu"])
    env = make_env(replay, [recreated])
    try:
        assert replay.scene.owners == provenance
        assert replay.build_report()["native_elements"] == rows
        assert replay.scene.native_elements[0].data == {"_tuple": [1]}
        env.step(None)
        np.testing.assert_allclose(host(recreated.get_observation()["specific_force"]), original, atol=.0001)
    finally:
        env.close()
