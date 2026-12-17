"""Blender render-role declaration, importable even in a different Python env."""
from dataclasses import replace

from unienv_sim.plugins import (
    BackendSpec,
    Graphics,
    Hosting,
    LightingCapabilities,
    RenderCapabilities,
    RenderRole,
)
from unienv_sim.scene.material_channels import MATERIAL_CHANNELS
from unienv_sim.scene.parity import ParityRule, ParityRules
from unienv_sim.world.segmentation import SEG_OUTPUTS

LIGHTING_RULES = ParityRules("lighting", (
    ParityRule("lighting.blender.spot", "light.spot_profile", "approximated", "match on-axis intensity"),
    ParityRule("lighting.blender.uniform_shadows", "dome.uniform_shadows", "approximated", "preserve geometric occlusion"),
    ParityRule("lighting.blender.cubemap", "dome.cubemap", "baked", "resample to lat-long"),
))
MATERIAL_RULES = ParityRules("material", (
    ParityRule("material.blender.gltf_ao", "material.occlusion_texture", "approximated",
               "multiply glTF diffuse color by the authored AO factor"),
    ParityRule("material.blender.ao", "material.occlusion_texture", "dropped", "omit unshaded AO map"),
))

SURFACE_RULES = ParityRules("output", (
    ParityRule("output.blender.particles.liquid", "render.particle_surface", "approximated", "voxel isosurface"),
    ParityRule("output.blender.particles.discrete", "render.particle_surface", "approximated", "icospheres at active slots"),
))

_CYCLES = RenderCapabilities(
    renderers=("cycles", "eevee"), output_devices=("cpu",),
    graphics=(Graphics("cycles", ("nvidia:cuda", "nvidia:optix", "cpu", "amd:hip", "intel:oneapi", "apple:metal"),
                       ("nvidia:cuda", "nvidia:optix", "cpu")),), batched=True,
    # Includes KHR_materials_transmission and KHR_materials_ior via GLB.
    material_channels=MATERIAL_CHANNELS - {"metallic_texture", "roughness_texture", "opacity_texture", "occlusion_texture"},
    material_alpha_test=True, resolve_authored_materials=True,
    preserve_native_material_formats=frozenset({"gltf", "usd"}),
    outputs=frozenset({"rgb", "depth", "normals"}) | SEG_OUTPUTS,
    splat_outputs=frozenset({"rgb", "depth"}),
    deformable_surfaces=True, particle_surfaces=True, backdrop_mesh=True, backdrop_splats=frozenset({".ply", ".spz"}), seg_levels=frozenset({"entity", "link", "visual"}),
    lighting=LightingCapabilities(maps_exposure=True, lights=frozenset({"distant", "point", "spot", "rect", "disk"}),
                                  soft_shadows=True, background=frozenset({"color", "texture"}),
                                  dome=frozenset({"uniform", "texture"}), texture_dome_shadows="toggle",
                                  uniform_dome_shadows="always", spot_profile="inner_outer",
                                  # bpy Light RNA spot_size is a full angle and SunLight.angle is a diameter.
                                  light_angle_limits=(("spot", "cone_angle", .5, 90.), ("distant", "angle", 0., 180.)),
                                  per_env=frozenset({"lights", "background", "dome"})),
)
_EEVEE = replace(_CYCLES, renderers=("eevee",),
                 graphics=(Graphics("eevee", ("gpu:vulkan", "gpu:opengl", "gpu:metal"), ("gpu:vulkan",)),),
                 lighting=replace(_CYCLES.lighting, uniform_dome_shadows="never",
                                  screen_space_dome_shadows=frozenset({"texture"})))


BACKEND = BackendSpec(
    "blender", {"Renderer": ">=1,<2"},
    render=RenderRole("unienv_sim_blender.renderer:BlenderRenderer",
                      replace(_CYCLES, variants={"cycles": replace(_CYCLES, renderers=("cycles",)), "eevee": _EEVEE}),
                      ("gltf", "usd"), graphics_setup="unienv_sim_blender._graphics:setup",
                      native_elements={"compositor": "unienv_sim_blender.native_elements:compositor"},
                      host_nodes={"studio_exposure": "unienv_sim_blender.host_nodes:StudioExposure"}),
    parity_rule_tables=('unienv_sim_blender.spec:LIGHTING_RULES', 'unienv_sim_blender.spec:MATERIAL_RULES', 'unienv_sim_blender.spec:SURFACE_RULES'),
    native_options_schema="unienv_sim_blender:native_options_blender.json",
    hosting=Hosting(docker_gpu_env={"NVIDIA_DRIVER_CAPABILITIES": "compute,utility,graphics"}, python=">=3.13,<3.14", extras="sim"), native_handle="bpy.types.Scene",
    verified_with={"bpy": "5.3.1", "OpenEXR": "3.5.5"},
)
