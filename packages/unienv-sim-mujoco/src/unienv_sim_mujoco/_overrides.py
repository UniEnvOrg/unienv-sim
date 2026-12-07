"""Resolve sampled overrides to MuJoCo array writes, shared with MJWarp."""
import re

import numpy as np

from unienv_sim.assets.runtime_overrides import checked_draw, inertia_tensor
from unienv_sim.state.layout import joint_slices

from .components import _assert_geom_property
from .model import mj

# Batched only when a scene actually has these overrides (MJWarp need not
# replicate whole actuator/DOF tables for scenes that never use them).
_NATIVE = {
    "mass": {"body_mass", "body_inertia"}, "com": {"body_ipos"}, "inertia": {"body_inertia", "body_iquat"},
    "friction": {"geom_friction"}, "restitution": {"geom_solref"},
    "joint.friction": {"dof_frictionloss"}, "damping": {"dof_damping"}, "armature": {"dof_armature"},
    "kp": {"actuator_gainprm", "actuator_biasprm"}, "kd": {"actuator_gainprm", "actuator_biasprm"},
    "effort_limit": {"actuator_forcerange"}, "ctrl_range": {"actuator_ctrlrange"},
}
_CONSTANTS = {"body_mass", "body_ipos", "body_inertia", "body_iquat", "dof_armature"}


def bind_native_overrides(world, model):
    """Enable static clamp flags before copying/capturing the native model."""
    fields = set()
    bound = {}
    for part in world._parts.values():
        if not part.present:
            continue
        plan = world._override_plans.get(part.key, ())
        if not plan:
            continue
        # At this point MJWarp has only compiled the CPU template.
        part.bind(model)
        local = bound[part.key] = {}
        for binding in plan:
            scope, target, field = binding.scope, binding.target, binding.field
            if field == "default_position":
                continue  # canonical initial-state writer handles this path
            fields.update(_NATIVE["joint.friction" if scope == "joint" and field == "friction" else field])
            if scope == "link":
                bid = part.index.native_body_ids[part.index.body_names.index(target)]
                if bid <= 0 or model.body_mass[bid] <= 0:
                    raise ValueError(f"Sampled link.{field} on {part.key!r}/{target} requires a native inertial body")
                local[binding] = bid
            elif scope == "geom":
                link, geom = target.rsplit("/", 1)
                bid = part.index.native_body_ids[part.index.body_names.index(link)]
                gids = _assert_geom_property(model, model, bid, field)
                def matches(native):
                    return (native == part.prefix + geom or
                            re.fullmatch(re.escape(part.prefix) + r"collision_\d+_" + re.escape(geom), native))
                hits = [g for g in gids if matches(mj.mj_id2name(model, mj.mjtObj.mjOBJ_GEOM, int(g)) or "")]
                if len(hits) != 1:
                    raise ValueError(f"Sampled geom.{field} on {part.key!r}/{target} has no unique native collider")
                local[binding] = hits[0]
            elif scope == "joint":
                _, _, start, width = joint_slices(part.ir)[target]
                local[binding] = tuple(part.v[start:start + width])
            else:
                local[binding] = drives = [(i, part.control[i][0]) for i, a in enumerate(part.ir.actuators) if a.joint == target]
                for _, aid in drives:
                    if field == "effort_limit":
                        model.actuator_forcelimited[aid] = True
                    elif field == "ctrl_range":
                        model.actuator_ctrllimited[aid] = True
                    else:
                        model.actuator_biastype[aid] = mj.mjtBias.mjBIAS_AFFINE
    world._native_overrides = bound
    return fields


def native_writes(world, model, sample):
    """Return validated, row-packed updates. Indices exclude the leading environment axis."""
    writes = []
    for key, bound in world._native_overrides.items():
        part = world._parts[key]
        for binding, value in world.sampled_overrides(sample, key):
            if binding not in bound:
                continue
            scope, field = binding.scope, binding.field
            value = checked_draw(binding, value, key)
            index = bound[binding]
            if scope == "link":
                if field == "inertia":
                    moments, vectors = np.linalg.eigh(inertia_tensor(value))
                    vectors[:, :, -1] *= np.linalg.det(vectors)[:, None]
                    quat = np.empty((len(value), 4))
                    for row, matrix in enumerate(vectors):
                        mj.mju_mat2Quat(quat[row], matrix.ravel())
                    writes.extend((("body_iquat", (index,), quat), ("body_inertia", (index,), moments)))
                else:
                    writes.append(("body_mass" if field == "mass" else "body_ipos", (index,), value))
            elif scope == "geom":
                if field == "restitution":
                    log = -np.log(np.maximum(value, np.finfo(float).tiny))
                    ratio = np.where(value == 0, 1., log / np.hypot(np.pi, log))
                    writes.append(("geom_solref", (index, 1), ratio))
                else:
                    writes.append(("geom_friction", (index, 0), value))
            elif scope == "joint":
                name = {"damping": "dof_damping", "armature": "dof_armature", "friction": "dof_frictionloss"}[field]
                writes.extend((name, (dof,), value) for dof in index)
            else:
                for i, aid in index:
                    a = part.ir.actuators[i]
                    gear = model.actuator_gear[aid, 0]
                    if field == "effort_limit":
                        bound = value / abs(gear)
                        writes.append(("actuator_forcerange", (aid,), np.column_stack((-bound, bound))))
                    elif field == "ctrl_range":
                        writes.append(("actuator_ctrlrange", (aid,), value))
                    else:
                        gain = value / gear**2
                        chan = 1 if field == "kp" else 2
                        writes.append(("actuator_biasprm", (aid, chan), -gain))
                        if (a.kind, field) in {("position", "kp"), ("velocity", "kd")}:
                            # Keep the build-time physical-command-to-control scale unchanged.
                            writes.append(("actuator_gainprm", (aid, 0), gain * gear / part.control[i][1]))
    return sorted(writes, key=lambda write: write[0] != "body_mass")


def apply_native_overrides(world, sample):
    writes = native_writes(world, world._model, sample)
    if not writes:
        return
    constants = any(name in _CONSTANTS for name, _, _ in writes)
    for i, row in enumerate(sample.env_ids):
        model = world._private_model(row)
        for name, index, values in writes:
            array = getattr(model, name)
            if name == "body_mass":
                model.body_inertia[index] *= values[i] / array[index]
            array[index] = values[i]
        if constants:
            mj.mj_setConst(model, mj.MjData(model))
    world._sim.rebind_models()
    world._contact_valid[sample.env_ids] = False
