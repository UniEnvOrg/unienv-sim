"""Shared mjOption bridge for the CPU, Warp, and JAX adapters."""
from unienv_sim.plugins import get_backend
from unienv_sim.world.native_options import check_versions, json_value, publish, schema_fields, set_native

ENUMS = {'cone': ('mjtCone', 'mjCONE_', 'ConeType'), 'jacobian': ('mjtJacobian', 'mjJAC_', 'JacobianType'),
          'integrator': ('mjtIntegrator', 'mjINT_', 'IntegratorType'), 'solver': ('mjtSolver', 'mjSOL_', 'SolverType'),
          'disableflags': ('mjtDisableBit', 'mjDSBL_', 'DisableBit'), 'enableflags': ('mjtEnableBit', 'mjENBL_', 'EnableBit')}


def enum_values(mj, field):
    enum, prefix, _ = ENUMS[field]
    return {name.removeprefix(prefix).lower(): int(value) for name, value in getattr(mj, enum).__members__.items()
            if name.startswith(prefix)}


def apply(mj, opt, values, backend):
    check_versions(get_backend(backend))
    native = None
    if values and backend == 'mjwarp':
        from mujoco_warp._src import types as native
    elif values and backend == 'mjx':
        from mujoco.mjx._src import types as native
    for field in values:
        implied = {'jacobian', 'impratio'} if backend == 'mjwarp' else set()
        if native is not None and field not in implied and field not in native.Option.__annotations__:
            raise ValueError(f'{backend}: option.{field} is not consumed by the installed simulator')

    def convert(field, value):
        if field not in ENUMS:
            return value
        names = enum_values(mj, field)
        subtype = getattr(native, ENUMS[field][2], None) if native else None
        if field.endswith('flags'):
            bits = [names[v.lower()] for v in value]
            if subtype is not None and set(bits) - {int(x) for x in subtype.__members__.values()}:
                raise ValueError('requested flag is not supported by the installed solver')
            return sum(set(bits))
        code = names[value.lower()]
        if subtype is not None and code not in {int(x) for x in subtype.__members__.values()}:
            raise ValueError('requested choice is not supported by the installed solver')
        enum, _, _ = ENUMS[field]
        return getattr(mj, enum)(code)

    try:
        set_native(opt, values, f'{backend}: option', convert=convert)
    except KeyError as exc:
        raise ValueError(f'{backend}: no native option enum matching {exc}') from exc


def _observed(value):
    # Warp stores several world-wide options in a one-row wp.array. JAX
    # arrays have tolist(), whereas Warp arrays expose a host numpy() copy.
    if not hasattr(type(value), 'tolist') and hasattr(type(value), 'numpy'):
        value = value.numpy()
        if value.shape and value.shape[0] == 1:
            value = value[0]
    return json_value(value)


def observe(world, mj, opt, backend, runtime=None):
    _, groups = schema_fields(get_backend(backend), 'physics')
    result = {}
    for field, rule in groups['option'].items():
        if rule.get('unsupported') or not hasattr(opt, field):
            continue
        if runtime is not None and field == 'impratio' and hasattr(runtime, 'impratio_invsqrt'):
            value = 1. / float(_observed(runtime.impratio_invsqrt))**2
        else:
            value = _observed(getattr(runtime, field, getattr(opt, field)))
        if field in ENUMS:
            names = enum_values(mj, field)
            value = ([name for name, bit in names.items() if int(value) & bit] if field.endswith('flags') else
                     next((name for name, code in names.items() if code == int(value)), int(value)))
        result[field] = json_value(value)
    publish(world, 'physics', {'option': result})


def configure_flex(spec, flexes, values, legacy, configure):
    if not flexes:
        return
    solver = spec.option.solver
    configure(spec, flexes, values.get('integrator', legacy.get('integrator', 'discrete')))
    if 'solver' in values and solver != spec.option.solver:
        raise ValueError('option.solver: native anchored flexes and rods require CG')
