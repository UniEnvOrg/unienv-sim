"""Opaque whole-batch Genesis 1.4.6 checkpoint."""
from importlib.metadata import version

import torch
from unienv_sim.world.native_checkpoint import NativeCheckpoint

from ._upstream import (
    batch_checkpoint,
    checkpoint_arrays,
    checkpoint_index_limits,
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
        self.index_limits = checkpoint_index_limits(self.scene, checkpoint_layout["solvers"].get("RigidSolver", {}))
        self.solver_layout = _map(checkpoint_layout, lambda a: a.unsqueeze(0))
        engines = {name: version(name) for name in ("genesis-world", "quadrants", "torch")}
        super().__init__(world, engines, whole_batch=True)

    def valid_indices(self, path, array, packet):
        if path[:4] == ("batch", "scene", "solvers", "RigidSolver"):
            field = path[-1]
            if field in ("dyn_info.equalities.eq_obj1id", "dyn_info.equalities.eq_obj2id"):
                import genesis as gs

                kind = packet["batch"]["scene"]["solvers"]["RigidSolver"]["dyn_info.equalities.eq_type"]
                solver = self.scene.rigid_solver
                upper = torch.where(kind == int(gs.EQUALITY_TYPE.JOINT), solver.n_joints, solver.n_links)
                return (array >= -1) & ((array < upper) | (upper == 0) & (array == 0))
            limits = self.index_limits.get(field)
            if limits is not None:
                low, high = limits
                return (array >= low) & (array <= high)
        return None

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
        return {"batch": batch}

    def capture(self):
        arrays = self.boundary.capture()
        adapter = _map(self._adapter(), lambda a: a.clone().unsqueeze(0))
        sensors = {k: r().clone().unsqueeze(0) for k, r in self.world._checkpoint_readings.items()}
        batch = {"scene": _map(arrays, lambda a: a.unsqueeze(0)),
                 **adapter, "sensor_samples": sensors}
        return self.pack({"batch": batch})

    def restore(self, packet):
        w = self.world
        payload = self.validate(packet, 1, self.layout(), lambda a: torch.as_tensor(a, device=w.device))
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
