"""Capability resolution for complete, renderer-specific PBR replacements."""
from dataclasses import asdict, fields, replace
from pathlib import Path

import numpy as np

from ..scene.alternatives import Alternatives, FallbackItem, choose
from ..scene.dist import Dist
from .ir import PBRMaterial

from ..scene.material_channels import MATERIAL_CHANNELS

_DEFAULT = PBRMaterial()


def replacements(overrides):
    """Yield selectors and authored replacement/alternative values (not partial patches)."""
    for section in ("links", "geoms"):
        for selector, patch in getattr(overrides, section).items():
            if isinstance(patch.material, (Alternatives, PBRMaterial, Dist)):
                yield f"{section}/{selector}", patch.material


def validate_replacement(value, what):
    if isinstance(value, Alternatives):
        for option in value.options:
            validate_replacement(option.value, f"{what}, option {option.label()}")
    elif isinstance(value, Dist) or (isinstance(value, PBRMaterial) and any(
            isinstance(getattr(value, f.name), Dist) for f in fields(value))):
        raise ValueError(f"{what}: per-environment Choice/distributions in complete materials or ranked options "
                         "are unsupported; use a static PBRMaterial per alternative. Existing sampled material "
                         "patch fields require a backend that declares those override paths.")
    elif not isinstance(value, PBRMaterial):
        raise TypeError(f"{what}: each material alternative must be a complete PBRMaterial")


def _used_channels(material):
    for channel in MATERIAL_CHANNELS:
        if getattr(material, channel) != getattr(_DEFAULT, channel):
            yield channel


class MaterialResolver:
    def __init__(self, consumer, keys, channels, *, classic=False, alpha_test=False, texture_path=None, authored=False):
        self.consumer, self.keys, self.channels = consumer, keys, frozenset(channels)
        self.classic, self.alpha_test, self.authored = classic, alpha_test, authored
        self.texture_path = texture_path or (lambda ref: Path(ref).resolve())
        self.report = {}

    def __call__(self, value, geom, ir=None):
        from . import _material_bake as bake
        from ._resources import resolve

        validate_replacement(value, f"{self.consumer}: material on {geom}")
        caps = self.channels
        path = self.texture_path if ir is None else lambda ref: resolve(ir, ref)
        can_store = 'base_color_texture' in caps
        can_average = 'base_color' in caps
        plans = {}

        def missing(material):
            used = set(_used_channels(material))
            absent = used - caps
            items, updates = [], {}

            def report(channel, category, action, detail):
                items.append(FallbackItem(f'material.{channel}', geom, action, detail, category=category))
                absent.discard(channel)

            def clear(channel):
                updates[channel] = getattr(_DEFAULT, channel)

            separate = ('roughness_texture', 'metallic_texture')
            packed = 'metallic_roughness_texture'
            repack = bool(set(separate) & absent and packed in caps)
            if repack:
                exact = bake.repack_exact(material, path)
                for key in separate:
                    if key in used:
                        report(key, 'exact' if exact else 'approximated', 'pack G/B channels',
                               'preserved channel texels' if exact else 'resampled to common texture dimensions')
                        clear(key)

            scalar = {'metallic': ('metallic_texture', 'B'), 'roughness': ('roughness_texture', 'G')}
            reduce_scalar = {}
            for key, (separate_map, component) in scalar.items():
                refs = [option for option in (separate_map, packed) if option in absent]
                if self.classic or key in caps:
                    if refs:
                        ref, channel = ((getattr(material, separate_map), 'R') if separate_map in refs
                                        else (getattr(material, packed), component))
                        reduce_scalar[key] = (ref, channel)
                    if self.classic and (key in absent or refs):
                        report(key, 'mapped', 'MuJoCo classic material', 'roughness → shininess; metallic → specular and reflectance')
            for key in (*separate, packed):
                if key in absent and (self.classic or set(scalar) & caps):
                    report(key, 'approximated', 'texture mean', 'replaced spatial variation with a channel average')
                    clear(key)

            ao = bool('occlusion_texture' in absent and (can_store or can_average))
            if ao:
                report('occlusion_texture', 'baked', 'base color', 'multiplied linear base color by occlusion')
                clear('occlusion_texture')
            e = tuple(key for key in ('emissive', 'emissive_texture') if key in used)
            emissive = e if absent.intersection(e) and material.bake.get('emissive') and (can_store or can_average) else ()
            for key in emissive:
                report(key, 'baked', 'base color', 'added emissive term to albedo by explicit opt-in')
                clear(key)
            cutoff = bool(material.alpha_mode == 'mask' and self.alpha_test and can_store and 'alpha_mode' in caps
                          and ('opacity_texture' in absent or material.base_color_texture is not None))
            opacity = bool(material.opacity_texture and ('opacity_texture' in absent or cutoff) and
                           'alpha_mode' in caps and can_store and material.alpha_mode != 'opaque')
            if cutoff:
                report('alpha_mode', 'baked', 'base-color alpha', 'baked mask threshold into base texture alpha')
            if opacity:
                report('opacity_texture', 'baked', 'base-color alpha', 'multiplied existing alpha by the opacity map')
                clear('opacity_texture')
            average = bool('base_color_texture' in absent and can_average)
            if average:
                report('base_color_texture', 'baked', 'mean base color', 'renderer has no texture channel; averaged in linear light')
                clear('base_color_texture')

            for key in sorted(absent):
                report(key, 'dropped', 'drop' if key.endswith('_texture') else 'use default',
                       f'{self.consumer} has no applicable rule for this channel')
                clear(key)
                if key == 'alpha_mode':
                    clear('alpha_cutoff')
            plans[id(material)] = (updates, repack, reduce_scalar, ao, emissive, opacity, cutoff, average)
            return tuple(sorted(items, key=lambda item: item.feature))

        selection = choose(value, missing, consumer=f'{self.consumer}: material on {geom}', override_keys=self.keys)
        material = selection.value
        changes, repack, reduce, ao, emit, opacity, cutoff, average = plans[id(material)]
        if repack:
            changes['metallic_roughness_texture'] = bake.repack(material, caps, path)
        factors = {key: getattr(material, key) * bake.scalar_average(ref, path, channel)
                   for key, (ref, channel) in reduce.items()}
        if self.classic and (factors or material.metallic != _DEFAULT.metallic or material.roughness != _DEFAULT.roughness):
            metal = factors.get('metallic', material.metallic)
            rough = factors.get('roughness', material.roughness)
            changes['classic'] = (float(np.clip(.04 * (1 - metal) + metal, 0, 1)),
                                  float(np.clip(1 - rough, 0, 1)), float(np.clip(metal, 0, 1)))
            changes['metallic'], changes['roughness'] = _DEFAULT.metallic, _DEFAULT.roughness
        else:
            changes.update(factors)
        if ao or emit or opacity or cutoff or average:
            rule = dict(ao=ao, emissive=emit, opacity=opacity, cutoff=cutoff)
            if can_store:
                changes['base_color_texture'] = bake.base_image(material, caps, path, **rule)
                changes['base_color'] = _DEFAULT.base_color
            else:
                rgb, alpha = bake.compose_base(material, path, **rule)
                changes['base_color'] = (*map(float, rgb.mean(axis=(0, 1))),
                                         float(alpha.mean()) if 'alpha_mode' in caps else 1.)
        alts = value if isinstance(value, Alternatives) else None
        self.report[geom] = {**selection.to_metadata(), 'consumer': self.consumer,
                             'fallback_items': [asdict(item) for item in selection.fallbacks],
                             'considered': [{'option': alts.options[index].label() if alts else 0,
                                             'fallback_items': [asdict(item) for item in items]}
                                            for index, items in selection.considered]}
        return replace(material, **changes)
