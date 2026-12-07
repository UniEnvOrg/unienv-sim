"""Genesis sensor overrides and extraction of solver data for derived nodes."""

from unienv_sim.nodes import IMUNode, RangeNode


class IMU(IMUNode):
    computed = "native"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._element = self._add_native("imu", {"type": "imu", **self._mount_config()["pose"], "mount": self.mount})

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        self._imu = self.world.native_element(self._element)

    def get_observation(self):
        data = self._imu.read()
        rigid = self.world._rigids[self.mount[0]].native
        quat = rigid.get_links_quat((rigid.get_link(self.mount[1]).idx_local,))[:, 0]
        # Orientation is the same sensor frame, not estimated by integrating gyro.
        parent = self.backend.concat((quat[:, :3] * 0, quat), axis=-1)
        return self._values(data.lin_acc, data.ang_vel, self._sensor_pose(parent)[:, 3:])


class Range(RangeNode):
    computed = "native"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._element = self._add_native("range", {"type": "range", **self._mount_config()["pose"], "mount": self.mount,
                                                   "directions": self.directions.tolist(), "max_range": self.max_range})

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        self._raycaster = self.world.native_element(self._element)

    def get_observation(self):
        return {"range": self._as_value("range", self._raycaster.read().distances)}


def motion(world, entity, link):
    native = world._rigids[entity].native
    ids = (native.get_link(link).idx_local,)
    pose = world.backend.concat((native.get_links_pos(ids)[:, 0], native.get_links_quat(ids)[:, 0]), axis=-1)
    return pose, native.get_links_vel(ids)[:, 0], native.get_links_ang(ids)[:, 0]


def effort(world, entity, names):
    rigid = world._rigids[entity]
    ids = tuple(rigid.joint_dofs[name][0] for name in names)
    return lambda: rigid.native.get_dofs_control_force(ids)


def tactile(world, entity, link, pose, size, shape, depth):
    import torch
    from unienv_sim.nodes.sensors import inverse_rotate
    from unienv_sim.state.kinematics import compose_pose

    rigid = world._rigids[entity].native
    bid = rigid.get_link(link).idx
    local = world._array((*pose.position, *pose.quat))
    ny, nx = shape
    dx, dy = size[0] / nx, size[1] / ny

    def measure():
        contacts = rigid.get_contacts(is_padded=True, exclude_self_contact=False)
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

    if "park" not in world.slot_modes.values():
        return lambda: torch.where(world._valid_contacts[:, None, None], measure(), torch.nan)

    class ParkedPad:
        values = local.new_full((world.batch_size, ny, nx), torch.nan)

        def capture(self):
            self.values = measure()

        def read(self):
            return torch.where(world._valid_contacts[:, None, None], self.values, torch.nan)

    key = (entity, link, tuple(pose.position), tuple(pose.quat), size, shape, depth)
    pad = world._tactile_pads.get(key)
    if pad is None:
        pad = world._tactile_pads[key] = ParkedPad()
    return pad.read
