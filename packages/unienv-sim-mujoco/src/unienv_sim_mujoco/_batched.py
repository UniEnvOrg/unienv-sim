"""Lockstep stepping on MuJoCo's native worker pool, retaining its solver data."""

import os
import warnings
from concurrent.futures import ThreadPoolExecutor
from copy import copy

import numpy as np

from .model import mj  # load the runtime GL default before mujoco.batch

# isort: split
from mujoco.batch import MODEL_FIELDS, Batch

_INTEGRATION = mj.mjtState.mjSTATE_INTEGRATION


def worker_count(rows):
    """A small scene needs enough rows per worker to amortize each dispatch."""
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    return max(1, min(cpus, 64, (rows + 7) // 8))


def simulation_rows(model, rows, workers):
    """Choose the row implementation once; the world only swaps it for legacy native access."""
    if rows > 1:
        return _NativeBatchRows(model, rows, workers)
    live = _LiveRows(model, rows, workers, [model], (mj.MjData(model),), {})
    live.forward()
    return live


def _refresh_native_pose(model, data):
    mj.mj_kinematics(model, data)
    mj.mj_comPos(model, data)
    mj.mj_camlight(model, data)


def _refresh_velocity(model, data):
    # These stages can detect contacts and invoke callbacks. Call only on
    # scratch, after checking eligibility; never run an acceleration solve.
    mj.mj_fwdPosition(model, data)
    mj.mj_sensorPos(model, data)
    mj.mj_fwdVelocity(model, data)
    mj.mj_sensorVel(model, data)


class _Rows:
    def set_integration_state(self, rows, state):
        self._put_integration_state(rows, state)
        self.forward(rows)
        # Forward refreshes derived kinematics/dynamics but may update warm starts.
        self._put_integration_state(rows, state)

    def kinematic_snapshot(self, row, *, sensors=False):
        model = self.model_at(row, scratch=True)
        data = self.snapshot(row)
        if self.batch is None:
            data = copy(data)
        if sensors:
            _refresh_velocity(model, data)
        else:
            _refresh_native_pose(model, data)
            mj.mj_comVel(model, data)
        return data

    def native_snapshot(self, row):
        model, data = self._copy_native_row(row)
        mj.mj_setState(model, data, self.integration_state([row])[0], _INTEGRATION)
        # Contact consumers deliberately retain the last solver solution. Only
        # refresh derived poses; don't forward or replace the saved warm start.
        _refresh_native_pose(model, data)
        return model, data


class _NativeBatchRows(_Rows):
    def __init__(self, model, rows, workers):
        self.model, self.rows, self.workers = model, rows, workers
        self.batch = Batch(model, rows, nthread=workers, persistent=True)
        self._scratch = self._model_scratch = None
        self.poses_current = True
        self._fields = {}
        for name in ("qpos", "qvel", "mocap_pos", "mocap_quat", "ctrl", "qacc_warmstart", "xpos", "xquat", "eq_active"):
            self._fields[name] = self.batch.bind(name)
        self.forward()

    def model_at(self, row, *, scratch=False):
        if scratch:
            self._model_scratch = self.batch.get_model(row, self._model_scratch)
            return self._model_scratch
        return self.batch.get_model(row)

    def model_values(self, name, rows, *index):
        base = np.asarray(getattr(self.model, name)[index])
        values = self.batch.expanded(name)
        if values is None:
            return np.broadcast_to(base, (len(rows), *base.shape))
        ri = rows[:, None] if index and isinstance(index[0], np.ndarray) else rows
        return values[(ri, *index)]

    def set_model_field(self, name, rows, index, values):
        if not len(rows):
            return
        ri = rows[:, None] if index and isinstance(index[0], np.ndarray) else rows
        self.batch.expand(name)[(ri, *index)] = values

    def set_const(self, rows):
        if not len(rows):
            return
        self.batch.set_const(rows)

    def set_data_field(self, rows, name, index, values):
        ri = rows[:, None] if index and isinstance(index[0], np.ndarray) else rows
        self._fields[name][(ri, *index)] = values

    def field(self, row, name):
        return self._fields[name][row]

    def sensor_field(self, name):
        """Read selected dense fields without switching out of native Batch mode."""
        if name not in self._fields:
            self._fields[name] = self.batch.bind(name)
        return self._fields[name][:]

    def set_controls(self, rows, controls, values):
        self._fields["ctrl"][np.ix_(rows, controls)] = values

    def set_ramp_controls(self, active, addresses, values):
        if active is None:
            self._fields["ctrl"][:, addresses] = values
        else:
            rows, cols = np.nonzero(active)
            self._fields["ctrl"][rows, addresses[cols]] = values[rows, cols]

    def pack(self, rows, name):
        return self._fields[name][rows]

    def forward(self, rows=None):
        self.batch.forward(rows)

    def integration_state(self, rows):
        return self.batch.state[rows]

    def reset(self, rows):
        self.batch.reset(rows, stage=mj.mjtStage.mjSTAGE_NONE)

    def step(self, substeps, *, contacts):
        # The next batch step resumes from VEL. Contact consumers retain its
        # last constraint solution (as with plain mj_step).
        stage = mj.mjtStage.mjSTAGE_NONE if contacts else mj.mjtStage.mjSTAGE_VEL
        self.batch.step(nstep=substeps, stage=stage)
        self.poses_current = not contacts

    def step_clamped(self, substeps, clamp):
        qvel = self._fields['qvel']
        # A prior Batch.forward may have cached velocity-dependent state.
        # If the input changed, re-prime those rows after writing qvel.
        if len(changed := np.flatnonzero(clamp.apply(qvel, report_changed=True))):
            self.batch.forward(changed, stage=mj.mjtStage.mjSTAGE_VEL)
        for _ in range(substeps):
            # NONE leaves the last solution intact, with no velocity stage
            # cached across the post-integration velocity edit.
            self.batch.step(nstep=1, stage=mj.mjtStage.mjSTAGE_NONE)
            clamp.apply(qvel)
        self.poses_current = False

    def snapshot(self, row, *, render=False):
        if self._scratch is None:
            self._scratch = mj.MjData(self.model)
        self.batch.get_data(row, self._scratch)
        if render and not self.poses_current:
            _refresh_native_pose(self.model_at(row, scratch=True), self._scratch)
        return self._scratch

    def _copy_native_row(self, row):
        return self.model_at(row), self.batch.get_data(row)

    def _put_integration_state(self, rows, state):
        self.batch.state[rows] = state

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

    def as_live(self):
        warnings.warn(
            "mujoco: accessing world.native switches to per-row MjData stepping until full reload. "
            "This can slow stepping and increase memory use. To keep Batch active, use "
            "world.native_snapshot(row), world.native_model(row) or world.native_batch. "
            "See https://unienvorg.github.io/unienv-sim/guides/performance/#keep-mujoco-batched",
            RuntimeWarning, stacklevel=3,
        )
        models, data, counts = self._legacy_models(), [], {}
        for row, model in enumerate(models):
            d = self.batch.get_data(row)
            mj.mj_setState(model, d, self.batch.state[row], _INTEGRATION)
            _refresh_native_pose(model, d)
            data.append(d)
            counts[id(model)] = counts.get(id(model), 0) + 1
        live = _LiveRows(self.model, self.rows, self.workers, models, tuple(data), counts)
        live.poses_current = self.poses_current
        self.close()
        return live

    def close(self):
        self._fields.clear()
        self.batch = self._scratch = self._model_scratch = None


class _LiveRows(_Rows):
    batch = None
    poses_current = True

    def __init__(self, model, rows, workers, models, data, counts):
        self.model, self.rows = model, rows
        self.models, self.data = models, data
        self._shared_models = {key: count for key, count in counts.items() if count > 1}
        # The GIL-bound compatibility path has a different dispatch sweet spot.
        self._legacy_workers = min(workers, 16, (rows + 15) // 16)
        self._const_scratch = self._pool = None

    def model_at(self, row, *, scratch=False):
        return self.models[row]

    def model_values(self, name, rows, *index):
        base = np.asarray(getattr(self.model, name)[index])
        if not len(rows):
            return np.empty((0, *base.shape), dtype=base.dtype)
        return np.stack([getattr(self.models[row], name)[index] for row in rows])

    def set_model_field(self, name, rows, index, values):
        if not len(rows):
            return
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
        if self._const_scratch is None:
            self._const_scratch = mj.MjData(self.model)
        for row in rows:
            mj.mj_setConst(self.models[row], self._const_scratch)

    def set_data_field(self, rows, name, index, values):
        if len(rows):
            shape = np.shape(getattr(self.data[0], name)[index])
            for row, value in zip(rows, np.broadcast_to(values, (len(rows), *shape))):
                getattr(self.data[row], name)[index] = value

    def field(self, row, name):
        return getattr(self.data[row], name)

    def sensor_field(self, name):
        """Read selected dense fields without switching out of native Batch mode."""
        return np.stack([getattr(data, name) for data in self.data])

    def set_controls(self, rows, controls, values):
        for row, values_row in zip(rows, values):
            self.data[row].ctrl[controls] = values_row

    def set_ramp_controls(self, active, addresses, values):
        if active is None:
            if self.rows == 1:
                self.data[0].ctrl[addresses] = values[0]
                return
            for data, row in zip(self.data, values):
                data.ctrl[addresses] = row
        else:
            for data, mask, row in zip(self.data, active, values):
                data.ctrl[addresses[mask]] = row[mask]

    def pack(self, rows, name):
        selected = self.data[rows] if isinstance(rows, slice) else (self.data[row] for row in rows)
        return np.stack([getattr(data, name) for data in selected])

    def forward(self, rows=None):
        for row in range(self.rows) if rows is None else rows:
            mj.mj_forward(self.models[row], self.data[row])
        if rows is None or len(rows) == self.rows:
            self.poses_current = True

    def integration_state(self, rows):
        result = np.empty((len(rows), mj.mj_stateSize(self.model, _INTEGRATION)))
        for row, dest in zip(rows, result):
            mj.mj_getState(self.models[row], self.data[row], dest, _INTEGRATION)
        return result

    def reset(self, rows):
        for row in rows:
            mj.mj_resetData(self.models[row], self.data[row])

    def step(self, substeps, *, contacts):
        self._advance(substeps, None, retain_solve=self.retain_solve)

    def step_clamped(self, substeps, clamp):
        self._advance(substeps, clamp)

    retain_solve = False

    def _advance(self, substeps, clamp, retain_solve=False):
        # Chunk work rather than submit N futures; mj_step releases the GIL.
        def advance(start, stop):
            for row in range(start, stop):
                model, data = self.models[row], self.data[row]
                if clamp is None:
                    mj.mj_step(model, data, substeps)
                    if not retain_solve:
                        mj.mj_kinematics(model, data)
                else:
                    clamp.apply_scalar(data.qvel)
                    for _ in range(substeps):
                        mj.mj_step(model, data)
                        clamp.apply_scalar(data.qvel)
        self.poses_current = clamp is None and not retain_solve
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
        data = self.data[row]
        if render:
            if not self.poses_current:
                data = copy(data)
            _refresh_native_pose(model, data)
        return data

    def _copy_native_row(self, row):
        return copy(self.models[row]), copy(self.data[row])

    def _put_integration_state(self, rows, state):
        for row, src in zip(rows, state):
            mj.mj_setState(self.models[row], self.data[row], src, _INTEGRATION)

    def as_live(self):
        return self

    def close(self):
        self.data = self._const_scratch = None
        self.models.clear()
        if self._pool is not None:
            self._pool.shutdown()
            self._pool = None
