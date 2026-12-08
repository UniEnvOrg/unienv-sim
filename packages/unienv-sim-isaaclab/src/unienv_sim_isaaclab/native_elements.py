"""Recordable, build-scoped Isaac Lab sensor declarations."""
from functools import partial

import numpy as np
import torch

from unienv_sim.components.contracts import contact_entity_kinds, contact_partner, select_contact_bodies, validate_contact_endpoints
from unienv_sim.nodes.sensors import normalized_sensor_pose
from unienv_sim.scene import Pose


def _ray_pattern(directions, cfg, device):
    rays = torch.as_tensor(directions, dtype=torch.float32, device=device)
    return torch.zeros_like(rays), rays


def _joint_effort(context, data):
    world = context.world
    if context.role != "physics" or not world.uses_newton or set(data) != {"type", "entity"}:
        raise ValueError("Joint effort element requires the Newton physics role and an entity")
    entry = world.native_entry(data["entity"])
    if entry is None or not entry.joints:
        raise ValueError("Joint effort needs a native articulation")
    world.native.physics_manager.request_extended_state_attribute("mujoco:qfrc_actuator")
    return {"entity": data["entity"], "attribute": "mujoco:qfrc_actuator"}


def _resolve_mount(context, data, kind):
    world = context.world
    required = {"type", "mount"}
    optional = set()
    if kind in {"imu", "range"}:
        optional |= {"position", "quat"}
    if kind == "range":
        required |= {"directions", "max_range"}
        if not world.uses_newton:
            required.add("mesh_prim_path")
    if context.role != "physics" or not required <= data.keys() <= required | optional:
        raise ValueError(f"Expected physics role, fields {sorted(required)}, and optional {sorted(optional)}")
    mount = data["mount"]
    if not isinstance(mount, list) or len(mount) != 2 or any(not isinstance(s, str) for s in mount):
        raise ValueError("mount must be [entity, link]")
    entity, link = mount
    paths = world.sensor_paths(entity)
    if paths is None:
        raise ValueError(f"Expected an ordinary rigid entity, got {entity!r}")
    pose = normalized_sensor_pose(Pose(data.get("position", (0., 0., 0.)), data.get("quat", (1., 0., 0., 0.))))
    if link in paths:
        path = paths[link]
    elif kind in {"imu", "range"}:
        # A completely welded fixed object has a single kinematic body.
        # Its other link frames still define valid rigid sensor offsets.
        from unienv_sim.assets.importers.primitives import compose_pose
        from unienv_sim.state.kinematics import link_pose_map

        ir = world.native_entry(entity).ir
        frames = link_pose_map(ir)
        if link not in frames:
            raise ValueError(f"Unknown link {entity!r}/{link!r}")
        path = paths[ir.root]
        pose = compose_pose(frames[link], pose)
    else:
        raise ValueError(f"No independent native body for {entity!r}/{link!r}")
    return entity, link, path, pose


def _imu(world, data, entity, link, path, pose):
    from isaaclab.sensors import ImuCfg

    w, x, y, z = pose.quat
    return ImuCfg(prim_path=path, offset=ImuCfg.OffsetCfg(pos=pose.position, rot=(x, y, z, w)))


def _contact_force(world, data, entity, link, path, pose):
    from isaaclab.sensors import ContactSensorCfg

    if not world.uses_newton:
        world.activate_contact(path)
    return ContactSensorCfg(prim_path=path)


def _joint_wrench(world, data, entity, link, path, pose):
    from isaaclab.sensors import JointWrenchSensorCfg

    entry = world.native_entry(entity)
    if not entry.joints or link == entry.ir.root:
        raise ValueError("Joint wrench requires a child link of a native articulation")
    return JointWrenchSensorCfg(prim_path=entry.cfg.prim_path)


def _range(world, data, entity, link, path, pose):
    from isaaclab.sensors import RayCasterCfg
    from isaaclab.sensors.ray_caster.patterns.patterns_cfg import PatternBaseCfg
    from pxr import UsdGeom, UsdPhysics
    from ._usd import set_pose

    directions = np.asarray(data["directions"], dtype=float)
    far = data["max_range"]
    if (directions.ndim != 2 or directions.shape[1] != 3 or not len(directions)
            or not np.allclose(np.linalg.norm(directions, axis=-1), 1)
            or not isinstance(far, (float, int)) or not 0 < far <= np.finfo(np.float32).max):
        raise ValueError("Expected unit directions with shape (R,3) and positive float32 max_range")
    # Native raycasters track an Xform, not a rigid body. The group name is
    # independent of the scene-facing sensor name and safe as a USD token.
    frame = path + f"/UniEnvRay{world.native_sensor_count}"
    for i in range(world.batch_size):
        prim = UsdGeom.Xform.Define(world.native.stage, world.numbered_path(frame, i)).GetPrim()
        set_pose(prim, (*pose.position, *pose.quat))
    args = dict(prim_path=frame, spawn=None, max_distance=far,
                pattern_cfg=PatternBaseCfg(func=partial(_ray_pattern, directions)))
    if not world.uses_newton:
        target = data["mesh_prim_path"]
        if not isinstance(target, str) or not UsdGeom.Mesh.Get(world.native.stage, target):
            raise ValueError(f"{world.backend_name} RayCaster needs an explicit USD Mesh path")
        if world.uses_ovphysx:
            from isaaclab.sensors import MultiMeshRayCasterCfg
            from ._visual_mirror import ENV, REGEX

            prim = world.native.stage.GetPrimAtPath(target)
            parent = prim
            while parent and not parent.IsPseudoRoot() and not parent.HasAPI(UsdPhysics.RigidBodyAPI):
                if "OmniPhysicsDeformableBodyAPI" in parent.GetAppliedSchemas():
                    from unienv_sim.errors import unsupported

                    from ._parity import PHYSICS_RULES

                    raise unsupported(PHYSICS_RULES, "physics.isaac.ovphysx_range_deformable", target,
                                      "ovphysx: native Range accepts static or rigid USD meshes, not deforming targets",
                                      consumer="ovphysx:physics", role="physics")
                parent = parent.GetParent()
            tracked = bool(parent and parent.HasAPI(UsdPhysics.RigidBodyAPI))
            if tracked and target.startswith(ENV.format(0) + "/"):
                target = target.replace(ENV.format(0), REGEX, 1)
            cfg = MultiMeshRayCasterCfg(mesh_prim_paths=[MultiMeshRayCasterCfg.RaycastTargetCfg(
                prim_expr=target, track_mesh_transforms=tracked)], **args)
        else:
            cfg = RayCasterCfg(mesh_prim_paths=[target], **args)
    else:
        from isaaclab_newton.sensors.ray_caster.newton_raycast_sensor_cfg import NewtonRaycastSensorCfg

        cfg = NewtonRaycastSensorCfg(**args)
    return cfg


_BUILDERS = {"imu": _imu, "range": _range, "contact_force": _contact_force, "joint_wrench": _joint_wrench}


def sensor(context, element):
    from isaaclab.utils import instantiate

    data = element.data
    kind = data.get("type")
    if kind == "contact_group":
        return _contact_group(context, element.name, data)
    if kind == "joint_effort":
        return _joint_effort(context, data)
    if kind not in _BUILDERS:
        raise ValueError(f"Unsupported Isaac Lab sensor type {kind!r}")
    mount = _resolve_mount(context, data, kind)
    cfg = _BUILDERS[kind](context.world, data, *mount)
    return context.world.track_native_sensor(instantiate(cfg))


def _contact_group(context, element_name, data):
    import re

    from isaaclab.sensors import ContactSensorCfg
    from isaaclab.utils import instantiate

    world = context.world
    required = {"type", "entity", "bodies"}
    if context.role != "physics" or required - data.keys() or data.keys() - (required | {"partner"}):
        raise ValueError("Contact group requires entity and bodies in the physics role")
    entity = data["entity"]
    partner = contact_partner(entity, data.get("partner"))
    if partner is not None:
        validate_contact_endpoints(context.backend, element_name, contact_entity_kinds(world.scene), entity, partner)
    paths = world.sensor_paths(entity)
    if paths is None:
        raise ValueError(f"Contact on {entity!r} requires an ordinary rigid entity")
    selectors = data["bodies"] if data["bodies"] is not None else tuple(paths)
    if not isinstance(selectors, (tuple, list)) or any(not isinstance(p, str) for p in selectors):
        raise ValueError("Contact bodies must be a sequence of link names or patterns")
    selected = set()
    for pattern in selectors:
        matches = [name for name in paths if name == pattern or re.fullmatch(pattern, name)]
        if not matches:
            raise ValueError(f"Unknown contact body {pattern!r} for {entity!r}")
        selected.update(matches)
    filtered = partner is not None
    if filtered:
        other, names = partner
        targets = world.sensor_paths(other)
        names = select_contact_bodies(other, targets, names)
    result = {}
    for name, path in paths.items():
        if name not in selected:
            continue
        filters = [targets[target] for target in names if targets[target] != path] if filtered else []
        if filtered and not filters:
            result[name] = None  # no other body can contribute a force on this one
            continue
        if not world.uses_newton:
            world.activate_contact(path)
        # Newton's body expressions resolve to the native counterpart shape
        # tables; PhysX resolves the prim filters in its PhysX tensor view.
        cfg = ContactSensorCfg(prim_path=path, filter_prim_paths_expr=filters)
        result[name] = world.track_native_sensor(instantiate(cfg))
    if world.uses_newton:
        world._checkpoint_contacts[element_name] = (tuple(result.values()), filtered,
            world._zeros(world.batch_size, len(result), 3))
    return result
