"""Policy order for named commands, independent of joint and backend indices."""
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from unienv_interface.space.space_utils.metadata_utils import action_metadata

from ..assets.actuators import ActuatorField, describe_actuators
from ..state import fields as f
from ..state.arrays import to_numpy
from ..state.layout import joint_slices
from ..world.actuator_binding import ActuatorAdmission, refuse_actuator


@dataclass(frozen=True)
class NamedActionBinding:
    kind: str
    fields: tuple[ActuatorField, ...]
    admission: tuple[ActuatorAdmission, ...]
    ordinary_action_columns: tuple[int, ...]
    ordinary_actuator_ids: tuple[int, ...]
    fixed_action_columns: tuple[int, ...]
    fixed_names: tuple[str, ...]
    hold_reference_columns: tuple[int, ...]
    normalized: bool
    low: Any
    high: Any
    space: Any

    def target(self, action, backend):
        action = self.space.clip(action)
        if self.normalized:
            weight = (action + 1) * .5
            action = (1 - weight) * self.low + weight * self.high
        return backend.clip(action, self.low, self.high)


def build_named(node, ir, names):
    if not hasattr(node.world, 'bind_actuator_actions'):
        refuse_actuator(node.world, node.entity, names[0], 'no compiled named actuator action implementation')
    authored = {row.name: row for row in describe_actuators(ir)}
    for name in names:
        if name not in authored:
            refuse_actuator(node.world, node.entity, name, 'no authored, supported drive of the requested name/kind')
        if authored[name].kind != node.kind:
            refuse_actuator(node.world, node.entity, name, f'{name!r} requires its own {authored[name].kind!r} action group')
    rows = node.world.bind_actuator_actions(node.entity, node.kind, names)
    if tuple(row.field.name for row in rows) != names:
        raise RuntimeError('Backend returned a different actuator selection or action order')
    ordinary = {a.name: (i, a) for i, a in enumerate(ir.actuators)}
    joints = joint_slices(ir)
    columns, ids, refs, fixed_columns, fixed_names = [], [], [], [], []
    fields, low, high = [], [], []
    for col, row in enumerate(rows):
        field = row.field
        declaration = authored[field.name]
        if any(getattr(field, key) != getattr(declaration, key)
               for key in ('kind', 'transmission', 'target', 'units', 'joints', 'tendon')):
            refuse_actuator(node.world, node.entity, field.name, 'selected native drive changes the canonical command coordinate')
        if field.transmission == 'fixed_sum' and (field.gear, field.native_control_range) != (
                declaration.gear, declaration.native_control_range):
            refuse_actuator(node.world, node.entity, field.name, 'selected native drive changes the authored fixed-sum gear or range')
        lo, hi = field.physical_range if field.physical_range is not None else (-np.inf, np.inf)
        # Float32 action endpoints must not round beyond authored bounds.
        with np.errstate(over="ignore"):
            bounds = np.asarray([lo, hi], dtype=np.float32)
        for i, limit in enumerate((lo, hi)):
            if np.isfinite(limit) and ((i == 0 and float(bounds[i]) < limit) or (i == 1 and float(bounds[i]) > limit)):
                bounds[i] = np.nextafter(bounds[i], np.float32(np.inf if i == 0 else -np.inf))
        a, b = map(float, bounds)
        lost_endpoint = any(np.isfinite(limit) and not np.isfinite(value)
                            for limit, value in zip((lo, hi), (a, b)))
        if a > b or lost_endpoint or (node.normalized and not np.isfinite(bounds).all()):
            raise ValueError(f'Cannot represent requested action range for {field.name!r}')
        low.append(a)
        high.append(b)
        fields.append(replace(field, policy_range=(-1., 1.) if node.normalized else (a, b)))
        if field.transmission == 'fixed_sum':
            fixed_columns.append(col)
            fixed_names.append(field.name)
        else:
            i, drive = ordinary[field.name]
            columns.append(col)
            ids.append(i)
            refs.append(joints[drive.joint][0])
    dtype = node.backend.float32
    lo, hi = node._array(low, dtype), node._array(high, dtype)
    space = node._box((len(names),), dtype=dtype, low=-1. if node.normalized else lo, high=1. if node.normalized else hi,
                      meta=action_metadata(control='actuator', mode='absolute', target=node.kind, names=names,
                                           normalized=node.normalized, units=tuple(f.units for f in fields),
                                           actuator_names=names, range=[low, high] if node.normalized else None))
    admissions = tuple(replace(row, field=field) for row,field in zip(rows, fields))
    return NamedActionBinding(node.kind, tuple(fields), admissions, tuple(columns), tuple(ids), tuple(fixed_columns),
                              tuple(fixed_names), tuple(refs), node.normalized, lo, hi, space)


def issue(node, binding, action):
    backend=node.backend
    if action is not None and not np.isfinite(to_numpy(action)).all():
        raise ValueError('Expected finite actuator actions')
    target = None if action is None else binding.target(action, backend)
    if target is not None and binding.fixed_names:
        node.world.set_fixed_sum_targets(node.entity, binding.fixed_names, target[:,list(binding.fixed_action_columns)])
    if binding.ordinary_actuator_ids:
        ids = list(binding.ordinary_action_columns)
        if target is None:
            if binding.kind == 'position':
                q = node.world.state()[node.entity][f.JOINT_POS][:,list(binding.hold_reference_columns)]
            else:
                q = backend.zeros((node.world.batch_size, len(ids)), dtype=binding.space.dtype, device=node.device)
            target = backend.clip(q, binding.low[ids], binding.high[ids])
        else:
            target = target[:,ids]
        node.world.set_actuator_targets(node.entity, binding.kind, target, binding.ordinary_actuator_ids)
