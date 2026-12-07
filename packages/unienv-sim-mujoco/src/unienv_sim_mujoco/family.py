"""Friend API for the MuJoCo, MuJoCo Warp, and MJX adapters, not a core API."""

import math
from collections.abc import Callable, Iterator, Mapping, Sequence

import numpy as np
from unienv_interface.space import BinarySpace, BoxSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim.components import BodyProperties as BodyPropertiesContract
from unienv_sim.components import Contact as ContactContract
from unienv_sim.plugins import BackendSpec
from unienv_sim.scene.sample import SceneSample
from unienv_sim.scene.spec import SceneSpec
from unienv_sim.state import fields as f
from unienv_sim.state.layout import joint_slices, slot_asset_key
from unienv_sim.world import EntityIndex
from unienv_sim.world.native_options import read_schema

from . import _native_options, sensors
from ._checkpoint import Checkpoint
from ._flex import Flex, attach_flexes, configure_flex
from ._lighting import ambient_rgb, light_args, skybox_pixels, unitless_rgb
from ._model import Part, mj, native_id
from ._native_options import observe as observe_physics_options
from ._overrides import _CONSTANTS as CONSTANT_FIELDS
from ._overrides import bind_native_overrides, native_writes, prepare_native_drives
from ._render_bind import (
    RenderHost,
    add_camera,
    bind_mounts,
    bind_part_geoms,
    validate_camera,
)
from ._scale import check_built_scale, validate_scene_scales
from ._scene import attach_entities, bind_backdrop_ids
from ._segmentation import palettes
from ._surface import (
    body_contact_geoms,
    contact_geoms,
    ratio_to_restitution,
    restitution_to_ratio,
)
from .visual_materials import VisualMaterials, explicit_rgba

__all__ = (
    "Checkpoint", "CONSTANT_FIELDS", "FamilyBodyProperties", "FamilyContact", "FamilyWorldMixin", "Flex", "Part",
    "RenderHost", "TARGET_FIELD_BY_KIND", "VisualMaterials", "add_camera", "ambient_rgb", "apply_physics_options",
    "attach_entities", "attach_flexes", "bind_backdrop_ids", "bind_mounts", "bind_native_overrides", "bind_part_geoms",
    "body_contact_geoms", "build_state_spaces", "configure_flex", "contact_geoms", "default_substep", "explicit_rgba",
    "iter_sampled_properties", "light_args", "mj", "native_id", "native_writes", "new_spec", "observe_physics_options",
    "palettes", "physics_options", "prepare_native_drives", "quaternion_slices", "ratio_to_restitution",
    "resolve_actuator_ids", "restitution_to_ratio", "skybox_pixels", "split_asset_key", "unitless_rgb",
    "validate_camera", "validate_scene_scales",
)

TARGET_FIELD_BY_KIND = {"position": f.ACTUATOR_TARGET_POS, "velocity": f.ACTUATOR_TARGET_VEL,
                        "effort": f.ACTUATOR_EFFORT}


def new_spec() -> mj.MjSpec:
    spec = mj.MjSpec()
    spec.option.disableflags |= int(mj.mjtDisableBit.mjDSBL_FILTERPARENT)
    spec.compiler.alignfree = False
    spec.compiler.fusestatic = False
    spec.copy_during_attach = True
    return spec


def default_substep(scene: SceneSpec) -> float:
    return scene.control_dt / max(1, round(scene.control_dt / .002))


def physics_options(scene: SceneSpec, options: Mapping, backend: BackendSpec, *,
                    legacy_integer_keys: frozenset[str] = frozenset()) -> tuple[float, int, dict]:
    """Validate adapter options once; core owns validation of the native section."""
    allowed = set(read_schema(backend.native_options_schema)["physics_adapter_keys"])
    if unknown := options.keys() - allowed - {"option"}:
        raise ValueError(f"{backend.name}: unknown physics options {sorted(unknown)}")
    step = float(options.get("timestep", default_substep(scene)))
    if not math.isfinite(step) or step <= 0:
        raise ValueError(f"{backend.name}: timestep must be positive and finite")
    for key in ("substeps", "iterations", "ls_iterations", "threads", "nconmax", "nccdmax", "njmax", "njmax_nnz"):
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
    opt.timestep, opt.gravity = step, scene.physics.gravity
    for key, value in parsed.items():
        setattr(opt, key, value)
    _native_options.apply(mj, opt, values, backend, native=native, implied=implied)


def quaternion_slices(ir) -> Iterator[slice]:
    return (slice(q + n - 4, q + n) for q, n, _, _ in joint_slices(ir).values() if n in (4, 7))


def split_asset_key(key: str) -> tuple[str, str]:
    slot, choice = key.split("/", 1)
    return slot, choice


def resolve_actuator_ids(ir, entity: str, kind: str, ids: Sequence[int] | None, backend: str) -> list[int]:
    if ids is None:
        return [i for i, a in enumerate(ir.actuators) if a.kind == kind]
    targets = list(ids)
    if any(not isinstance(i, (int, np.integer)) or not 0 <= i < len(ir.actuators) or ir.actuators[i].kind != kind
           for i in targets) or len(set(targets)) != len(targets):
        raise ValueError(f"{backend}: invalid {kind} actuator IDs for {entity!r}")
    return targets


def build_state_spaces(world, make_space: Callable, *, int_dtype, device=None, merge_bounds: Callable | None = None,
                       index: dict | None = None) -> tuple[dict, dict, dict]:
    """Build the common entity/slot spaces; MJX keeps only active-variant bounds."""
    spaces = {}
    index = {} if index is None else index
    active = {}
    for name, part in world._ordinary.items():
        spaces[name], index[name] = make_space(part), part.index
    for name, parts in world._slots.items():
        split = name in world.split_slots
        part = active[name] = next(p for p in parts if p.present)
        space = spaces[name] = make_space(None if split else part)
        index[name] = EntityIndex((), (), (), ()) if split else part.index
        space[f.SLOT_CHOICE] = BoxSpace(world.backend, low=0, high=len(parts)-1, shape=(world.batch_size,),
            dtype=int_dtype, device=device,
            metadata=metadata("slot_choice", choices=[split_asset_key(p.key)[1] for p in parts]))
        for variant in parts:
            index[variant.key] = variant.index
            if split:
                sp = spaces[variant.entity] = make_space(variant)
                sp[f.ACTIVE] = BinarySpace(world.backend, (world.batch_size,), device=device, metadata=metadata("active"))
                index[variant.entity] = variant.index
        if merge_bounds is not None and not split and f.JOINT_POS in space.keys() and len(parts) > 1:
            old = space[f.JOINT_POS]
            low, high = merge_bounds(parts)
            space[f.JOINT_POS] = BoxSpace(world.backend, low=low, high=high, shape=old.shape, dtype=old.dtype,
                                         device=device, metadata=old.metadata)
    return spaces, index, active


def _sampled_parts(world, sample, *, part_order: bool, sampled_choices_only: bool) -> Iterator[tuple[Part, Mapping]]:
    if part_order:
        for key, part in world._parts.items():
            values = (sample.values.get(part.slot, {}).get("choices", {}).get(split_asset_key(key)[1], {})
                      if part.slot else sample.values.get(key, {}))
            yield part, values
        return
    for name, values in sample.values.items():
        if name in world._ordinary:
            yield world._ordinary[name], values
        elif name in world._slots:
            choices = values.get("choices", {})
            if sampled_choices_only:
                for choice, fields in choices.items():
                    yield world._parts[slot_asset_key(name, choice)], fields
            else:
                for part in world._slots[name]:
                    yield part, choices.get(split_asset_key(part.key)[1], {})


def iter_sampled_properties(world, sample: SceneSample, backend: str, *, part_order: bool = False,
                            sampled_choices_only: bool = False) -> Iterator[tuple[Part, str, object]]:
    for part, values in _sampled_parts(world, sample, part_order=part_order, sampled_choices_only=sampled_choices_only):
        # Warp also checks the compiled scale of sampled but inactive choices.
        if part.present or sampled_choices_only:
            check_built_scale(part, values, backend)
        if part.present:
            for prop in ("mass", "friction", "restitution"):
                if prop in values and values[prop][0] is not None:
                    yield part, prop, values[prop]


class FamilyWorldMixin:
    """Backend-side hooks shared by the MuJoCo family worlds."""

    def _init_render_inputs(self) -> None:
        # Declared locally until core Renderer owns the composer inputs.
        self._backdrop_geometry = {}
        self._lighting_plans = {}
        self._render_routes = {}
        self._requested_render_options = {}

    _sensor_motion = sensors.motion
    _sensor_joint_effort = sensors.joint_effort

    @property
    def host_model(self) -> mj.MjModel:
        """The compiled host template, not a row's mutable runtime model."""
        return self._host

    def _entity_parts(self, name: str) -> Sequence[Part]:
        if name in self._parts:
            return (self._parts[name],)
        if name in self._slots:
            return self._slots[name]
        slot, choice = self._split_owner[name]
        return (self._slots[slot][choice],)

    def _record_built_assets(self) -> None:
        self._built_asset_scales = {key: part.scale for key, part in self._parts.items() if part.scale != 1.}
        self._built_asset_irs = {key: self._parts[key].ir for key in self._built_asset_scales}

    def reload_envs(self, sample: SceneSample, mask) -> None:
        # The masked sampler retains reload-mode choices and compiled scales.
        self.reset_envs(mask)
        self.apply_reset_sample(sample, mask)


class FamilyContact(ContactContract):
    after_reload_priorities = {-50}
    accepts_body_string = False

    def __init__(self, world, name: str, entity: str, bodies: Sequence[str] | None = None):
        self.world, self.name, self.entity = world, name, entity
        if self.accepts_body_string and isinstance(bodies, str):
            bodies = (bodies,)
        self.bodies = None if bodies is None else tuple(bodies)


class FamilyBodyProperties(BodyPropertiesContract):
    backend_label: str

    def __init__(self, world, name: str, **config):
        if config:
            raise ValueError(f"{self.backend_label}: unknown BodyProperties options {sorted(config)}")
        self.world, self.name = world, name
