"""Capability resolution for complete, renderer-specific PBR replacements."""
from dataclasses import fields, replace
from pathlib import Path

import numpy as np

from ..scene.alternatives import Alternatives, choose
from ..scene.parity import ParityRule, ParityRules
from ..scene.dist import Dist
from .ir import PBRMaterial

from ..scene.material_channels import MATERIAL_CHANNELS

_DEFAULT = PBRMaterial()

# Stable IDs describe the transformation, not the translated label or channel data.
_TRANSFORMS = {
    'repack': ('exact', 'pack G/B channels'),
    'resample': ('approximated', 'resample packed G/B channels'),
    'classic': ('mapped', 'map to classic specular, shininess and reflectance'),
    'phong': ('mapped', 'map metallic and roughness to specular and shininess'),
    'scalar_emission': ('approximated', 'scale base color by peak emission'),
    'texture_mean': ('approximated', 'average channel texture'),
    'sample_resolution': ('approximated', 'limit sampled texture resolution'),
    'occlusion': ('baked', 'multiply linear base color by occlusion'),
    'emission': ('baked', 'add emission to albedo'),
    'opacity': ('baked', 'multiply base-color alpha'),
    'mask': ('baked', 'bake threshold into base-color alpha'),
    'glass_alpha': ('approximated', 'approximate transmission with tinted alpha in the exporter'),
    'blend': ('approximated', 'blend alpha without a cutoff'),
    'color_mean': ('baked', 'average base color in linear light'),
    'drop': ('dropped', 'leave out unsupported channel'),
}
MATERIAL_RULES = ParityRules('material', (
    ParityRule(f'material.{channel}.{rule}', f'material.{channel}', category, action,
               requires_opt_in=rule == 'emission')
    for channel in MATERIAL_CHANNELS for rule, (category, action) in _TRANSFORMS.items()
))


def replacements(overrides):
    """Yield selectors and authored replacement/alternative values (not partial patches)."""
    for section in ("links", "geoms"):
        for selector, patch in getattr(overrides, section).items():
            if not getattr(patch, "collision_only", False) and isinstance(patch.material, (Alternatives, PBRMaterial, Dist)):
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


def needs_resolution(material):
    return material is not None and any(channel not in {'base_color', 'base_color_texture'}
                                        for channel in _used_channels(material))


class MaterialResolver:
    def __init__(self, consumer, keys, channels, *, classic=False, classic_reflectance=True, classic_pbr_factors=False,
                 base_color_emission=False, linear_baked_base_color=False, alpha_test=False, texture_path=None, authored=False):
        self.consumer, self.keys, self.channels = consumer, keys, frozenset(channels)
        self.classic, self.alpha_test, self.authored = classic, alpha_test, authored
        self.classic_pbr_factors = classic_pbr_factors
        self.classic_reflectance, self.base_color_emission = classic_reflectance, base_color_emission
        self.linear_baked_base_color = linear_baked_base_color
        self.texture_path = texture_path or (lambda ref: Path(ref).resolve())
        self.selections = {}

    @property
    def report(self):
        """View of material selection provenance for tools and reports."""
        return {geom: {**selection.to_metadata(), 'consumer': self.consumer,
                       'fallback_items': [item.to_metadata() for item in selection.fallbacks if item.is_fallback],
                       'considered': [{'option': alts.options[index].label() if alts else 0,
                                       'fallback_items': [item.to_metadata() for item in items if item.is_fallback]}
                                      for index, items in selection.considered]}
                for geom, (selection, alts) in self.selections.items()}

    def evaluate(self, material, geom, *, equal_texture_dimensions):
        """Pure ladder evaluation with dimensions supplied by the caller."""
        items, _ = self._plan(material, geom, lambda _: equal_texture_dimensions)
        return items

    def _plan(self, material, geom, repack_exact):
        caps = self.channels
        can_store = 'base_color_texture' in caps
        can_average = 'base_color' in caps
        used = set(_used_channels(material))
        absent = used - caps
        items, updates = [], {}

        def report(channel, rule, detail=''):
            rule_id = f'material.{channel}.{rule}'
            items.append(MATERIAL_RULES.decide(rule_id, geom, detail=detail, consumer=self.consumer,
                role='render', accepted=(rule_id,) if rule == 'emission' and material.bake.get('emissive') else ()))
            absent.discard(channel)

        def clear(channel):
            updates[channel] = getattr(_DEFAULT, channel)

        if 'transmission' in absent and 'alpha_mode' in caps:
            # Keep the optical inputs until the MJCF/USD writer has the
            # final sampled roughness map. Opaque-only consumers drop both.
            report('transmission', 'glass_alpha')
            absent.discard('ior')

        if 'alpha_mode' in caps and material.alpha_mode == 'mask' and not self.alpha_test:
            # Some raster adapters can blend, but do not implement a true
            # threshold. Keep the alpha data; conversion reports the fallback.
            report('alpha_mode', 'blend')

        separate = ('roughness_texture', 'metallic_texture')
        packed = 'metallic_roughness_texture'
        repack = bool(set(separate) & absent and packed in caps)
        if repack:
            exact = repack_exact(material)
            for key in separate:
                if key in used:
                    report(key, 'repack' if exact else 'resample',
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
                    if self.classic_pbr_factors:
                        report(key, 'classic', 'approximate metallic and roughness with reduced diffuse and a classic highlight')
                    elif self.classic_reflectance:
                        report(key, 'classic', 'roughness → shininess; metallic → specular and reflectance')
                    else:
                        report(key, 'phong', 'roughness → shininess; metallic → specular, not reflectance')
        for key in (*separate, packed):
            if key in absent and (self.classic or set(scalar) & caps):
                report(key, 'texture_mean', 'replaced spatial variation with a channel average')
                clear(key)

        ao = bool('occlusion_texture' in absent and (can_store or can_average))
        if ao:
            report('occlusion_texture', 'occlusion')
            clear('occlusion_texture')
        e = tuple(key for key in ('emissive', 'emissive_texture') if key in used)
        emissive = e if absent.intersection(e) and material.bake.get('emissive') and (can_store or can_average) else ()
        for key in emissive:
            report(key, 'emission')
            clear(key)
        if self.base_color_emission and 'emissive' in absent:
            report('emissive', 'scalar_emission', 'multiply the native base color by the largest authored RGB component')
        cutoff = bool(material.alpha_mode == 'mask' and self.alpha_test and can_store and 'alpha_mode' in caps
                      and ('opacity_texture' in absent or material.base_color_texture is not None))
        opacity = bool(material.opacity_texture and ('opacity_texture' in absent or cutoff) and
                       'alpha_mode' in caps and can_store and material.alpha_mode != 'opaque')
        if cutoff:
            report('alpha_mode', 'mask')
        if opacity:
            report('opacity_texture', 'opacity')
            clear('opacity_texture')
        average = bool('base_color_texture' in absent and can_average)
        if average:
            report('base_color_texture', 'color_mean')
            clear('base_color_texture')

        for key in sorted(absent):
            report(key, 'drop',
                   f'{self.consumer} has no applicable rule for this channel')
            clear(key)
            if key == 'alpha_mode':
                clear('alpha_cutoff')
        plan = (updates, repack, reduce_scalar, ao, emissive, opacity, cutoff, average)
        return tuple(sorted(items, key=lambda item: item.feature)), plan


    def __call__(self, value, geom, ir=None):
        from . import _material_bake as bake
        from ._resources import resolve

        validate_replacement(value, f"{self.consumer}: material on {geom}")
        caps = self.channels
        path = self.texture_path if ir is None else lambda ref: resolve(ir, ref)
        can_store = 'base_color_texture' in caps
        plans = {}

        def missing(material):
            original = material

            def plan(mat):
                return self._plan(mat, geom, lambda source: bake.repack_exact(source, path))

            fields = {sample.field for sample in material.texture_samples}
            # These descriptors refer to raw inputs, not portable maps. Resolve
            # channel edits against the sampled pixels (including swizzles and
            # UV transforms), and don't let descriptors survive a dropped map.
            # With no texture edits, leave the existing export path untouched.
            lowered = bool(fields - caps)
            if not lowered:
                items, steps = plan(material)
                lowered = bool(fields and any(steps[3:]))  # edits to the base-color/opacity bake
            if lowered:
                limited = set()
                material = bake.lower_texture_samples(material, geom, path, limited.update)
                items, steps = plan(material)
                changes, repack, reduce, ao, emit, opacity, _, _ = steps
                used = fields - changes.keys()
                if repack or reduce:
                    used |= {'metallic_texture', 'roughness_texture'}
                if ao:
                    used.add('occlusion_texture')
                if opacity:
                    used.add('opacity_texture')
                used.update(emit)
                items += tuple(MATERIAL_RULES.decide(f'material.{field}.sample_resolution', geom,
                    detail='limited the UV bake to 4096 texels per axis', consumer=self.consumer, role='render')
                    for field in sorted(limited & used))
            plans[id(original)] = material, steps
            return items

        selection = choose(value, missing, consumer=f'{self.consumer}: material on {geom}', override_keys=self.keys)
        material, (changes, repack, reduce, ao, emit, opacity, cutoff, average) = plans[id(selection.value)]
        if repack:
            changes['metallic_roughness_texture'] = bake.repack(material, caps, path)
        factors = {key: getattr(material, key) * bake.scalar_average(ref, path, channel)
                   for key, (ref, channel) in reduce.items()}
        # Phong-only consumers also need explicit portable defaults: otherwise
        # MJCF supplies specular=.5 and shininess=.5 for a plain base color.
        default_phong = not self.classic_reflectance and material.classic is None
        if self.classic and not self.classic_pbr_factors and (
                default_phong or factors or material.metallic != _DEFAULT.metallic or material.roughness != _DEFAULT.roughness):
            metal = factors.get('metallic', material.metallic)
            rough = factors.get('roughness', material.roughness)
            changes['classic'] = (float(np.clip(.04 * (1 - metal) + metal, 0, 1)),
                                  float(np.clip(1 - rough, 0, 1)),
                                  float(np.clip(metal, 0, 1)) if self.classic_reflectance else 0.)
            changes['metallic'], changes['roughness'] = _DEFAULT.metallic, _DEFAULT.roughness
        else:
            changes.update(factors)
        if ao or emit or opacity or cutoff or average:
            rule = dict(ao=ao, emissive=emit, opacity=opacity, cutoff=cutoff)
            if can_store:
                changes['base_color_texture'] = bake.base_image(material, caps, path, linear=self.linear_baked_base_color, **rule)
                changes['base_color'] = _DEFAULT.base_color
            else:
                rgb, alpha = bake.compose_base(material, path, **rule)
                changes['base_color'] = (*map(float, rgb.mean(axis=(0, 1))),
                                         float(alpha.mean()) if 'alpha_mode' in caps else 1.)
        alts = value if isinstance(value, Alternatives) else None
        self.selections[geom] = selection, alts
        return replace(material, **changes)
