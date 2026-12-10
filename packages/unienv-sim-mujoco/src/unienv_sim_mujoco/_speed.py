"""Sparse boundary clamp for actual CPU-resident MuJoCo velocities."""
from math import isfinite

import numpy as np

from .model import mj
from ._validate import decision, refuse


# These process-global callbacks can be reached by added POS/VEL evaluation.
# Use public Python getters only; never temporarily replace a user's callback.
_FORWARD_CALLBACKS = {
    'mjcb_passive': mj.get_mjcb_passive,
    'mjcb_contactfilter': mj.get_mjcb_contactfilter,
    'mjcb_sensor': mj.get_mjcb_sensor,
    'mjcb_time': mj.get_mjcb_time,
}


def require_callback_free(request, action):
    if request is None:
        return
    if active := [name for name, getter in _FORWARD_CALLBACKS.items() if getter() is not None]:
        refuse(*request, f'{action} requires callback-free forward stages; registered {", ".join(active)}')


def first_request(requested):
    if requested:
        entity, caps = next(iter(requested.items()))
        joint, limit = next(iter(caps.items()))
        return entity, joint, limit
    return None


def require_plugin_free(model, request):
    # Check immediately after the native compile, before allocating runtime
    # simulation rows or forwarding them. Compilation itself may use plugins.
    if request is not None and model.nplugin:
        refuse(*request, 'capped models with native plugins are outside the verified callback-free scope')


def bind_velocity_clamp(world, model, requested):
    if not requested:
        return None
    request = first_request(requested)
    joint_eq = model.eq_type == mj.mjtEq.mjEQ_JOINT
    constrained = set(model.eq_obj1id[joint_eq]) | set(model.eq_obj2id[joint_eq])
    joint_wrap = model.wrap_type == mj.mjtWrap.mjWRAP_JOINT
    tendon_joints = set(model.wrap_objid[joint_wrap])
    # Spatial tendons and non-joint equalities can depend on a chain of
    # coordinates. Do not infer independence from the actuators or current pose.
    nonlocal_constraints = model.neq != np.count_nonzero(joint_eq) or np.any(~joint_wrap)
    columns, limits, decisions = [], [], []
    for part in world._parts.values():
        if not part.present or part.key not in requested:
            continue
        joints = {j.name: j for j in part.ir.movable_joints}
        bound = dict(zip(part.index.joint_names, part.index.native_joint_ids))
        for name, authored in requested[part.key].items():
            joint = joints.get(name)
            jid = bound.get(name, -1)
            if joint is None or jid < 0:
                refuse(part.key, name, authored, 'no native coordinate for the authored joint')
            expected = mj.mjtJoint.mjJNT_SLIDE if joint.type == 'prismatic' else mj.mjtJoint.mjJNT_HINGE
            dof = int(model.jnt_dofadr[jid])
            if model.jnt_type[jid] != expected or not 0 <= dof < model.nv or dof in columns:
                refuse(part.key, name, authored, 'requires a unique, matching native scalar DOF')
            if nonlocal_constraints or jid in constrained or jid in tendon_joints:
                refuse(part.key, name, authored, 'native equality or tendon prevents independent scalar clamping')
            limit = joint.limits.velocity
            if not isfinite(limit) or not 0 <= limit <= np.finfo(np.float32).max:
                refuse(part.key, name, authored, 'scaled speed is not representable')
            # The canonical observation is float32. Round inward so its
            # conversion cannot publish a value just outside the authored cap.
            rounded = np.float32(limit)
            if float(rounded) > limit:
                rounded = np.nextafter(rounded, np.float32(0))
            if authored > 0 and rounded == 0:
                refuse(part.key, name, authored, 'scaled speed underflows the published velocity type')
            columns.append(dof)
            limits.append(float(rounded))
            decisions.append(decision(part.key, name, limit))
    return VelocityClamp(columns, limits, decisions, request) if columns else None


class VelocityClamp:
    def __init__(self, columns, limits, decisions, request):
        self.decisions = tuple(decisions)
        self.request = request
        self.columns = np.asarray(columns, np.intp)
        self.upper = np.asarray(limits, dtype=np.float64)
        self.lower = -self.upper
        self.scalar_bounds = tuple(zip(self.columns.tolist(), self.lower.tolist(), self.upper.tolist()))

    def apply_scalar(self, qvel):
        for column, lo, hi in self.scalar_bounds:
            value = qvel[column]
            if not isfinite(value):
                raise FloatingPointError('mujoco: nonfinite qvel at a capped substep boundary')
            if value < lo:
                qvel[column] = lo
            elif value > hi:
                qvel[column] = hi

    def apply(self, qvel, *, report_changed=False):
        values = qvel[..., self.columns]
        if not np.isfinite(values).all():
            raise FloatingPointError('mujoco: nonfinite qvel at a capped substep boundary')
        changed = np.any((values < self.lower) | (values > self.upper), axis=-1) if report_changed else None
        np.clip(values, self.lower, self.upper, out=values)
        qvel[..., self.columns] = values
        return changed
