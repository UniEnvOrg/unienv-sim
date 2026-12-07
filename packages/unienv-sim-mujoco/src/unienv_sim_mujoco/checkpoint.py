"""Device-native packed checkpoints for the MuJoCo family."""

from collections.abc import Mapping
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
import json

import numpy as np
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace
from unienv_sim.state.fields import NATIVE

from .model import mj


class Checkpoint:
    """Fingerprint the model before applying row-specific randomization."""

    def __init__(self, world, model, layout):
        self.world = world
        self.backend = world.backend_name
        self.engine_versions = {"mujoco": mj.__version__}
        if self.backend != "mujoco":
            engine = {"mjwarp": "mujoco-warp", "mjx": "mujoco-mjx"}[self.backend]
            self.engine_versions[engine] = version(engine)

        def shapes(tree):
            return {k: shapes(v) if isinstance(v, Mapping) else (v.shape[1:], str(v.dtype)) for k, v in tree.items()}

        # Model serialization is the public descriptor of the compiled graph.
        # The adapter schema and authored controls matter even if two graphs have
        # identical state widths (for instance actuator commands aliasing a DOF).
        buffer = np.zeros(mj.mj_sizeModel(model), dtype=np.uint8)
        mj.mj_saveModel(model, buffer=buffer)
        digest = sha256(buffer)
        digest.update(json.dumps({
            "format": 2, "backend": self.backend, "engines": self.engine_versions,
            "substeps": world._substeps, "slot_modes": sorted(world.slot_modes.items()),
            "parts": [(key, asdict(part.index) if part.present else None, [asdict(a) for a in part.ir.actuators])
                      for key, part in world._parts.items()],
            "schema": shapes(layout),
        }, sort_keys=True, separators=(",", ":")).encode())
        self.fingerprint = digest.hexdigest()
        self._identity = world.backend.asarray(np.frombuffer(digest.digest(), dtype=np.uint8).copy(), device=world.device)
        self._version = world.backend.asarray([2], dtype=world.backend.uint8, device=world.device)

    def space(self, layout):
        xp, dev = self.world.backend, self.world.device
        fields = self._fields(layout, self.world.batch_size)
        metadata = dict(backend=self.backend, fingerprint=self.fingerprint, engine_versions=self.engine_versions)

        def group(tree):
            children = {}
            for key, array in tree.items():
                if isinstance(array, Mapping):
                    children[key] = group(array)
                else:
                    kwargs = dict(shape=array.shape, dtype=array.dtype, device=dev, metadata={"field": key})
                    if xp.dtype_is_boolean(array.dtype):
                        children[key] = BinarySpace(xp, **kwargs)
                    else:
                        lo, hi = (-np.inf, np.inf) if xp.dtype_is_real_floating(array.dtype) else (
                            int(xp.iinfo(array.dtype).min), int(xp.iinfo(array.dtype).max))
                        children[key] = BoxSpace(xp, lo, hi, **kwargs)
            return DictSpace(xp, children, device=dev)

        return DictSpace(xp, {NATIVE: group({self.backend: fields})}, device=dev, metadata=metadata)

    def _fields(self, payload, n):
        xp = self.world.backend
        return {"version": xp.broadcast_to(self._version, (n,)),
                "model": xp.broadcast_to(self._identity, (n, len(self._identity))), **payload}

    def pack(self, payload, n):
        return {NATIVE: {self.backend: self._fields(payload, n)}}

    def validate(self, fields, n, layout, convert):
        """Validate recursively before any native buffer or controller is changed."""
        native = fields[NATIVE]
        if not isinstance(native, Mapping) or native.keys() != {self.backend}:
            raise ValueError(f"{self.backend}: expected a same-backend native checkpoint")

        def check(value, template, path):
            if isinstance(template, Mapping):
                if not isinstance(value, Mapping) or value.keys() != template.keys():
                    raise ValueError(f"{self.backend}: incompatible checkpoint keys at {path}")
                return {key: check(value[key], child, f"{path}.{key}") for key, child in template.items()}
            arr = convert(value)
            shape = (n, *template.shape[1:])
            if tuple(arr.shape) != shape or arr.dtype != template.dtype:
                raise ValueError(f"{self.backend}: incompatible checkpoint array {path}; expected {shape} of {template.dtype}")
            return arr

        xp = self.world.backend
        data = check(native[self.backend], self._fields(layout, n), self.backend)
        if not bool(xp.all(data.pop("model") == self._identity) & xp.all(data.pop("version") == 2)):
            raise ValueError(f"{self.backend}: incompatible checkpoint version or compiled model")
        return data
