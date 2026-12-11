"""Native sensor bindings shared by the MuJoCo family."""

import numpy as np
from unienv_sim.nodes import ForceTorqueNode, IMUNode, JointTorqueNode, RangeNode
from unienv_sim.state.kinematics import cross, compose_pose

from .model import mj


class _Native:
    computed = "native"

    @property
    def channels(self) -> dict:
        """Observation names and compiled sensordata columns for the built world."""
        return {}

    def _read(self, slices):
        world = self.world
        def read():
            values = world.sensor_field("sensordata")
            return [values[:, col] for col in slices]
        return read

    def _mounted_channel(self, channel, **extra):
        return self.declare_native_sensor_channel(channel, {"type": channel, **self.sensor_mount_config()["pose"], "mount": self.mount, **extra})


class IMU(_Native, IMUNode):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._elements = tuple(self._mounted_channel(channel) for channel in ("accelerometer", "gyro", "framequat"))

    @property
    def channels(self) -> dict:
        return {key: (self.world.native_element(name).slice,) for key, name in zip(
            ("specific_force", "angular_velocity", "orientation"), self._elements)}

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        self._read_imu = self._read(tuple(col for (col,) in self.channels.values()))

    def get_observation(self):
        return self.imu_observation(*self._read_imu())


class ForceTorque(_Native, ForceTorqueNode):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._elements = tuple(self._mounted_channel(channel) for channel in ("force", "torque"))

    @property
    def channels(self) -> dict:
        return {"wrench": tuple(self.world.native_element(name).slice for name in self._elements)}

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        self._read_ft = self._read(self.channels["wrench"])

    def get_observation(self):
        return {"wrench": self.cast_sensor_reading("wrench", self.backend.concat(self._read_ft(), axis=-1))}


class JointTorque(_Native, JointTorqueNode):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        config = self.world.sensor_selections[self.name]["config"]
        self._element = self.declare_native_sensor_channel("effort", {"entity": self.entity, "joints": config["joints"]}, kind="joint_effort")

    @property
    def channels(self) -> dict:
        return {"effort": (self.world.native_element(self._element),)}

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        indices, = self.channels["effort"]
        self._read_effort = lambda: self.world.sensor_field("sensordata")[:, indices]


def _ray_quat(direction):
    # Shortest rotation from +Z to this unit vector, including the antipode.
    x, y, z = direction
    if z < 0:
        s = np.hypot(x, y)
        if s == 0:
            return (0., 1., 0., 0.)
        r = np.sqrt((1 - z) / 2)
        return (s / (2 * r), -y / s * r, x / s * r, 0.)
    w = np.sqrt((1 + z) / 2)
    return (w, -y / (2 * w), x / (2 * w), 0.)


class Range(_Native, RangeNode):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        quats = []
        for ray in self.directions:
            pose = compose_pose(np.asarray((0., 0., 0., *self.pose.quat)), np.asarray((0., 0., 0., *_ray_quat(ray))))
            quats.append(pose[3:].tolist())
        self._element = self.declare_native_sensor_channel("range", {"mount": self.mount, "position": self.pose.position, "quats": quats},
                                         kind="collision_range")

    @property
    def channels(self) -> dict:
        return {"range": (self.world.native_element(self._element),)}

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        self._indices, = self.channels["range"]

    def get_observation(self):
        values = self.world.sensor_field("sensordata")[:, self._indices]
        return {"range": self.cast_sensor_reading("range", self.backend.where((values >= 0) & (values <= self.max_range), values, np.inf))}


def motion(world, entity, link):
    model = world.host_model
    bid = world._ordinary[entity].body_id(model, link)
    pose = world.backend.concat((world.sensor_field("xpos")[:, bid], world.sensor_field("xquat")[:, bid]), axis=-1)
    vel = world.sensor_field("cvel")[:, bid]
    com = world.sensor_field("subtree_com")[:, int(model.body_rootid[bid])]
    omega = vel[:, :3]
    return pose, vel[:, 3:] + cross(omega, pose[:, :3] - com, world.backend), omega


JOINT_FORCE_FIELDS = {"smooth": "qfrc_smooth", "constraint": "qfrc_constraint"}


def _joint_field(world, entity, names, field):
    model = world.host_model
    part = world._ordinary[entity]
    indices = tuple(int(model.jnt_dofadr[part.index.native_joint_ids[part.index.joint_names.index(j)]]) for j in names)
    return lambda: world.sensor_field(field)[:, indices]


def joint_effort(world, entity, names):
    return _joint_field(world, entity, names, "qfrc_actuator")


def joint_force(world, entity, names, quantity):
    return _joint_field(world, entity, names, JOINT_FORCE_FIELDS[quantity])


def wrench(world, entity, link):
    model = world.host_model
    bid = world._ordinary[entity].body_id(model, link)
    root = int(model.body_rootid[bid])
    # Batch keeps its full solver contact state only on its contact path.
    world._enable_contacts()

    def read():
        poses = np.empty((world.batch_size, 7))
        reference = np.empty((world.batch_size, 3))
        spatial = np.empty((world.batch_size, 6))
        for row in range(world.batch_size):
            row_model = world._sim.model_at(row, scratch=True)
            data = world._sim.snapshot(row)
            mj.mj_rnePostConstraint(row_model, data)
            poses[row, :3], poses[row, 3:] = data.xpos[bid], data.xquat[bid]
            reference[row], spatial[row] = data.subtree_com[root], data.cfrc_int[bid]
        return np.concatenate((poses, reference, spatial[:, 3:], spatial[:, :3]), axis=1)

    from ._checkpoint_sensor import SolvedSensor

    sample = SolvedSensor(world, f"wrench/{entity}/{link}".replace("/", ":"), (16,), read, dtype=np.float64)

    def unpack():
        value = sample()
        return value[:, :7], value[:, 7:10], value[:, 10:13], value[:, 13:]
    return unpack
