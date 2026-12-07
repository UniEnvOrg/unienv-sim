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

    @staticmethod
    def _automatic_fallback(world, *, mount, **kwargs):
        from unienv_sim import Asset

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


def wrench(world, entity, link):
    """Estimate the parent-on-child wrench by balancing the rigid subtree."""
    import numpy as np
    import torch
    from ._rigid import rotate

    if (existing := world._wrench_sensors.get((entity, link))) is not None:
        return existing[1]
    bind = world._rigids[entity]
    rigid, ir = bind.native, bind.ir
    if ir.loop_closures or ir.couplings or ir.tendons:
        raise ValueError(f"Genesis ForceTorque on {entity}/{link}: cross-cut constraint wrench is unavailable")
    mount_link = rigid.get_link(link)
    native_indices = {mount_link.idx}
    for native_link in rigid.links:
        if native_link.parent_idx in native_indices:
            native_indices.add(native_link.idx)
    local = tuple(i.idx_local for i in rigid.links if i.idx in native_indices)
    glob = bind.ids([i + rigid.link_start for i in local])
    mount = rigid.get_link(link).idx_local
    mount_index = local.index(mount)
    q_inertial = world._array(np.asarray([rigid.links[i].desc.inertial_quat for i in local]))
    gravity = world._array(world.scene.physics.gravity)
    zeros = world._zeros((world.batch_size, 3))
    out = [None, None, None, None]

    def capture():
        pos, quat = rigid.get_links_pos(local), rigid.get_links_quat(local)
        com = rotate(quat, rigid.get_links_COM(local))
        origin = pos[:, mount_index]
        arm = pos + com - origin[:, None, :]
        omega = rigid.get_links_ang(local)
        alpha = rigid.get_links_acc_ang(local)
        cross = torch.linalg.cross
        accel = rigid.get_links_acc(local) + cross(alpha, com) + cross(omega, cross(omega, com))
        f = rigid.get_links_mass(local)[..., None] * (accel - gravity)
        q = quat
        # The inertia tensor is expressed in the native inertial frame.
        from genesis.utils.geom import quat_to_R
        r = quat_to_R(q) @ quat_to_R(q_inertial)
        inertia = r @ rigid.get_links_inertia(local) @ r.transpose(-1, -2)
        momentum = (inertia @ omega[..., None])[..., 0]
        torque = (inertia @ alpha[..., None])[..., 0] + cross(omega, momentum) + cross(arm, f)
        contacts = rigid.get_contacts(is_padded=True)
        values = []
        for side in ("a", "b"):
            present = torch.isin(contacts[f"link_{side}"], glob) & contacts["valid_mask"]
            values.append(torch.where(present[..., None], contacts[f"force_{side}"], 0.))
        external = values[0] + values[1]
        contact_arm = torch.where(contacts["valid_mask"][..., None], contacts["position"] - origin[:, None], 0.)
        out[:] = [torch.cat((origin, quat[:, mount_index]), dim=-1), origin,
                  f.sum(1) - external.sum(1), torque.sum(1) - cross(contact_arm, external).sum(1)]

    def read():
        if out[0] is None:
            pose = torch.cat((rigid.get_links_pos((mount,))[:, 0], rigid.get_links_quat((mount,))[:, 0]), dim=-1)
            return pose, pose[:, :3], zeros + float("nan"), zeros + float("nan")
        pose, origin, force, torque = out
        valid = world._valid_contacts[:, None]
        return pose, origin, torch.where(valid, force, float("nan")), torch.where(valid, torque, float("nan"))

    world._wrench_sensors[entity, link] = capture, read
    return read
