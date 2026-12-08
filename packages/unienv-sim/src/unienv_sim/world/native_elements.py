"""Resolve native contributions without importing a simulator; materialize them per build."""

from ..errors import UnsupportedError
from ..plugins.registry import plugin_entries, load_symbol, select_provider
from ..plugins.spec import NATIVE_ELEMENTS_GROUP
from ..scene.native import AfterCompile, NativeBuildContext, NativeElement


def plan_native(scene, physics, render_specs, variants, *, fused_variants=None, resolve_handlers=True, names=None):
    if not scene.native_elements:
        return [], {}
    handlers = {}
    if any(element.recordable for element in scene.native_elements):
        for key, dist, load in plugin_entries(NATIVE_ELEMENTS_GROUP):
            handlers.setdefault(key, []).append((dist, load))
    consumers = [(physics, "physics", None)] if physics is not None else []
    consumers.extend((render_specs[name], "render", variant) for name, variant in sorted(variants))
    plan, report = [], {}
    for element in scene.native_elements:
        if names is not None and element.name not in names:
            continue
        owner = scene.owners.get(element.name, "base")
        label = f"Native element {element.name!r} (owner {owner!r})"
        row = report[element.name] = {"backend": element.backend, "kind": element.kind, "owner": owner,
                                      "recordable": element.recordable, "status": "ignored"}
        matches = []
        for spec, role, variant in consumers:
            keys = {"*", *(k for name in (spec.name, *spec.families) for k in (name, f"{name}:{role}"))}
            if variant is not None:
                keys.add(f"{spec.name}.{variant}")
            if element.backend in keys:
                matches.append((spec.name, role, variant))
        if not matches:
            continue
        # One element has one handle. Plain selectors prefer the physics role when it matches.
        backend, role, variant = matches[0]
        split = role == "render" and (physics is None or backend != physics.name or
                                      (fused_variants is not None and variant not in fused_variants))
        path = render_specs[backend].render.native_elements.get(element.kind) if role == "render" else None
        if role == "render" and len(matches) != 1:
            raise ValueError(f"{label}: select one render variant for {element.kind!r}")
        if split and path is None:
            raise ValueError(f"{label}: split render builds for {backend!r} have no native builder for {element.kind!r}")
        candidates = list(handlers.get(f"{backend}.{element.kind}", ())) if element.recordable else []
        if path is not None and element.recordable:
            candidates.append((backend, lambda path=path: load_symbol(path)))
        check = resolve_handlers or split
        if check and element.callback is None and not candidates:
            raise ValueError(f"{label}: backend {backend!r} has no handler for kind {element.kind!r}")
        if check and len(candidates) > 1:
            raise ValueError(f"{label}: conflicting handlers for {element.kind!r} on {backend!r}: "
                             + ", ".join(dist for dist, _ in candidates))
        row.update(status="pending", consumer=f"{backend}.{variant}" if variant is not None else f"{backend}:{role}")
        if check:
            plan.append((element, owner, role, variant, candidates))
    return plan, report


def apply_native(world):
    result = {}
    for element, owner, role, variant, candidates in world.native_inputs.bindings:
        try:
            handler = element.callback or select_provider(f"{world.backend_name}.{element.kind}", candidates, None)
            context = NativeBuildContext(world.backend_name, role, world.native, world, owner, variant)
            contribution = NativeElement(element.name, element.backend, element.kind, element.data, element.callback)
            result[element.name] = handler(context, contribution)
        except UnsupportedError:
            raise
        except Exception as exc:
            raise ValueError(f"Native element {element.name!r} (owner {owner!r}): {exc}") from exc
    return result


def bind_native(world, pending):
    result = {}
    for name, value in pending.items():
        try:
            result[name] = value.bind(world) if isinstance(value, AfterCompile) else value
        except Exception as exc:
            owner = world.native_inputs.report[name]["owner"]
            raise ValueError(f"Native element {name!r} (owner {owner!r}): {exc}") from exc
    for name in result:
        world.native_inputs.report[name]["status"] = "built"
    return result
