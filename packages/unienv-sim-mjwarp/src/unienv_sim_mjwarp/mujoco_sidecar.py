"""Single-row CPU queries against the standalone MJWarp world's compiled template."""

from typing import Literal

import numpy as np
import torch
import warp as wp

from unienv_sim.world.index import _native_binding_row
from unienv_sim_mujoco.model import mj

from .components import BATCHED_CONSTANTS


def _matches(name, actual, expected):
    # set_const recomputes derived values for *all* rows in float32 even
    # when only another row's mass changed. Inputs must still match exactly.
    if name in BATCHED_CONSTANTS:
        return np.allclose(actual, expected, rtol=1e-5, atol=1e-7)
    return np.array_equal(actual, expected)


class _Row:
    """Pinned staging for one row, including vector-valued Warp elements."""

    def __init__(self, source):
        self.source = source
        self.host = wp.empty(source.shape[1:] or (1,), dtype=source.dtype, device="cpu", pinned=True)
        self.values = self.host.numpy()

    def enqueue(self, i):
        wp.copy(self.host, self.source, src_offset=i * self.host.size, count=self.host.size)


class MujocoSidecar:
    """One borrowed CPU model and one scratch data object, shared across all rows."""

    def __init__(self, world, integration):
        self._world = world
        self._data = mj.MjData(world.host_model)
        self._state = {k: _Row(a) for k in integration if (a := getattr(world._data, k)).size}
        # Use the exact batch_sizes passed to put_model, even when nworld == 1.
        # Compare in device precision so ordinary float64 -> float32 rounding
        # is not mistaken for an override.
        self._checks = {}
        for name in sorted(world._batched_fields):
            source = getattr(world._model, name)
            if source.size:
                row = _Row(source)
                expected = np.asarray(getattr(world.host_model, name), dtype=row.values.dtype)
                self._checks[name] = row, expected.reshape(row.values.shape)
        self._graphs = {}

    def _enqueue(self, i):
        for row, _ in self._checks.values():
            row.enqueue(i)
        for row in self._state.values():
            row.enqueue(i)

    def sync(self, i: int, forward: bool | Literal["position", "full"] | None = True) -> tuple[mj.MjModel, mj.MjData]:
        """Overwrite scratch integration state; by default also run full CPU forward."""
        world = self._world
        if world._sidecar is not self:
            raise RuntimeError("Sidecar invalidated by world close or rebuild")
        i = _native_binding_row(i, world.batch_size)
        if forward is not True and forward is not False and forward not in ("position", "full", None):
            raise ValueError("forward must be True, False, 'position', 'full' or None")
        # Like the step graph, the readback graph has stable addresses until
        # rebuild. Queue all small D2H transfers on the caller's stream at once.
        if i not in self._graphs:
            self._graphs[i] = world._capture(lambda: self._enqueue(i))
        world._launch(self._graphs[i])
        torch.cuda.current_stream(world.device).synchronize()
        changed = [name for name, (row, expected) in self._checks.items()
                   if not _matches(name, row.values, expected)]
        if changed:
            raise ValueError(f"mjwarp: row {i} has unsupported per-world model overrides: {', '.join(changed)}")

        m, d = world.host_model, self._data
        for name, row in self._state.items():
            if name == "time":
                d.time = row.values.item()
            else:
                target = getattr(d, name)
                target[...] = row.values.reshape(target.shape)
        if forward == "position":
            mj.mj_fwdPosition(m, d)
        elif forward:
            mj.mj_forward(m, d)
        return m, d
