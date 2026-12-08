"""Apply per-row sampled properties to compiled Isaac assets."""
import numpy as np

from unienv_sim.assets.runtime_overrides import checked_draw, inertia_tensor

from ._scale import scene_scales
from .components import BodyProperties


def apply_sampled_overrides(world, sample, mask=None):
    body_properties = BodyProperties(world)
    rows = world._rows(mask)
    requested = scene_scales(world.scene, world.backend_name)
    if requested != world._scales:
        raise ValueError(f"{world.backend_name}: changing ObjectSpec.scale requires a full reload")
    for name, bind in world._rigids.items():
        asset_key = name
        if name in world._slot_sources:
            slot, _ = world._slot_sources[name]
            fields = sample.values.get(slot, {}).get("choices", {}).get(name.split("/", 1)[1], {})
        else:
            fields = sample.values.get(name, {})
        for prop in ("mass", "friction", "restitution"):
            if prop not in fields:
                continue
            value = np.asarray(fields[prop])[:, None]
            if prop == "mass":
                current = body_properties.get(name, prop, mask)
                value = world._array(value) * current / current.sum(1, keepdim=True)
            else:
                value = np.broadcast_to(value, (len(value), len(bind.ir.links))).copy()
            body_properties._set_sampled(name, prop, value, mask)
        for override, values in world.sampled_overrides(sample, asset_key):
            if override.field == "default_position":
                continue  # SimWorld writes sampled generalized coordinates.
            values = checked_draw(override, values, name)
            if override.scope == "link" and not bind.welded_static:
                body = bind.index.native_body_ids[bind.index.body_names.index(override.target)]
                ids = world._ids_tensor((body,))
                scale = world._scales.get(asset_key, 1.)
                if override.field == "mass":
                    body_properties.set_mass(bind, (body,), rows, world._array(values * scale**3)[:, None],
                                              scale_inertia=override.scale_inertia)
                    continue
                if override.field == "com":
                    coms = world._array(values * scale)[:, None, :]
                    if not world.uses_newton:
                        pose = bind.native.data.body_com_pose_b.torch[rows[:, None], ids].clone()
                        pose[..., :3] = coms
                        coms = pose
                    bind.native.set_coms_index(coms=coms.contiguous(), body_ids=ids, env_ids=rows)
                    continue
                if override.field == "inertia":
                    inertia = world._array(inertia_tensor(values).reshape(-1, 1, 9) * scale**5)
                    bind.native.set_inertias_index(inertias=inertia.contiguous(), body_ids=ids, env_ids=rows)
                    continue
            if override.scope == "actuator" and override.field in {"kp", "kd", "effort_limit", "ctrl_range"}:
                draws = world._array(values)
                if override.field == "ctrl_range":
                    joint = bind.joint_specs[override.target]
                    if joint.type == "prismatic" and all(a.kind != "effort" for a in bind.ir.actuators
                                                        if a.joint == joint.name):
                        draws = draws * world._scales.get(asset_key, 1.)
                bind.set_actuator_draw(override.target, override.field, rows, draws)
                continue
            if override.scope == "joint" and override.field in {"armature", "friction", "damping"}:
                joint, = bind.joints[override.target]
                ids = world._ids_tensor((joint,))
                draws = world._array(values)[:, None]
                if override.field == "armature":
                    bind.native.write_joint_armature_to_sim_index(armature=draws, joint_ids=ids, env_ids=rows)
                elif override.field == "damping":
                    if override.target in bind.drive_damped:
                        bind.native.write_joint_damping_to_sim_index(
                            damping=draws + bind.servo[override.target].kd, joint_ids=ids, env_ids=rows)
                    else:
                        bind.native.write_joint_viscous_friction_coefficient_to_sim_index(
                            joint_viscous_friction_coeff=draws, joint_ids=ids, env_ids=rows)
                else:
                    extra = {"joint_dynamic_friction_coeff": draws} if not world.uses_newton else {}
                    bind.native.write_joint_friction_coefficient_to_sim_index(
                        joint_friction_coeff=draws, joint_ids=ids, env_ids=rows, **extra)
                continue
            raise NotImplementedError(f"{world.backend_name}: unsupported runtime override {override}")
    world.update_scene(sample, mask)
