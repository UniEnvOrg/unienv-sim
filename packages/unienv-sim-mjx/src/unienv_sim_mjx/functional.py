"""Device-resident MJX state and pure operations on a single compiled topology."""
import gc
from copy import copy
from typing import NamedTuple

from ._jax import jax, jnp  # isort: skip
# isort: split
import mujoco
import numpy as np
from mujoco import mjtStage, mjx
from unienv_interface.backends.jax import JaxComputeBackend
from unienv_interface.world import FuncWorld
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import body_poses_from_joints, rotate
from unienv_sim.state.layout import quaternion_slices, resolve_actuator_ids
from unienv_sim_mujoco.contacts import check_warp_state, uses_pyramidal_newton

from ._upstream import derived_data
from .sensors import jax_contact_forces


class MjxState(NamedTuple):
    data: mjx.Data
    parameters: dict[str, jax.Array]
    contact_valid: jax.Array
    inactive: dict[str, dict[str, jax.Array]]


def select_rows(old, new, mask):
    return jnp.where(mask.reshape((len(mask),) + (1,) * (old.ndim - 1)), new, old)


def put_properties(state, writes, mask):
    """Apply a static sequence of model column edits in one dispatch."""
    params = dict(state.parameters)
    for name, index, value in writes:
        if name == "body_mass":
            a = params["body_mass"][(slice(None), *index)]
            ni = (slice(None), *index, slice(None))
            inertia = params["body_inertia"]
            scale = jnp.where(a > 0, value / jnp.where(a > 0, a, 1), 1.)
            params["body_inertia"] = inertia.at[ni].set(inertia[ni] * scale[..., None])
        name = "body_mass" if name == "mass_only" else name
        dest = (slice(None), *index)
        a = params[name]
        params[name] = a.at[dest].set(value if mask is None else select_rows(a[dest], value, mask))
    # Preserve every unselected inertia row when the mass path also scaled it.
    if mask is not None and "body_inertia" in params:
        params["body_inertia"] = select_rows(state.parameters["body_inertia"], params["body_inertia"], mask)
    d = state.data
    return state._replace(parameters=params, contact_valid=(jnp.zeros_like(state.contact_valid) if mask is None
                                                             else state.contact_valid & ~mask),
                          data=d.replace(qacc_warmstart=(jnp.zeros_like(d.qacc_warmstart) if mask is None else
                                         jnp.where(mask[:, None], 0., d.qacc_warmstart))))


def _unit(q):
    scale = jnp.max(jnp.abs(q), axis=-1, keepdims=True)
    q = q / jnp.where(scale > 0, scale, 1.)
    norm = jnp.linalg.norm(q, axis=-1, keepdims=True)
    return q / jnp.where(norm > 0, norm, 1.)


def check_observation_flag(flag, fail):
    """Eager typed errors; under JIT call the host only on the failure branch."""
    if isinstance(flag, jax.core.Tracer):
        def raise_error(_):
            jax.debug.callback(fail)
        jax.lax.cond(flag, raise_error, lambda _: None, operand=None)
    elif flag:
        fail()


class MjxFuncWorld(FuncWorld):
    """Pure physics for one built scene. Get it from ``world.func_world`` after build.

    Masks and values are full-batch in this API so shapes remain static under JIT.
    Scene sampling and changes of topology are host operations, outside this class.
    """

    backend = JaxComputeBackend

    def __init__(self, host, model, space, entities, aliases, choice, parameters, device, substeps, *,
                 batch_size, capacity=None, flexes=None, contact_sensors=(), debug_checks=False):
        self.model, self.state_space, self.device = model, space, device
        self.host_template = host
        self.entities, self.aliases, self.slot_choice = entities, aliases, choice
        self.flexes = flexes or {}
        self.batch_size = batch_size
        self.world_subtimestep = float(host.opt.timestep)
        self.world_timestep = self.world_subtimestep * substeps
        self.substeps = substeps
        self._mocap_bodies = np.flatnonzero(host.body_mocapid >= 0)
        self._mocap_ids = host.body_mocapid[self._mocap_bodies].copy()
        self._acts = tuple((p, k, np.array([(i, aid, scale) for i, (aid, scale) in enumerate(p.control)
                                           if p.ir.actuators[i].kind == k]).reshape(-1, 3))
                           for p in entities.values() if p.present for k in f.ACTUATOR_TARGET_FIELDS)
        self._body_dofs = np.flatnonzero(host.body_dofnum[host.body_weldid] > 0)
        self._simple_bodies = np.flatnonzero(host.body_simple == 2)
        self._simple_joints = np.flatnonzero(host.body_simple[host.jnt_bodyid] == 2)
        self._dof_groups = tuple((int(i), width) for i, jt in zip(host.jnt_dofadr, host.jnt_type)
                                 for width in ({0: (3, 3), 1: (3,)}.get(jt, ()),) if width)
        self._warp = model.impl == mjx.Impl.WARP
        self.debug_checks = self._warp and debug_checks
        self._pyramidal_newton = self.debug_checks and uses_pyramidal_newton(host)
        if self._warp:
            # vmap honors Warp's native batch-global contact buffers; ordinary
            # PyTree broadcasting would duplicate each buffer for every row.
            self._template = mjx.make_data(host, device=device, impl="warp", **capacity)
            data = jax.vmap(lambda _: self._template)(jnp.arange(self.batch_size))
            self._unconstrained_acc_sensors = False
        else:
            self._template = mjx.make_data(host, device=device, impl="jax")
            self._unconstrained_acc_sensors = (not derived_data(self._template, "efc_J").size
                and np.any(host.sensor_needstage == mjtStage.mjSTAGE_ACC))
            data = jax.tree.map(lambda a: jnp.broadcast_to(a, (self.batch_size, *a.shape)), self._template)
        inactive = {name: {k: jax.device_put(jnp.zeros(leaf.shape, leaf.dtype), device)
                           for k in space[name].keys() for leaf in (space[name][k],) if k not in (f.BODY_POSE, f.ACTIVE)}
                    for name, p in entities.items() if not p.present}
        self._initial = MjxState(data, parameters, jax.device_put(np.zeros(self.batch_size, bool), device), inactive)
        # Compile per topology, not per call. When traced inside a larger policy these
        # calls are still JAX primitives and can be optimized with the enclosing scan.
        self._advance = jax.jit(self._advance)
        self._advance_ticks = jax.jit(self._advance_ticks, static_argnames=("ticks",))
        self._scheduled_tick = jax.jit(self._scheduled_tick, static_argnames=("controls",))
        self._command_tick = jax.jit(self._command_tick, static_argnames=("controls", "fields"))
        self._write = jax.jit(self._write)
        self._read = jax.jit(self._read, static_argnames=("keys",))
        if self.debug_checks:
            self._read_checked_state = jax.jit(self._read_checked_state, static_argnames=("keys",))
        if self._warp:
            self._contact_sensor_addresses = np.full(model.nbody, -1, dtype=int)
            for body, address in contact_sensors:
                self._contact_sensor_addresses[body] = address
        else:
            self._contacts = jax.jit(jax.vmap(self._net_contact))
        self._update_constants = (jax.jit(self._host_constants) if self._warp else
                                  jax.jit(self._jax_constants))
        self._reset = jax.jit(self._reset)
        self._set_targets = jax.jit(self._set_targets, static_argnames=("entity", "kind", "actuator_ids"))
        self._warp_capture_pending = self._warp

    def _prepare_warp_capture(self):
        if self._warp_capture_pending:
            # Run at the first Python step invocation (possibly while tracing
            # an outer JIT) but never inside a compiled rollout. Pending XLA
            # module destruction is not legal during Warp's first CUDA capture.
            jax.effects_barrier()
            gc.collect()
            jax.effects_barrier()
            self._warp_capture_pending = False

    def asset_ir(self, name):
        return self.entities[self.aliases.get(name, name)].ir

    def _mask(self, mask):
        if mask is None:
            return None
        mask = jnp.asarray(mask)
        if mask.shape != (self.batch_size,) or mask.dtype != jnp.bool_:
            raise ValueError(f"mjx: expected boolean mask of shape ({self.batch_size},), got {mask.shape} {mask.dtype}")
        return mask

    def initial(self, *, seed=None):
        return self._initial

    def step(self, state):
        self._prepare_warp_capture()
        return self._advance(state), self.world_timestep

    def step_with_targets(self, state, controls, targets, *, mask=None, fields=()):
        """Apply full-batch targets, step every row, and read named fields in one dispatch.

        ``controls`` is a static tuple of ``(entity, kind, actuator_ids)``;
        ``targets`` supplies a matching tuple of physical command arrays. The
        optional full-batch mask selects target writes, not solver steps.
        ``fields`` is a static tuple of (entity, canonical field) pairs.
        """
        if len(controls) != len(targets):
            raise ValueError("mjx: expected one value array per control")
        normalized, arrays = [], []
        for (entity, kind, ids), values in zip(controls, targets):
            if kind not in f.ACTUATOR_TARGET_FIELDS:
                raise ValueError(f"mjx: unknown actuator kind {kind!r}")
            _, ids = self.actuator_indices(entity, kind, ids)
            values = jnp.asarray(values, dtype=state.data.ctrl.dtype)
            if values.shape != (self.batch_size, len(ids)):
                raise ValueError(f"mjx: expected full-batch targets of shape {(self.batch_size, len(ids))}")
            normalized.append((entity, kind, tuple(ids)))
            arrays.append(values)
        self._prepare_warp_capture()
        updated, observation = self._command_tick(state, tuple(normalized), tuple(arrays), self._mask(mask), fields)
        return updated, self.world_timestep, observation

    def _command_tick(self, state, controls, targets, mask, fields):
        for (entity, kind, ids), values in zip(controls, targets):
            if ids:
                state = self._set_targets(state, entity, kind, values, ids, mask)
        state = self._advance(state)
        return state, self._read(state, fields)

    def _scheduled_tick(self, state, controls, commands, tick, ticks):
        # Keep the counter, limits and switches dynamic. Only the actuator
        # selection participates in the JIT key, just as in _command_tick.
        for (entity, kind, ids), (values, k) in zip(controls, commands):
            state = self._set_targets(state, entity, kind, values, ids, None, tick >= k)
        state = self._advance(state)
        tick = tick + 1
        # A boundary command belongs to the next solve, but is observable
        # immediately after the last solve of this interval.
        for (entity, kind, ids), (values, k) in zip(controls, commands):
            state = self._set_targets(state, entity, kind, values, ids, None, (tick == ticks) & (k == ticks))
        return state, tick

    def _advance_ticks(self, state, ticks):
        # Preserve the single-tick rounding boundary (notably on CPU XLA).
        return jax.lax.fori_loop(0, ticks, lambda _, s: jax.lax.optimization_barrier(self._advance(s)), state)

    def _advance(self, state):
        def advance(params, data):
            model = self._row_model(data, params)
            if not self._unconstrained_acc_sensors:
                return mjx.step(model, data)
            # MJX 4.0.1's unconstrained forward path returns before sensor_acc.
            # Populate velocity/force-stage observations at the solved pose,
            # just as its constrained path does, before updating coordinates.
            data = mjx.sensor_acc(model, mjx.forward(model, data))
            integrator = model.opt.integrator
            if integrator == mjx.IntegratorType.EULER:
                return mjx.euler(model, data)
            if integrator == mjx.IntegratorType.RK4:
                return mjx.rungekutta4(model, data)
            if integrator == mjx.IntegratorType.IMPLICITFAST:
                return mjx.implicit(model, data)
            raise NotImplementedError(f"mjx: integrator {integrator} not implemented")

        def tick(_, data):
            return jax.vmap(advance)(state.parameters, data)
        data = jax.lax.fori_loop(0, self.substeps, tick, state.data)
        return state._replace(data=data, contact_valid=jnp.ones_like(state.contact_valid))

    def _reset(self, state, template, mask):
        if self._warp:
            data = jax.vmap(lambda a, b, done: a.where(done, b))(state.data, template.data, mask)
            params, valid, inactive = jax.tree.map(lambda a, b: select_rows(a, b, mask), state[1:], template[1:])
            return MjxState(data, params, valid, inactive)
        return jax.tree.map(lambda a, b: select_rows(a, b, mask), state, template)

    def reset(self, state, *, seed=None, mask=None, template=None):
        # A normal reset retains runtime model properties. When supplying a
        # resampled template (e.g. from a reset curriculum), use its model leaves.
        if template is None:
            template = self._initial._replace(parameters=state.parameters)
        return template if mask is None else self._reset(state, template, self._mask(mask))

    def reload(self, state, *, seed=None, mask=None, template=None):
        template = self._initial if template is None else template
        return template if mask is None or state is None else self._reset(state, template, self._mask(mask))

    def state(self, state, *, fields=None):
        """Read all canonical fields, or a static tuple of (entity, field) pairs."""
        keys = tuple((name, k) for name in self.state_space.keys() for k in self.state_space[name].keys()) if fields is None else fields
        if not self.debug_checks:
            return self._read(state, keys)
        values, nonfinite = self._read_checked_state(state, keys)
        check_observation_flag(nonfinite, self._nonfinite_error)
        return values

    def _nonfinite_error(self):
        check_warp_state(False, "mjx-warp", pyramidal_newton=self._pyramidal_newton)

    def _read_checked_state(self, state, keys):
        d = state.data
        return self._read(state, keys), ~(jnp.isfinite(d.qpos).all() & jnp.isfinite(d.qvel).all())

    def _read(self, state, keys):
        d = state.data
        poses = None
        if any(k == f.BODY_POSE and self.entities[self.aliases.get(n, n)].present for n, k in keys):
            x, q = jax.vmap(lambda row: self._kinematics(row))(d)
            poses = jnp.concatenate((x, q), axis=-1)
        out = {}
        for name, k in keys:
            if name in self.flexes:
                flex = self.flexes[name]
                value = d.qpos[:, flex.q] + flex.origin if k == f.VERTEX_POS else d.qvel[:, flex.v]
                out.setdefault(name, {})[k] = value
                continue
            entity = self.aliases.get(name, name)
            p = self.entities[entity]
            if k == f.SLOT_CHOICE:
                value = jnp.full((self.batch_size,), self.slot_choice[name], jnp.int32)
            elif k == f.ACTIVE:
                value = jnp.full((self.batch_size,), p.present, bool)
            elif k == f.BODY_POSE:
                bids = np.asarray(p.index.native_body_ids)
                if not p.present or np.any(bids < 0):
                    qpos = self._read_field(state, entity, p, f.JOINT_POS) if p.ir.movable_joints else None
                    value = body_poses_from_joints(p.ir, self._read_field(state, entity, p, f.ROOT_POSE), qpos,
                                                  backend=self.backend, device=self.device)
                    if p.present:
                        value = jnp.where((bids >= 0)[None, :, None], poses[:, np.maximum(bids, 0)], value)
                else:
                    value = poses[:, bids]
            else:
                value = self._read_field(state, entity, p, k)
            out.setdefault(name, {})[k] = value
        return out

    def audit_constraint_rows(self, state):
        from ._upstream import audit_position_constraints

        return audit_position_constraints(self._row_model, state)

    def _row_model(self, data, params=None):
        if params is not None and "geom_surfacevel" in params:
            from ._upstream import with_surface_field

            return with_surface_field(self.model, params)
        model = self.model if params is None else self.model.replace(**params)
        if len(self._mocap_bodies) and not self._warp:
            # MJX 4.0.1 patches mocap poses after traversing the tree. Seed
            # world-child mocap transforms before that traversal as well, so
            # all descendants (including colliders and joint axes) follow.
            bids, mids = self._mocap_bodies, self._mocap_ids
            model = model.replace(body_pos=model.body_pos.at[bids].set(data.mocap_pos[mids]),
                                  body_quat=model.body_quat.at[bids].set(data.mocap_quat[mids]))
        return model

    def _kinematics(self, data):
        data = mjx.kinematics(self._row_model(data), data)
        return data.xpos, data.xquat

    def _root(self, d, p):
        if p.fixed:
            return jnp.concatenate((d.mocap_pos[:, p.mocap], d.mocap_quat[:, p.mocap]), axis=-1)
        return d.qpos[:, p.qroot:p.qroot + 7]

    def _read_field(self, state, name, p, k):
        if not p.present:
            return state.inactive[name][k]
        d = state.data
        if k == f.ROOT_POSE:
            return self._root(d, p)
        if k == f.ROOT_TWIST:
            if p.fixed:
                return jnp.zeros((self.batch_size, 6), dtype=d.qvel.dtype)
            v = d.qvel[:, p.vroot:p.vroot + 6]
            return jnp.concatenate((v[:, :3], rotate(self._root(d, p)[:, 3:], v[:, 3:], jnp)), axis=-1)
        if k == f.JOINT_POS:
            return d.qpos[:, p.q]
        if k == f.JOINT_VEL:
            return d.qvel[:, p.v]
        targets = jnp.zeros((self.batch_size, len(p.control)), dtype=d.ctrl.dtype)
        for part, kind, mapping in self._acts:
            if part is p and f.ACTUATOR_TARGET_FIELDS[kind] == k and len(mapping):
                i, aid = mapping[:, :2].astype(np.int32).T
                targets = targets.at[:, i].set(d.ctrl[:, aid] / mapping[:, 2])
        return targets

    def write_state(self, state, fields, mask=None):
        """Pure canonical write. Inputs must be finite and valid for the state space.

        Structural fields (choice, active) and derived body poses are read-only.
        Fixed-root twists must be zero. Use the stateful facade for checked I/O.
        """
        if self.aliases:
            fields = dict(fields)
            for name, entity in self.aliases.items():
                if name in fields:
                    fields[entity] = {**fields.get(entity, {}), **fields.pop(name)}
        return self._write(state, fields, self._mask(mask))

    def _write(self, state, fields, mask):
        d = state.data
        inactive = dict(state.inactive)
        dirty = False

        def put(a, idx, value):
            if mask is not None:
                value = select_rows(a[:, idx], value, mask)
            return a.at[:, idx].set(value)

        for name, patch in fields.items():
            if name in self.flexes:
                flex = self.flexes[name]
                if f.VERTEX_POS in patch:
                    d = d.replace(qpos=put(d.qpos, flex.q, patch[f.VERTEX_POS] - flex.origin))
                if f.VERTEX_VEL in patch:
                    d = d.replace(qvel=put(d.qvel, flex.v, patch[f.VERTEX_VEL]))
                dirty |= bool(patch)
                continue
            entity = self.aliases.get(name, name)
            p = self.entities[entity]
            changes = {k: v for k, v in patch.items() if k not in (f.BODY_POSE, f.SLOT_CHOICE, f.ACTIVE)}
            if not p.present:
                if f.ROOT_POSE in changes:
                    q = changes[f.ROOT_POSE]
                    changes[f.ROOT_POSE] = q.at[:, 3:].set(_unit(q[:, 3:]))
                inactive[entity] = dict(inactive[entity])
                for k, v in changes.items():
                    inactive[entity][k] = v if mask is None else select_rows(inactive[entity][k], v, mask)
                continue
            dirty |= bool(changes)
            if f.ROOT_POSE in changes:
                pose = changes[f.ROOT_POSE]
                quat = _unit(pose[:, 3:])
                if p.fixed:
                    d = d.replace(mocap_pos=put(d.mocap_pos, p.mocap, pose[:, :3]),
                                  mocap_quat=put(d.mocap_quat, p.mocap, quat))
                else:
                    # Retain the canonical *world* twist across orientation-only writes.
                    world_w = rotate(self._root(d, p)[:, 3:], d.qvel[:, p.vroot+3:p.vroot+6], jnp)
                    local_w = rotate(quat * jnp.array([1, -1, -1, -1]), world_w, jnp)
                    d = d.replace(qpos=put(d.qpos, slice(p.qroot, p.qroot+7), jnp.concatenate((pose[:, :3], quat), -1)),
                                  qvel=put(d.qvel, slice(p.vroot+3, p.vroot+6), local_w))
            if f.ROOT_TWIST in changes and not p.fixed:
                twist = changes[f.ROOT_TWIST]
                local = rotate(self._root(d, p)[:, 3:] * jnp.array([1, -1, -1, -1]), twist[:, 3:], jnp)
                d = d.replace(qvel=put(d.qvel, slice(p.vroot, p.vroot+6), jnp.concatenate((twist[:, :3], local), -1)))
            if f.JOINT_POS in changes:
                q = changes[f.JOINT_POS]
                for coords in quaternion_slices(p.ir):
                    q = q.at[:, coords].set(_unit(q[:, coords]))
                d = d.replace(qpos=put(d.qpos, p.q, q))
            if f.JOINT_VEL in changes:
                d = d.replace(qvel=put(d.qvel, p.v, changes[f.JOINT_VEL]))
            for part, kind, mapping in self._acts:
                key = f.ACTUATOR_TARGET_FIELDS[kind]
                if part is p and key in changes and len(mapping):
                    i, aid = mapping[:, :2].astype(np.int32).T
                    d = d.replace(ctrl=put(d.ctrl, aid, changes[key][:, i] * mapping[:, 2]))
        if dirty:
            d = d.replace(qacc_warmstart=put(d.qacc_warmstart, slice(None), jnp.zeros_like(d.qacc_warmstart)))
        valid = state.contact_valid
        if dirty:
            valid = jnp.zeros_like(valid) if mask is None else valid & ~mask
        return MjxState(d, state.parameters, valid, inactive)

    def actuator_indices(self, entity, kind, actuator_ids):
        p = self.entities[self.aliases.get(entity, entity)]
        ids = resolve_actuator_ids(p.ir, entity, kind, actuator_ids, "mjx")
        return p, np.asarray(ids, dtype=np.int32)

    def set_actuator_targets(self, state, entity, kind, values, actuator_ids=None, mask=None):
        if kind not in f.ACTUATOR_TARGET_FIELDS:
            raise ValueError(f"mjx: unknown actuator kind {kind!r}")
        _, ids = self.actuator_indices(entity, kind, actuator_ids)
        values = jnp.asarray(values, dtype=state.data.ctrl.dtype)
        if values.shape != (self.batch_size, len(ids)):
            raise ValueError(f"mjx: expected actuator targets of shape {(self.batch_size, len(ids))}")
        mask = self._mask(mask)
        return self._set_targets(state, entity, kind, values, tuple(ids), mask) if len(ids) else state

    def _set_targets(self, state, entity, kind, values, actuator_ids, mask, columns=None):
        p, ids = self.actuator_indices(entity, kind, actuator_ids)
        if not p.present:
            targets = state.inactive[p.entity][f.ACTUATOR_TARGET_FIELDS[kind]]
            if columns is not None:
                values = jnp.where(columns, values, targets[:, ids])
            return self.write_state(state, {entity: {f.ACTUATOR_TARGET_FIELDS[kind]: targets.at[:, ids].set(values)}}, mask)
        aid, scale = np.asarray([p.control[i] for i in ids]).T
        aid = aid.astype(np.int32)
        ctrl = state.data.ctrl
        values = values * scale
        if columns is not None:
            values = jnp.where(columns, values, ctrl[:, aid])
        if mask is not None:
            values = select_rows(ctrl[:, aid], values, mask)
        return state._replace(data=state.data.replace(ctrl=ctrl.at[:, aid].set(values)))

    def _net_contact(self, d, partner_geoms=None):
        contacts = derived_data(d, "contact")  # JAX DataImpl, not the Warp representation
        result = jnp.zeros((self.model.nbody, 3), dtype=d.qpos.dtype)
        for ids, world in jax_contact_forces(self.model, d, contacts):
            geoms = contacts.geom[ids]
            b1, b2 = jnp.asarray(self.model.geom_bodyid)[geoms].T
            if partner_geoms is None:
                result = result.at[b1].add(-world).at[b2].add(world)
            else:
                xp = self.backend
                hit1, hit2 = partner_geoms[geoms].T
                result = result.at[b1].add(xp.where(hit2[:, None], -world, 0.))
                result = result.at[b2].add(xp.where(hit1[:, None], world, 0.))
        return result

    def contact_reader(self, ids):
        """Gather native world-frame force and mark rows without a solved observation."""
        addresses = self._contact_sensor_addresses[np.maximum(ids, 0)]
        active = (ids >= 0) & (addresses >= 0)
        columns = np.maximum(addresses, 0)

        @jax.jit
        def read(data, valid, rows):
            valid = valid[rows]
            if active.any():
                force = data.sensordata[rows[:, None, None], columns[None, :, None] + np.arange(3)]
                force = jnp.where(active[None, :, None], force, 0.)
            else:
                force = jnp.zeros((len(rows), len(ids), 3), dtype=data.qpos.dtype)
            return jnp.where(valid[:, None, None] & (ids >= 0)[None, :, None], force, jnp.nan)

        return read

    def _host_constants(self, params, mask):
        # Use one host model and data per batch callback. Only selected rows
        # need mj_setConst; unselected constants are returned unchanged.
        inputs = ("body_mass", "body_inertia", "body_ipos", "body_iquat", "dof_armature")
        outputs = ("body_subtreemass", "body_invweight0", "dof_invweight0", "tendon_invweight0")
        values = tuple(params[k] if k in params else jnp.broadcast_to(getattr(self.model, k),
                       (self.batch_size, *getattr(self.model, k).shape)) for k in inputs)
        previous = tuple(params[k] for k in outputs)
        shapes = tuple(jax.ShapeDtypeStruct(a.shape, a.dtype) for a in previous)
        selected = jnp.ones(self.batch_size, dtype=bool) if mask is None else mask

        def compute(rows, *arrays):
            result = tuple(np.array(a, copy=True) for a in arrays[len(inputs):])
            rows = np.flatnonzero(rows)
            if rows.size:
                model = copy(self.host_template)
                data = mujoco.MjData(model)
                source = tuple((getattr(model, k), value) for k, value in zip(inputs, arrays))
                dest = tuple((value, getattr(model, k)) for k, value in zip(outputs, result))
                for row in rows:
                    for field, value in source:
                        field[:] = value[row]
                    mujoco.mj_setConst(model, data)
                    for value, field in dest:
                        value[row] = field
            return result

        weights = jax.pure_callback(compute, shapes, selected, *values, *previous, vmap_method="sequential")
        return {**params, **dict(zip(outputs, weights))}

    def _jax_constants(self, params, mask):
        updated = jax.vmap(self._constants)(params)
        return updated if mask is None else jax.tree.map(lambda a, b: select_rows(a, b, mask), params, updated)

    def _constants(self, params):
        """Reference inverse weights after inertia changes, as in MuJoCo's mj_setConst."""
        m = self.model.replace(**params)
        mass = m.body_mass
        subtree = mass
        for i in range(m.nbody - 1, 0, -1):
            subtree = subtree.at[m.body_parentid[i]].add(subtree[i])
        params = {**params, "body_subtreemass": subtree}
        if not m.nv:
            return params
        initial = self._template.replace(qpos=m.qpos0)
        d = mjx.com_pos(m, mjx.kinematics(m, initial))
        if m.ntendon:
            d = mjx.tendon(m, d)
        d = mjx.crb(m, d)
        mat = mjx.full_m(m, d)
        inv = jnp.linalg.inv(mat)
        dof = jnp.diag(inv)
        for start, groups in self._dof_groups:
            for n in groups:
                dof = dof.at[start:start+n].set(dof[start:start+n].mean())
                start += n
        ids = self._body_dofs
        jacp, jacr = jax.vmap(lambda pt, i: mjx.jac(m, d, pt, i))(d.xipos[ids], ids)
        def mean_weight(jac):
            return jnp.einsum("bik,ij,bjk->b", jac, inv, jac) / 3
        weights = jnp.stack((mean_weight(jacp), mean_weight(jacr)), axis=-1)
        body = jnp.zeros_like(m.body_invweight0).at[ids].set(weights)
        simple_bodies = self._simple_bodies
        body = body.at[simple_bodies, 0].set(1 / mass[simple_bodies]).at[simple_bodies, 1].set(0.)
        joints = self._simple_joints
        dof = dof.at[m.jnt_dofadr[joints]].set(1 / mass[m.jnt_bodyid[joints]])
        params.update(body_invweight0=body, dof_invweight0=dof)
        if m.ntendon:
            jac = derived_data(d, "ten_J")
            params["tendon_invweight0"] = jnp.einsum("bi,ij,bj->b", jac, inv, jac)
        return params
