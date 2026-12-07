"""Pixel evidence for the texture channels Filament advertises for MJCF."""

from dataclasses import replace

import numpy as np
from PIL import Image
import pytest

from unienv_sim import Asset, CameraSpec, DistantLight, DomeLight, Intrinsics, Lighting, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.plugins import get_backend
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Link, PBRMaterial, VisualGeom

from .parity_evidence import claim
from .scenes import host, initialize


@pytest.mark.parametrize("field", ["base_color_texture", "emissive_texture", "normal_texture",
                                   "occlusion_texture", "metallic_roughness_texture"])
def test_filament_texture_changes_shading(sim_backend, tmp_path, field, record_property):
    role = get_backend(sim_backend).render
    if role is None or "filament" not in role.capabilities.renderers:
        pytest.skip("Filament material probe")
    consumer = f"{sim_backend}.filament"
    pair = {
        "base_color_texture": ((88, 0, 0), (0, 180, 0)),
        "emissive_texture": ((0, 0, 0), (0, 90, 0)),
        "normal_texture": ((128, 128, 255), (255, 128, 128)),
        "occlusion_texture": ((255, 255, 255), (0, 0, 0)),
        "metallic_roughness_texture": ((255, 30, 0), (255, 245, 255)),
    }[field]
    box = Box((.65, .65, .06))
    m = PBRMaterial(base_color=(.6, .3, .18, 1.), metallic=1. if "metallic" in field else 0.,
                    emissive=(1., 1., 1.) if field == "emissive_texture" else (0., 0., 0.))
    frames = []
    camera = CameraSpec("camera", (52, 52), Intrinsics(52, 52, 25.5, 25.5), outputs={"rgb": consumer},
                        pose=Pose((0, 0, 1.), (0, 1, 0, 0)))
    for i, pixel in enumerate(pair):
        tex = tmp_path / f"{field}-{i}.png"
        Image.new("RGB", (8, 8), pixel).save(tex)
        source = Asset(AssetIR("card", "card", (Link("card", inertial=Inertial(mass=1., inertia=(.04, .04, .07, 0., 0., 0.)), visuals=(VisualGeom("face", box,
            material=replace(m, **{field: str(tex)})),), collisions=(CollisionGeom("shell", box),)),)))
        dome = DomeLight(intensity=200., visible=False) if field == "occlusion_texture" else None
        lights = () if dome or field == "emissive_texture" else (DistantLight("key", illuminance=1600., angle=0., cast_shadows=False),)
        scene = SceneSpec(.02, cameras=[camera], objects=[ObjectSpec("card", source, fixed=True)],
                          lighting=Lighting(dome=dome, lights=lights))
        world = initialize(make_world(scene, physics=sim_backend, render_options={sim_backend: {"device": "cpu"}}))
        try:
            rgb = host(world.render_pipeline.render(["camera"])["camera"]["rgb"])
            frames.append(rgb[0, 23:29, 23:29].astype(float).mean(axis=(0, 1)))
        finally:
            world.close()
    assert np.max(np.abs(frames[0] - frames[1])) > 10, (field, frames)
    feature = {"normal_texture": "material.normal map", "occlusion_texture": "material.occlusion map"}.get(field)
    if feature:
        record_property("parity", [claim(consumer, feature, "native")])
