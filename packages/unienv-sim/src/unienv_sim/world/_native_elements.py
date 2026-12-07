"""Resolve native contributions without importing a simulator; materialize them per build."""

from ..plugins.registry import _entries, _pick
from ..plugins.spec import NATIVE_ELEMENTS_GROUP
from ..scene.native import AfterCompile, NativeBuildContext, NativeElement


def plan_native(scene, physics, render_specs, variants, *, fused_variants=None, resolve_handlers=True):
    if not scene.native_elements:
        return [], {}
    handlers = {}
    if resolve_handlers and any(element.recordable for element in scene.native_elements):
        for key, dist, load in _entries(NATIVE_ELEMENTS_GROUP):
            handlers.setdefault(key, []).append((dist, load))
    consumers = [(physics, "physics", None)]
    consumers.extend((render_specs[name], "render", variant) for name, variant in sorted(variants))
    plan, report = [], {}
    for element in scene.native_elements:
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
        if role == "render" and (len(matches) != 1 or backend != physics.name
                                 or (fused_variants is not None and variant not in fused_variants)):
            raise ValueError(f"{label}: select one fused render variant; split render builds do not expose a native builder")
        candidates = handlers.get(f"{backend}.{element.kind}", ()) if element.recordable else ()
        if resolve_handlers and element.callback is None and not candidates:
            raise ValueError(f"{label}: backend {backend!r} has no handler for kind {element.kind!r}")
        if len(candidates) > 1:
            raise ValueError(f"{label}: conflicting handlers for {element.kind!r} on {backend!r}: "
                             + ", ".join(dist for dist, _ in candidates))
        row.update(status="pending", consumer=f"{backend}.{variant}" if variant is not None else f"{backend}:{role}")
        plan.append((element, owner, role, variant, candidates))
    return plan if resolve_handlers else (), report


def apply_native(world):
    result = {}
    for element, owner, role, variant, candidates in world._native_plan:
        try:
            handler = element.callback or _pick(f"{world.backend_name}.{element.kind}", candidates, None)
            context = NativeBuildContext(world.backend_name, role, world.native, world, owner, variant)
            contribution = NativeElement(element.name, element.backend, element.kind, element.data, element.callback)
            result[element.name] = handler(context, contribution)
        except Exception as exc:
            raise ValueError(f"Native element {element.name!r} (owner {owner!r}): {exc}") from exc
    return result


def bind_native(world, pending):
    result = {}
    for name, value in pending.items():
        try:
            result[name] = value.bind(world) if isinstance(value, AfterCompile) else value
        except Exception as exc:
            owner = world._native_report[name]["owner"]
            raise ValueError(f"Native element {name!r} (owner {owner!r}): {exc}") from exc
    for name in result:
        world._native_report[name]["status"] = "built"
    return result
