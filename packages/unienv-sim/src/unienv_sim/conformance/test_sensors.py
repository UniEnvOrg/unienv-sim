"""Analytic checks for every declared sensor implementation and backend."""

from pathlib import Path

import numpy as np
import pytest

from unienv_sim import ObjectSpec, Pose, SceneSpec, make_env
from unienv_sim.nodes import IMUNode
from unienv_sim.plugins import backends, get_backend
from unienv_sim.state import fields as f

from .helpers import ARM, CASES, G, MASS, requires_dynamic_sensor_fixture, sensor_case
from .parity_evidence import claim
from .scenes import asset, host


# Adapter-specific rules are an independent oracle, not read from the build report.
_DERIVED_RULES = {("genesis", "ForceTorque"): ("physics.genesis.wrench",)}


_NATIVE_APPROX = {("genesis", "JointTorque"): "physics.genesis.native_joint_torque"}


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
    native_approx = _NATIVE_APPROX.get((sim_backend, kind)) if implementation == "native" else None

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
        rules = (("sensor.derived", *_DERIVED_RULES.get((sim_backend, kind), ()))
                 if implementation == "derived" else (native_approx,) if native_approx else ())
        assert tuple(item["rule_id"] for item in actual_items) == rules
        record_property("parity", [claim(f"{sim_backend}:physics", f"sensor.{kind}",
                                         "approximated" if implementation == "derived" or native_approx else "native")])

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
            rotated_mount = "pose" in params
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
    if requires_dynamic_sensor_fixture(get_backend(sim_backend)):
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


@pytest.mark.parametrize("quantity", ["smooth", "constraint", "projected"])
def test_joint_force_gravity(sim_backend, physics, sensor_world, quantity):
    """Distinguish smooth gravity load, a limit reaction, and projected drive load."""
    from dataclasses import replace

    from unienv_sim import Asset
    from unienv_sim.assets.ir import JointLimits
    from unienv_sim.errors import UnsupportedError
    from unienv_sim.nodes import JointForceNode

    scene, params = sensor_case("JointTorque", sim_backend)
    robot, = scene.robots
    ir = robot.asset.ir
    joint, = ir.joints
    if quantity == "smooth":
        ir = replace(ir, actuators=())  # Gravity alone acts on the positive hinge axis.
    elif quantity == "constraint":
        ir = replace(ir, joints=(replace(joint, limits=JointLimits(-1., 0.)),), actuators=())
    scene = replace(scene, robots=(replace(robot, asset=Asset(ir)),))
    world = sensor_world(scene, num_envs=2)
    if quantity not in world.capabilities.joint_force_quantities:
        with pytest.raises(UnsupportedError, match=f"does not expose '{quantity}'"):
            JointForceNode(world, "load", quantity=quantity, **params)
        return
    node = JointForceNode(world, "load", quantity=quantity, **params)
    env = make_env(world, [node])
    try:
        env.reset()
        for _ in range(1 if quantity == "smooth" else 100):
            obs = env.step(None)[0]
        expected = MASS * G * ARM * (1 if quantity == "smooth" else -1)
        np.testing.assert_allclose(host(obs["force"]), np.full((2, 1), expected), atol=.06, rtol=0)
        meta = node.observation_space["force"].metadata
        assert meta["quantity"] == quantity
        assert list(meta["units"]) == ["N*m"] and list(meta["names"]) == ["pivot"]
    finally:
        env.close()


@pytest.mark.parametrize(("mode", "split"), [("park", False), ("park", True), ("native", False), ("reload", False)])
def test_range_slots(physics, sensor_world, mode, split):
    from unienv_sim import ObjectSlot
    from unienv_sim.nodes import RangeNode

    from .helpers import _block

    if mode not in physics.capabilities.slot_modes or "Range" not in physics.capabilities.derived_sensors:
        pytest.skip(f"derived Range with {mode} slots not declared")
    eye = ObjectSpec("eye", _block("eye"), fixed=True)
    other = asset("arm.xml") if split else _block("b", (.4, .2, .2))
    slot = ObjectSlot("target", [ObjectSpec("a", _block("a", (.2, .2, .2))), ObjectSpec("b", other)],
                      p=[1, 0], mode=mode, pose=Pose((1.2345, 0., 0.)), allow_empty=mode != "reload")
    world = sensor_world(SceneSpec(.01, objects=[eye], slots=[slot]), num_envs=3)
    # An inactive mesh must not shorten a nearby hit, even at long range.
    node = RangeNode(world, "scan", mount=("eye", "eye"),
                     directions=[(1, 0, 0), (1, 1, -1), (0, 0, -1)], max_range=float(np.finfo(np.float32).max))
    assert node.computed == "derived"

    def check(expected):
        reading = host(node.get_observation()["range"])
        np.testing.assert_allclose(reading[:, 0], expected, atol=1e-6, rtol=0)
        assert np.isposinf(reading[:, 1:]).all()  # toward parked choice 0 and straight down

    with make_env(world, [node]) as env:
        env.reset()
        check([1.1345] * 3)
        if mode != "reload":
            # A newly activated choice may have its own retained pose. Specify
            # the pose rather than assuming it inherits the previous choice’s.
            world.write_state({"target": {f.SLOT_CHOICE: [1], f.ROOT_POSE: [[1.2345, 0, 0, 1, 0, 0, 0]]}},
                              mask=[False, True, False])
            world.write_state({"target": {f.SLOT_CHOICE: [-1]}}, mask=[False, False, True])
            distance = 1.1545 if split else 1.0345
            check([1.1345, distance, np.inf])
            env.reset(mask=np.array([False, False, True]))
            check([1.1345, distance, 1.1345])


def test_range_slots_explicit_native(sim_backend, physics, sensor_world):
    from unienv_sim import ObjectSlot
    from unienv_sim.nodes import RangeNode

    from .helpers import _block

    if "Range" not in physics.overrides or "reload" not in physics.capabilities.slot_modes:
        pytest.skip("native Range or reload slots not declared")
    slot = ObjectSlot("slot", [ObjectSpec("box", asset("box.urdf"))], mode="reload")
    eye = ObjectSpec("eye", _block("eye"), fixed=True)
    world = sensor_world(SceneSpec(.01, objects=[eye], slots=[slot]))
    node = RangeNode(world, "scan", mount=("eye", "eye"), impl=backends()[sim_backend].distribution)
    with pytest.raises(ValueError, match="native range with slots"):
        make_env(world, [node])
