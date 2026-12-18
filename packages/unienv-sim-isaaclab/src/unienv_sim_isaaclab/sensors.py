"""Portable sensor bindings backed by batched Isaac Lab views."""
import torch

from unienv_sim.nodes import ForceTorqueNode, IMUNode, JointTorqueNode, RangeNode

from unienv_sim.assets.runtime_overrides import bind_overrides
from unienv_sim.errors import unsupported
from unienv_sim.nodes.sensors import inverse_rotate
from unienv_sim.state.kinematics import quaternion_product, rotate, compose_pose
from unienv_sim.world.build_report import SENSOR_RULES

from ._binding import wxyz
from ._drives import drive_plan


class IMU(IMUNode):
    computed = "native"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._element = self.declare_native_sensor_channel("imu", {"type": "imu", **self.sensor_mount_config()["pose"], "mount": self.mount})

    def after_reload(self, **kwargs):
        super().after_reload(**kwargs)
        w = self.world
        self._imu = w.native_element(self._element)
        self._binding = w._rigids[self.mount[0]]
        self._binding.eager = True
        self._native_body = self._binding.index.native_body_ids[self._mount_index]
        # The native body for a collapsed fixed descendant is the weld root.
        # Canonical FK still supplies the authored relative mounting transform.
        self._collapsed = self._binding.welded_static and self.mount[1] != self._binding.ir.root
        if not w.uses_kit:
            dtype = w.state_space[self.mount[0]]["root_pose"].dtype
            placeholder = torch.empty((w.batch_size, 2, 3), device=w.device, dtype=dtype)
            w._checkpoint_imus[self._element] = (self._solved_imu, placeholder)

    def _solved_imu(self, rows):
        data = self._imu.data
        return torch.stack((data.lin_acc_b.torch[rows], data.ang_vel_b.torch[rows]), dim=1)

    def get_observation(self):
        data = self._imu.data
        bind = self._binding
        if self._collapsed:
            q = self.sensor_world_pose(self.mount_link_pose())[:, 3:]
        else:
            if bind.fixed and not bind.joints:
                # The fixed root's canonical pose is authoritative even for a
                # manual write between solver ticks.
                rotation = bind.pose[:, 3:]
            else:
                rotation = wxyz(bind.native.data.body_link_pose_w.torch[:, self._native_body, 3:])
            q = quaternion_product(rotation, self._local_pose[3:], self.backend)
        valid = self.world._valid_contacts[:, None]
        # Before a solver step Isaac's accelerometer is not a current sample.
        # The angular velocity at a rigid offset is well-defined even at reset.
        if bind.fixed and not bind.joints:
            reset_gyro = 0.
        else:
            omega = bind.native.data.body_link_vel_w.torch[:, self._native_body, 3:]
            reset_gyro = inverse_rotate(q, omega, self.backend)
        accel, gyro = data.lin_acc_b.torch, data.ang_vel_b.torch
        if not self.world.uses_kit:
            saved = self.world._checkpoint_imus[self._element][1]
            restored = self.world._checkpoint_contact_rows[:, None]
            accel, gyro = torch.where(restored, saved[:, 0], accel), torch.where(restored, saved[:, 1], gyro)
        return self.imu_observation(torch.where(valid, accel, torch.nan), torch.where(valid, gyro, reset_gyro), q)


class NewtonRange(RangeNode):
    computed = "native"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._element = self.declare_native_sensor_channel("range", {"type": "range", **self.sensor_mount_config()["pose"], "mount": self.mount,
                                                   "directions": self.directions.tolist(), "max_range": self.max_range})

    def validate_sensor_scene(self, scene, assets):
        super().validate_sensor_scene(scene, assets)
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
        return {"range": self.cast_sensor_reading("range", self._rays.data.ray_distances.torch)}


def _unavailable(world, entity, message):
    return unsupported(SENSOR_RULES, "sensor.unsupported", f"entity/{entity}",
                       f"{world.backend_name}: {message}", subject=entity,
                       consumer=f"{world.backend_name}:physics", role="physics")


class ForceTorque(ForceTorqueNode):
    """Incoming articulation wrench shifted from the native joint anchor to the sensor."""

    computed = "native"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._element = self.declare_native_sensor_channel("joint_wrench", {"type": "joint_wrench", "mount": self.mount})

    def validate_sensor_scene(self, scene, assets):
        super().validate_sensor_scene(scene, assets)
        if not assets[self.mount[0]].ir.movable_joints:
            raise _unavailable(self.world, self.mount[0],
                               f"force/torque needs an uncollapsed articulation cut at {'/'.join(self.mount)}")

    def after_reload(self, **kwargs):
        from pxr import Usd, UsdPhysics

        super().after_reload(**kwargs)
        w = self.world
        entity, link = self.mount
        self._wrench = w.native_element(self._element)
        bind = w._rigids[entity]
        self._body_dof = bind.index.native_body_ids[self._mount_index]
        native_name = bind.native.body_names[self._body_dof]
        if native_name not in self._wrench.body_names:
            raise _unavailable(w, entity, f"no independent joint wrench for {entity}/{link}")
        self._column = self._wrench.body_names.index(native_name)
        source = w.native.stage.GetPrimAtPath(w.numbered_path(w.native_entry(entity).cfg.prim_path, 0))
        child_path = w.numbered_path(w.sensor_paths(entity)[link], 0)
        cut = next((joint for prim in Usd.PrimRange(source) if (joint := UsdPhysics.Joint(prim))
                    and (paths := joint.GetBody1Rel().GetTargets()) and str(paths[0]) == child_path
                    and not joint.GetExcludeFromArticulationAttr().Get()), None)
        if cut is None:
            raise _unavailable(w, entity, f"cannot locate the native joint frame for {entity}/{link}")
        pos, quat = cut.GetLocalPos1Attr().Get(), cut.GetLocalRot1Attr().Get()
        self._anchor = w._array((*pos, quat.GetReal(), *quat.GetImaginary())).expand(w.batch_size, -1)

    def get_observation(self):
        w = self.world
        raw_pose = w._rigids[self.mount[0]].native.data.body_link_pose_w.torch[:, self._body_dof]
        pose = torch.cat((raw_pose[:, :3], wxyz(raw_pose[:, 3:])), dim=-1)
        joint = compose_pose(pose, self._anchor, self.backend)
        data = self._wrench.data
        force = rotate(joint[:, 3:], data.force.torch[:, self._column], self.backend)
        torque = rotate(joint[:, 3:], data.torque.torch[:, self._column], self.backend)
        wrench = self._local_wrench(pose, joint[:, :3], force, torque)["wrench"]
        return {"wrench": torch.where(w._valid_contacts[:, None], wrench, torch.nan)}


def projected_joint_force(world, entity, names):
    import warp as wp

    bind = world._rigids[entity]
    columns = world._ids_tensor([bind.joints[name][0] for name in names])
    view = bind.native.root_view

    def refuse(cause):
        return _unavailable(world, entity, f"projected joint force is unavailable on {world.device}: {cause}")

    if world.uses_ovphysx and torch.device(world.device).type != "cuda":
        raise refuse("OvPhysX only exposes joint force feedback on the GPU")

    try:
        if world.uses_ovphysx:
            from isaaclab_ov.tensor_types import DOF_PROJECTED_JOINT_FORCE

            def measure():
                return view.get_attribute(DOF_PROJECTED_JOINT_FORCE)
        else:
            measure = view.get_dof_projected_joint_forces
        # Reject unavailable bindings (e.g. a CPU pipeline) at build, before observations.
        if measure() is None:
            raise RuntimeError("native tensor view did not return a force sample")
    except (AttributeError, KeyError, RuntimeError, ValueError) as exc:
        raise refuse(exc) from exc

    def read():
        try:
            sample = wp.to_torch(measure()).reshape(world.batch_size, -1)
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            raise refuse(exc) from exc
        return torch.where(world._valid_contacts[:, None], sample[:, columns], torch.nan)

    return read


class NewtonJointTorque(JointTorqueNode):
    """Solver-reported generalized actuator effort for ordinary Newton servo drives."""

    computed = "native"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._element = self.declare_native_sensor_channel("joint_effort", {"type": "joint_effort", "entity": self.entity})

    def validate_sensor_scene(self, scene, assets):
        super().validate_sensor_scene(scene, assets)
        asset = assets[self.entity]
        ir = asset.ir
        drives = drive_plan(ir, bind_overrides(ir, asset.overrides, self.entity))
        for joint in self._names:
            if joint not in drives:
                raise _unavailable(self.world, self.entity, f"joint effort on {self.entity}/{joint} requires a "
                                   "single native servo; explicit forces are not qfrc_actuator")

    def after_reload(self, **kwargs):
        import warp as wp

        super().after_reload(**kwargs)
        bind = self.world._rigids[self.entity]
        self._native_view = bind.native.root_view
        self._columns = self.world._ids_tensor([bind.joints[name][0] for name in self._names])
        if ordering := bind.native.data.joint_ordering:
            self._columns = wp.to_torch(ordering.user_to_backend)[self._columns].long()

    def get_observation(self):
        import warp as wp

        w = self.world
        state = w.native.physics_manager.get_state_0()
        effort = wp.to_torch(self._native_view.get_attribute("mujoco.qfrc_actuator", state)[:, 0])[:, self._columns]
        return {"effort": torch.where(w._valid_contacts[:, None], effort, torch.nan)}
