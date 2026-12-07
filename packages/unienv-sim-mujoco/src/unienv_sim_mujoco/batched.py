"""Lockstep stepping on MuJoCo's native worker pool, retaining its solver data."""

from concurrent.futures import ThreadPoolExecutor
from copy import copy
import os
import warnings

import numpy as np
from mujoco.batch import Batch, MODEL_FIELDS

from .model import mj


_INTEGRATION = mj.mjtState.mjSTATE_INTEGRATION


def worker_count(rows):
    """A small scene needs enough rows per worker to amortize each dispatch."""
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    return max(1, min(cpus, 64, (rows + 7) // 8))


class SimulationBatch:
    def __init__(self, model, rows, workers):
        self.model, self.workers, self.rows = model, workers, rows
        self.models = [model] * rows
        self._shared_models = {}
        # The GIL-bound compatibility path has a different dispatch sweet spot.
        self._legacy_workers = min(workers, 16, (rows + 15) // 16)
        self.batch = Batch(model, rows, nthread=workers, persistent=True) if rows > 1 else None
        self._live = None if self.batch is not None else (mj.MjData(model),)
        self._scratch = None
        self._pool = None
        self.poses_current = True
        self._fields = {}
        if self.batch is not None:
            for name in ("qpos", "qvel", "mocap_pos", "mocap_quat", "ctrl", "qacc_warmstart", "xpos", "xquat"):
                self._fields[name] = self.batch.bind(name)
        self.forward()

    def model_at(self, row, *, scratch=False):
        if self.batch is None:
            return self.models[row]
        if scratch:
            self._model_scratch = self.batch.get_model(row, getattr(self, "_model_scratch", None))
            return self._model_scratch
        return self.batch.get_model(row)

    def model_values(self, name, rows, *index):
        base = np.asarray(getattr(self.model, name)[index])
        if self.batch is not None:
            values = self.batch.expanded(name)
            if values is None:
                return np.broadcast_to(base, (len(rows), *base.shape))
            ri = rows[:, None] if index and isinstance(index[0], np.ndarray) else rows
            return values[(ri, *index)]
        if not len(rows):
            return np.empty((0, *base.shape), dtype=base.dtype)
        return np.stack([getattr(self.models[row], name)[index] for row in rows])

    def set_model_field(self, name, rows, index, values):
        if not len(rows):
            return
        if self.batch is not None:
            ri = rows[:, None] if index and isinstance(index[0], np.ndarray) else rows
            self.batch.expand(name)[(ri, *index)] = values
        else:
            shape = np.shape(getattr(self.model, name)[index])
            for row, value in zip(rows, np.broadcast_to(values, (len(rows), *shape))):
                model = self.models[row]
                count = self._shared_models.get(id(model), 1)
                if self.rows > 1 and (model is self.model or count > 1):
                    self.models[row] = copy(model)
                    if count > 2:
                        self._shared_models[id(model)] = count - 1
                    else:
                        self._shared_models.pop(id(model), None)
                getattr(self.models[row], name)[index] = value

    def set_const(self, rows):
        if not len(rows):
            return
        if self.batch is not None:
            self.batch.set_const(rows)
        else:
            if getattr(self, "_const_scratch", None) is None:
                self._const_scratch = mj.MjData(self.model)
            for row in rows:
                mj.mj_setConst(self.models[row], self._const_scratch)

    def set_data_field(self, rows, name, index, values):
        if self.batch is not None:
            ri = rows[:, None] if index and isinstance(index[0], np.ndarray) else rows
            self._fields[name][(ri, *index)] = values
        elif len(rows):
            shape = np.shape(getattr(self._live[0], name)[index])
            for row, value in zip(rows, np.broadcast_to(values, (len(rows), *shape))):
                getattr(self._live[row], name)[index] = value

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
        selected = self._live[rows] if isinstance(rows, slice) else (self._live[row] for row in rows)
        return np.stack([getattr(data, name) for data in selected])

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
            workers = self._legacy_workers
            if workers > 1:
                if self._pool is None:
                    self._pool = ThreadPoolExecutor(max_workers=workers)
                chunk = (self.rows + workers - 1) // workers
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
            model = self.model_at(row, scratch=True)
            mj.mj_kinematics(model, self._scratch)
            mj.mj_comPos(model, self._scratch)
            mj.mj_camlight(model, self._scratch)
        return self._scratch

    @staticmethod
    def _refresh_native_pose(model, data):
        mj.mj_kinematics(model, data)
        mj.mj_comPos(model, data)
        mj.mj_camlight(model, data)

    def native_snapshot(self, row):
        if self.batch is not None:
            model, data = self.model_at(row), self.batch.get_data(row)
        else:
            model, data = copy(self.models[row]), copy(self._live[row])
        mj.mj_setState(model, data, self.integration_state([row])[0], _INTEGRATION)
        # Contact consumers deliberately retain the last solver solution. Only
        # refresh derived poses; don't forward or replace the saved warm start.
        self._refresh_native_pose(model, data)
        return model, data

    def _legacy_models(self):
        """Materialize one effective model per distinct expanded parameter row."""
        caller_models = self.batch.models
        if isinstance(caller_models, mj.MjModel):
            return [caller_models] * self.rows
        if caller_models is not None:
            return list(caller_models)
        expanded = []
        for name in sorted(MODEL_FIELDS):
            values = self.batch.expanded(name)
            if values is None:
                continue
            obj, field = (self.model.opt, name[4:]) if name.startswith("opt.") else (self.model, name)
            base = np.asarray(getattr(obj, field), dtype=values.dtype)
            expanded.append((values, base.tobytes()))
        if not expanded:
            return [self.model] * self.rows
        original = tuple(base for _, base in expanded)
        groups, models = {original: self.model}, []
        for row in range(self.rows):
            key = tuple(values[row].tobytes() for values, _ in expanded)
            model = groups.get(key)
            if model is None:
                model = groups[key] = self.batch.get_model(row)
            models.append(model)
        return models

    def native_data(self):
        if self.batch is not None:
            warnings.warn(
                "mujoco: mutable world.native switches to per-row MjData stepping until full reload "
                "and increases memory use. Use world.native_batch or world.native_snapshot(row) to retain batching.",
                RuntimeWarning, stacklevel=3,
            )
            models, live = self._legacy_models(), []
            counts = {}
            for row, model in enumerate(models):
                data = self.batch.get_data(row)
                mj.mj_setState(model, data, self.batch.state[row], _INTEGRATION)
                self._refresh_native_pose(model, data)
                live.append(data)
                counts[id(model)] = counts.get(id(model), 0) + 1
            self.models, self._live = models, tuple(live)
            self._shared_models = {key: count for key, count in counts.items() if count > 1}
            self._fields.clear()
            self.batch = None
            self.poses_current = True
        return self._live

    def close(self):
        self._fields.clear()
        self.batch = None
        self._scratch = self._live = None
        self.models.clear()
        self._model_scratch = self._const_scratch = None
        if self._pool is not None:
            self._pool.shutdown()
            self._pool = None
