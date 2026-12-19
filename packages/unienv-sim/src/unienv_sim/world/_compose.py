"""Validate, plan and construct a world in order, without importing unselected simulators."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import get_args

import numpy as np

from ..assets.source_selection import consumer_keys, installed_keys
from ..errors import UnsupportedError, unsupported
from ..plugins.registry import get_backend, load_symbol
from ..plugins.spec import BackendSpec
from ..plugins.upstream import version_report
from ..remote.launch import HostConfig
from ..scene.alternatives import Alternatives, check_override_keys
from ..scene.intrinsics import resolve_intrinsics_presets
from ..scene.sample import mask_ids
from ..scene.spec import CameraOutput, _group_physics_options
from ..state.arrays import to_numpy
from ._asset_plan import _plan_assets, _unique
from ._routes import plan_routes
from .backdrop import instance_backdrop
from .build_report import (
    DEFORMABLE_RULES,
    OUTPUT_RULES,
    WORLD_RULES,
    BuildReport,
    deformable_adapter_decisions,
    output_id,
)
from .capabilities import RenderCapabilities, resolve_slot_modes
from .graphics import device_kind
from .lighting import ResolvedLighting, renderer_lighting_rules, resolve
from .native_elements import plan_native
from .native_options import physics_options, validate_sections
from .native_options import render_groups as resolve_native_render
from .pipeline import RenderPipeline
from .plans import NativePlan, PhysicsPlan, _configure_render
from .sim_world import SimWorld


def _key(name, what):
    if not isinstance(name, str) or not name or "/" in name or "." in name:
        raise ValueError(f"Invalid {what} key {name!r}: expected a nonempty name without '/' or '.'")


def _refuse(rules, rule, subject, message, *, consumer, role):
    raise unsupported(rules, rule, subject, message, consumer=consumer, role=role)


def _select_physics_spec(spec, options):
    selector = spec.physics.select_capabilities
    if selector is None:
        return spec
    caps = load_symbol(selector)(spec.physics.capabilities, options)
    return spec if caps is spec.physics.capabilities else replace(spec, physics=replace(spec.physics, capabilities=caps))


def _select_scene_physics_spec(spec, physics, options):
    if spec.physics.select_capabilities is None:
        return spec
    # Placement isn't known yet. Only the simulator process can check installed versions.
    resolved, _, _ = physics_options(spec, _group_physics_options(physics.backends), options, check_requirements=False)
    return _select_physics_spec(spec, resolved)


def _physics_checks(scene, spec, num_envs, device):
    caps = spec.physics.capabilities
    if scene.contact_pairs is not None:
        from ..scene.spec import ContactPairsSpec

        if not isinstance(scene.contact_pairs, ContactPairsSpec):
            raise TypeError('SceneSpec.contact_pairs must be ContactPairsSpec or None')
        if not caps.contact_pairs:
            _refuse(WORLD_RULES, "world.contact_pairs.unsupported", "world/contact_pairs",
                    f"Backend {spec.name!r} does not support contact_pairs", consumer=f"{spec.name}:physics", role="physics")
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
            decisions = tuple(item for item in deformable_adapter_decisions(
                caps, kind, f"deformable/{entity.name}", subject=entity.name,
                consumer=f"{spec.name}:physics", role="physics") if item.category == "refused")
            if decisions:
                raise UnsupportedError(f"{spec.name}: {entity.name}: {decisions[0].detail}", items=decisions)
            refuse_deformable(entity, f"Backend {spec.name!r}: {kind} deformables needed by {entity.name!r}")
        for enabled, feature in ((entity.attachments, "attachments"), (entity.self_collision, "self_collision"),
                                 (entity.coupling == "one_way", "one_way")):
            if enabled and kind not in getattr(caps, f"deformable_{feature}"):
                message = f"Backend {spec.name!r}: {kind} {feature} needed by {entity.name!r}"
                detail = next((text for family, representation, key, text in caps.adapter_rules
                               if family == "deformable" and representation == kind and key == f"refuse:{feature}"), None)
                if detail:
                    message += f": {detail}"
                refuse_deformable(entity, message)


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
class _RenderRoutes:
    default: str | None
    specs: dict[str, BackendSpec]
    capabilities: dict[str, RenderCapabilities]
    routes: dict[str, dict[str, tuple[str, str] | None]]
    override_keys: set[str]
    variants: set[tuple[str, str]]
    lighting: dict[str, dict[str, ResolvedLighting]]


@dataclass(frozen=True)
class _Hosts:
    physics: HostConfig | None
    render: dict[str, HostConfig | None]


@dataclass(frozen=True)
class _Options:
    physics: dict
    runtime_overrides: dict
    physics_sections: dict
    render_sections: dict
    native_render: dict


@dataclass(frozen=True)
class _NativeElements:
    fused: list
    report: dict
    split: dict


@dataclass(frozen=True)
class _RenderInstances:
    paths: dict
    options: dict
    variants: dict


def _validate_scene(scene):
    if not np.isfinite(scene.control_dt) or scene.control_dt <= 0:
        raise ValueError("Scene control_dt must be finite and positive")
    _unique([*scene.entity_names(), *(s.name for s in scene.cameras), *(s.name for s in scene.splats)], "scene")
    for name in scene.entity_names():
        _key(name, "entity")
    for entity in (*scene.robots, *scene.objects, *(choice for slot in scene.slots for choice in slot.choices)):
        if type(entity.disable_gravity) is not bool:
            raise ValueError(f"Entity {entity.name!r}: disable_gravity must be a build-time bool")
    for slot in scene.slots:
        for choice in slot.choices:
            _key(choice.name, f"slot {slot.name!r} choice")
    for camera in scene.cameras:
        _key(camera.name, "camera")
        for output in camera.outputs:
            _key(output, f"camera {camera.name!r} output")
            if output not in get_args(CameraOutput):
                raise ValueError(f"Camera {camera.name!r}: unknown output {output!r}")


def _resolve_renderers(scene, spec, discovered, default, num_envs, device, render_mask):
    physics = spec.name
    render_specs = {}
    if default is not None:
        try:
            name = default.partition(".")[0]
            render_specs[name] = get_backend(name, _installed=discovered)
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
    routes = plan_routes(scene, capabilities, default, num_envs, fused=physics, split_count=len(mask_ids(rows, num_envs)),
                     fused_device=device_kind(device) if device is not None else None)
    if scene.stains:
        for route in {r for outputs in routes.values() for r in outputs.values() if r is not None}:
            name, variant = route
            if route == ("mujoco", "gl") or (name != physics and variant == "ovrtx"
                                              and name in ("ovphysx", "isaaclab-newton")):
                continue
            _refuse(WORLD_RULES, "world.stains.unsupported", "world/stains",
                    "Wipeable stains require mujoco.gl or split ovphysx.ovrtx / isaaclab-newton.ovrtx",
                    consumer=f"{name}.{variant}", role="render")
    return render_specs, capabilities, routes


def _resolve_lighting(scene, default, render_specs, capabilities, routes, discovered, num_envs, options):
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
        rules = renderer_lighting_rules(render_specs[name], variant, num_envs, options.get(name, {}))
        plans.setdefault(name, {})[variant] = resolve(scene.lighting, caps.for_variant(variant).lighting,
                                                     consumer=consumer, override_keys=keys, num_envs=num_envs,
                                                     rules=rules)
    return _RenderRoutes(default, render_specs, capabilities, routes, override_keys, variants, plans)


def _fused_variants(physics, render, assets):
    if (groups := assets.groups.get(physics)) is None:
        return None  # no variant partition: use the ordinary fused policy
    first = groups[0]
    return () if render.capabilities[physics].for_variant(first[0]).render_only else first


def _resolve_hosts(placement, spec, render):
    physics, default, render_specs = spec.name, render.default, render.specs
    p_host = placement.physics
    if placement.requested_render is not None and default is None:
        raise ValueError("render_host needs a default render backend")
    r_hosts = {name: placement.renderer(name, physics) for name in render_specs}
    same_variant = tuple(v for b, v in render.variants if b == physics)
    separate = same_variant and all(render.capabilities[physics].for_variant(v).render_only for v in same_variant)
    if not separate and r_hosts.get(physics) is not None:
        if p_host is not None and r_hosts[physics] != p_host:
            _refuse(WORLD_RULES, "world.host.conflict", "world/host",
                    "Fused physics and render roles must use the same host", consumer=physics, role="physics")
        p_host = r_hosts[physics]
    if spec.physics.world_type not in {"world", "funcworld"}:
        _refuse(WORLD_RULES, "world.adapter.unsupported", "world/adapter",
                f"Backend {physics!r}: {spec.physics.world_type!r} SimWorld adapter is not implemented",
                consumer=physics, role="physics")
    return _Hosts(p_host, r_hosts)


def _render_host(name, physics, hosts):
    host = hosts.render[name]
    return hosts.physics if host is None and name == physics else host


def _plan_options(scene, spec, render, options, hosts):
    render_specs, variants = render.specs, render.variants
    physics_backends = _group_physics_options(scene.physics.backends)
    if physics_backends is not scene.physics.backends:
        scene = replace(scene, physics=replace(scene.physics, backends=physics_backends))
    # Hosted roles resolve again on the endpoint against the host's distributions.
    merged, option_overrides, physics_sections = physics_options(
        spec, physics_backends, options, check_requirements=hosts.physics is None)
    validate_sections("render", scene.render.backends)
    native_render, render_sections = {}, {}
    for name, rs in render_specs.items():
        requested, dispositions = resolve_native_render(
            rs, scene.render.backends, (v for b, v in variants if b == name),
            check_requirements=_render_host(name, spec.name, hosts) is None)
        native_render.update({(name, variant): values for variant, values in requested.items()})
        render_sections.update({(name, variant): row for variant, row in dispositions.items()})
    return scene, _Options(merged, option_overrides, physics_sections, render_sections, native_render)


def _plan_native(scene, spec, render, assets, hosts):
    physics, render_specs, variants = spec.name, render.specs, render.variants
    p_host, r_hosts = hosts.physics, hosts.render
    fused_variants = _fused_variants(physics, render, assets)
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
    return _NativeElements(native_plan, native_report, split_native)


def _plan_instances(spec, render, assets, hosts, render_options, *, simulate):
    from .graphics import configure_graphics

    physics = spec.name
    render_specs, variants = render.specs, render.variants
    render_groups = assets.groups
    for name, groups in render_groups.items():
        host = _render_host(name, physics, hosts)
        unfused = name == physics and _fused_variants(physics, render, assets) == ()
        separate_from_same_host = (unfused
                                   and hosts.physics is not None and host is not None
                                   and host.address == hosts.physics.address)
        if (len(groups) > 1 or separate_from_same_host) and host is not None and host.address is not None:
            _refuse(OUTPUT_RULES, "output.host.variants", f"renderer/{name}",
                    f"Renderer variants, ranked sources or backdrops for {name!r} require separate renderer instances; "
                    "use a launching HostConfig instead of one attached host address", consumer=name, role="render")

        role = spec.physics if name == physics else render_specs[name].physics
        if host is None and role is not None and (limit := role.capabilities.worlds_per_process) is not None:
            renderer = render_specs[name].render
            if (renderer.standalone_renderer or renderer.renderer) != role.world:
                continue
            local_physics = unfused and simulate and hosts.physics is None
            if len(groups) + local_physics > limit:
                split = ([f"[{name}:physics]"] if local_physics else []) + [
                    "[" + ", ".join(f"{name}.{variant}" for variant in group) + "]" for group in groups]
                _refuse(OUTPUT_RULES, "output.instance.unsupported", f"renderer/{name}",
                        f"Renderer routes {' / '.join(split)} require separate {name} worlds; "
                        f"the backend supports at most {limit} live world(s) per process. "
                        "Use a launching HostConfig for separate processes, or request one renderer group per scene.",
                        consumer=name, role="render")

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
        host = _render_host(name, physics, hosts)
        for i, group in enumerate(render_groups.get(name, (tuple(active),))):
            selected = {v: active[v] for v in group if v in active}
            local_options = {k: ({v: value[v] for v in selected if v in value}
                                 if k in {"graphics", "device"} and isinstance(value, Mapping) else value)
                             for k, value in settings.items()}
            instance_options[name, i], group_variants[name, i] = local_options, tuple(selected)
            if host is None:
                setup = load_symbol(rs.render.graphics_setup) if selected and rs.render.graphics_setup else configure_graphics
                paths[name, i] = setup(name, selected, local_options)
    return _RenderInstances(paths, instance_options, group_variants)


def _construct(scene, *, spec, render, hosts, options, assets, native, instances, modes, simulate,
               num_envs, device, seed, render_mask, sensor_choices, sensor_nodes, ledger):
    physics, render_specs, capabilities, default = spec.name, render.specs, render.capabilities, render.default
    p_host = hosts.physics
    handles, override_plans, split = assets.handles, assets.override_plans, assets.split
    plans, backdrop_plans = render.lighting, assets.backdrops
    render_asset_variants, render_groups = assets.variants, assets.groups
    native_plan, native_report, split_native = native.fused, native.report, native.split
    paths, instance_options, group_variants = instances.paths, instances.options, instances.variants
    report_providers = tuple(load_symbol(provider) for provider in dict.fromkeys(
        backend.report_sections for backend in (spec, *render_specs.values())) if provider is not None)
    fused = physics in render_specs and _fused_variants(physics, render, assets) != ()
    roles = frozenset() if not simulate else frozenset({"physics", "render"} if fused else {"physics"})
    if p_host is None:
        world_class = load_symbol(spec.physics.world)
        if simulate:
            _check_world_class(world_class, spec, modes)
        world = world_class(scene, num_envs=num_envs, device=device, seed=seed, options=options.physics)
    else:
        from ..remote.proxy import RemoteSimWorld
        from ..remote.sensors import attach_hosted_node

        world = RemoteSimWorld(spec, p_host, scene, roles=roles, num_envs=num_envs, device=device, seed=seed, options=options.physics,
                               render_options=instance_options.get((physics, 0)) if fused else None,
                               graphics_variants=group_variants.get((physics, 0), ()) if fused else (),
                               sensor_choices=sensor_choices)
    renderers, routed_renderers, extra_render_assets = {}, {}, {}
    try:
        if roles:
            world._upstream_versions = version_report(spec, getattr(world, "_target_versions", None))
        world.adopt(PhysicsPlan(physics, roles, spec.physics.capabilities, modes, *handles[physics],
                                split_slots=split, asset_overrides=assets.asset_overrides,
                                override_bindings=override_plans, native=NativePlan(native_plan, native_report),
                                recorded_options=options.runtime_overrides, physics_sections=options.physics_sections,
                                render_sections=options.render_sections,
                                eef_solver_ir=spec.physics.eef_solver_ir,
                                root_attachments=assets.root_attachments), check_timestep=True)
        for name, r in render_specs.items():
            host = _render_host(name, physics, hosts)
            groups = render_groups.get(name, (group_variants[name, 0],))
            for i, group in enumerate(groups):
                active = group_variants[name, i]
                rc = r.render.capabilities
                output_devices = set.intersection(*(set(rc.for_variant(v).output_devices) for v in active)) if active else rc.output_devices
                output_device = device if device is None or device_kind(device) in output_devices else None
                if name == physics and not i and fused:
                    renderer = world
                elif host is None:
                    factory = load_symbol(r.render.standalone_renderer or r.render.renderer)
                    renderer = factory(num_envs=num_envs, device=output_device)
                else:
                    from ..remote.proxy import RemoteRenderer

                    renderer = RemoteRenderer(r, host, scene, num_envs=num_envs, device=output_device,
                                              render_options=instance_options[name, i], graphics_variants=active)
                if renderer is not world:
                    if i == 0:
                        world._upstream_versions.update(version_report(r, getattr(renderer, "_target_versions", None)))
                inputs = {}
                if renderer is not world:
                    bindings = [item for variant in group for item in split_native.get(f"{name}.{variant}", ())]
                    inputs.update(backend_name=name, native=NativePlan(
                        bindings, {item[0].name: native_report[item[0].name] for item in bindings}))
                if host is None:
                    inputs["graphics_paths"] = paths[name, i]
                geometry = instance_backdrop(backdrop_plans.get(name, {}).get(group[0]) if group else None)
                _configure_render(renderer, **inputs, options=instance_options[name, i],
                                 requested_options={v: options.native_render[name, v] for v in active},
                                 backdrop_geometry={key: value for key, value in geometry.items() if key != "background"})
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


def _compose_validated(scene, *, spec, discovered, placement, num_envs, device, seed, render_mask,
                       options, render_options, checks, sensor_choices, sensor_nodes, ledger, modes, simulate, playback_assets=None):
    scene = resolve_intrinsics_presets(scene)
    specs, caps, routes = _resolve_renderers(scene, spec, discovered, placement.default_render,
                                               num_envs, device, render_mask)
    render_options = {} if render_options is None else render_options
    if not isinstance(render_options, Mapping) or any(not isinstance(v, Mapping) for v in render_options.values()):
        raise ValueError("render_options must map backend names to renderer options")
    if unknown := render_options.keys() - specs.keys():
        raise ValueError(f"render_options names unknown renderer backends: {sorted(unknown)}")
    render = _resolve_lighting(scene, placement.default_render, specs, caps, routes, discovered, num_envs, render_options)
    hosts = _resolve_hosts(placement, spec, render)
    if simulate and scene.contact_pairs is not None and hosts.physics is not None:
        _refuse(WORLD_RULES, "world.contact_pairs.unsupported", "world/contact_pairs",
                "contact_pairs requires local physics", consumer=f"{spec.name}:physics", role="physics")
    scene, options = _plan_options(scene, spec, render, options, hosts)
    authored = scene
    scene, assets = _plan_assets(scene, spec, render, hosts, device, ledger, simulate=simulate,
                                 playback_assets=playback_assets)
    if simulate:
        from ._runtime_writes import check_physics_writes

        check_physics_writes(scene, spec.name, assets.override_plans, options.physics, modes)
    native = _plan_native(scene, spec, render, assets, hosts)
    for check in checks:
        check(scene, assets.handles[spec.name][0])
    instances = _plan_instances(spec, render, assets, hosts, render_options, simulate=simulate)
    world = _construct(scene, spec=spec, render=render, hosts=hosts, options=options, assets=assets, native=native,
                       instances=instances, modes=modes, simulate=simulate, num_envs=num_envs, device=device,
                       seed=seed, render_mask=render_mask, sensor_choices=sensor_choices, sensor_nodes=sensor_nodes,
                       ledger=ledger)
    if assets.alias_scales:
        world._alias_scales = assets.alias_scales
        world._before_aliases = authored
    return world


def _compose(scene, *, spec, discovered, num_envs, device, seed, placement, render_mask, options,
             render_options, checks, sensor_choices, sensor_nodes, ledger):
    _validate_scene(scene)
    spec = _select_scene_physics_spec(spec, scene.physics, options)
    _physics_checks(scene, spec, num_envs, device)
    modes = resolve_slot_modes(scene, spec.physics.capabilities, spec.name)
    return _compose_validated(scene, spec=spec, discovered=discovered, placement=placement, num_envs=num_envs,
                              device=device, seed=seed, render_mask=render_mask, options=options,
                              render_options=render_options, checks=checks, sensor_choices=sensor_choices,
                              sensor_nodes=sensor_nodes, ledger=ledger, modes=modes, simulate=True)


def _compose_playback(scene, *, spec, discovered, placement, slot_modes, device, seed, render_options, num_envs=1,
                      playback_assets=None):
    """Reuse renderer planning, but keep the recording's slot modes and no physics role."""
    _validate_scene(scene)
    return _compose_validated(scene, spec=spec, discovered=discovered, placement=placement, num_envs=num_envs,
                              device=device, seed=seed, render_mask=None, options={}, render_options=render_options,
                              checks=(), sensor_choices={}, sensor_nodes={}, ledger=BuildReport(),
                              modes=slot_modes, simulate=False, playback_assets=playback_assets)
