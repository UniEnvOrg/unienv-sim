"""MuJoCo and MJWarp sensor implementations; GPU reads remain on device."""

import numpy as np
from unienv_sim.nodes import ForceTorqueNode, IMUNode, JointTorqueNode, RangeNode
from unienv_sim.state.kinematics import _cross, compose_pose


class _Native:
    computed = "native"

    def _read(self, names):
        slices = tuple(self.world.native_element(name).slice for name in names)
        world = self.world
        def read():
            values = sensor_field(world, "sensordata")
            return [values[:, col] for col in slices]
        return read

    def _mounted_channel(self, channel, **extra):
        return self._add_native(channel, {"type": channel, **self._mount_config()["pose"], "mount": self.mount, **extra})


class IMU(_Native, IMUNode):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._elements = tuple(self._mounted_channel(channel) for channel in ("accelerometer", "gyro", "framequat"))

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        self._read_imu = self._read(self._elements)

    def get_observation(self):
        return self._values(*self._read_imu())


class ForceTorque(_Native, ForceTorqueNode):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._elements = tuple(self._mounted_channel(channel) for channel in ("force", "torque"))

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        self._read_ft = self._read(self._elements)

    def get_observation(self):
        return {"wrench": self._as_value("wrench", self.backend.concat(self._read_ft(), axis=-1))}


class JointTorque(_Native, JointTorqueNode):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        config = self.world._sensor_choices[self.name]["config"]
        self._element = self._add_native("effort", {"entity": self.entity, "joints": config["joints"]}, kind="joint_effort")

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        indices = self.world.native_element(self._element)
        self._read_effort = lambda: sensor_field(self.world, "sensordata")[:, indices]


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
        self._element = self._add_native("range", {"mount": self.mount, "position": self.pose.position, "quats": quats},
                                         kind="collision_range")

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        self._indices = self.world.native_element(self._element)

    def get_observation(self):
        values = sensor_field(self.world, "sensordata")[:, self._indices]
        return {"range": self._as_value("range", self.backend.where((values >= 0) & (values <= self.max_range), values, np.inf))}


def sensor_field(world, key):
    if world.backend_name == "mjwarp":
        return world.tensor(key)
    if world.backend_name == "mjx":
        data = world.world_state.data
        return getattr(data, key) if hasattr(data, key) else getattr(data._impl, key)
    return world._sim.sensor_field(key)


def host_model(world):
    return world._host if world.backend_name in {"mjx", "mjwarp"} else world._model


def motion(world, entity, link):
    model = host_model(world)
    bid = world._ordinary[entity].body_id(model, link)
    pose = world.backend.concat((sensor_field(world, "xpos")[:, bid], sensor_field(world, "xquat")[:, bid]), axis=-1)
    vel = sensor_field(world, "cvel")[:, bid]
    com = sensor_field(world, "subtree_com")[:, int(model.body_rootid[bid])]
    omega = vel[:, :3]
    return pose, vel[:, 3:] + _cross(omega, pose[:, :3] - com, world.backend), omega


def joint_effort(world, entity, names):
    model = host_model(world)
    part = world._ordinary[entity]
    indices = tuple(int(model.jnt_dofadr[part.index.native_joint_ids[part.index.joint_names.index(j)]]) for j in names)
    return lambda: sensor_field(world, "qfrc_actuator")[:, indices]


def wrench(world, entity, link):
    model = host_model(world)
    bid = world._ordinary[entity].body_id(model, link)
    root = int(model.body_rootid[bid])
    if world.backend_name == "mjwarp":
        col = world._sensor_frame_ids[entity, link]

        def read():
            import torch

            spatial = torch.where(torch.isnan(world._contact[:, :1, 0]), torch.nan, world.tensor("cfrc_int")[:, bid])
            return world._sensor_frames[:, col], world.tensor("subtree_com")[:, root], spatial[:, 3:], spatial[:, :3]
    else:
        from .model import mj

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
            return poses, reference, spatial[:, 3:], spatial[:, :3]
    return read


def _ragged_tactile(world, entity, link, pose, size, shape, depth):
    from .model import mj

    bid = world._ordinary[entity].body_id(world._model, link)
    world._enable_contacts()
    ny, nx = shape
    dx, dy = size[0] / nx, size[1] / ny
    local_rot = np.empty(9)
    mj.mju_quat2Mat(local_rot, np.asarray(pose.quat))
    local_rot = local_rot.reshape(3, 3)

    def read(selected=None, positions=None, quaternions=None):
        out = np.zeros((world.batch_size, ny, nx))
        valid = world._contact_valid
        out[~valid] = np.nan
        # MjData's contact arrays are ragged, so the Batch API cannot bind them.
        # Retrieve each solver snapshot once. Its array fields are strided views
        # of the contact arena, much cheaper than materializing each mjContact.
        rows, points, forces, centers, rotations = [], [], [], [], []
        force_buffer = np.empty((0, 6))
        for row in np.flatnonzero(valid) if selected is None else selected:
            data = world._sim.snapshot(row)
            if not data.ncon:
                continue
            model = world._model if world.native_batch is not None else world._sim.model_at(row)
            contacts = data.contact
            geoms = contacts.geom
            owners = model.geom_bodyid[geoms]
            first, second = owners[:, 0] == bid, owners[:, 1] == bid
            indices = np.flatnonzero((first ^ second) & (geoms >= 0).all(axis=1) & (contacts.efc_address >= 0))
            if not len(indices):
                continue
            if len(force_buffer) < len(indices):
                force_buffer = np.empty((len(indices), 6))
            for i, index in enumerate(indices):
                mj.mj_contactForce(model, data, int(index), force_buffer[i])
            if positions is None:
                p, center = data.xmat[bid].reshape(3, 3), data.xpos[bid]
            else:
                matrix = np.empty(9)
                mj.mju_quat2Mat(matrix, quaternions[row])
                p, center = matrix.reshape(3, 3), positions[row]
            centers.append(center + p @ pose.position)
            rotations.append(p @ local_rot)
            rows.append(np.full(len(indices), row, np.intp))
            points.append(contacts.pos[indices])
            force = np.einsum("cij,ci->cj", contacts.frame[indices].reshape(-1, 3, 3), force_buffer[:len(indices), :3])
            forces.append(np.where(first[indices, None], force, -force))
        if not rows:
            return out
        row_ids, counts = np.concatenate(rows), [len(row) for row in rows]
        rot = np.repeat(rotations, counts, axis=0)
        point = np.einsum("cij,ci->cj", rot, np.concatenate(points) - np.repeat(centers, counts, axis=0))
        x = np.floor((point[:, 0] + size[0] / 2) / dx).astype(np.intp)
        y = np.floor((point[:, 1] + size[1] / 2) / dy).astype(np.intp)
        keep = (abs(point[:, 2]) <= depth / 2) & (x >= 0) & (x < nx) & (y >= 0) & (y < ny)
        normal = np.einsum("ci,ci->c", rot[:, :, 2], np.concatenate(forces))
        np.add.at(out, (row_ids[keep], y[keep], x[keep]), np.maximum(0., normal[keep]) / (dx * dy))
        return out

    return read
