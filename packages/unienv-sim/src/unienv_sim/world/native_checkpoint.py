"""Fixed-shape native state schema and validate-before-write codec for adapter plugins."""
from collections.abc import Mapping

import numpy as np
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace

from ..errors import NativeStateMismatch
from ..state.fields import NATIVE


def _checkpoint_keys(tree):
    # Native model names can contain slashes (slot/choice, for example).
    # Checkpoint keys also serve as HDF5 path components; escape the escape
    # character first to keep external keys unambiguous and reversible.
    return {k.replace("%", "%25").replace("/", "%2F"): _checkpoint_keys(v) if isinstance(v, Mapping) else v
            for k, v in tree.items()}


def _decode_key(key):
    return key.replace("%2F", "/").replace("%25", "%")


def native_layout_signature(layout):
    """Checkpoint schema excluding its leading environment axis."""
    return {k: native_layout_signature(v) if isinstance(v, Mapping) else (tuple(v.shape[1:]), str(v.dtype))
            for k, v in layout.items()}


class NativeCheckpoint:
    """Pack and validate native tensors without depending on the solver."""

    def __init__(self, world, digest, engine_versions, *, format_version, rung="exact", immutable_arrays=False,
                 whole_batch=False):
        self.world = world
        self.backend = world.backend_name
        self.engine_versions = engine_versions
        self.format_version = format_version
        self.rung = rung
        self.fingerprint = digest.hex()
        self._identity = world.backend.asarray(np.frombuffer(digest, dtype=np.uint8).copy(), device=world.device)
        self._version = world.backend.asarray([format_version], dtype=world.backend.uint8, device=world.device)
        self._immutable_arrays = immutable_arrays
        self._whole_batch = whole_batch
        self._full_identity = self._broadcast_identity(world.batch_size) if immutable_arrays else None

    def space(self, layout):
        xp, dev = self.world.backend, self.world.device
        fields = self._fields(layout, 1 if self._whole_batch else self.world.batch_size)
        metadata = {"backend": self.backend, "fingerprint": self.fingerprint,
                    "engine_versions": self.engine_versions, "rung": self.rung}
        if self._whole_batch:
            metadata.update(whole_batch=True, batch_size=self.world.batch_size)

        def group(tree):
            children = {}
            for key, array in tree.items():
                if isinstance(array, Mapping):
                    children[key] = group(array)
                else:
                    kwargs = {"shape": array.shape, "dtype": array.dtype, "device": dev, "metadata": {"field": key}}
                    if xp.dtype_is_boolean(array.dtype):
                        children[key] = BinarySpace(xp, **kwargs)
                    else:
                        lo, hi = (-np.inf, np.inf) if xp.dtype_is_real_floating(array.dtype) else (
                            int(xp.iinfo(array.dtype).min), int(xp.iinfo(array.dtype).max))
                        children[key] = BoxSpace(xp, lo, hi, **kwargs)
            return DictSpace(xp, children, device=dev)

        return DictSpace(xp, {NATIVE: group({self.backend: fields})}, device=dev, metadata=metadata)

    def _broadcast_identity(self, n):
        xp = self.world.backend
        return {"version": xp.broadcast_to(self._version, (n,)),
                "model": xp.broadcast_to(self._identity, (n, len(self._identity)))}

    def _fields(self, payload, n):
        identity = self._full_identity if n == self.world.batch_size and self._full_identity is not None else (
            self._broadcast_identity(n))
        return {**identity, **_checkpoint_keys(payload)}

    def pack(self, payload, n):
        fields = self._fields(payload, n)
        # Broadcast views can alias the codec identity (e.g. on Torch).
        # A caller must not be able to change which model the codec accepts.
        if not self._immutable_arrays:
            for key in ("version", "model"):
                fields[key] = self.world.backend.asarray(fields[key], copy=True)
        return {NATIVE: {self.backend: fields}}

    def validate(self, fields, n, layout, convert):
        """Validate structure and physical inputs before changing any buffer."""
        xp = self.world.backend
        native = fields.get(NATIVE) if isinstance(fields, Mapping) else None
        if not isinstance(native, Mapping) or native.keys() != {self.backend}:
            raise NativeStateMismatch("backend", f"{self.backend}: expected a same-backend native checkpoint")
        value_checks = []

        def fail(reason, detail, path=None):
            name = ".".join((self.backend, *path)) if path else self.backend
            raise NativeStateMismatch(reason, f"{name}: {detail}", path=name)

        def check(value, template, path):
            if isinstance(template, Mapping):
                if not isinstance(value, Mapping) or value.keys() != template.keys():
                    fail("schema", "incompatible checkpoint keys", path)
                return {_decode_key(key): check(value[key], child, (*path, _decode_key(key)))
                        for key, child in template.items()}
            try:
                arr = convert(value)
            except (TypeError, ValueError, RuntimeError) as exc:
                name = ".".join((self.backend, *path))
                raise NativeStateMismatch("schema", f"{name}: not a compatible native array", path=name) from exc
            shape = (n, *template.shape[1:])
            if tuple(arr.shape) != shape or arr.dtype != template.dtype:
                reason = "batch" if self._whole_batch and path[:2] == ("batch", "scene") else "schema"
                fail(reason, f"incompatible checkpoint array; expected {shape} of {template.dtype}", path)
            if n and all(arr.shape):
                valid = self._valid_values(path, arr, template)
                if valid is not None:
                    value_checks.append((path, xp.all(valid)))
            return arr

        data = check(native[self.backend], self._fields(layout, n), ())
        version_ok = xp.all(data.pop("version") == self.format_version)
        model_ok = xp.all(data.pop("model") == self._identity)
        # One host decision on a good packet; identify the culprit only when
        # the aggregated reduction fails. All arrays remain on their device.
        checks = [version_ok, model_ok, *(valid for _, valid in value_checks)]
        if not bool(xp.all(xp.stack(checks))):
            if not bool(version_ok):
                fail("engine_version", "incompatible native checkpoint format or engine version")
            if not bool(model_ok):
                fail("fingerprint", "incompatible checkpoint compiled model fingerprint")
            for path, valid in value_checks:
                if not bool(valid):
                    fail("values", "invalid checkpoint values", path)
        return data

    def _valid_values(self, path, arr, template):
        xp = self.world.backend
        group, leaf = path[0], path[-1]
        if group == "choices":
            return (arr >= 0) & (arr < len(self.world.slot_specs[leaf].choices))
        if leaf == "steps" and group == "batch":
            return arr >= 0
        if not xp.dtype_is_real_floating(arr.dtype):
            return None
        # Absent or intentionally unbounded readings are not integration
        # inputs (e.g. padded points, unavailable IMU, and missed range rays).
        if group in {"contact_force", "contacts", "solved_sensors", "sensor_inputs", "last_solve", "sensor_samples"}:
            return None
        if group == "batch":
            if path[1] == "sensor_samples":
                return None
            if path[1] == "scene":
                # The opaque solver workspace holds inactive slots and bound
                # sentinels. Validate named active integration/model inputs.
                if leaf not in _GENESIS_PHYSICAL:
                    return None
        if leaf in _UNBOUNDED:
            return ~xp.isnan(arr)
        valid = xp.isfinite(arr)
        if leaf in _MASS:
            return valid & (arr >= 0) & ((arr > 0) | ~xp.any(template > 0, axis=0))
        if leaf in _MATRIX_INERTIA and (leaf != "body_inertia" or self.backend == "isaaclab-newton"):
            return xp.all(valid, axis=(-2, -1)) & _inertia_matrix_valid(xp, arr, template)
        if leaf == "body_inertia":
            positive = xp.all(arr > 0, axis=-1)
            massless = xp.all(arr == 0, axis=-1) & ~xp.any(template > 0, axis=(0, -1))
            maximum = xp.max(arr, axis=-1)
            triangle = 2 * maximum <= xp.sum(arr, axis=-1) + maximum * 2e-6
            return xp.all(valid, axis=-1) & (massless | (positive & triangle))
        if leaf in _NONNEGATIVE:
            return valid & (arr >= 0)
        return valid


_MASS = {"body_mass", "body_inv_mass", "dyn_info.links.inertial_mass"}
_MATRIX_INERTIA = {"body_inertia", "body_inv_inertia", "dyn_info.links.inertial_i"}
_NONNEGATIVE = {"geom_friction", "dof_frictionloss", "shape_material_mu", "joint_friction", "dyn_info.geoms.friction"}
_UNBOUNDED = {"joint_effort_limit", "joint_limit_lower", "joint_limit_upper"}
_GENESIS_PHYSICAL = _MASS | _MATRIX_INERTIA | _NONNEGATIVE | {
    "rigid_info.qpos", "dyn_state.dofs.vel", "dyn_state.dofs.ctrl_pos", "dyn_state.dofs.ctrl_vel", "dyn_state.dofs.ctrl_force",
}


def _inertia_matrix_valid(xp, arr, template):
    # A symmetric positive definite inertia (or all zeros for massless
    # bodies). Check Sylvester's criterion in normalized units.
    scale = xp.max(xp.abs(arr), axis=(-2, -1))
    m = arr / xp.where(scale > 0, scale, 1)[..., None, None]
    a, b, c = m[..., 0, 0], m[..., 1, 1], m[..., 2, 2]
    x, y, z = m[..., 0, 1], m[..., 0, 2], m[..., 1, 2]
    sym = (xp.abs(x - m[..., 1, 0]) + xp.abs(y - m[..., 2, 0]) + xp.abs(z - m[..., 2, 1])) <= 2e-6
    det = a * (b * c - z * z) + x * (y * z - x * c) + y * (x * z - b * y)
    return (sym & (a > 0) & (a * b > x * x) & (det > 0)) | (
        (scale == 0) & ~xp.any(template != 0, axis=(0, -2, -1)))
