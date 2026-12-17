"""Vocabulary for renderer material capabilities."""
from typing import Literal, get_args

# Names follow the IR fields. A mask threshold is part of alpha_mode.
MaterialChannel = Literal[
    "base_color", "base_color_texture", "metallic", "roughness", "metallic_roughness_texture",
    "normal_texture", "occlusion_texture", "emissive", "emissive_texture", "alpha_mode",
    "metallic_texture", "roughness_texture", "opacity_texture", "transmission", "ior",
]
MATERIAL_CHANNELS = frozenset(get_args(MaterialChannel))
BASE_COLOR_CHANNELS = frozenset({"base_color", "base_color_texture"})
SCALAR_CHANNELS = BASE_COLOR_CHANNELS | {"metallic", "roughness"}
