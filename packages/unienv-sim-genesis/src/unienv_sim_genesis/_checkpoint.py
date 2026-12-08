"""Stable adapter identity and opaque whole-batch Genesis 1.4.6 checkpoint."""
import json
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version

import torch
from unienv_sim.errors import NativeStateMismatch
from unienv_sim.assets._resources import fingerprint
from unienv_sim.world.native_checkpoint import NativeCheckpoint

from ._logging import physics_backend
from ._native_options import SOFT_GROUPS
from ._upstream import (
    batch_checkpoint,
    checkpoint_arrays,
    checkpoint_environment_layout,
    checkpoint_template,
    BoundaryCheckpoint,
    restore_batch_checkpoint,
)


def _map(tree, fn):
    return {k: _map(v, fn) if isinstance(v, dict) else fn(v) for k, v in tree.items()}


class SolvedReading:
    """Retain a public sensor sample across upstream's cache reset; never write its internals."""

    def __init__(self, world, key, shape, read, *, dtype):
        self.read_live = read
        self.saved = torch.empty(shape, dtype=dtype, device=world.device)
        self.valid = False
        world._checkpoint_readings[key] = self

    def __call__(self):
        return self.saved.clone() if self.valid else self.read_live()


class GenesisCheckpoint(NativeCheckpoint):
    def __init__(self, world):
        self.world = world
        self.scene = world.native
        if version("genesis-world") != "1.4.6":
            world._require_native_state("the whole-batch checkpoint record has been verified only on Genesis 1.4.6")
        snapshot = batch_checkpoint(self.scene, quiet=True)
        self.template = checkpoint_template(snapshot)
        checkpoint_layout = checkpoint_arrays(snapshot)
        self.boundary = BoundaryCheckpoint(self.scene, checkpoint_layout)
        # The full build snapshot is retained as a validation reference for
        # massless links and the disabled placeholders omitted by fused saves.
        self.solver_layout = _map(checkpoint_layout, lambda a: a.unsqueeze(0))
        layout = checkpoint_environment_layout(snapshot)
        engines = {name: version(name) for name in ("genesis-world", "quadrants", "torch")}
        options = {name: getattr(self.scene.options, name).model_dump(mode="json")
                   for name in ("sim", "rigid", *SOFT_GROUPS, "coupler")}
        entities = {obj.name: obj for obj in (*world.scene.robots, *world.scene.objects)}
        signature = {"format": 2, "backend": "genesis", "engine_versions": engines,
                     "target": str(physics_backend(world.device)),
                     "precision": str(world.state_space[next(iter(entities))]["root_pose"].dtype) if entities else None,
                     "options": options, "mesh_collision": world.options.get("mesh_collision", {}),
                     "n_native_entities": len(self.scene.entities),
                     "entities": [(name, fingerprint(bind.ir),
                                   getattr(entities[name], "fixed_base", getattr(entities[name], "fixed", False)),
                                   asdict(bind.index),
                                   [(i, field, tuple(a.shape[1:]), str(a.dtype))
                                    for (i, field), a in sorted(bind.drive_overrides.items())])
                                  for name, bind in world._rigids.items()],
                     "sensor_choices": world.sensor_selections,
                     "native": [(el.name, el.kind, el.data) for el, _, role, _, _ in world.native_inputs.bindings
                                if role == "physics"]}
        # Model identity excludes layout, but restore also binds a packet to
        # the destination environment layout (same count and spacing).
        digest = sha256(json.dumps(signature, sort_keys=True, separators=(",", ":")).encode()).digest()
        layout_hash = sha256(json.dumps(layout, sort_keys=True, separators=(",", ":")).encode()).digest()
        self.layout_token = torch.tensor(list(layout_hash), dtype=torch.uint8, device=world.device)[None]
        super().__init__(world, digest, engines, format_version=2, whole_batch=True)

    def _adapter(self):
        w = self.world
        return {"targets": {name: bind.targets for name, bind in w._rigids.items() if bind.targets},
                "drives": {name: {f"{i}:{field}": value for (i, field), value in bind.drive_overrides.items()}
                           for name, bind in w._rigids.items() if bind.drive_overrides},
                "controllers": w.native_controller_arrays(),
                "contact_valid": w._valid_contacts}

    def layout(self):
        batch = {"scene": self.solver_layout, **_map(self._adapter(), lambda a: a.unsqueeze(0)),
                 "sensor_samples": {k: r.saved.unsqueeze(0) for k, r in self.world._checkpoint_readings.items()}}
        return {"layout": self.layout_token, "batch": batch}

    def capture(self):
        arrays = self.boundary.capture()
        adapter = _map(self._adapter(), lambda a: a.clone().unsqueeze(0))
        sensors = {k: r().clone().unsqueeze(0) for k, r in self.world._checkpoint_readings.items()}
        batch = {"scene": _map(arrays, lambda a: a.unsqueeze(0)),
                 **adapter, "sensor_samples": sensors}
        return self.pack({"layout": self.layout_token.clone(), "batch": batch}, 1)

    def restore(self, packet):
        w = self.world
        payload = self.validate(packet, 1, self.layout(), lambda a: torch.as_tensor(a, device=w.device))
        if not torch.equal(payload["layout"], self.layout_token):
            raise NativeStateMismatch("layout", "genesis: native checkpoint environment layout differs", path="layout")
        payload = _map(payload["batch"], lambda a: a[0])
        commit = w.stage_native_controller_write(payload.pop("controllers"))
        restore_batch_checkpoint(self.scene, payload.pop("scene"), self.template)
        rows = w._rows(None)
        w._state_changed(rows)
        samples = payload.pop("sensor_samples")
        adapter = self._adapter()
        adapter.pop("controllers")

        def write(dst, src):
            for k, v in src.items():
                if isinstance(v, dict):
                    write(dst[k], v)
                else:
                    dst[k].copy_(v)
        write(adapter, payload)
        for name, reading in w._checkpoint_readings.items():
            reading.saved.copy_(samples[name])
            reading.valid = True
        # Public rigid queries can recompute point/wrench caches from the
        # restored last contact solve. No additional simulation step is taken.
        w._captures.capture(w)
        commit()
