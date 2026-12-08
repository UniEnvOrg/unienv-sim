"""Install requested RNA settings after portable defaults, before the first draw."""
from .spec import BACKEND
from unienv_sim.world.native_options import check_versions, json_value, publish, schema_fields, set_native


def apply(renderer, scene):
    spec = BACKEND
    check_versions(spec)
    _, groups = schema_fields(spec, 'render')
    effective = {}
    for variant, supplied in renderer.render_plan.requested_options.items():
        targets = {variant: getattr(scene, variant), 'view': scene.view_settings}
        # Blender shares scene.view_settings across engines on this instance.
        # The adapter sets it when switching variants (see bind_view).
        if values := supplied.get(variant):
            nested = values.get('ray_tracing_options') if variant == 'eevee' else None
            set_native(targets[variant], {k: v for k, v in values.items() if k != 'ray_tracing_options'}, f'blender: {variant}')
            if nested:
                set_native(targets[variant].ray_tracing_options, nested, 'blender: eevee.ray_tracing_options')
        effective[variant] = {variant: _observe(targets[variant], groups[variant])}
    renderer._native_view_defaults = _observe(scene.view_settings, groups['view'])
    renderer._native_view_variant = None
    for variant in effective:
        bind_view(renderer, scene, variant)
        effective[variant]['view'] = _observe(scene.view_settings, groups['view'])
    publish(renderer, 'render', effective)


def _observe(target, fields):
    values = {}
    for k, rule in fields.items():
        if rule.get('unsupported') or not hasattr(target, k):
            continue
        value = getattr(target, k)
        values[k] = (_observe(value, rule['properties']) if 'properties' in rule
                     else json_value(list(value) if rule.get('type') == 'array' else value))
    return values


def bind_view(renderer, scene, variant):
    baseline = renderer._native_view_defaults
    values = renderer.render_plan.requested_options.get(variant, {}).get('view', {})
    if not baseline or renderer._native_view_variant == variant:
        return
    # A look is valid only for its view transform. Set transform first, then
    # let Blender choose its default look if the new transform lacks the old one.
    bound = baseline | values
    for key in ('view_transform', 'look'):
        if key not in bound:
            continue
        if key == 'look' and 'view_transform' in values and key not in values:
            continue
        set_native(scene.view_settings, {key: bound[key]}, 'blender: view')
    set_native(scene.view_settings, {k: v for k, v in bound.items() if k not in ('view_transform', 'look')}, 'blender: view')
    renderer._native_view_variant = variant
