"""Resolve sampled overrides to MuJoCo array writes, shared with MJWarp."""

import numpy as np
from unienv_sim.assets.runtime_overrides import checked_draw, inertia_tensor
from unienv_sim.state.layout import joint_slices

from unienv_sim.assets.exporters.mjcf import (DIRECT_RESTITUTION_IMPEDANCE, DIRECT_RESTITUTION_STIFFNESS,
                                              direct_restitution_damping)

from .contacts import body_contact_geoms, direct_restitution_mask, restitution_to_ratio
from .model import mj
from .segmentation import canonical_geom_name

# Batched only when a scene actually has these overrides (MJWarp need not
# replicate whole actuator/DOF tables for scenes that never use them).
_NATIVE = {
    "mass": {"body_mass", "body_inertia"}, "com": {"body_ipos"}, "inertia": {"body_inertia", "body_iquat"},
    "friction": {"geom_friction"}, "restitution": {"geom_solref", "geom_solimp"},
    "joint.friction": {"dof_frictionloss"}, "damping": {"dof_damping"}, "armature": {"dof_armature"},
    "kp": {"actuator_gainprm", "actuator_biasprm"}, "kd": {"actuator_gainprm", "actuator_biasprm"},
    "effort_limit": {"actuator_forcerange"}, "ctrl_range": {"actuator_ctrlrange"},
}
CONSTANT_FIELDS = {"body_mass", "body_ipos", "body_inertia", "body_iquat", "dof_armature"}


def prepare_native_drives(world):
    """Give a servo with no nominal gain a valid command conversion at build."""
    for key, part in world._parts.items():
        for binding in world.physics_plan.override_bindings.get(key, ()):
            if not part.present or binding.scope != "actuator":
                continue
            for actuator in part.ir.actuators:
                if actuator.joint != binding.target:
                    continue
                drive = world._spec.actuator(part.prefix + actuator.name)
                if drive is not None and drive.trntype == mj.mjtTrn.mjTRN_TENDON:
                    raise ValueError(f"mujoco: native tendon drive {part.key}/{actuator.name} does not support "
                                     "sampled actuator overrides; use a converted scalar drive")
                if (drive is not None and drive.gainprm[0] == 0 and (actuator.kind, binding.field) in {
                    ("position", "kp"), ("velocity", "kd")
                }):
                    drive.gainprm[0] = actuator.control_scale
                    drive.biasprm[1 if actuator.kind == "position" else 2] = -1.


def bind_native_overrides(world, model):
    """Enable static clamp flags before copying/capturing the native model."""
    fields = set()
    bound = {}
    for part in world._parts.values():
        if not part.present:
            continue
        plan = world.physics_plan.override_bindings.get(part.key, ())
        if not plan:
            continue
        # At this point MJWarp has only compiled the CPU template.
        part.bind(model)
        local = bound[part.key] = {}
        for binding in plan:
            scope, target, field = binding.scope, binding.target, binding.field
            if field == "default_position":
                continue  # canonical initial-state writer handles this path
            native = _NATIVE["joint.friction" if scope == "joint" and field == "friction" else field]
            fields.update(native - {"geom_solimp"} if world.family_name == "mjx" else native)
            if scope == "link":
                bid = part.index.native_body_ids[part.index.body_names.index(target)]
                if bid <= 0 or model.body_mass[bid] <= 0:
                    raise ValueError(f"{world.family_name}: sampled link.{field} on {part.key!r}/{target} requires a native inertial body")
                local[binding] = bid
            elif scope == "geom":
                link, geom = target.rsplit("/", 1)
                bid = part.index.native_body_ids[part.index.body_names.index(link)]
                hits = []
                for gid in body_contact_geoms(model, bid):
                    name = model.geom(int(gid)).name
                    if name.startswith(part.prefix):
                        name = name.removeprefix(part.prefix)
                        if name == geom or canonical_geom_name(name, generated=True, collision=True) == geom:
                            hits.append(gid)
                if len(hits) != 1:
                    raise ValueError(f"{world.family_name}: sampled geom.{field} on {part.key!r}/{target} has no unique native collider")
                gid = hits[0]
                if gid in model.pair_geom1 or gid in model.pair_geom2:
                    raise ValueError(f"{world.family_name}: sampled geom.{field} on {part.key!r}/{target} cannot override an explicit contact pair")
                if (field == "restitution" and np.any(model.geom_solref[gid] <= 0)
                        and not direct_restitution_mask(model.geom_solref[gid], model.geom_solimp[gid])):
                    raise ValueError(f"{world.family_name}: sampled restitution cannot override authored direct solref on {part.key!r}/{target}")
                local[binding] = gid
            elif scope == "joint":
                _, _, start, width = joint_slices(part.ir)[target]
                local[binding] = dofs = tuple(part.v[start:start + width])
                if field == "friction":
                    # MJWarp estimates sparse constraint capacity from the host
                    # model before applying the first draws, including zero draws.
                    dofs_idx = list(dofs)
                    model.dof_frictionloss[dofs_idx] = np.maximum(model.dof_frictionloss[dofs_idx], 1e-8)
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
                    moments, vectors = np.linalg.eigh(inertia_tensor(value) * part.scale**5)
                    vectors[:, :, -1] *= np.linalg.det(vectors)[:, None]
                    quat = np.empty((len(value), 4))
                    for row, matrix in enumerate(vectors):
                        mj.mju_mat2Quat(quat[row], matrix.ravel())
                    writes.extend((("body_iquat", (index,), quat), ("body_inertia", (index,), moments)))
                else:
                    name = ("body_mass" if binding.scale_inertia else "mass_only") if field == "mass" else "body_ipos"
                    factor = part.scale**3 if field == "mass" else part.scale
                    writes.append((name, (index,), value * factor))
            elif scope == "geom":
                if field == "restitution" and world.family_name == "mjx":
                    writes.append(("geom_solref", (index, 1), restitution_to_ratio(value, np, tiny=np.finfo(float).tiny)))
                elif field == "restitution":
                    damping = direct_restitution_damping(value, world.world_subtimestep)
                    writes.append(("geom_solref", (index,), np.stack((np.full_like(damping, -DIRECT_RESTITUTION_STIFFNESS), damping), axis=-1)))
                    writes.append(("geom_solimp", (index,), np.broadcast_to(DIRECT_RESTITUTION_IMPEDANCE, (len(value), 5))))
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
                        force_limit = value / abs(gear)
                        writes.append(("actuator_forcerange", (aid,), np.column_stack((-force_limit, force_limit))))
                    elif field == "ctrl_range":
                        joint = next(j for j in part.ir.movable_joints if j.name == a.joint)
                        factor = part.scale if joint.type == "prismatic" and a.kind != "effort" else 1.
                        writes.append(("actuator_ctrlrange", (aid,), value * factor))
                    else:
                        gain = value / gear**2
                        chan = 1 if field == "kp" else 2
                        writes.append(("actuator_biasprm", (aid, chan), -gain))
                        if (a.kind, field) in {("position", "kp"), ("velocity", "kd")}:
                            # Keep the build-time physical-command-to-control scale unchanged.
                            writes.append(("actuator_gainprm", (aid, 0), gain * gear / part.control[i][1]))
    return sorted(writes, key=lambda write: write[0] not in {"body_mass", "mass_only"})


def apply_native_overrides(world, sample):
    writes = native_writes(world, world._host, sample)
    if not writes:
        return
    constants = any(name in CONSTANT_FIELDS or name == "mass_only" for name, _, _ in writes)
    sim, rows = world._sim, sample.env_ids
    for name, index, values in writes:
        if name == "body_mass":
            scale = values / sim.model_values(name, rows, *index)
            sim.set_model_field("body_inertia", rows, index,
                                sim.model_values("body_inertia", rows, *index) * scale[:, None])
        sim.set_model_field("body_mass" if name == "mass_only" else name, rows, index, values)
    if constants:
        sim.set_const(rows)
    world._contact_valid[rows] = False
