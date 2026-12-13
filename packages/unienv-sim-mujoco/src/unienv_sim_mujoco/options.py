"""Shared mjOption bridge for the CPU, Warp, and JAX adapters."""

import math
from collections.abc import Mapping
from xml.etree import ElementTree as ET

from unienv_sim.assets._mujoco_friction import friction_hold_options
from unienv_sim.plugins import BackendSpec, get_backend
from unienv_sim.scene.spec import SceneSpec
from unienv_sim.world.native_options import (
    check_versions,
    json_value,
    publish,
    read_schema,
    schema_fields,
    set_native,
)

from unienv_sim.world.timing import physics_substep

from .model import mj

ENUMS = {'cone': ('mjtCone', 'mjCONE_', 'ConeType'), 'jacobian': ('mjtJacobian', 'mjJAC_', 'JacobianType'),
          'integrator': ('mjtIntegrator', 'mjINT_', 'IntegratorType'), 'solver': ('mjtSolver', 'mjSOL_', 'SolverType'),
          'fricmix': ('mjtFricMix', 'mjFRICMIX_', 'FricMix'), 'solmix': ('mjtSolMix', 'mjSOLMIX_', 'SolMix'),
          'disableflags': ('mjtDisableBit', 'mjDSBL_', 'DisableBit'), 'enableflags': ('mjtEnableBit', 'mjENBL_', 'EnableBit')}


def enum_values(mj, field):
    enum, prefix, _ = ENUMS[field]
    return {name.removeprefix(prefix).lower(): int(value) for name, value in getattr(mj, enum).__members__.items()
            if name.startswith(prefix)}


def apply(mj, opt, values, backend, *, native=None, implied=()):
    check_versions(get_backend(backend))
    for field in values:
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
    assets = ((key, part.ir) for key, part in world._parts.items() if part.present)
    publish(world, 'physics', {'option': result, **friction_hold_options(assets)})


def new_spec() -> mj.MjSpec:
    """Create a spec with the family attachment and collision defaults."""
    spec = mj.MjSpec()
    spec.option.disableflags |= int(mj.mjtDisableBit.mjDSBL_FILTERPARENT)
    spec.compiler.alignfree = False
    spec.compiler.fusestatic = False
    spec.copy_during_attach = True
    return spec


def default_substep(scene: SceneSpec) -> float:
    """Choose the nearest subdivision to a 2 ms physics step."""
    return physics_substep(scene.control_dt, .002, rounding="nearest")


def physics_options(scene: SceneSpec, options: Mapping, backend: BackendSpec, *,
                    legacy_integer_keys: frozenset[str] = frozenset()) -> tuple[float, int, dict]:
    """Validate adapter options once; core owns validation of the native section."""
    allowed = set(read_schema(backend.native_options_schema)["physics_adapter_keys"])
    if unknown := options.keys() - allowed - {"option"}:
        raise ValueError(f"{backend.name}: unknown physics options {sorted(unknown)}")
    step = float(options["timestep"]) if "timestep" in options else default_substep(scene)
    if not math.isfinite(step) or step <= 0:
        raise ValueError(f"{backend.name}: timestep must be positive and finite")
    for key in ("substeps", "iterations", "ls_iterations", "threads", "nconmax", "naconmax", "nccdmax", "njmax", "njmax_nnz"):
        if key in options:
            lower = 0 if key in {"nconmax", "nccdmax"} else 1
            value = options[key]
            # Preserve acceptance of Python int subclasses on the classic adapter's legacy keys.
            integer = isinstance(value, int) if key in legacy_integer_keys else type(value) is int
            if not integer or value < lower:
                raise ValueError(f"{backend.name}: invalid integer {key}={value!r} (minimum {lower})")
    parsed = {key: options[key] for key in ("iterations", "ls_iterations") if key in options}
    if "impratio" in options:
        ratio = float(options["impratio"])
        if not math.isfinite(ratio) or ratio <= 0:
            raise ValueError(f"{backend.name}: impratio must be positive and finite")
        parsed["impratio"] = ratio
    for key, enum, prefix, default in (
        ("cone", mj.mjtCone, "mjCONE_", "PYRAMIDAL"),
        ("integrator", mj.mjtIntegrator, "mjINT_", "IMPLICITFAST"),
        ("solver", mj.mjtSolver, "mjSOL_", "NEWTON"),
    ):
        if key in allowed:
            value = str(options.get(key, default)).upper()
            try:
                parsed[key] = enum.__members__[prefix + value]
            except KeyError as exc:
                raise ValueError(f"{backend.name}: unknown {key} {value!r}") from exc
    return step, options.get("substeps", 1), parsed


def apply_physics_options(opt: mj.MjOption, scene: SceneSpec, step: float, parsed: Mapping, values: Mapping, backend: str,
                          *, native=None, implied=()) -> None:
    """Apply adapter defaults followed by the validated native overrides."""
    opt.timestep, opt.gravity = step, scene.physics.gravity
    for key, value in parsed.items():
        setattr(opt, key, value)
    apply(mj, opt, values, backend, native=native, implied=implied)


def scene_option_differences(path, source, scene, backend, subject):
    """Report authored solver choices discarded by native attachment, not XML defaults."""
    from unienv_sim.assets._resources import _mjcf_files
    from unienv_sim.assets.loss_policy import ASSET_RULES

    authored = {field for dep in (path, *_mjcf_files(path, xml_only=True))
                for option in ET.parse(dep).getroot().findall("option") for field in option.attrib}
    for field in ("integrator", "cone", "impratio"):
        if field not in authored:
            continue
        before, after = getattr(source, field), getattr(scene, field)
        if before != after:
            if field in ENUMS:
                names = {code: name for name, code in enum_values(mj, field).items()}
                before, after = names[int(before)], names[int(after)]
            yield ASSET_RULES.decide("asset.physics_option.scene_owned", f"{subject}/option/{field}",
                                    detail=f"authored {before}; scene {after}",
                                    consumer=f"{backend}:physics", role="physics")
