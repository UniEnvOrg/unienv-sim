"""Install requested RNA settings after portable defaults, before the first draw."""
from unienv_sim.plugins import get_backend
from unienv_sim.world.native_options import check_versions, json_value, publish, schema_fields, set_native


def apply(renderer, scene):
    spec = get_backend('blender')
    check_versions(spec)
    _, groups = schema_fields(spec, 'render')
    effective = {}
    for variant, supplied in getattr(renderer, '_requested_render_options', {}).items():
        targets = {variant: getattr(scene, variant), 'view': scene.view_settings}
        # Blender shares scene.view_settings across engines on this instance.
        # The adapter sets it when switching variants (see bind_view).
        for group in supplied.keys() - targets.keys():
            if group not in renderer._lighting_plans:
                raise ValueError(f'blender: native option group {group!r} does not have a routed camera')
        if values := supplied.get(variant):
            set_native(targets[variant], values, f'blender: {variant}')
        effective[variant] = {variant: _observe(targets[variant], groups[variant])}
    renderer._native_view_defaults = _observe(scene.view_settings, groups['view'])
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
        values[k] = json_value(list(value) if rule.get('type') == 'array' else value)
    return values


def bind_view(renderer, scene, variant):
    baseline = getattr(renderer, '_native_view_defaults', {})
    values = getattr(renderer, '_requested_render_options', {}).get(variant, {}).get('view', {})
    if not baseline:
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
