"""Portable sensor bindings backed by batched Isaac Lab views."""
import torch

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
        from unienv_sim.nodes.sensors import inverse_rotate

        data = self._imu.data
        pose, _, omega = self.world._sensor_motion(*self.mount)
        q = self._sensor_pose(pose)[:, 3:]
        valid = self.world._valid_contacts[:, None]
        # Before a solver step Isaac's accelerometer is not a current sample.
        # The angular velocity at a rigid offset is well-defined even at reset.
        return self._values(torch.where(valid, data.lin_acc_b.torch, torch.nan),
                            torch.where(valid, data.ang_vel_b.torch, inverse_rotate(q, omega, self.backend)), q)


class NewtonRange(RangeNode):
    computed = "native"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._element = self._add_native("range", {"type": "range", **self._mount_config()["pose"], "mount": self.mount,
                                                   "directions": self.directions.tolist(), "max_range": self.max_range})

    def _validate(self, scene, assets):
        super()._validate(scene, assets)
        ir = assets[self.mount[0]].ir
        mount_links = ([link for link in ir.links if link.name == self.mount[1]]
                       if ir.movable_joints or len(ir.links) == 1 else ir.links)
        if any(link.collisions for link in mount_links):
            raise ValueError("Newton's native range cannot exclude a colliding mount body; use impl='generic'")

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        self._rays = self.world.native_element(self._element)

    def get_observation(self):
        # Refresh the native BVH after a teleport even without a physics step.
        self._rays.update(0., force_recompute=True)
        return {"range": self._as_value("range", self._rays.data.ray_distances.torch)}
