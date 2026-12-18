"""Reusable conformance scenes and tasks for backend tests and verification tools.

These builders do not collect tests or start a simulator. Use ``projection_scene``
for metric depth and labels, ``sensor_case`` with a kind from ``CASES`` for analytic
sensors, ``lighting_camera`` for the photometry target, and ``mechanism`` or
``ReachTask`` for actuator and recording checks.
"""

from dataclasses import replace
from pathlib import Path

import numpy as np

from unienv_sim import Asset, CameraSpec, Intrinsics, ObjectSpec, Pose, RobotSpec, SceneSpec
from unienv_sim.assets.ir import Actuator, AssetIR, Box, CollisionGeom, Inertial, Joint, JointLimits, Link
from unienv_sim.plugins import get_backend
from unienv_sim.nodes import ForceTorqueNode, IMUNode, JointTorqueNode, RangeNode, TactileNode, TaskNode, TaskSignals

from .scenes import asset

__all__ = ("ARM", "CASES", "G", "MASS", "ReachTask", "lighting_camera", "mechanism", "projection_scene", "sensor_case",
           "cabinet_scene", "check_cabinet", "check_target_schedule", "physics_for_render", "renderer_for_pairing", "solid_texture",
           "gaussian_ply_header", "write_gaussian_ply")


def projection_scene(variant, outputs):
    """Build the off-axis metric-depth and label test scene."""
    # Camera turned +90 degrees about Z: world Y becomes camera horizontal,
    # world -X vertical. Both test points are off-axis so radial depth is wrong.
    quat = (np.sqrt(.5), 0., 0., np.sqrt(.5))
    objects = [ObjectSpec("marker", asset("box.urdf"), fixed=True, pose=Pose((.18, .27, 1.8), quat)),
               ObjectSpec("other", asset("box.urdf"), fixed=True, pose=Pose((-.3, -.28, 2.1), quat))]
    return SceneSpec(.02, objects=objects, cameras=[CameraSpec("camera", (112, 80), Intrinsics(132, 81, 42, 34),
        pose=Pose((.03, -.02, .25), quat), outputs=dict.fromkeys(outputs, variant), near=.04, far=7.)])


def lighting_camera(consumer, name="camera"):
    """Return the top-down camera for the photometry target."""
    return CameraSpec(name, (64, 64), Intrinsics(64, 64, 32, 32), pose=Pose((0, 0, 2), (0, 1, 0, 0)),
                      outputs={"rgb": consumer})


def mechanism(**actuator):
    """Return a one-DOF prismatic mechanism with the requested actuator."""
    box = Box((.1, .12, .13))
    return Asset(AssetIR("slide", "base", (Link("base"), Link("carriage",
        Inertial(1, inertia=(.006, .005, .004, 0, 0, 0)), collisions=(CollisionGeom("box", box),))),
        (Joint("slide", "prismatic", "base", "carriage", axis=(1, 0, 0), limits=JointLimits(-4., 4.)),),
        actuators=(Actuator("drive", "slide", **(actuator or {"kind": "effort"})),)))


class ReachTask(TaskNode):
    """Score the second arm joint position for recording and replay checks."""

    def evaluate(self, state):
        position = state["arm"]["joint_pos"][:, 1]
        success = position > .29
        return TaskSignals(position, success & False, success)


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


def requires_dynamic_sensor_fixture(spec):
    """A physics-only MuJoCo-family solver needs nonempty generalized state."""
    return spec is not None and "mujoco" in spec.families and spec.render is None


def sensor_case(kind, backend=None):
    """Return the analytic scene and node parameters for a declared sensor kind."""
    scene, params = _sensor_case(kind)
    spec = get_backend(backend) if backend else None
    isaac_family = spec is not None and "isaac" in spec.families
    if isaac_family and kind == "ForceTorque":
        # Isaac binds an incoming joint wrench only at uncollapsed cuts. A
        # free horizontal axis keeps this fixture articulated without changing
        # its analytic gravity force or torque.
        robot = scene.robots[0]
        ir = robot.asset.ir
        joint = replace(ir.joints[0], type="prismatic", axis=(1., 0., 0.))
        scene = replace(scene, robots=(replace(robot, asset=Asset(replace(ir, joints=(joint,)))),))
        params["pose"] = Pose((.1, .2, 0.), (2**-.5, 0., 0., 2**-.5))
    if kind == "Range" and not isaac_family:
        # MuJoCo-family native rangefinding requires verbatim MJCF collision
        # geoms rather than regenerated, invisible collision proxies.
        path = Path(__file__).with_name("fixtures") / "sensor-wall.xml"
        eye, wall = scene.objects
        scene = replace(scene, objects=(eye, replace(wall, asset=Asset.load({"*": path, "mujoco": path}))))
    if requires_dynamic_sensor_fixture(spec) and kind in {"ForceTorque", "Range"}:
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


def physics_for_render(backend, *, split=False):
    """Select fused physics where available, or the reference split driver."""
    return backend if not split and get_backend(backend).physics else "reference"


def renderer_for_pairing(backend, *, split=False):
    """Use the standalone reference camera for the reference split check."""
    return "reference-camera" if split and backend == "reference" else backend


def solid_texture(path, rgb, size=(8, 8)):
    """Write a constant RGB patch and return the path as a string."""
    from PIL import Image

    Image.new("RGB", size, rgb).save(path)
    return str(path)


def gaussian_ply_header(columns, count, *, binary=False):
    """Format a float-column PLY header for a known Gaussian fixture."""
    encoding = "binary_little_endian" if binary else "ascii"
    return (f"ply\nformat {encoding} 1.0\nelement vertex {count}\n"
            + "".join(f"property float {column}\n" for column in columns) + "end_header\n")


def write_gaussian_ply(path, columns, vertices):
    """Write test vertices as binary little-endian float32."""
    vertices = np.asarray(vertices, dtype="<f4")
    with path.open("wb") as stream:
        stream.write(gaussian_ply_header(columns, len(vertices), binary=True).encode())
        vertices.tofile(stream)


def check_target_schedule(world):
    """Compare device-side staggered switches with explicit writes on the two-link arm."""
    from .scenes import assert_close, assert_equal, host
    from unienv_sim.state import fields as f

    assert world.capabilities.tick_scheduled_targets
    initial = np.array([[.1, -.1], [.2, -.2]], np.float32)
    # Change delays, values and interval length, but not the graph layout.
    intervals = [(4, np.array([[0, 4], [2, 1]]), -initial), (3, np.array([[3, 2], [0, 1]]), 2 * initial)]
    world.reset()
    world.set_actuator_targets('arm', 'position', initial)
    old = initial
    for ticks, switch, values in intervals:
        with world.control_interval(ticks, ticks * world.world_timestep):
            # Reverse columns. The elbow drive also has non-unit gear.
            world.stage_targets(('arm', 'position', (1, 0)), values[:, ::-1], switch_tick=switch[:, ::-1])
            for i in range(ticks):
                world.step()
                applied = switch <= (ticks if i + 1 == ticks else i)
                assert_equal(world.state()['arm'][f.ACTUATOR_TARGET_POS], np.where(applied, values, old))
        old = values
    world.step()  # normal graph must keep the final boundary command
    expected = host(world.state()['arm'][f.JOINT_VEL]).copy()

    world.reset()
    old = initial
    for ticks, switch, values in intervals:
        for i in range(ticks):
            world.set_actuator_targets('arm', 'position', np.where(switch <= i, values, old))
            world.step()
        old = values
    world.set_actuator_targets('arm', 'position', old)
    world.step()
    assert_close(world.state()['arm'][f.JOINT_VEL], expected, atol=1e-6)


def cabinet_scene(frozen):
    """A hinged cabinet with a sliding tray and a free payload just above it."""
    from unienv_sim.assets import AssetOverrides, JointOverride, VisualGeom

    block = Box((.1, .1, .1))
    links = tuple(Link(name, Inertial(1., inertia=(.01, .01, .01, 0., 0., 0.)),
                       visuals=(VisualGeom('panel', block, Pose((.01, -.02, .03))),),
                       collisions=(CollisionGeom('block', block),)) for name in ('base', 'door', 'drawer'))
    joints = (Joint('hinge', 'revolute', 'base', 'door', Pose((0., 0., .2))),
              Joint('slide', 'prismatic', 'door', 'drawer', Pose((0., 0., .2)), axis=(1., 0., 0.)))
    q = {'hinge': .32, 'slide': .024}
    overrides = AssetOverrides(joints={name: JointOverride(fixed=True, default_position=q.pop(name)) for name in frozen})
    fixture = RobotSpec('fixture', Asset(AssetIR('cabinet', 'base', links, joints)), fixed_base=True,
                        initial_joint_positions=q, overrides=overrides)
    payload = ObjectSpec('payload', Asset(AssetIR('cube', 'base', links[:1])), pose=Pose((.023, .008, .51)))
    return SceneSpec(.002, robots=[fixture], objects=[payload])


def check_cabinet(world, frozen):
    """Compare native links and mounted visuals at reset against the live cabinet FK."""
    from unienv_sim.assets.importers.primitives import compose_pose
    from unienv_sim.state.kinematics import link_pose_map
    from .scenes import host

    live = cabinet_scene(()).robots[0]
    expected = link_pose_map(live.asset.ir, live.initial_joint_positions)
    state = world.state()['fixture']
    assert 'root_pose' in state
    for key in ('joint_pos', 'joint_vel'):
        if len(frozen) == 2:
            assert key not in state
        else:
            assert state[key].shape == (1, 2 - len(frozen))

    def check(a, b):
        # Native MJCF serializes authored fixed transforms to six significant digits.
        # Compare at 1 µm / 1 µrad, also allowing float32 pose reads on GPU.
        assert np.linalg.norm(np.subtract(a.position, b.position)) < 1e-6
        qa, qb = np.asarray(a.quat), np.asarray(b.quat)
        assert 2 * min(np.linalg.norm(qa - qb), np.linalg.norm(qa + qb)) < 1e-6

    poses = host(world.body_poses('fixture'))[0]
    for row, link, original in zip(poses, world.asset_ir('fixture').links, live.asset.ir.links, strict=True):
        actual = Pose(tuple(row[:3]), tuple(row[3:]))
        check(actual, expected[original.name])
        for g, other in zip(link.visuals, original.visuals, strict=True):
            check(compose_pose(actual, g.origin), compose_pose(expected[original.name], other.origin))
    for _ in range(100):
        world.step()
    assert abs(host(world.state()['payload']['root_pose'])[0, 2] - .5) < .002
