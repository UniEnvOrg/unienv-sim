"""Build worlds and environments from scene and plugin contracts."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal, get_args

import numpy as np
from unienv_interface.utils.control_util import is_integer_multiple
from unienv_interface.world import CombinedWorldNode, WorldEnv, WorldNode

from ..assets._loss_policy import ASSET_RULES
from ..assets._source_selection import consumer_keys, installed_keys
from ..assets.asset import Asset, Assets
from ..assets.convert import AssetError
from ..assets.runtime_overrides import bind_overrides, validate_distributions
from ..errors import UnsupportedError, unsupported
from ..plugins._config import load_config
from ..plugins.upstream import version_report
from ..remote.launch import HostConfig, by_backend
from ..scene.alternatives import Alternatives, SelectionError, check_override_keys
from ..scene.contributions import SceneContributions, SceneOpenError
from ..scene.intrinsics import resolve_intrinsics_presets
from ..scene.sample import _mask_ids
from ..scene.spec import CameraOutput, SceneSpec, _group_physics_options
from ..state._arrays import to_numpy
from ..state.layout import slot_entity, split_slot_assets
from ..viz.api import Viz
from ._build_report import (
    DEFORMABLE_RULES,
    OUTPUT_RULES,
    OVERRIDE_RULES,
    WORLD_RULES,
    BuildReport,
    output_id,
)
from ._native_elements import plan_native
from .backdrop import BACKDROP, instance_backdrop, resolve_backdrop
from .capabilities import resolve_slot_modes
from .graphics import device_kind
from .lighting import resolve
from .native_options import physics_options, validate_sections
from .native_options import render_groups as resolve_native_render
from .pipeline import RenderPipeline, _routes
from .sim_world import SimWorld


def _unique(names, what):
    if any(not name or name in {"_lighting", "_physics", "_native", "_render", BACKDROP} for name in names):
        raise ValueError(f"Empty or reserved {what} name")
    if len(set(names)) != len(names):
        raise ValueError(f"Duplicate {what} names: {names}")


def _key(name, what):
    if not isinstance(name, str) or not name or "/" in name or "." in name:
        raise ValueError(f"Invalid {what} key {name!r}: expected a nonempty name without '/' or '.'")


def _sources(scene, *, physics=None):
    from ..assets.deformables import prepare_deformable_asset, validate_deformable

    entities = (*scene.robots, *scene.objects)
    refs = [(s.name, s) for s in entities]
    for slot in scene.slots:
        refs.extend((f"{slot.name}/{obj.name}", obj) for obj in slot.choices)
    _unique([name for name, _ in refs] + [s.name for s in (*scene.slots, *scene.deformables)], "asset entity")
    assets = {}
    paths = {}
    for name, entity in refs:
        try:
            if isinstance(entity.asset, Asset):
                asset = entity.asset
            elif isinstance(entity.asset, (str, Path)):
                # Repeated instances share the parsed source. Apply their own
                # overrides below, and start fresh on every new scene freeze.
                source = Path(entity.asset).expanduser().absolute()
                if source not in paths:
                    paths[source] = Asset.load(entity.asset)
                asset = paths[source]
            else:
                asset = Asset.load(entity.asset)
        except AssetError as exc:
            if physics is None:
                raise
            item = ASSET_RULES.decide("asset.source_unavailable", f"entity/{name}", subject=name,
                                      detail=str(exc), consumer=f"{physics}:physics", role="physics")
            raise SelectionError(str(item), items=(item,)) from exc
        patch = getattr(entity, "overrides", None)
        assets[name] = asset = asset.with_overrides(patch) if patch is not None else asset
        if not getattr(entity, "fixed", getattr(entity, "fixed_base", False)):
            loose = asset.ir.provenance.mesh if asset.ir.provenance is not None else None
            if loose is not None and (loose.collision == "mesh" or any(link.inertial is None for link in asset.ir.links)):
                raise ValueError(f"{name!r}: a loose mesh with triangle collision or no solid inertia must be fixed; "
                                 "use convex collision and a closed surface for a movable object")
    for deformable in scene.deformables:
        assets[deformable.name] = asset = prepare_deformable_asset(deformable)
        validate_deformable(deformable, asset.ir, assets, {e.name for e in entities})
    return assets


def _assets(assets, backend, role, *, variant=None, authored_materials=False):
    result, handles = {}, {}
    for name, asset in assets.items():
        # Within one consumer the same Asset has identical selection, target
        # versions and overrides. Build a handle once for its instances.
        key = id(asset)
        if key not in handles:
            handles[key] = (asset.handle(backend, role, variant=variant)
                            if variant and (asset.needs_variant_resolution or authored_materials)
                            else asset.handle(backend, role))
        result[name] = handles[key]
    return Assets(result, role)


def _ranked_render_assets(assets, backend, caps, variants, default, backdrops):
    """Resolve before simulator init, grouping variants that can share one visual build."""
    variants = tuple(variants) or (default,)
    if default in variants:
        variants = (default, *(v for v in variants if v != default))
    by_variant = {v: _assets(assets, backend, "render", variant=v,
                             authored_materials=caps.for_variant(v).resolve_authored_materials) for v in variants}
    groups = {}
    for variant, handles in by_variant.items():
        signature = []
        for entity, handle in handles.items():
            if handle.needs_variant_resolution:
                handle.prepare()
                signature.append(handle._representation())
        backdrop = backdrops.get(variant)
        if backdrop is not None:
            # An instance shares its static geometry across variants. HDRIs are
            # already materialized separately by each variant's lighting plan.
            geometry = instance_backdrop(backdrop)
            signature.append(backdrop.selection.index if "mesh_pose" in geometry or "splat" in geometry else None)
            if backdrop.handle is not None:
                signature.append(backdrop.handle._representation())
                handles = by_variant[variant] = Assets({**handles, BACKDROP: backdrop.handle}, "render")
        groups.setdefault(tuple(signature), []).append(variant)
    return tuple(tuple(group) for group in groups.values()), by_variant


def _refuse(rules, rule, subject, message, *, consumer, role):
    raise unsupported(rules, rule, subject, message, consumer=consumer, role=role)


def _physics_checks(scene, spec, num_envs, device):
    caps = spec.physics.capabilities
    if num_envs > 1 and caps.parallel_envs == "single":
        _refuse(WORLD_RULES, "world.batch.unsupported", "world/environments",
                f"Backend {spec.name!r} supports only one environment", consumer=f"{spec.name}:physics", role="physics")
    if device is not None:
        kind = device_kind(device)
        if kind not in caps.devices:
            _refuse(WORLD_RULES, "world.device.unsupported", "world/device",
                    f"Backend {spec.name!r} does not support device {device!r}; offers {caps.devices}",
                    consumer=f"{spec.name}:physics", role="physics")
    for slot in scene.slots:
        if not slot.choices:
            raise ValueError(f"Slot {slot.name!r} needs at least one choice")
        _unique([c.name for c in slot.choices], f"{slot.name} choice")
    def refuse_deformable(entity, message):
        item = DEFORMABLE_RULES.decide("deformable.unsupported", f"deformable/{entity.name}", subject=entity.name,
                                       consumer=f"{spec.name}:physics", role="physics", detail=message)
        raise UnsupportedError(message, items=(item,))

    for entity in scene.deformables:
        from ..assets.deformables import validate_deformable_spec

        validate_deformable_spec(entity)
        kind = entity.representation
        if kind == "particles":
            if entity.particle_kind not in caps.particles:
                refuse_deformable(entity, f"Backend {spec.name!r}: {entity.particle_kind} particles needed by {entity.name!r}")
        elif kind not in caps.deformables:
            refuse_deformable(entity, f"Backend {spec.name!r}: {kind} deformables needed by {entity.name!r}")
        for enabled, feature in ((entity.attachments, "attachments"), (entity.self_collision, "self_collision"),
                                 (entity.coupling == "one_way", "one_way")):
            if enabled and kind not in getattr(caps, f"deformable_{feature}"):
                refuse_deformable(entity, f"Backend {spec.name!r}: {kind} {feature} needed by {entity.name!r}")



class _ComposedWorld:
    """Stable world identity while the scene is open; dispatch once to the selected plugin at freeze."""

    def __init__(self, scene, spec, num_envs, device, compose, hosted_physics, default_renderer=None):
        # Names private to the proxy must not shadow plugin fields (e.g. Genesis
        # also has `_scene`, and MuJoCo has `_spec`). After freeze, components
        # write and read the same backend fields whether using the proxy or the
        # concrete world supplied to a native handler.
        self._composed_scene = SceneContributions(scene)
        self._composed_hosted = hosted_physics
        self._composed_spec, self._composed_build, self._composed_world = spec, compose, None
        self._composed_nenv, self._composed_device = num_envs, device
        self._composed_viz = Viz(num_envs)
        self._composed_sensor_choices = {}
        self._composed_scene_checks = []
        self._composed_sensor_nodes = {}
        self._composed_report = BuildReport()
        self._composed_default_renderer = default_renderer

    @property
    def hosted_physics(self):
        if self._composed_world is None:
            return self._composed_hosted
        return getattr(self._composed_world, "hosted_physics", False)

    @property
    def __class__(self):
        world = self._composed_world
        return type(world) if world is not None else SimWorld

    @property
    def scene(self):
        return self._composed_scene

    @property
    def backend_name(self):
        return self._composed_spec.name

    @property
    def capabilities(self):
        return self._composed_spec.physics.capabilities

    @property
    def batch_size(self):
        return self._composed_nenv

    @property
    def device(self):
        world = self._composed_world
        return self._composed_device if world is None else world.device

    @property
    def viz(self):
        return self._composed_viz

    @property
    def scene_frozen(self):
        return self.scene.frozen

    def _composed_backends(self):
        names = [self.backend_name, self._composed_default_renderer]
        names.extend(route.partition(".")[0] for camera in self.scene.cameras for route in camera.outputs.values()
                     if route and route != "overlay")
        return tuple(dict.fromkeys(name for name in names if name is not None))

    def freeze_scene(self):
        if self._composed_world is None:
            ledger = self._composed_report
            ledger.begin()
            try:
                world = self._composed_build(self.scene.snapshot(), self._composed_scene_checks,
                                             self._composed_sensor_choices, self._composed_sensor_nodes, ledger)
                world._parity = ledger
                world._plan_deformables()
            except Exception as exc:
                ledger.fail("freeze", exc)
                exc.build_report = ledger.snapshot()
                raise
            ledger.status = "frozen"
            self.viz._camera_debug = world.viz._camera_debug
            self.viz._enabled |= self.viz._camera_debug
            world.viz = self.viz
            world._sensor_choices = self._composed_sensor_choices
            self.scene._freeze(world.scene)
            self._composed_world = world
            self._composed_build = None
            self._composed_scene_checks.clear()

    def build_report(self):
        if self._composed_world is None:
            return self._composed_report.snapshot()
        return self._composed_world.build_report()

    def _build_stage(self, stage, kwargs):
        try:
            return getattr(self._composed_world, stage)(**kwargs)
        except Exception as exc:
            ledger = self._composed_report
            ledger.fail(stage, exc)
            exc.build_report = self.build_report()
            raise

    def reload(self, **kwargs):
        self.freeze_scene()
        return self._build_stage("reload", kwargs)

    def reload_stage2(self, **kwargs):
        return self._build_stage("reload_stage2", kwargs)

    def after_reload(self, **kwargs):
        return self._build_stage("after_reload", kwargs)

    def close(self):
        if self._composed_world is not None:
            return self._composed_world.close()

    def __getattr__(self, name):
        if name.startswith(("__", "_composed_")):
            raise AttributeError(name)
        world = self._composed_world
        if world is not None:
            return getattr(world, name)
        if name == "_sensor_choices":
            return self._composed_sensor_choices
        if name == "_scene_checks":
            return self._composed_scene_checks
        raise SceneOpenError(f"Cannot read world.{name}: the scene is still open; "
                             "spaces and runtime properties depend on the complete scene. "
                             "Call freeze_scene() or make_env() first.")

    def __setattr__(self, name, value):
        if name.startswith("_composed_"):
            object.__setattr__(self, name, value)
        elif self._composed_world is None or isinstance(getattr(type(self), name, None), property):
            raise AttributeError(f"Cannot assign world.{name}; use the scene contribution methods for structural edits")
        else:
            setattr(self._composed_world, name, value)

    def __delattr__(self, name):
        if name.startswith("_composed_") or self._composed_world is None:
            object.__delattr__(self, name)
        else:
            delattr(self._composed_world, name)


def _check_world_class(world_class, spec, modes):
    if not issubclass(world_class, SimWorld):
        raise TypeError(f"{spec.physics.world} must implement SimWorld")
    if spec.physics.world_type == "funcworld":
        from unienv_interface.world import FuncWorldBasedWorld

        if not issubclass(world_class, FuncWorldBasedWorld):
            raise TypeError(f"{spec.physics.world} must expose its FuncWorld through FuncWorldBasedWorld")
    if "park" in modes.values() and world_class.park_slot_choice is SimWorld.park_slot_choice:
        raise ValueError(f"Backend {spec.name!r} declares but does not implement park-mode slots")


@dataclass(frozen=True)
class _HostPlacement:
    physics: HostConfig | None
    physics_render: HostConfig | None
    default_render: str | None
    requested_render: HostConfig | str | Mapping | None
    configured: Mapping

    def renderer(self, name, physics):
        if name == physics:
            return self.physics_render
        return by_backend(name, self.requested_render if name == self.default_render else None,
                          configured=self.configured)


def _resolve_host_placement(spec, render, physics_host, render_host):
    configured = load_config().get("hosting", {})
    if render is False:
        default = None
    else:
        default = render if render is not None else (spec.name if spec.render else None)
    physics = by_backend(spec.name, physics_host, configured=configured)
    fused = (by_backend(spec.name, render_host if default == spec.name else None, configured=configured)
             if spec.render else None)
    return _HostPlacement(physics, fused, default, render_host, configured)


def make_world(
    scene: SceneSpec,
    *,
    physics: str,
    render: str | Literal[False] | None = None,
    num_envs: int = 1,
    device: Any = None,
    seed: int | None = None,
    physics_host: HostConfig | str | Mapping[str, Any] | None = None,
    render_host: HostConfig | str | Mapping[str, Any] | None = None,
    render_mask: Any = None,
    options: Mapping[str, Any] | None = None,
    render_options: Mapping[str, Mapping[str, Any]] | None = None,
) -> SimWorld:
    """Open a scene for contributions without importing a simulator implementation.

    ``render`` is the default backend (omitted: use physics if it has a render role;
    ``False``: no default renderer).
    Camera outputs can select additional backends or renderer variants. The world
    freezes on ``freeze_scene()``, ``make_env`` or the first reload; validation runs then.
    ``render_options`` is keyed by backend; its ``graphics`` and ``device`` select drawing
    paths independently of the array ``device``. Use ``physics_host`` / ``render_host`` or
    ``[hosting.<backend>]`` in ``unienv_sim.toml`` to host a role remotely.
    """
    from ..plugins.registry import backends, get_backend

    if not isinstance(num_envs, (int, np.integer)) or num_envs < 1:
        raise ValueError("num_envs must be a positive integer")
    discovered = backends()
    spec = get_backend(physics, _installed=discovered)
    if not spec.physics:
        raise ValueError(f"Backend {physics!r} has no physics role")
    options = dict(options or {})

    # Snapshot placement before nodes pick their providers. New camera routes at
    # freeze resolve against the same configuration, even after cwd/file changes.
    placement = _resolve_host_placement(spec, render, physics_host, render_host)

    def compose(snapshot, checks, sensor_choices, sensor_nodes, ledger):
        return _compose(snapshot, spec=spec, discovered=discovered, num_envs=num_envs, device=device, seed=seed,
                        placement=placement, render_mask=render_mask,
                        options=options, render_options=render_options, checks=checks, sensor_choices=sensor_choices,
                        sensor_nodes=sensor_nodes, ledger=ledger)

    return _ComposedWorld(scene, spec, num_envs, device, compose,
                          placement.physics is not None or placement.physics_render is not None,
                          placement.default_render)


def _compose(scene, *, spec, discovered, num_envs, device, seed, placement, render_mask, options,
             render_options, checks, sensor_choices, sensor_nodes, ledger=None, playback_modes=None):
    from ..plugins.registry import _load, get_backend

    ledger = BuildReport() if ledger is None else ledger
    physics = spec.name
    if not np.isfinite(scene.control_dt) or scene.control_dt <= 0:
        raise ValueError("Scene control_dt must be finite and positive")
    _unique([*scene.entity_names(), *(s.name for s in scene.cameras), *(s.name for s in scene.splats)], "scene")
    for name in scene.entity_names():
        _key(name, "entity")
    for slot in scene.slots:
        for choice in slot.choices:
            _key(choice.name, f"slot {slot.name!r} choice")
    for camera in scene.cameras:
        _key(camera.name, "camera")
        for output in camera.outputs:
            _key(output, f"camera {camera.name!r} output")
            if output not in get_args(CameraOutput):
                raise ValueError(f"Camera {camera.name!r}: unknown output {output!r}")
    if playback_modes is None:
        _physics_checks(scene, spec, num_envs, device)
        modes = resolve_slot_modes(scene, spec.physics.capabilities, physics)
    else:
        modes = playback_modes

    scene = resolve_intrinsics_presets(scene)
    default = placement.default_render
    render_specs = {}
    if default is not None:
        try:
            render_specs[default] = get_backend(default, _installed=discovered)
        except ValueError as exc:
            _refuse(OUTPUT_RULES, "output.instance.unsupported", f"renderer/{default}",
                    str(exc), consumer=default, role="render")
    for camera in scene.cameras:
        if camera.period is not None and (not np.isfinite(camera.period) or camera.period < scene.control_dt):
            raise ValueError(f"Camera {camera.name!r} period must be at least one control step")
        if min(camera.resolution) <= 0:
            raise ValueError(f"Camera {camera.name!r} resolution must be positive")
        for output, selector in camera.outputs.items():
            if selector is not None and selector != "overlay":
                name = selector.partition(".")[0]
                if name not in render_specs:
                    try:
                        render_specs[name] = get_backend(name, _installed=discovered)
                    except ValueError as exc:
                        _refuse(OUTPUT_RULES, "output.instance.unsupported", output_id(camera.name, output),
                                f"Camera {camera.name!r}: {exc}", consumer=selector, role="render")
    for name, r in render_specs.items():
        if not r.render:
            _refuse(OUTPUT_RULES, "output.instance.unsupported", f"renderer/{name}",
                    f"Backend {name!r} has no render role", consumer=name, role="render")
        if name == physics:
            if r.render.renderer != spec.physics.world:
                _refuse(OUTPUT_RULES, "output.instance.unsupported", f"renderer/{name}",
                        f"Backend {name!r} must declare one implementation class for fused roles", consumer=name, role="render")
            if device is not None and device_kind(device) not in r.render.capabilities.output_devices:
                _refuse(OUTPUT_RULES, "output.device.unsupported", f"renderer/{name}",
                        f"Backend {name!r} cannot return fused output arrays on {device!r}; "
                        f"offers {r.render.capabilities.output_devices}", consumer=name, role="render")
    capabilities = {name: r.render.capabilities for name, r in render_specs.items()}
    # Until the world exists masks are host data. Device masks are materialized
    # only for this one setup-time capability check.
    if render_mask is not None and hasattr(render_mask, "__dlpack__") and not isinstance(render_mask, np.ndarray):

        rows = to_numpy(render_mask)
    else:
        rows = render_mask
    routes = _routes(scene, capabilities, default, num_envs, fused=physics, split_count=len(_mask_ids(rows, num_envs)),
                     fused_device=device_kind(device) if device is not None else None)
    override_keys = installed_keys({name: status.spec for name, status in discovered.items()})
    if isinstance(scene.lighting, Alternatives) and scene.lighting.overrides:
        check_override_keys(scene.lighting, override_keys,
                            what="lighting")
    if scene.backdrop is not None:
        if not isinstance(scene.backdrop, Alternatives):
            raise TypeError("SceneSpec.backdrop must be Alternatives or None")
        check_override_keys(scene.backdrop, override_keys,
                            what="backdrop")
    plans = {}
    # Build the recipe for each routed variant before importing either simulator role.
    variants = {route for outputs in routes.values() for route in outputs.values() if route is not None}
    for name, variant in sorted(variants):
        caps = capabilities[name]
        consumer = f"{name}.{variant}"
        families = tuple(f for f in render_specs[name].families if f != name)
        keys = consumer_keys(name, "render", families, variant)
        plans.setdefault(name, {})[variant] = resolve(scene.lighting, caps.for_variant(variant).lighting,
                                                     consumer=consumer, override_keys=keys, num_envs=num_envs)
    p_host = placement.physics
    if placement.requested_render is not None and default is None:
        raise ValueError("render_host needs a default render backend")
    r_hosts = {name: placement.renderer(name, physics) for name in render_specs}
    if r_hosts.get(physics) is not None:
        if p_host is not None and r_hosts[physics] != p_host:
            _refuse(WORLD_RULES, "world.host.conflict", "world/host",
                    "Fused physics and render roles must use the same host", consumer=physics, role="physics")
        p_host = r_hosts[physics]
    if spec.physics.world_type not in {"world", "funcworld"}:
        _refuse(WORLD_RULES, "world.adapter.unsupported", "world/adapter",
                f"Backend {physics!r}: {spec.physics.world_type!r} SimWorld adapter is not implemented",
                consumer=physics, role="physics")

    from .graphics import configure_graphics

    render_options = {} if render_options is None else render_options
    if not isinstance(render_options, Mapping) or any(not isinstance(v, Mapping) for v in render_options.values()):
        raise ValueError("render_options must map backend names to renderer options")
    if unknown := render_options.keys() - render_specs.keys():
        raise ValueError(f"render_options names unknown renderer backends: {sorted(unknown)}")
    physics_backends = _group_physics_options(scene.physics.backends)
    if physics_backends is not scene.physics.backends:
        scene = replace(scene, physics=replace(scene.physics, backends=physics_backends))
    merged, option_overrides, physics_sections = physics_options(spec, physics_backends, options)
    validate_sections("render", scene.render.backends)
    native_render, render_sections = {}, {}
    for name, rs in render_specs.items():
        requested, dispositions = resolve_native_render(rs, scene.render.backends, (v for b, v in variants if b == name))
        native_render.update({(name, variant): values for variant, values in requested.items()})
        render_sections.update({(name, variant): row for variant, row in dispositions.items()})
    assets = _sources(scene, physics=physics)
    if spec.physics.validate_scene is not None:
        _load(spec.physics.validate_scene)(scene, _assets(assets, physics, "physics"))
    from ..assets.materials import replacements, validate_replacement

    if any(asset.needs_variant_resolution for asset in assets.values()):
        # A native USD runtime may need to initialize before an eager asset
        # conversion loads an incompatible USD library in the same process.
        for name, selection in {**render_specs, physics: spec}.items():
            host = p_host if name == physics else r_hosts[name]
            if host is None and selection.prepare_assets is not None:
                _load(selection.prepare_assets)(device=device)
    for entity, asset in assets.items():
        for selector, material in replacements(asset.overrides):
            what = f"{entity}: material override {selector}"
            validate_replacement(material, what)
            check_override_keys(material, override_keys, what=what)
        if playback_modes is None:
            try:
                validate_distributions(asset.overrides, entity, physics, spec.physics.capabilities.per_env_overrides)
            except ValueError as exc:
                ledger.add(OVERRIDE_RULES.decide("override.unsupported", f"entity/{entity}", subject=entity,
                                                 detail=str(exc), consumer=f"{physics}:physics", role="physics"))
                raise
    handles = {name: (_assets(assets, name, "physics"), _assets(assets, name, "render"))
               for name in sorted({physics, *render_specs})}
    for entity, handle in handles[physics][0].items():
        if playback_modes is None and (assets[entity].has_alternatives or not spec.physics.asset_targets):
            try:
                handle.prepare()
            except SelectionError as exc:
                items = tuple(replace(item, subject_id=f"entity/{entity}/{item.subject_id}") for item in exc.items)
                raise SelectionError(f"Asset for {entity!r}: {exc}", items=items) from exc
    backdrop_plans, backdrop_assets = {}, {}
    if scene.backdrop is not None:
        outputs_by_route = {}
        for route_outputs in routes.values():
            for output, route in route_outputs.items():
                if route is not None:
                    outputs_by_route.setdefault(route, set()).add(output)
            if "rgb_debug" in route_outputs and route_outputs["rgb_debug"] is None:
                # An RGB-only backdrop cannot be composed against unrelated depth.
                outputs_by_route[route_outputs["rgb"]].add("rgb_debug")

        def backdrop_asset(option):
            if id(option) not in backdrop_assets:
                backdrop_assets[id(option)] = option.asset if isinstance(option.asset, Asset) else Asset.load(option.asset)
            return backdrop_assets[id(option)]

        for (name, variant), outputs in sorted(outputs_by_route.items()):
            spec_for = render_specs[name]
            caps = capabilities[name]
            plan = resolve_backdrop(scene.backdrop, caps.for_variant(variant), plans[name][variant],
                                    backend=name, variant=variant, keys=consumer_keys(name, "render", spec_for.families, variant),
                                    outputs=outputs, asset_for=backdrop_asset)
            backdrop_plans.setdefault(name, {})[variant] = plan
            if background := instance_backdrop(plan).get("background"):
                plans[name][variant] = replace(plans[name][variant], backdrop_background=background)
    render_asset_variants, render_groups = {}, {}
    if (backdrop_plans or any(asset.needs_variant_resolution for asset in assets.values())
            or any(c.resolve_authored_materials for caps in capabilities.values() for c in (caps, *caps.variants.values()))):
        for name, caps in capabilities.items():
            if name not in plans and not any(a.needs_variant_resolution for a in assets.values()):
                continue
            groups, by_variant = _ranked_render_assets(assets, name, caps, tuple(plans.get(name, {})),
                                                      caps.renderers[0], backdrop_plans.get(name, {}))
            handles[name] = (handles[name][0], by_variant[groups[0][0]])
            render_asset_variants[name], render_groups[name] = by_variant, groups
    def refuse_asset(feature, entity, message):
        item = ASSET_RULES.decide(f"asset.{feature}.unsupported", f"entity/{entity}", subject=entity,
                                  detail=message, consumer=f"{physics}:physics", role="physics")
        raise UnsupportedError(message, items=(item,))

    for entity, handle in handles[physics][0].items():
        ir = handle.ir
        caps = spec.physics.capabilities
        missing = sorted({joint.type for joint in ir.movable_joints} & caps.unsupported_internal_joints)
        if missing:
            refuse_asset("joint_type", entity,
                         f"Backend {physics!r}: unsupported internal joint coordinates {missing} in {entity!r}")
        for feature, label, have, wanted in (
            ("actuator", "actuator", caps.actuator_kinds, {a.kind for a in ir.actuators}),
            ("loop_closure", "loop closure", caps.loop_closure_kinds, {c.kind for c in ir.loop_closures}),
            ("tendon", "tendon", caps.tendon_kinds, {"fixed"} if ir.tendons else set()),
        ):
            if have is not None and (missing_kinds := wanted - have):
                if not have and feature != "actuator":
                    refuse_asset(feature, entity, f"Backend {physics!r}: {feature}s needed by {entity!r}")
                refuse_asset(feature, entity,
                             f"Backend {physics!r}: unsupported {label} kinds {sorted(missing_kinds)} in {entity!r}")
    override_plans = {entity: bind_overrides(handle.ir, assets[entity].overrides, entity)
             for entity, handle in handles[physics][0].items()} if playback_modes is None else {}
    split = split_slot_assets(scene, handles[physics][0])
    _unique([*scene.entity_names(), *(camera.name for camera in scene.cameras), *(s.name for s in scene.splats),
             *(element.name for element in scene.native_elements),
             *(slot_entity(slot.name, obj.name) for slot in scene.slots if slot.name in split for obj in slot.choices)],
            "scene/state entity")

    fused_variants = render_groups[physics][0] if physics in render_groups else None
    for element in scene.native_elements:
        _key(element.name, "native element")
        if (p_host is not None or any(host is not None for host in r_hosts.values())) and not element.recordable:
            _refuse(WORLD_RULES, "world.host.non_recordable", f"native_element/{element.name}",
                    f"Native element {element.name!r} (owner {scene.owners[element.name]!r}) "
                    "is non-recordable and cannot be sent to a simulator host",
                    consumer=element.backend,
                    role="render" if "." in element.backend or element.backend.endswith(":render") else "physics")
    native_plan, native_report = plan_native(scene, spec, render_specs, variants, fused_variants=fused_variants,
                                             resolve_handlers=p_host is None)
    split_native = {}
    for item in native_plan:
        element, _, role, variant, _ = item
        consumer = native_report[element.name]["consumer"]
        if role == "render" and (consumer != f"{physics}.{variant}" or
                                 (fused_variants is not None and variant not in fused_variants)):
            split_native.setdefault(consumer, []).append(item)
    native_plan = [item for item in native_plan if native_report[item[0].name]["consumer"] not in split_native]
    for check in checks:
        check(scene, handles[physics][0])
    for name, groups in render_groups.items():
        host = p_host if name == physics else r_hosts[name]
        if len(groups) > 1 and host is not None and host.address is not None:
            _refuse(OUTPUT_RULES, "output.host.variants", f"renderer/{name}",
                    f"Ranked sources or backdrops for {name!r} require separate renderer instances; "
                    "use a launching HostConfig instead of one attached host address", consumer=name, role="render")

    # Validate backend-wide settings before narrowing them to the variants an
    # instance actually serves. A launched host may have different hardware.
    paths, instance_options, group_variants = {}, {}, {}
    for name, rs in render_specs.items():
        caps = rs.render.capabilities
        active = {v: caps.for_variant(v) for b, v in sorted(variants) if b == name}
        settings = dict(render_options.get(name, {}))
        for key in ("graphics", "device"):
            if isinstance(value := settings.get(key), Mapping) and (unknown := value.keys() - active.keys()):
                raise ValueError(f"{name}: render_options {key!r} names unrouted variants {sorted(unknown)}")
        host = p_host if name == physics else r_hosts[name]
        for i, group in enumerate(render_groups.get(name, (tuple(active),))):
            selected = {v: active[v] for v in group if v in active}
            local_options = {k: ({v: value[v] for v in selected if v in value}
                                 if k in {"graphics", "device"} and isinstance(value, Mapping) else value)
                             for k, value in settings.items()}
            instance_options[name, i], group_variants[name, i] = local_options, tuple(selected)
            if host is None:
                setup = _load(rs.render.graphics_setup) if selected and rs.render.graphics_setup else configure_graphics
                paths[name, i] = setup(name, selected, local_options)

    report_providers = tuple(_load(provider) for provider in dict.fromkeys(
        backend.report_sections for backend in (spec, *render_specs.values())) if provider is not None)
    roles = frozenset() if playback_modes is not None else frozenset(
        {"physics", "render"} if physics in render_specs else {"physics"})
    if p_host is None:
        world_class = _load(spec.physics.world)
        if playback_modes is None:
            _check_world_class(world_class, spec, modes)
        world = world_class(scene, num_envs=num_envs, device=device, seed=seed, options=merged)
    else:
        from ..remote.proxy import RemoteSimWorld
        from ..remote.sensors import attach_hosted_node

        world = RemoteSimWorld(spec, p_host, scene, roles=roles, num_envs=num_envs, device=device, seed=seed, options=merged,
                               render_options=instance_options.get((physics, 0)), graphics_variants=group_variants.get((physics, 0), ()),
                               sensor_choices=sensor_choices)
    renderers, routed_renderers, extra_render_assets = {}, {}, {}
    try:
        if roles:
            world._upstream_versions = version_report(spec, getattr(world, "_target_versions", None))
        world.roles = roles
        world.backend_name = physics
        world._native_plan, world._native_report = native_plan, native_report
        world._recorded_option_overrides = option_overrides
        world._physics_option_sections = physics_sections
        world._render_option_sections = render_sections
        if getattr(world, "capabilities", None) != spec.physics.capabilities:
            world.capabilities = spec.physics.capabilities
        world.slot_modes = world.sampler.slot_modes = modes
        world._override_plans = override_plans
        world.sampler.asset_overrides = {entity: asset.overrides for entity, asset in assets.items()}
        if (world.world_timestep is None or not np.isfinite(world.world_timestep) or world.world_timestep <= 0
                or not is_integer_multiple(scene.control_dt, world.world_timestep)):
            _refuse(WORLD_RULES, "world.timestep.unsupported", "world/timestep",
                    f"Backend {physics!r} timestep {world.world_timestep} does not divide {scene.control_dt}",
                    consumer=physics, role="physics")
        world.physics_assets, world.visual_assets = handles[physics]
        world._configure_slot_layouts(split)
        for name, r in render_specs.items():
            host = p_host if name == physics else r_hosts[name]
            groups = render_groups.get(name, (group_variants[name, 0],))
            for i, group in enumerate(groups):
                active = group_variants[name, i]
                rc = r.render.capabilities
                output_devices = set.intersection(*(set(rc.for_variant(v).output_devices) for v in active)) if active else rc.output_devices
                output_device = device if device is None or device_kind(device) in output_devices else None
                if name == physics and not i:
                    renderer = world
                elif host is None:
                    factory = _load(r.render.standalone_renderer or r.render.renderer)
                    renderer = factory(num_envs=num_envs, device=output_device)
                else:
                    from ..remote.proxy import RemoteRenderer

                    renderer = RemoteRenderer(r, host, scene, num_envs=num_envs, device=output_device,
                                              render_options=instance_options[name, i], graphics_variants=active)
                if renderer is not world:
                    if i == 0:
                        world._upstream_versions.update(version_report(r, getattr(renderer, "_target_versions", None)))
                    renderer.backend_name = name
                    renderer._native_plan = [item for variant in group for item in split_native.get(f"{name}.{variant}", ())]
                    renderer._native_report = {item[0].name: native_report[item[0].name] for item in renderer._native_plan}
                if host is None:
                    renderer.graphics_paths = paths[name, i]
                renderer.render_options = instance_options[name, i]
                renderer._requested_render_options = {v: native_render[name, v] for v in active}
                renderer._backdrop_geometry = {key: value for key, value in instance_backdrop(
                    backdrop_plans.get(name, {}).get(group[0]) if group else None).items() if key != "background"}
                if not i:
                    renderers[name] = renderer
                else:
                    extra_render_assets[renderer] = (handles[name][0], render_asset_variants[name][group[0]])
                routed_renderers.update({(name, variant): renderer for variant in group})
        world.render_pipeline = RenderPipeline(world, renderers, render_mask=render_mask,
                                               default=default, capabilities=capabilities, assets=handles, lighting=plans,
                                               asset_variants=render_asset_variants, routed_renderers=routed_renderers,
                                               extra_render_assets=extra_render_assets, backdrops=backdrop_plans)
    except BaseException:
        for renderer in (*renderers.values(), *extra_render_assets):
            if renderer is not world:
                renderer.close()
        world.close()
        raise
    if p_host is not None:
        for node in sensor_nodes.values():
            attach_hosted_node(node)
    for provider in report_providers:
        ledger.add_section_provider(provider)
    return world


class _SimWorldEnv(WorldEnv):
    def __init__(self, world, node, recorders=(), *, defer_targets=False, return_state=False):
        super().__init__(world, node)
        self._recorders = recorders
        self._defer_targets, self._return_state = defer_targets, return_state
        self._inside_reset = False
        self._initializing_spaces = True
        self._first_observation = True
        self._initial_observation_mask = None
        try:
            self.reload()
        except Exception:
            self.close()
            raise
        finally:
            self._initializing_spaces = False

    def _read_reset_result(self, mask=None):
        if self._initializing_spaces:
            # Compile and run the node setup hooks, but do not render or read observations.
            return None, None, {}
        return super()._read_reset_result(mask if self._initial_observation_mask is None else
                                          self._initial_observation_mask)

    def reset(self, *, mask=None, seed=None, reload=False, **kwargs):
        rebuilt = reload and mask is None
        self._inside_reset = True
        try:
            if not self._first_observation:
                result = super().reset(mask=mask, seed=seed, reload=reload, **kwargs)
            elif seed is not None or reload or kwargs:
                # The first seeded reset rebuilds the full batch, then slices outputs.
                self._initial_observation_mask = mask
                try:
                    result = self.reload(seed=seed, **kwargs)
                    rebuilt = True
                finally:
                    self._initial_observation_mask = None
            else:
                result = self._read_reset_result(mask)
            self._first_observation = False
        finally:
            self._inside_reset = False
        for recorder in self._recorders:
            recorder._reset(self, None if rebuilt else mask, rebuilt=rebuilt, seed=seed)
        return result

    def reload(self, **kwargs):
        try:
            result = super().reload(**kwargs)
        except Exception as exc:
            concrete = self.world._composed_world if isinstance(self.world, _ComposedWorld) else self.world
            if concrete is not None and concrete._parity.status != "failed":
                concrete._parity.fail("node_setup", exc)
                exc.build_report = concrete.build_report()
            raise
        if not self._initializing_spaces:
            self._first_observation = False
            if not self._inside_reset:
                mask = kwargs.get("mask")
                for recorder in self._recorders:
                    recorder._reset(self, mask, rebuilt=mask is None, seed=kwargs.get("seed"))
        return result

    def step(self, action):
        if self.world.viz.enabled:
            self.world.viz.end_frame()
        copies = [recorder._before_step(self, action) for recorder in self._recorders]
        with self.world.control_interval(self._n_world_substeps, self._update_dt,
                                         defer_targets=self._defer_targets, return_state=self._return_state):
            result = super().step(action)
        for recorder, recorded_action in zip(self._recorders, copies):
            recorder._step(recorded_action, result)
        return result

    def close(self):
        try:
            for recorder in self._recorders:
                recorder._close_episodes()
        finally:
            super().close()


def make_env(world: SimWorld, nodes: Iterable[WorldNode], *, render_mode: str | None = "auto",
             direct_return: bool = True) -> WorldEnv:
    """Build the world and node spaces at the scene control rate without reading observations.

    Following UniEnvPy, a single observation/action node's space and values are
    returned directly by default. Set ``direct_return=False`` to keep node names.
    Pass the initial seed to :func:`make_world` to avoid rebuilding on a seeded first reset.
    A task's ``success`` info remains promoted in either mode.
    """
    from ..nodes.native import compose_nodes
    from ..nodes.task import TaskNode

    if isinstance(world, _ComposedWorld):
        matching = world._composed_backends()
    else:
        matching = (world.backend_name, *(world.render_pipeline.renderers if world.render_pipeline else ()))
    accepted, native_report, host_placements = compose_nodes(world, nodes, matching)
    if getattr(world, "hosted_physics", False):
        from ..components.base import Component
        from ..remote.components import is_hosted_safe

        for node in accepted:
            for component in node.get_nodes_by_type(Component):
                if component.role == "physics" and not is_hosted_safe(component):
                    _refuse(WORLD_RULES, "world.component.local_only", f"component/{component.kind}",
                            f"{world.backend_name}: {component.kind} provider is local-only; "
                            "resolve_component(world, kind) selects a hosted provider when available",
                            consumer=world.backend_name, role="physics")
    tasks = [task for node in accepted for task in node.get_nodes_by_type(TaskNode)]
    if len(tasks) > 1:
        raise ValueError("Exactly one TaskNode may own info['success']")
    if isinstance(world, _ComposedWorld):
        world.freeze_scene()
    if host_placements:
        from ..remote.nodes import place_nodes

        try:
            place_nodes(world, host_placements)
        except BaseException:
            world.close()
            raise
        world._host_node_report = [dict(declaration.document(), backend=backend, placement="host")
                                   for declaration, backend in host_placements]
    world._native_node_report = native_report if native_report["nodes"] else None

    # CombinedWorldNode chooses the largest requested period as its control rate.
    # A root clock sets that contract even for passive or empty user node lists.
    clock = WorldNode()
    clock.world, clock.name, clock.control_timestep = world, "_sim_clock", world.scene.control_dt
    for node in accepted:
        if node.control_timestep is not None and node.control_timestep > world.scene.control_dt:
            raise ValueError(f"Node {node.name!r} would change the scene control rate")
    if accepted:
        combined = CombinedWorldNode("combined", accepted, direct_return=direct_return, render_mode=render_mode, root_node=clock,
                                     promote_keys={"info": ["success"]})
    else:
        combined = CombinedWorldNode("combined", [clock], direct_return=direct_return, render_mode=render_mode,
                                     promote_keys={"info": ["success"]})
    from ..nodes.generic import (
        ActuatorTargetNode,
        JointStateNode,
        LinkPoseNode,
        RootPoseNode,
    )
    from ..nodes.recording import RecordingNode

    recorders = tuple(combined.get_nodes_by_type(RecordingNode))
    # Only defer a known action writer, without custom lifecycle hooks that
    # could observe or modify a queued target before the first solver tick.
    simple = {ActuatorTargetNode, JointStateNode, LinkPoseNode, RootPoseNode, RecordingNode}
    defer = all(type(node) in simple for node in accepted)
    snapshot = bool(recorders) or any(type(node) in {JointStateNode, LinkPoseNode, RootPoseNode}
                                      or (type(node) is ActuatorTargetNode and node.mode == "delta") for node in accepted)
    return _SimWorldEnv(world, combined, recorders, defer_targets=defer, return_state=snapshot)
