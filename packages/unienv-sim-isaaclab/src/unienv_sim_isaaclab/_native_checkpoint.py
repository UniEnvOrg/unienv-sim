"""Isaac Lab 3 / Newton 1.6 public State, Control and Model checkpoint boundary."""
import json
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version

import torch
import warp as wp
from newton import JointType, ModelFlags
from unienv_sim.world.native_checkpoint import NativeCheckpoint, native_layout_signature

from ._newton_upstream import checkpoint_solver_arrays
from .components import _contact_sample

_STATE = ('joint_q', 'joint_qd', 'body_q', 'body_qd', 'body_f', 'body_qdd', 'body_parent_f')
_CONTROL = ('joint_f', 'joint_target_q', 'joint_target_qd', 'joint_act')
_PARAMETERS = (
    (ModelFlags.BODY_INERTIAL_PROPERTIES, ('body_mass', 'body_inv_mass', 'body_inertia', 'body_inv_inertia', 'body_com')),
    (ModelFlags.SHAPE_PROPERTIES, ('shape_material_mu',)),
    (ModelFlags.JOINT_DOF_PROPERTIES, ('joint_target_ke', 'joint_target_kd', 'joint_armature', 'joint_damping',
                                     'joint_friction', 'joint_effort_limit', 'joint_limit_lower', 'joint_limit_upper')),
)


class NewtonCheckpoint(NativeCheckpoint):
    """A replicated rigid restart with a checked MJWarp warm-start path."""

    def __init__(self, world, asset_digests):
        self.world = world
        self.manager = world.native.physics_manager
        self.model = self.manager.get_model()
        self.n = world.batch_size
        # The cloner copies one rigid prototype per world, with no dynamic
        # global objects. Check that before treating the model arrays as rows.
        if (self.model.world_count != self.n or self.model.particle_count
                or any(not self._replicated(getattr(self.model, k)) for k in ('body_world', 'joint_world', 'shape_world'))):
            raise ValueError('Newton checkpoint needs a replicated rigid model with no global objects')
        joint_types = self.model.joint_type.numpy()
        starts = self.model.joint_q_start.numpy()
        first = len(joint_types) // self.n
        free = [int(starts[i]) for i, kind in enumerate(joint_types[:first]) if kind == int(JointType.FREE)]
        self.free = world._ids_tensor([i + j for i in free for j in range(3)]).reshape(-1, 3)
        self.solver, capacities = checkpoint_solver_arrays(self.manager, self.n)
        if not self.solver:
            raise ValueError("Newton checkpoint needs the verified rigid MJWarp warm-start path")
        layout = self.layout()
        engines = {k: version(k) for k in ('isaaclab', 'newton', 'mujoco', 'mujoco-warp', 'warp-lang')}
        signature = {
            "engines": engines, "simulator": world.backend_name, "assets": asset_digests,
            "dt": world.world_timestep, "options": world.options, "capacities": capacities,
            "layout": native_layout_signature(layout),
            "bindings": [(k, b.fixed, asdict(b.index), [asdict(a) for a in b.ir.actuators])
                         for k, b in world._rigids.items()],
            "slots": world.slot_modes,
            "sensors": [(e.name, e.kind, e.data) for e in world.scene.native_elements if e.recordable],
        }
        digest = sha256(json.dumps(signature, sort_keys=True, separators=(',', ':')).encode()).digest()
        super().__init__(world, digest, engines, format_version=3, rung='approximated')

    def _replicated(self, array):
        owners = wp.to_torch(array) if array.size else torch.empty(0, device=self.world.device)
        return len(owners) % self.n == 0 and bool((owners.reshape(self.n, -1) == self.world._rows(None)[:, None]).all())

    def _fields_of(self, obj, fields):
        result = {}
        for field in fields:
            value = getattr(obj, field, None)
            if value is not None and value.size:
                tensor = wp.to_torch(value)
                result[field] = tensor.reshape(self.n, -1, *tensor.shape[1:])
        return result

    def layout(self):
        w, manager = self.world, self.manager
        current, following = manager.get_state_0(), manager.get_state_1()
        out = {'current': self._fields_of(current, _STATE),
               'next': self._fields_of(following, _STATE),
               'control': self._fields_of(manager.get_control(), _CONTROL),
               'model_parameters': {flag.name: self._fields_of(self.model, names) for flag, names in _PARAMETERS},
               'origin': w._origins,
               'controllers': w.native_controller_arrays(),
               'choices': w._choices,
               'unloaded': w._unloaded,
               'bindings': {},
               'solver': self.solver,
               'contacts': {k: saved for k, (_, saved) in w._checkpoint_contacts.items()},
               'solved_sensors': {k: saved for k, (_, saved) in w._checkpoint_imus.items()},
               'contact_valid': w._valid_contacts}
        for key, binding in w._rigids.items():
            data = out['bindings'][key] = {'pose': binding.pose, 'targets': binding.targets,
                                           'actuator_draws': {f'{i}:{field}': value
                                                              for (i, field), value in binding._actuator_draws.items()}}
            if binding.parked is not None:
                data['parked'], data['saved'] = binding.parked, binding.saved
        value = getattr(getattr(current, 'mujoco', None), 'qfrc_actuator', None)
        if value is not None and value.size:
            for name, source in (('current', current), ('next', following)):
                out[name].update(self._fields_of(source.mujoco, ('qfrc_actuator',)))
        return out

    def capture(self, rows):
        def copy(tree):
            return {k: copy(v) if isinstance(v, dict) else v.clone() if rows is self.world._all_rows else v[rows]
                    for k, v in tree.items()}
        layout = self.layout()
        # Contact data are public observations. Retain them by sensor group
        # rather than changing upstream's lazy sensor or collision buffers.
        layout.pop('contacts')
        layout.pop('solved_sensors')
        payload = copy(layout)
        payload['contacts'] = {k: _contact_sample(self.world, k, sensors, rows)
                               for k, (sensors, _) in self.world._checkpoint_contacts.items()}
        retained = self.world._checkpoint_contact_rows[rows, None, None]
        payload['solved_sensors'] = {k: torch.where(retained, saved[rows], read(rows))
                                     for k, (read, saved) in self.world._checkpoint_imus.items()}
        return self.pack(payload, len(rows))

    def restore(self, fields, rows, mask):
        w = self.world
        layout = self.layout()
        data = self.validate(fields, len(rows), layout, lambda v: torch.as_tensor(v, device=w.device))
        commit = w.stage_native_controller_write(data.pop('controllers'), mask)
        if not len(rows):
            return
        # Between clone indices, the raw Newton transforms are expressed in a
        # different translated frame. Translation in float32 is not bit exact.
        offset = w._origins[rows] - data.pop('origin')
        if bool(offset.any()):
            for block in ('current', 'next'):
                group = data[block]
                if 'body_q' in group:
                    group['body_q'] = group['body_q'].clone()
                    group['body_q'][..., :3] += offset[:, None, :]
                if 'joint_q' in group and self.free.numel():
                    group['joint_q'] = group['joint_q'].clone()
                    group['joint_q'][:, self.free] += offset[:, None, :]

        def write(target, source):
            for k, value in source.items():
                if isinstance(value, dict):
                    write(target[k], value)
                elif rows is w._all_rows:
                    target[k].copy_(value)
                else:
                    target[k].index_copy_(0, rows, value)

        # Publish the change and flush any pending solver/FK work before the
        # authoritative body transforms and control buffers are copied back.
        self.manager.invalidate_body_state(env_ids=wp.from_torch(rows.int()))
        self.manager.forward()
        write(layout, data)
        for binding in w._rigids.values():
            binding.update_targets(rows)  # the Lab actuator bridge owns pending target commands
        for flag, _ in _PARAMETERS:
            self.manager.add_model_change(flag)
        for native in w.native_assets.values():
            native.update(w.world_timestep)  # invalidate Isaac Lab's public asset read caches
        # manager.forward() clears warm starts before the authoritative device writes.
        # Keep restored contact observations until the first fresh solve.
        w._checkpoint_contact_rows[rows] = True
        w._cache = None
        if w._cameras:
            w._cameras.invalidate()
        commit()
