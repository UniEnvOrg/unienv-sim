"""Construct the exact Isaac Lab config classes used by the adapter."""
from dataclasses import fields

from unienv_sim.plugins import get_backend
from unienv_sim.world.native_options import check_versions, publish, schema_fields, validate


def _configure(cls, values, name, group):
    allowed = {field.name for field in fields(cls)}
    if missing := values.keys() - allowed:
        raise ValueError(f'{name}: {group}: installed simulator has no fields {sorted(missing)}')
    _, groups = schema_fields(get_backend(name), 'physics')
    for k, value in values.items():
        validate(value, groups[group][k], f'{name}: {group}.{k}')
    if group == 'physx':
        for kind in ('position', 'velocity'):
            low, high = (f'{bound}_{kind}_iteration_count' for bound in ('min', 'max'))
            defaults = cls()
            if values.get(low, getattr(defaults, low)) > values.get(high, getattr(defaults, high)):
                raise ValueError(f'{name}: {group}.{low} cannot exceed {high}')
    try:
        return cls(**values)
    except (ValueError, TypeError) as exc:
        raise ValueError(f'{name}: {group}: {exc}') from exc


def configure(*, uses_kit, options=None):
    if uses_kit:
        from isaaclab_physx.physics import PhysxCfg

        return PhysxCfg() if options is None else _configure(PhysxCfg, options.get('physx', {}), 'isaaclab', 'physx')
    from isaaclab_newton.physics import MJWarpSolverCfg, NewtonCfg

    values = {'integrator': 'implicitfast', **(options or {}).get('solver', {})}
    solver = MJWarpSolverCfg(**values) if options is None else _configure(MJWarpSolverCfg, values, 'isaaclab-newton', 'solver')
    return NewtonCfg(solver_cfg=solver)


def validate_newton_sensors(options, native_plan):
    if not options.get("solver", {}).get("disable_sensors"):
        return
    for element, _, role, _, _ in native_plan:
        if (role == "physics" and element.recordable and element.kind == "sensor"
                and element.data.get("type") in {"imu", "joint_wrench"}):
            raise ValueError(f"isaaclab-newton: solver.disable_sensors conflicts with native "
                             f"{element.data['type']} element {element.name!r}")


def observe(world, cfg):
    name = world.backend_name
    check_versions(get_backend(name))
    group = 'physx' if world.uses_kit else 'solver'
    target = cfg if world.uses_kit else cfg.solver_cfg
    _, groups = schema_fields(get_backend(name), 'physics')
    publish(world, 'physics', {group: {k: getattr(target, k) for k in groups[group] if hasattr(target, k)}})
