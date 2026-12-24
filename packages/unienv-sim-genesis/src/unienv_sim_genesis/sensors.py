"""Genesis sensor overrides and extraction of solver data for derived nodes."""

import numpy as np
import torch

from genesis.utils.geom import quat_to_R
from unienv_sim import Asset
from unienv_sim.errors import unsupported
from unienv_sim.nodes import IMUNode, RangeNode
from unienv_sim.nodes.sensors import inverse_rotate
from unienv_sim.state.kinematics import compose_pose
from unienv_sim.world.build_report import SENSOR_RULES

from ._checkpoint import SolvedReading
from ._rigid import rotate


class IMU(IMUNode):
    computed = "native"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._element = self.declare_native_sensor_channel("imu", {"type": "imu", **self.sensor_mount_config()["pose"], "mount": self.mount})

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        self._imu = self.world.native_element(self._element)
        space = self.observation_space["specific_force"]
        self._solved_imu = SolvedReading(self.world, self.name, (self.world.batch_size, 6),
                                         self._read_motion, dtype=space.dtype)

    def _read_motion(self):
        data = self._imu.read()
        return torch.cat((data.lin_acc, data.ang_vel), dim=-1)

    def get_observation(self):
        if self._solved_imu.valid:
            sample = self._solved_imu()
            acc, gyro = sample[:, :3], sample[:, 3:]
        else:
            data = self._imu.read()
            acc, gyro = data.lin_acc, data.ang_vel
        rigid = self.world._rigids[self.mount[0]].native
        quat = rigid.get_links_quat((rigid.get_link(self.mount[1]).idx_local,))[:, 0]
        # Orientation is the same sensor frame, not estimated by integrating gyro.
        parent = self.backend.concat((quat[:, :3] * 0, quat), axis=-1)
        return self.imu_observation(acc, gyro, self.sensor_world_pose(parent)[:, 3:])


class Range(RangeNode):
    computed = "native"

    @staticmethod
    def prefer_portable_sensor(world, *, mount, **kwargs):
        if RangeNode.prefer_portable_sensor(world):
            return True
        if isinstance(mount, str) or len(mount) != 2:
            return False  # the ordinary sensor validation supplies the diagnostic
        entity, link = mount
        obj = next((spec for spec in (*world.scene.objects, *world.scene.robots) if spec.name == entity), None)
        if obj is None:
            return False
        asset = obj.asset if isinstance(obj.asset, Asset) else Asset.load(obj.asset)
        if obj.overrides is not None:
            asset = asset.with_overrides(obj.overrides)
        ir = asset.handle("genesis", "physics").ir
        return any(body.name == link and body.collisions for body in ir.links)


    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._element = self.declare_native_sensor_channel("range", {"type": "range", **self.sensor_mount_config()["pose"], "mount": self.mount,
                                                   "directions": self.directions.tolist(), "max_range": self.max_range})

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        self._raycaster = self.world.native_element(self._element)
        space = self.observation_space["range"]
        self._solved_range = SolvedReading(self.world, self.name, space.shape,
                                           lambda: self._raycaster.read().distances, dtype=space.dtype)

    def get_observation(self):
        return {"range": self.cast_sensor_reading("range", self._solved_range())}



def motion(world, entity, link):
    native = world._rigids[entity].native
    ids = (native.get_link(link).idx_local,)
    pose = world.backend.concat((native.get_links_pos(ids)[:, 0], native.get_links_quat(ids)[:, 0]), axis=-1)
    return pose, native.get_links_vel(ids)[:, 0], native.get_links_ang(ids)[:, 0]


def effort(world, entity, names):
    return _joint_sample(world, entity, names, "get_dofs_control_force", 0.)


def _unavailable(world, entity, message):
    return unsupported(SENSOR_RULES, "sensor.unsupported", f"entity/{entity}", message,
                       subject=entity, consumer=f"{world.backend_name}:physics", role="physics")


def joint_force(world, entity, names):
    key = f"joint_force:{entity}:{names!r}"
    if key not in world._checkpoint_readings:
        read = _joint_sample(world, entity, names, "get_dofs_force", float("nan"))
        SolvedReading(world, key, (world.batch_size, len(names)), read, dtype=world._zeros((0,)).dtype)
    return world._checkpoint_readings[key]


def _joint_sample(world, entity, names, getter, missing):
    rigid = world._rigids[entity]
    ids = tuple(rigid.joint_dofs[name][0] for name in names)
    empty = world._zeros((world.batch_size, len(ids))) + missing

    read = getattr(rigid.native, getter, None)
    if read is None:
        raise _unavailable(world, entity, f"Genesis does not provide {getter}")

    def measure():
        return read(dofs_idx_local=ids)

    # Genesis 1.7 invalidates the last solve when a masked write or parking pass
    # writes qpos. Preserve the unaffected rows' last solved values.
    key = entity, ids, getter
    if key not in world._captures.efforts:
        world._captures.efforts[key] = StepEffort(world, measure, empty)
    return world._captures.efforts[key].read


class StepEffort:
    def __init__(self, world, measure, empty):
        self.world, self.measure, self.empty = world, measure, empty
        self.value = empty

    def capture(self):
        if (value := self.measure()) is not None:
            self.value = value

    def read(self):
        live = self.measure() if not self.world._has_park else None
        return torch.where(self.world._valid_contacts[:, None], self.value if live is None else live, self.empty)


def tactile(world, entity, link, pose, size, shape, depth):
    rigid = world._rigids[entity].native
    bid = rigid.get_link(link).idx
    local = world._array((*pose.position, *pose.quat))
    ny, nx = shape
    dx, dy = size[0] / nx, size[1] / ny

    def measure():
        contacts = rigid.get_contacts(is_padded=True, exclude_self_contact=False)
        if contacts is None or contacts["force_a"] is None:
            return None
        link_pose, _, _ = motion(world, entity, link)
        frame = compose_pose(link_pose, local, world.backend)
        point = inverse_rotate(frame[:, None, 3:], contacts["position"] - frame[:, None, :3], world.backend)
        a, b = contacts["link_a"] == bid, contacts["link_b"] == bid
        force = torch.where(a[..., None], contacts["force_a"], contacts["force_b"])
        force = inverse_rotate(frame[:, None, 3:], force, world.backend)
        x = torch.floor((point[..., 0] + size[0] / 2) / dx).long()
        y = torch.floor((point[..., 1] + size[1] / 2) / dy).long()
        valid = contacts["valid_mask"] & (a ^ b) & (point[..., 2].abs() <= depth / 2)
        valid &= (x >= 0) & (x < nx) & (y >= 0) & (y < ny)
        pressure = torch.where(valid, (-force[..., 2]).clamp_min(0) / (dx * dy), 0.)
        bins = pressure.new_zeros((world.batch_size, ny * nx))
        bins.scatter_add_(1, (y * nx + x).clamp_(0, ny * nx - 1), pressure)
        return bins.reshape(world.batch_size, ny, nx)

    key = (entity, link, tuple(pose.position), tuple(pose.quat), size, shape, depth)
    pad = world._captures.pads.get(key)
    if pad is None:
        pad = world._captures.pads[key] = TactilePad(world, measure, local.new_full((world.batch_size, ny, nx), torch.nan))
    return pad.read


class TactilePad:
    """Cache taxels before park repins invalidate native contacts."""

    def __init__(self, world, measure, values):
        self.world, self.measure, self.values = world, measure, values

    def capture(self):
        if (values := self.measure()) is not None:
            self.values = values

    def read(self):
        live = self.measure() if not self.world._has_park else None
        return torch.where(self.world._valid_contacts[:, None, None], self.values if live is None else live, torch.nan)


class WrenchCut:
    """Balance inertial and applied forces on the mounted rigid subtree."""

    def __init__(self, world, entity, link):
        bind = world._rigids[entity]
        rigid, ir = bind.native, bind.ir
        if ir.loop_closures or ir.couplings or ir.tendons:
            raise _unavailable(world, entity, f"Genesis ForceTorque at {entity}/{link}: cross-cut constraint wrench is unavailable")
        mount_link = rigid.get_link(link)
        native_indices = {mount_link.idx}
        for native_link in rigid.links:
            if native_link.parent_idx in native_indices:
                native_indices.add(native_link.idx)
        local = tuple(i.idx_local for i in rigid.links if i.idx in native_indices)
        indices = tuple(i + rigid.link_start for i in local)
        glob = bind.ids(indices)
        mount = rigid.get_link(link).idx_local
        mount_index = local.index(mount)
        q_inertial = world._array(np.asarray([rigid.links[i].desc.inertial_quat for i in local]))
        gravity = world._array(world.scene.physics.gravity)
        zeros = world._zeros((world.batch_size, 3))
        self.world, self.bind, self.rigid = world, bind, rigid
        self.local, self.indices, self.glob = local, indices, glob
        self.mount, self.mount_index = mount, mount_index
        self._shared_links = not world.native.rigid_solver.is_links_info_batched
        self.q_inertial, self.gravity, self.zeros = q_inertial, gravity, zeros
        self.result = None

    def capture(self, contacts, valid):
        bind, rigid = self.bind, self.rigid
        local, indices, mount_index = self.local, self.indices, self.mount_index
        # Geometry may be current while the dynamics solve is invalidated.
        if contacts is None or contacts["force"] is None:
            self.result = None
            return
        accel = rigid.get_links_acc(local)
        alpha = rigid.get_links_acc_ang(local)
        if accel is None or alpha is None:
            self.result = None
            return
        pos, quat = bind.link_pose_columns(indices)
        offset = rigid.get_links_COM(local)
        if self._shared_links:
            offset = offset.unsqueeze(0).expand_as(pos)
        com = rotate(quat, offset)
        origin = pos[:, mount_index]
        arm = pos + com - origin[:, None, :]
        omega = rigid.get_links_ang(local)
        cross = torch.linalg.cross
        accel = accel + cross(alpha, com) + cross(omega, cross(omega, com))
        f = rigid.get_links_mass(local)[..., None] * (accel - self.gravity)
        q = quat
        # The inertia tensor is expressed in the native inertial frame.
        r = quat_to_R(q) @ quat_to_R(self.q_inertial)
        inertia = r @ rigid.get_links_inertia(local) @ r.transpose(-1, -2)
        momentum = (inertia @ omega[..., None])[..., 0]
        torque = (inertia @ alpha[..., None])[..., 0] + cross(omega, momentum) + cross(arm, f)
        # A contact entirely inside the cut cancels, even for self-collision.
        a = torch.isin(contacts["link_a"], self.glob) & valid
        b = torch.isin(contacts["link_b"], self.glob) & valid
        external = torch.where((a ^ b)[..., None], torch.where(a[..., None], -contacts["force"], contacts["force"]), 0.)
        contact_arm = torch.where(valid[..., None], contacts["position"] - origin[:, None], 0.)
        self.result = (torch.cat((origin, quat[:, mount_index]), dim=-1), origin,
                  f.sum(1) - external.sum(1), torque.sum(1) - cross(contact_arm, external).sum(1))

    def read(self):
        if self.result is None:
            rigid, mount, zeros = self.rigid, self.mount, self.zeros
            pose = torch.cat((rigid.get_links_pos((mount,))[:, 0], rigid.get_links_quat((mount,))[:, 0]), dim=-1)
            return pose, pose[:, :3], zeros + float("nan"), zeros + float("nan")
        pose, origin, force, torque = self.result
        valid = self.world._valid_contacts[:, None]
        return pose, origin, torch.where(valid, force, float("nan")), torch.where(valid, torque, float("nan"))


def wrench(world, entity, link):
    key = entity, link
    cut = world._captures.cuts.get(key)
    if cut is None:
        cut = world._captures.cuts[key] = WrenchCut(world, entity, link)
    return cut.read


class StepCaptures:
    """Preserve two ordered capture phases before inactive variants are repinned."""

    def __init__(self):
        self.contacts = []
        self.points = []
        self.cuts = {}
        self.pads = {}
        self.efforts = {}

    def add_contact(self, observer):
        self.contacts.append(observer)
        if observer.max_points:
            self.points.append(observer)

    def capture(self, world):
        if self.points or self.cuts:
            contacts = world.native.rigid_solver.collider.get_contacts(is_padded=True)
            # A checkpoint can restore an invalidated solve. Drop point and
            # wrench samples from the previously loaded state in that case.
            valid = (None if contacts is None else
                     torch.arange(contacts["link_a"].shape[1], device=world.device)[None] < contacts["n_contacts"][:, None])
            for observer in self.points:
                observer.capture_points(contacts, valid)
            for cut in self.cuts.values():
                cut.capture(contacts, valid)
        if world._has_park:
            # Native qpos setters will invalidate the solve before readback.
            self.before_state_write()
        else:
            for observer in self.contacts:
                observer.clear_force_snapshot()

    def before_state_write(self):
        """Keep the last solve for unchanged rows across native invalidation."""
        for observer in self.contacts:
            observer.capture_forces()
        for pad in self.pads.values():
            pad.capture()
        for effort in self.efforts.values():
            effort.capture()
