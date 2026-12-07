"""Blender render-role declaration, importable even in a different Python env."""
from dataclasses import replace

from unienv_sim.world.lighting import register_exposure_mapping
from unienv_sim.plugins import BackendSpec, Hosting, RenderRole
from unienv_sim.scene.material_channels import MATERIAL_CHANNELS
from unienv_sim.world.capabilities import Graphics, LightingCapabilities, RenderCapabilities
from unienv_sim.world.segmentation import SEG_OUTPUTS

_CYCLES = RenderCapabilities(
    renderers=("cycles", "eevee"), output_devices=("cpu",),
    graphics=(Graphics("cycles", ("nvidia:cuda", "nvidia:optix", "cpu", "amd:hip", "intel:oneapi", "apple:metal"),
                       ("nvidia:cuda", "nvidia:optix", "cpu")),), batched=True,
    material_channels=MATERIAL_CHANNELS - {"metallic_texture", "roughness_texture", "opacity_texture", "occlusion_texture"},
    material_alpha_test=True,
    outputs=frozenset({"rgb", "depth", "normals"}) | SEG_OUTPUTS,
    splats=True, splat_outputs=frozenset({"rgb"}),
    deformable_surfaces=True, particle_surfaces=True, backdrop_mesh=True, backdrop_splats=frozenset({".ply", ".spz"}), seg_levels=frozenset({"entity", "link", "visual"}),
    lighting=LightingCapabilities(lights=frozenset({"distant", "point", "spot", "rect", "disk"}),
                                  soft_shadows=True, background=frozenset({"color", "texture"}),
                                  dome=frozenset({"uniform", "texture"}), texture_dome_shadows="always",
                                  per_env=frozenset({"lights", "background", "dome"})),
)
_EEVEE = replace(_CYCLES, renderers=("eevee",),
                 graphics=(Graphics("eevee", ("gpu:vulkan", "gpu:opengl"), ("gpu:vulkan",)),), lighting=replace(_CYCLES.lighting, texture_dome_shadows="never"))

register_exposure_mapping("blender.cycles", "blender.eevee")

BACKEND = BackendSpec(
    "blender", {"Renderer": ">=1,<2"},
    render=RenderRole("unienv_sim_blender.renderer:BlenderRenderer",
                      replace(_CYCLES, variants={"cycles": replace(_CYCLES, renderers=("cycles",)), "eevee": _EEVEE}),
                      ("gltf", "usd"), graphics_setup="unienv_sim_blender._graphics:setup",
                      native_elements={"compositor": "unienv_sim_blender.native_elements:compositor"},
                      host_nodes={"studio_exposure": "unienv_sim_blender.host_nodes:StudioExposure"}),
    native_options_schema="unienv_sim_blender:native_options_blender.json",
    hosting=Hosting(python=">=3.13,<3.14", extras="sim"), native_handle="bpy.types.Scene",
    verified_with={"bpy": "5.3.0", "OpenEXR": "3.5.5"},
)
