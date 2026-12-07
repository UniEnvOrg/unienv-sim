"""Lockstep stepping on MuJoCo's native worker pool, retaining its solver data."""

from concurrent.futures import ThreadPoolExecutor
import os

import numpy as np
from mujoco.batch import Batch

from .model import mj


_INTEGRATION = mj.mjtState.mjSTATE_INTEGRATION


def worker_count(rows):
    """A small scene needs enough rows per worker to amortize each dispatch."""
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    return max(1, min(cpus, 16, (rows + 15) // 16))


class SimulationBatch:
    def __init__(self, model, rows, workers):
        self.model, self.workers, self.rows = model, workers, rows
        self.models = [model] * rows
        self.batch = Batch(model, rows, nthread=workers, persistent=True) if rows > 1 else None
        self._live = None if self.batch is not None else (mj.MjData(model),)
        self._scratch = None
        self._pool = None
        self.poses_current = True
        self._fields = {}
        if self.batch is not None:
            self.batch.set_models(model)
            for name in ("qpos", "qvel", "mocap_pos", "mocap_quat", "ctrl", "qacc_warmstart", "xpos", "xquat"):
                self._fields[name] = self.batch.bind(name)
        self.forward()

    def rebind_models(self):
        if self.batch is not None:
            self.batch.set_models(self.model if all(m is self.model for m in self.models) else self.models)

    def field(self, row, name):
        if self.batch is not None:
            return self._fields[name][row]
        return getattr(self._live[row], name)

    def sensor_field(self, name):
        """Read selected dense fields without switching out of native Batch mode."""
        if self.batch is not None:
            if name not in self._fields:
                self._fields[name] = self.batch.bind(name)
            return self._fields[name][:]
        return np.stack([getattr(data, name) for data in self._live])

    def set_controls(self, rows, controls, values):
        if self.batch is not None:
            self._fields["ctrl"][np.ix_(rows, controls)] = values
        else:
            for row, values_row in zip(rows, values):
                self._live[row].ctrl[controls] = values_row

    def pack(self, rows, name):
        if self.batch is not None:
            return self._fields[name][rows]
        return np.stack([getattr(self._live[row], name) for row in rows])

    def forward(self, rows=None):
        if self.batch is not None:
            self.batch.forward(rows)
        else:
            for row in range(self.rows) if rows is None else rows:
                mj.mj_forward(self.models[row], self._live[row])

    def integration_state(self, rows):
        if self.batch is not None:
            return self.batch.state[rows].copy()
        result = np.empty((len(rows), mj.mj_stateSize(self.model, _INTEGRATION)))
        for row, dest in zip(rows, result):
            mj.mj_getState(self.models[row], self._live[row], dest, _INTEGRATION)
        return result

    def set_integration_state(self, rows, state):
        def put():
            if self.batch is not None:
                self.batch.state[rows] = state
            else:
                for row, src in zip(rows, state):
                    mj.mj_setState(self.models[row], self._live[row], src, _INTEGRATION)

        put()
        self.forward(rows)
        # Forward refreshes derived kinematics/dynamics but may also update warm
        # starts and other integration fields. Branch from the saved inputs.
        put()

    def reset(self, rows):
        if self.batch is not None:
            self.batch.reset(rows, stage=mj.mjtStage.mjSTAGE_NONE)
        else:
            for row in rows:
                mj.mj_resetData(self.models[row], self._live[row])

    def step(self, substeps, *, contacts):
        if self.batch is not None:
            # The next batch step resumes from VEL. Contact consumers instead
            # retain the last constraint solution (as with plain mj_step).
            stage = mj.mjtStage.mjSTAGE_NONE if contacts else mj.mjtStage.mjSTAGE_VEL
            self.batch.step(nstep=substeps, stage=stage)
            self.poses_current = not contacts
        else:
            # Native-handle compatibility path. Chunk work instead of submitting
            # N Python futures, and let mj_step release the GIL over substeps.
            def advance(start, stop):
                for row in range(start, stop):
                    model, data = self.models[row], self._live[row]
                    mj.mj_step(model, data, substeps)
                    mj.mj_kinematics(model, data)
            if self.workers > 1:
                if self._pool is None:
                    self._pool = ThreadPoolExecutor(max_workers=self.workers)
                chunk = (self.rows + self.workers - 1) // self.workers
                jobs = [self._pool.submit(advance, i, min(i + chunk, self.rows)) for i in range(0, self.rows, chunk)]
                for job in jobs:
                    job.result()
            else:
                advance(0, self.rows)

    def snapshot(self, row, *, render=False):
        model = self.models[row]
        if self.batch is None:
            data = self._live[row]
            if render:
                mj.mj_kinematics(model, data)
                mj.mj_comPos(model, data)
                mj.mj_camlight(model, data)
            return data
        if self._scratch is None:
            self._scratch = mj.MjData(self.model)
        self.batch.get_data(row, self._scratch)
        if render and not self.poses_current:
            mj.mj_kinematics(model, self._scratch)
            mj.mj_comPos(model, self._scratch)
            mj.mj_camlight(model, self._scratch)
        return self._scratch

    def native_data(self):
        if self.batch is not None:
            # Preserve the original mutable MjData escape hatch, including any
            # controls written since the last native integration. Native Batch
            # users can stay on the fast path via world.native_batch.
            live = []
            for row, model in enumerate(self.models):
                data = self.batch.get_data(row)
                mj.mj_setState(model, data, self.batch.state[row], _INTEGRATION)
                mj.mj_kinematics(model, data)
                mj.mj_comPos(model, data)
                mj.mj_camlight(model, data)
                live.append(data)
            self._live = tuple(live)
            self._fields.clear()
            self.batch = None
            self.poses_current = True
        return self._live

    def close(self):
        self._fields.clear()
        self.batch = None
        self._scratch = self._live = None
        if self._pool is not None:
            self._pool.shutdown()
            self._pool = None
