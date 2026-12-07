"""Blender render-role declaration, importable even in a different Python env."""
from dataclasses import replace

from unienv_sim.plugins import BackendSpec, Hosting, RenderRole
from unienv_sim.scene.material_channels import MATERIAL_CHANNELS
from unienv_sim.world.capabilities import LightingCapabilities, RenderCapabilities
from unienv_sim.world.segmentation import SEG_OUTPUTS

_CYCLES = RenderCapabilities(
    renderers=("cycles", "eevee"), devices=("cpu", "cuda"), batched=True, material_channels=MATERIAL_CHANNELS,
    outputs=frozenset({"rgb", "depth", "normals"}) | SEG_OUTPUTS,
    seg_levels=frozenset({"entity", "link", "visual"}),
    lighting=LightingCapabilities(lights=frozenset({"distant", "point", "spot", "rect", "disk"}),
                                  soft_shadows=True, background=frozenset({"color", "texture"}),
                                  dome=frozenset({"uniform", "texture"}), texture_dome_shadows="always",
                                  per_env=frozenset({"lights", "background", "dome"})),
)
_EEVEE = replace(_CYCLES, renderers=("eevee",), lighting=replace(_CYCLES.lighting, texture_dome_shadows="never"))
BACKEND = BackendSpec(
    "blender", {"Renderer": ">=1,<2"},
    render=RenderRole("unienv_sim_blender.renderer:BlenderRenderer",
                      replace(_CYCLES, variants={"cycles": replace(_CYCLES, renderers=("cycles",)), "eevee": _EEVEE}),
                      ("gltf", "usd")),
    hosting=Hosting(python=">=3.13,<3.14", extras="sim"), native_handle="bpy.types.Scene",
)
