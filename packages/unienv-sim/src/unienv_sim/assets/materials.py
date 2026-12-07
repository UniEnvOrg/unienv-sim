"""Capability resolution for complete, renderer-specific PBR replacements."""
from dataclasses import asdict, fields, replace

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
    def __init__(self, consumer, keys, channels):
        self.consumer, self.keys, self.channels = consumer, keys, channels
        self.report = {}

    def __call__(self, value, geom):
        validate_replacement(value, f"{self.consumer}: material on {geom}")

        def missing(material):
            return tuple(FallbackItem(f"material.{channel}", geom,
                                      "drop" if channel.endswith("_texture") else "use_default",
                                      f"{self.consumer} does not support {channel}")
                         for channel in sorted(set(_used_channels(material)) - self.channels))

        selection = choose(value, missing, consumer=f"{self.consumer}: material on {geom}", override_keys=self.keys)
        fields_to_reset = {item.feature.split(".", 1)[1] for item in selection.fallbacks}
        if "alpha_mode" in fields_to_reset:
            fields_to_reset.add("alpha_cutoff")
        self.report[geom] = {**selection.to_metadata(), "consumer": self.consumer,
                             "fallback_items": [asdict(item) for item in selection.fallbacks]}
        return replace(selection.value, **{key: getattr(_DEFAULT, key) for key in fields_to_reset})
