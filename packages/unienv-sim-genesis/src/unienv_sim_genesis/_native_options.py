"""Pass portable option data through the installed Genesis pydantic validators."""
from collections.abc import Mapping
from enum import Enum

from unienv_sim.errors import unsupported
from unienv_sim.plugins import get_backend
from unienv_sim.world.build_report import DEFORMABLE_RULES
from unienv_sim.world.native_options import check_versions, publish, read_schema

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
            if isinstance(annotation, type) and issubclass(annotation, Enum) and not isinstance(value, annotation):
                value = annotation[value] if isinstance(value, str) and value in annotation.__members__ else annotation(value)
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
    opts['rigid_options'] = option(gs.options.RigidOptions, {
        'enable_neutral_collision': True, 'enable_adjacent_collision': True,
        **source.get('rigid', {}), 'batch_links_info': True, 'batch_dofs_info': physics and any(
            b.scope in {'joint', 'actuator'} and b.field != 'default_position'
            for plan in world.physics_plan.override_bindings.values() for b in plan)}, 'rigid')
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


def observe(world):
    options = world._scene.options
    publish(world, 'physics', {name: getattr(options, name).model_dump(mode='json')
                               for name in ('sim', 'rigid', *SOFT_GROUPS, 'coupler')})
