"""Pass portable option data through the installed Genesis pydantic validators."""
from collections.abc import Mapping
from enum import Enum
from typing import get_args

import numpy as np
from unienv_sim.assets._mujoco_friction import HOLD_SOLIMP
from unienv_sim.assets.ir import Plane
from unienv_sim.errors import unsupported
from unienv_sim.plugins import get_backend
from unienv_sim.state.kinematics import compose_pose
from unienv_sim.world._runtime_writes import (
    dynamic_body_properties,
    runtime_body_properties_option,
)
from unienv_sim.world.build_report import DEFORMABLE_RULES
from unienv_sim.world.native_options import check_versions, publish, read_schema

from ._asset_parity import writes_dof_info
from .spec import BACKEND

# Non-rigid solver groups to construct unless SoftScene supplied geometry defaults.
SOFT_GROUPS = {"mpm": "MPMOptions", "sph": "SPHOptions", "pbd": "PBDOptions", "fem": "FEMOptions"}


def validate_world_keys(values):
    schema = read_schema(BACKEND.native_options_schema)
    supported = set(schema["physics_adapter_keys"]) | schema["physics"].keys()
    if unknown := values.keys() - supported:
        raise ValueError(f"Unknown Genesis options: {sorted(unknown)}")
    if type(values.get("sap_self_contact", False)) is not bool:
        raise ValueError("Genesis sap_self_contact must be a boolean")
    tuning = values.get("mesh_collision", {})
    if not isinstance(tuning, Mapping):
        raise ValueError("Genesis mesh_collision tuning must be a mapping")
    if unknown := tuning.keys() - {"decompose_object_error_threshold", "decompose_robot_error_threshold", "coacd_options"}:
        raise ValueError(f"Unknown Genesis mesh_collision tuning: {sorted(unknown)}")


def nyx_settings(world):
    # Keep legacy physics options as fallbacks; new scenes use render_options.
    return {**world.options, **world.render_options}


def option(cls, values, name):
    if missing := values.keys() - cls.model_fields.keys():
        raise ValueError(f'genesis: {name}: installed Genesis does not expose {sorted(missing)}')
    try:
        resolved = {}
        for key, value in values.items():
            annotation = cls.model_fields[key].annotation
            # Nullable enums (e.g. rigid.friction_cone) still require a
            # native member for non-null values. Leave None to Genesis.
            args = get_args(annotation)
            if value is not None and len(args) == 2 and type(None) in args:
                annotation = next(arg for arg in args if arg is not type(None))
            if isinstance(annotation, type) and issubclass(annotation, Enum) and not isinstance(value, annotation):
                # 1.6 serializes e.g. Newton and SAP as newton and sap. Resolve
                # either spelling against the installed enum, including on 1.5.
                if isinstance(value, str):
                    value = next((m for k, m in annotation.__members__.items() if k.casefold() == value.casefold()), value)
                value = annotation(value)
            resolved[key] = value
        return cls(**resolved)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f'genesis: {name}: {exc}') from exc


def scene_options(world, scene, physics, gs, options, soft):
    source = world.options if physics else {}
    if physics:
        check_versions(get_backend('genesis'))
    opts = {**options}
    # SoftScene configures geometry-dependent defaults (hash grids, FEM
    # attachments etc.). It has already passed the same requests to Genesis.
    for group, cls in {**SOFT_GROUPS, "coupler": "LegacyCouplerOptions"}.items():
        key = f'{group}_options'
        if not soft or key not in opts or group == 'coupler':
            opts[key] = option(getattr(gs.options, cls), source.get(group, {}), group)
    if physics:
        _volume_self_contact(scene, source, gs, opts)
    dt = world.world_timestep if physics else scene.control_dt
    opts['sim_options'] = option(gs.options.SimOptions, {
        **source.get('sim', {}), 'dt': dt, 'substeps': world._substeps if physics else 1,
        'gravity': tuple(scene.physics.gravity)}, 'sim')
    rigid = source.get('rigid', {})
    bindings = world.physics_plan.override_bindings if physics else {}
    needs_links = physics and (runtime_body_properties_option(world) or any(field == "mass" for _, field in dynamic_body_properties(scene)) or
        any(b.scope == 'link' for plan in bindings.values() for b in plan))
    needs_dofs = any(plan and writes_dof_info(world.asset_ir(key), plan) for key, plan in bindings.items())
    needs_dofs |= physics and getattr(world, '_needs_gravity_feedforward', False)
    opts['rigid_options'] = option(gs.options.RigidOptions, {
        'enable_neutral_collision': True, 'enable_adjacent_collision': True,
        **rigid, 'batch_links_info': bool(needs_links or rigid.get('batch_links_info')),
        'batch_dofs_info': bool(needs_dofs or rigid.get('batch_dofs_info'))}, 'rigid')
    return opts


def _volume_self_contact(scene, source, gs, opts):
    volumes = [part for part in scene.deformables if part.representation == "volume"]
    requested = [part for part in volumes if part.self_collision]
    enabled = source.get("sap_self_contact", False)
    if not requested and not enabled:
        return

    def refuse(detail):
        name = (requested or volumes)[0].name if requested or volumes else "sap"
        raise unsupported(DEFORMABLE_RULES, "deformable.unsupported", f"deformable/{name}",
                          f"Genesis volume self_collision: {detail}",
                          subject=name, consumer="genesis:physics", role="physics")

    if not enabled or not requested:
        refuse("requires matching volume requests and explicit adapter option sap_self_contact=True")
    if len(requested) != len(scene.deformables):
        refuse("SAP self-contact is scene-wide; requires rigid bodies and only volumes requesting self-contact")
    if source.get("sim", {}).get("requires_grad"):
        refuse("the SAP coupler does not support gradient simulation")
    if source.get("coupler"):
        refuse("legacy coupler options cannot be combined with SAP self-contact")
    if source.get("fem", {}).get("use_implicit_solver") is False:
        refuse("the SAP coupler requires implicit FEM")
    opts["fem_options"] = opts["fem_options"].model_copy(update={"use_implicit_solver": True})
    opts["coupler_options"] = gs.options.SAPCouplerOptions(enable_fem_self_collision=True)


def refuse_sap_ground(subject, detail):
    raise unsupported(DEFORMABLE_RULES, "deformable.unsupported", f"deformable/{subject}",
                      f"Genesis sap_self_contact: {detail}", subject=subject, consumer="genesis:physics", role="physics")


def validate_sap_ground(entities, assets, *, eps):
    """Refuse invalid authored plane layouts before the standalone plane builder."""
    planes = []
    for key, spec, values, _ in entities:
        ir = assets[key].ir
        for link in ir.links:
            for geom in link.collisions:
                if isinstance(geom.geometry, Plane):
                    planes.append((key, spec, values, geom, link.name == ir.root))
    if len(planes) > 1:
        refuse_sap_ground(planes[1][0], "only one fixed upward ground plane is supported")
    if not planes:
        return
    key, spec, values, geom, root = planes[0]
    if not root or not getattr(spec, "fixed", getattr(spec, "fixed_base", False)):
        refuse_sap_ground(key, "the ground plane must be fixed")
    poses = values.get("base_pose", values.get("pose"))
    quat = compose_pose(np.asarray(poses), np.array((*geom.origin.position, *geom.origin.quat)))[..., 3:]
    # A unit wxyz quaternion rotates local +Z to world z = 1-2(x²+y²).
    # Check all sampled rows, not just the one used to build the native entity.
    if not (2 * np.square(quat[..., 1:3]).sum(-1) < eps).all():
        refuse_sap_ground(key, "the ground plane must face up in every environment")


def validate_native_sap_ground(scene, gs):
    """Cover native entries (including terrain) not describable as a portable Plane."""
    solver = scene.rigid_solver
    if not isinstance(scene.options.coupler, gs.options.SAPCouplerOptions):
        return
    ground = [g for ent in solver.entities for g in ent.geoms if g.type in (gs.GEOM_TYPE.PLANE, gs.GEOM_TYPE.TERRAIN)]
    if terrain := next((g for g in ground if g.type == gs.GEOM_TYPE.TERRAIN), None):
        refuse_sap_ground(terrain.entity.name, "terrain is not supported")
    if len(ground) > 1:
        refuse_sap_ground(ground[1].entity.name, "only one fixed upward ground plane is supported")
    if ground and not ground[0].is_fixed:
        refuse_sap_ground(ground[0].entity.name, "the ground plane must be fixed")


def hold_sol_params(world):
    # Genesis uses one impedance for joint limits and dry friction, and floors
    # the time constant at twice the solver step. Keep the tested 10 ms or that floor.
    return (max(.01, 2 * world.world_subtimestep), 1., *HOLD_SOLIMP)


def observe(world):
    options = world._scene.options
    effective = {name: getattr(options, name).model_dump(mode='json')
                 for name in ('sim', 'rigid', *SOFT_GROUPS, 'coupler')}
    affected = {key: bind.friction_hold for key, bind in world._rigids.items() if bind.friction_hold}
    if affected:
        effective['friction_hold'] = {'joints': affected, 'sol_params': hold_sol_params(world),
                                      'shared_with_joint_limits': True}
    publish(world, 'physics', effective)
