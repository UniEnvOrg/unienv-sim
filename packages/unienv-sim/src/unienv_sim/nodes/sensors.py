"""Sensor contracts. Noise, latency and dropout belong to wrappers, not implementations."""

from __future__ import annotations

import math
from hashlib import sha256

import numpy as np
from unienv_interface.space.space_utils.metadata_utils import metadata

from ..errors import unsupported
from ..scene import NativeElement, Pose
from ..state.kinematics import compose_pose, cross, rotate
from ..world.build_report import SENSOR_RULES
from .generic import GenericNode, resolve_names

_IDENTITY = Pose()


def inverse_rotate(quat, vec, xp):
    return rotate(xp.concat((quat[..., :1], -quat[..., 1:]), axis=-1), vec, xp)


def _vector(value, size, label):
    array = np.asarray(value, dtype=float)
    if array.shape != (size,) or not np.all(np.isfinite(array)):
        raise ValueError(f"{label} must be a finite {size}-vector")
    return tuple(map(float, array))


def normalized_sensor_pose(value):
    p = _vector(value.position, 3, "position")
    q = _vector(value.quat, 4, "quaternion")
    if not math.isclose(math.hypot(*q), 1., abs_tol=1e-6):
        raise ValueError("Sensor quaternion must have unit length (wxyz)")
    return Pose(p, q)


class _Sensor(GenericNode):
    computed = "derived"

    def _register(self, **config):
        world = self.world
        if world.scene_frozen:
            raise RuntimeError(f"Sensor {self.name!r}: construct sensors before the scene freezes")
        if self.name in world._sensor_choices:
            raise ValueError(f"Duplicate sensor node name {self.name!r}")
        if self.computed == "derived" and self._sensor_kind not in world.capabilities.derived_sensors:
            raise unsupported(SENSOR_RULES, "sensor.unsupported", f"sensor/{self.name}",
                              f"{world.backend_name!r} does not provide derived {self._sensor_kind} readings",
                              subject=self.name, consumer=f"{world.backend_name}:physics", role="physics")
        world._sensor_choices[self.name] = {"kind": self._sensor_kind, "computed": self.computed,
                                            "implementation": f"{type(self).__module__}:{type(self).__qualname__}",
                                            "config": config}
        world._scene_checks.append(self.validate_sensor_scene)

    def declare_native_sensor_channel(self, channel, data, *, kind="sensor"):
        """Declare a native element owned by this sensor and return its stable name."""
        name = f"{native_sensor_prefix(self.name)}{channel}"
        element = NativeElement(name, f"{self.world.backend_name}:physics", kind, data)
        # A recorded scene may already hold this exact element. Claim it only if
        # both payload and provenance match; otherwise the duplicate is an error.
        scene = self.world.scene
        if scene.owners.get(name) == self.name and element in scene.native_elements:
            return name
        scene.add_native_element(element, owner=self)
        return name

    def _scalar_space(self, shape, *, signal, low=-np.inf, **extras):
        fallbacks = self.world._parity.output_fallbacks(f"sensor/{self.name}")
        return self._box(shape, low=low, meta=metadata(signal, source=self.name,
                                                      computed=self.computed, fallbacks=fallbacks, **extras))

    def _compute(self, pure):
        return self.world.compile_pure(pure)

    def cast_sensor_reading(self, key, array):
        """Cast a native reading to its declared observation dtype and device."""
        return self._array(array, self.observation_space[key].dtype)


class _Mounted(_Sensor):
    def __init__(self, world, name, *, mount, pose=_IDENTITY):
        super().__init__(world, name)
        if isinstance(mount, str) or len(mount) != 2 or any(not isinstance(x, str) or not x for x in mount):
            raise ValueError("mount must be (entity, link)")
        self.mount = tuple(mount)
        self.pose = normalized_sensor_pose(pose)

    def sensor_mount_config(self):
        """Serialize the portable mount and its normalized local pose."""
        return {"mount": list(self.mount), "pose": {"position": list(self.pose.position), "quat": list(self.pose.quat)}}

    def validate_sensor_scene(self, scene, assets):
        """Validate the authored sensor mount before the simulator is built."""
        entity, link = self.mount
        if not any(spec.name == entity for spec in (*scene.objects, *scene.robots)):
            raise ValueError(f"Sensor {self.name!r}: mount {entity!r} must be an ordinary rigid object or robot")
        if not any(body.name == link for body in assets[entity].ir.links):
            raise ValueError(f"Sensor {self.name!r}: no link {link!r} on {entity!r}")

    def _bind_mount(self):
        self._local_pose = self._array((*self.pose.position, *self.pose.quat), self.backend.default_floating_dtype)
        self._mount_index = self.world.index[self.mount[0]].body_names.index(self.mount[1])
        self._transform_pose = self._compute(self._compose_mount)

    def mount_link_pose(self):
        """Read the mounted link pose from canonical physics state."""
        return self.world.body_poses(self.mount[0])[:, self._mount_index]

    def sensor_world_pose(self, parent):
        """Compose the sensor mount with the supplied link pose."""
        return self._transform_pose(parent)

    def _compose_mount(self, parent):
        return compose_pose(parent, self._local_pose, self.backend)


class IMUNode(_Mounted):
    """Specific force [m/s²], angular velocity [rad/s], and sensor-to-world orientation [wxyz]."""

    _sensor_kind = _override_kind = "IMU"
    after_reset_priorities = frozenset({0})
    pre_environment_step_priorities = frozenset({-100})
    post_environment_step_priorities = frozenset({0})

    def __init__(self, world, name, *, mount, pose=_IDENTITY):
        super().__init__(world, name, mount=mount, pose=pose)
        self._register(**self.sensor_mount_config())

    def after_reload(self, *, priority=0, mask=None):
        self._bind_mount()
        self.observation_space = self._dict({
            "specific_force": self._scalar_space((3,), signal="specific_force", frame="sensor", units=["m/s^2"] * 3),
            "angular_velocity": self._scalar_space((3,), signal="angular_velocity", frame="sensor", units=["rad/s"] * 3),
            "orientation": self._scalar_space((4,), signal="orientation", frame="world", order="wxyz"),
        })
        if self.computed == "derived":
            self._gravity = self._array(self.world.scene.physics.gravity, self.observation_space["specific_force"].dtype)
            self._transform_motion = self._compute(self._point_motion)
            self._accel_reading = self._compute(self._pack)
            self.after_reset(mask=mask)

    def _motion(self):
        return self._transform_motion(*self.world.read_mount_motion(*self.mount))

    def _point_motion(self, link, linear, omega):
        xp = self.backend
        pose = self._compose_mount(link)
        return pose, linear + cross(omega, pose[:, :3] - link[:, :3], xp), omega

    def after_reset(self, *, priority=0, mask=None):
        if self.computed != "derived":
            return
        pose, velocity, omega = self._motion()
        reading = self._accel_reading(pose, omega, velocity * 0 + np.nan)
        if mask is None or not hasattr(self, "_velocity"):
            self._velocity, self._reading = velocity, reading
        else:
            selected = self._array(mask)[:, None]
            self._velocity = self.backend.where(selected, velocity, self._velocity)
            self._reading = {key: self.backend.where(selected, val, self._reading[key]) for key, val in reading.items()}

    def _pack(self, pose, omega, acceleration):
        xp = self.backend
        q = pose[:, 3:]
        return self.imu_observation(inverse_rotate(q, acceleration - self._gravity, xp), inverse_rotate(q, omega, xp), q)

    def imu_observation(self, acc, gyro, quat):
        """Pack sensor-frame acceleration, angular velocity and world orientation."""
        return {key: self.cast_sensor_reading(key, value) for key, value in zip(("specific_force", "angular_velocity", "orientation"), (acc, gyro, quat))}

    def pre_environment_step(self, dt, *, priority=0):
        if self.computed == "derived":
            # Take the baseline after any state writes, not from a preceding episode.
            _, self._velocity, _ = self._motion()

    def post_environment_step(self, dt, *, priority=0):
        if self.computed == "derived":
            pose, velocity, omega = self._motion()
            self._reading = self._accel_reading(pose, omega, (velocity - self._velocity) / dt)
            self._velocity = velocity

    def get_observation(self):
        return self._reading


class ForceTorqueNode(_Mounted):
    """Parent-on-child wrench across the mounted link cut, in sensor coordinates [Fx,Fy,Fz,Tx,Ty,Tz]."""

    _sensor_kind = _override_kind = "ForceTorque"

    def __init__(self, world, name, *, mount, pose=_IDENTITY):
        super().__init__(world, name, mount=mount, pose=pose)
        self._register(**self.sensor_mount_config())

    def validate_sensor_scene(self, scene, assets):
        super().validate_sensor_scene(scene, assets)
        if self.mount[1] == assets[self.mount[0]].ir.root:
            raise ValueError(f"Sensor {self.name!r}: force/torque needs a non-root link with a parent cut")

    def after_reload(self, *, priority=0, mask=None):
        self._bind_mount()
        self.observation_space = self._dict({"wrench": self._scalar_space((6,), signal="wrench", frame="sensor",
                            units=["N"] * 3 + ["N*m"] * 3, sign="parent_on_child", order=["Fx", "Fy", "Fz", "Tx", "Ty", "Tz"])})
        if self.computed == "derived":
            self._read_wrench = self.world.bind_mount_wrench_reader(*self.mount)
            self._convert_wrench = self._compute(self._local_wrench)

    def get_observation(self):
        return self._convert_wrench(*self._read_wrench())

    def _local_wrench(self, pose, origin, force, torque):
        # Constraint snapshot: body pose and force/torque about a world-space reference.
        sensor = self._compose_mount(pose)
        xp = self.backend
        torque = torque - cross(sensor[:, :3] - origin, force, xp)
        return {"wrench": self.cast_sensor_reading("wrench", xp.concat((inverse_rotate(sensor[:, 3:], force, xp),
                                                               inverse_rotate(sensor[:, 3:], torque, xp)), axis=-1))}


class _ScalarJoints(_Sensor):
    def __init__(self, world, name, *, entity, joints=None, **config):
        super().__init__(world, name)
        self.entity = entity
        self.joints = joints if isinstance(joints, str) or joints is None else tuple(joints)
        self._register(entity=entity, joints=None if joints is None else [joints] if isinstance(joints, str) else list(self.joints),
                       **config)

    def validate_sensor_scene(self, scene, assets):
        if not any(spec.name == self.entity for spec in (*scene.objects, *scene.robots)):
            raise ValueError(f"Sensor {self.name!r}: expected an ordinary rigid object or robot, got {self.entity!r}")
        joints = assets[self.entity].ir.movable_joints
        selected = [joints[i] for i in resolve_names(tuple(j.name for j in joints), self.joints)]
        if any(j.type not in {"revolute", "continuous", "prismatic"} for j in selected):
            raise ValueError(f"Sensor {self.name!r}: joint force readings are supported only for hinge and slide joints")
        self._names = tuple(j.name for j in selected)
        self._units = ["N" if j.type == "prismatic" else "N*m" for j in selected]


class JointTorqueNode(_ScalarJoints):
    """Net actuator effort at scalar joints, along each canonical positive joint axis."""

    _sensor_kind = _override_kind = "JointTorque"

    def __init__(self, world, name, *, entity, joints=None):
        super().__init__(world, name, entity=entity, joints=joints)

    def after_reload(self, *, priority=0, mask=None):
        self.observation_space = self._dict({"effort": self._scalar_space((len(self._names),), signal="joint_effort",
                         names=list(self._names), units=self._units, sign="positive_joint_axis", quantity="actuator_effort")})
        if self.computed == "derived":
            self._read_effort = self.world.bind_joint_effort_reader(self.entity, self._names)

    def get_observation(self):
        return {"effort": self.cast_sensor_reading("effort", self._read_effort())}


class JointForceNode(_ScalarJoints):
    """Read generalized force in the canonical positive direction of each selected scalar joint.

    ``smooth`` is the unconstrained dynamics force (legacy Genesis ``joint_torque``),
    not actuator effort. ``constraint`` is the solver's generalized constraint force.
    ``projected`` is PhysX's native joint force feedback projected onto the DOF; it
    is not interchangeable with either dynamics term. See backend capabilities.
    """

    _sensor_kind = "JointForce"

    def __init__(self, world, name, *, entity, joints=None, quantity="smooth"):
        if quantity not in ("smooth", "constraint", "projected"):
            raise ValueError(f"Unknown joint force quantity {quantity!r}")
        choices = world.capabilities.joint_force_quantities
        if quantity not in choices:
            raise unsupported(SENSOR_RULES, "sensor.unsupported", f"sensor/{name}",
                              f"{world.backend_name!r} does not expose {quantity!r} joint force; "
                              f"available quantities: {', '.join(sorted(choices)) or 'none'}",
                              subject=name, consumer=f"{world.backend_name}:physics", role="physics")
        self.quantity = quantity
        super().__init__(world, name, entity=entity, joints=joints, quantity=quantity)

    def after_reload(self, *, priority=0, mask=None):
        self._read_force = self.world.bind_joint_force_reader(self.entity, self._names, self.quantity)
        self.observation_space = self._dict({"force": self._scalar_space((len(self._names),), signal="joint_force",
                         names=list(self._names), units=self._units, sign="positive_joint_axis", quantity=self.quantity)})

    def get_observation(self):
        return {"force": self.cast_sensor_reading("force", self._read_force())}


def lidar_directions(horizontal=(-180., 180.), vertical=None, channels=None, resolution=0.4, *, elevations=None):
    """Return unit rays (R, 3) in channel-major order, +X forward and +Z up.

    Angles are degrees. Azimuth increases toward +Y by ``resolution``,
    including the end of a partial sector if it falls on a step. A full
    circle never repeats its first ray. By default 16 channels span -15
    to +15 degrees, endpoints included (one channel uses the midpoint).
    Alternatively, specify just ``elevations`` in the desired channel order.
    """
    lo, hi = _vector(horizontal, 2, "horizontal")
    span = hi - lo
    if not 0 < span <= 360 or not math.isfinite(resolution) or resolution <= 0:
        raise ValueError("Expected horizontal span in (0, 360] and positive finite resolution")
    steps = span / resolution
    if math.isclose(steps, round(steps), rel_tol=1e-14):
        steps = round(steps)
    count = math.ceil(steps) if span == 360 else math.floor(steps) + 1
    az = np.deg2rad(lo + np.arange(count) * resolution)
    if elevations is not None:
        if vertical is not None or channels is not None:
            raise ValueError("elevations replaces both vertical and channels")
        angles = np.asarray(elevations, dtype=float)
        if angles.ndim != 1 or not len(angles) or not np.all(np.abs(angles) <= 90):
            raise ValueError("elevations must be a nonempty sequence in [-90, 90]")
    else:
        low, high = _vector((-15., 15.) if vertical is None else vertical, 2, "vertical")
        channels = 16 if channels is None else channels
        if not -90 <= low <= high <= 90:
            raise ValueError("Expected vertical limits -90 <= low <= high <= 90")
        if isinstance(channels, bool) or not isinstance(channels, (int, np.integer)) or channels < 1:
            raise ValueError("channels must be a positive integer")
        angles = np.linspace(low, high, channels) if channels > 1 else [(low + high) / 2]
    el = np.deg2rad(angles)[:, None]
    radius = np.cos(el)
    x, y = radius * np.cos(az), radius * np.sin(az)
    return np.stack((x, y, np.broadcast_to(np.sin(el), x.shape)), axis=-1).reshape(-1, 3)


class RangeNode(_Mounted):
    """Distance along unit rays (metres) in caller order. Miss or beyond max range is +inf."""

    _sensor_kind = _override_kind = "Range"

    def __init__(self, world, name, *, mount, pose=_IDENTITY, directions=((0, 0, 1),), max_range=100.):
        super().__init__(world, name, mount=mount, pose=pose)
        rays = np.asarray(directions, dtype=float)
        if rays.ndim != 2 or rays.shape[1] != 3 or not len(rays) or not np.all(np.isfinite(rays)):
            raise ValueError("directions must be a nonempty (R, 3) array of finite vectors")
        # Scale first, so normalizing finite vectors cannot over/underflow.
        scale = np.max(abs(rays), axis=-1, keepdims=True)
        if np.any(scale == 0) or not math.isfinite(max_range) or not 0 < max_range <= np.finfo(np.float32).max:
            raise ValueError("expected nonzero directions and a positive finite max_range representable in float32")
        scaled = rays / scale
        norms = np.linalg.norm(scaled, axis=-1, keepdims=True)
        unit = np.isclose(scale, 1. / norms, atol=1e-15, rtol=1e-15)
        # A recorded unit ray should survive another constructor bit for bit.
        self.directions = np.where(unit, rays, scaled / norms)
        self.max_range = float(max_range)
        self._register(**self.sensor_mount_config(), directions=self.directions.tolist(), max_range=self.max_range)

    @staticmethod
    def prefer_portable_sensor(world, **kwargs):
        return bool(world.scene.slots)

    def validate_sensor_scene(self, scene, assets):
        from ..world.capabilities import resolve_slot_modes

        super().validate_sensor_scene(scene, assets)
        if scene.deformables:
            raise ValueError(f"Sensor {self.name!r}: range is restricted to rigid collision geometry")
        if scene.slots:
            if self.computed != "derived":
                raise ValueError(f"Sensor {self.name!r}: native range with slots is unsupported; use impl='generic'")
            modes = resolve_slot_modes(scene, self.world.capabilities, self.world.backend_name)
            if not set(modes.values()) <= {"park", "reload"}:
                raise ValueError(f"Sensor {self.name!r}: range supports only park and reload slots")

    def after_reload(self, *, priority=0, mask=None):
        self._bind_mount()
        self.observation_space = self._dict({"range": self._scalar_space((len(self.directions),), signal="range",
            low=0., units="m", frame="sensor", directions=self.directions.tolist(), max_range=self.max_range, miss="+inf")})
        if self.computed == "derived":
            from ._raycast import RayScene

            self._rays = RayScene(self.world, self.mount, self.directions, self.max_range)

    def get_observation(self):
        return {"range": self.cast_sensor_reading("range", self._rays.cast(self.sensor_world_pose(self.mount_link_pose())))}


class ClothContactNode(_Mounted):
    """Last solved cloth load on one named rigid link, in newtons.

    ``force`` is the world-frame resultant. ``normal_load`` sums individual
    compressive loads, so opposing forces don't hide loaded contact. Both
    are NaN before the first solve after build, reset or state write.
    """

    _sensor_kind = "ClothContact"

    def __init__(self, world, name, *, cloth, mount):
        super().__init__(world, name, mount=mount)
        self.cloth = cloth
        self._register(cloth=cloth, mount=list(self.mount))

    def validate_sensor_scene(self, scene, assets):
        super().validate_sensor_scene(scene, assets)
        if not any(d.name == self.cloth and d.representation == "cloth" for d in scene.deformables):
            raise ValueError(f"Sensor {self.name!r}: expected a cloth, got {self.cloth!r}")

    def after_reload(self, *, priority=0, mask=None):
        self._read_contact = self.world.bind_cloth_contact_reader(self.cloth, *self.mount)
        self.observation_space = self._dict({
            "force": self._scalar_space((3,), signal="contact_force", frame="world", units=["N"]*3),
            "normal_load": self._scalar_space((1,), signal="normal_load", low=0., units="N"),
        })

    def get_observation(self):
        loads = self._read_contact()
        return {"force": self.cast_sensor_reading("force", loads[:, :3]),
                "normal_load": self.cast_sensor_reading("normal_load", loads[:, 3:])}


def tactile_key(entity, link, pose, size, shape, depth):
    return 'tactile:' + sha256(repr((entity, link, pose, tuple(size), tuple(shape), depth)).encode()).hexdigest()


class TactileNode(_Mounted):
    """Projected normal contact load per area on a rectangular planar taxel grid (Pa)."""

    _sensor_kind = _override_kind = "Tactile"

    def __init__(self, world, name, *, mount, pose=_IDENTITY, size, shape, depth=.005):
        super().__init__(world, name, mount=mount, pose=pose)
        self.size = _vector(size, 2, "size")
        self.shape = tuple(shape)
        if (len(self.shape) != 2 or any(type(n) is not int or n <= 0 for n in self.shape) or min(self.size) <= 0
                or not math.isfinite(depth) or depth <= 0):
            raise ValueError("expected positive size (x,y), integer shape (ny,nx), and positive depth")
        self.depth = float(depth)
        self._register(**self.sensor_mount_config(), size=list(self.size), shape=list(self.shape), depth=self.depth)

    def validate_sensor_scene(self, scene, assets):
        super().validate_sensor_scene(scene, assets)
        if scene.deformables:
            raise ValueError(f"Sensor {self.name!r}: tactile requires rigid-rigid contacts")

    def after_reload(self, *, priority=0, mask=None):
        self._bind_mount()
        self.observation_space = self._dict({"pressure": self._scalar_space(self.shape, signal="pressure", low=0.,
                        units="Pa", frame="sensor", convention="compression_along_negative_z", size=list(self.size),
                        depth=self.depth, taxel_axes=["y", "x"], taxel_area=self._area)})
        self._read_pressure = self.world.bind_tactile_reader(*self.mount, self.pose, self.size, self.shape, self.depth)

    @property
    def _area(self):
        return self.size[0] * self.size[1] / math.prod(self.shape)

    def get_observation(self):
        return {"pressure": self.cast_sensor_reading("pressure", self._read_pressure())}


def native_sensor_prefix(name):
    return f"_sensor_{name.encode().hex()}_"


def _sensor_factory(record):
    factories = {cls._sensor_kind: cls for cls in (
        IMUNode, ForceTorqueNode, JointTorqueNode, JointForceNode, RangeNode, TactileNode, ClothContactNode)}
    config = dict(record["config"])
    if "pose" in config:
        config["pose"] = Pose(**config["pose"])
    return factories[record["kind"]], config


def sensor_from_config(world, name, record, *, impl=None):
    """Recreate a node using a row from ``world.build_report()['sensors']`` on any backend."""
    factory, config = _sensor_factory(record)
    if world.scene_frozen:
        raise RuntimeError(f"Sensor {name!r}: restore sensors before the scene freezes")
    if name in world._sensor_choices:
        raise ValueError(f"Duplicate sensor node name {name!r}")
    # A recorded native selector can match more than one backend in a family.
    # When the node is being recreated, replace its generated contributions;
    # state-only replay, in contrast, retains the authored elements unchanged.
    scene = world.scene
    for element in scene.native_elements:
        if element.name.startswith(native_sensor_prefix(name)) and scene.owners[element.name] == name:
            scene.remove(element.name, owner=name)
    return factory(world, name, impl=impl, **config)
