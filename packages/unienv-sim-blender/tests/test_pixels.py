"""Small Blender image probes for backend-specific photometry and shader channels."""
from dataclasses import replace
from math import pi

import numpy as np
import pytest

from unienv_sim import (Asset, CameraSpec, DiskLight, DistantLight, Intrinsics, Lighting, ObjectSpec, Pose,
                        RectLight, SceneSpec, SpotLight, make_world)
from unienv_sim.assets.ir import AssetIR, Box, Link, PBRMaterial, VisualGeom
from unienv_sim.conformance.scenes import asset, grey_card, initialize
from unienv_sim.conformance.helpers import lighting_camera
from unienv_sim.world.light_texture import linear_to_srgb
from unienv_sim.world.lighting import saturation_luminance


def run(scene):
    world = make_world(scene, physics='reference', render='blender')
    try:
        initialize(world)
        pipe = world.render_pipeline
        images = pipe.render([cam.name for cam in scene.cameras])
        return images, {cam.name: pipe.output_metadata(cam.name, 'rgb') for cam in scene.cameras}
    finally:
        world.close()


def cameras(outputs=('rgb',)):
    return [replace(lighting_camera(f'blender.{variant}', variant), outputs=dict.fromkeys(outputs, f'blender.{variant}'))
            for variant in ('cycles', 'eevee')]


def test_rect_disk_flux_and_size(tmp_path, record_property):
    card = grey_card(tmp_path / 'card.urdf')
    expected = float(255 * linear_to_srgb(.5 * 1000. / (pi * saturation_luminance(9.))))
    measurements = {}
    for size in (.03, .12):
        for light in [RectLight('area', pose=Pose((0, 0, 1.01)), size=(size, size), power=pi*1000, cast_shadows=False),
                      DiskLight('area', pose=Pose((0, 0, 1.01)), radius=size / 2, power=pi*1000, cast_shadows=False)]:
            frames, _ = run(SceneSpec(.02, objects=[card], cameras=cameras(), lighting=Lighting(lights=[light], dome=None)))
            for variant, data in frames.items():
                center = float(data['rgb'][0, 30:34, 30:34].mean())
                measurements.setdefault(variant, {})[f'{type(light).__name__}:{size}'] = center
                assert center == pytest.approx(expected, abs=14), (variant, light, center)
    record_property('backend.blender.area_flux_srgb8', {'expected': expected, 'actual': measurements})


def test_spot_profile_and_eevee_penumbra(tmp_path, record_property):
    card = grey_card(tmp_path / 'card.urdf')
    spot = SpotLight('spot', pose=Pose((0, 0, .51)), cone_angle=20., cone_softness=1., power=190., cast_shadows=False)
    spot_frames, _ = run(SceneSpec(.02, objects=[card], cameras=cameras(), lighting=Lighting(lights=[spot], dome=None)))
    profiles = {name: frames['rgb'][0, 31:34].mean(axis=(0, 2))[32:39].tolist() for name, frames in spot_frames.items()}
    for profile in profiles.values():
        assert profile[0] > profile[-1] + 20, profile
    # Upper block casts onto the receiver; offset the light so the shadow isn't hidden
    # by the block itself in the top-down camera.
    occluder = ObjectSpec('block', asset('box.urdf'), fixed=True, pose=Pose((-.02, 0., .22)))
    cam = lighting_camera('blender.eevee', 'eevee')
    cam = replace(cam, resolution=(96, 64), intrinsics=Intrinsics(175., 175., 48., 32.))
    widths = {}
    for size in (.02, .38):
        panel = RectLight('panel', pose=Pose((.35, 0., .65)), size=(size, size), power=1000.)
        frames, _ = run(SceneSpec(.02, objects=[card, occluder], cameras=[cam], lighting=Lighting(lights=[panel], dome=None)))
        profile = frames['eevee']['rgb'][0, 29:35, 28:41].mean(axis=(0, 2))
        # Measure shades between the dark shadow and lit patch, not antialiasing at the card boundary.
        widths[str(size)] = profile.tolist()
    record_property('backend.blender.spot_profiles_srgb8', profiles)
    record_property('backend.blender.eevee_shadow_profiles_srgb8', widths)
    assert not np.allclose(widths['0.02'], widths['0.38'], atol=4)


@pytest.mark.parametrize('target', ['gltf', 'usd'])
def test_blender_pbr_channels_change_pixels(target, tmp_path, record_property):
    from PIL import Image

    canonical = asset('box.urdf')
    if target == 'usd':
        pytest.importorskip('pxr.Usd')
    def texture(name, color):
        file = tmp_path / f'{name}.png'
        Image.new('RGB', (4, 4), color).save(file)
        return str(file)

    neutral = PBRMaterial(base_color=(.32, .32, .32, 1.), roughness=.44)
    # Each column changes just the authored channel or texture.
    patches = {
        'base_color': dict(base_color=(.8, .02, .02, 1.)),
        'base_color_texture': dict(base_color_texture=texture('green', (12, 255, 12))),
        'metallic': dict(metallic=1., roughness=.9),
        'roughness': dict(metallic=1., roughness=.03),
        'metallic_roughness_texture': dict(metallic=1., roughness=1., metallic_roughness_texture=texture('packed', (255, 100, 0))),
        'normal_texture': dict(normal_texture=texture('tilted', (245, 128, 171))),
        'emissive': dict(emissive=(.35, .03, .02)),
        'emissive_texture': dict(emissive=(.35, .35, .35), emissive_texture=texture('emit', (10, 200, 10))),
        'opacity_texture': dict(opacity_texture=texture('mask', (0, 0, 0)), alpha_mode='mask'),
        'occlusion_texture': dict(occlusion_texture=texture('ao', (0, 0, 0))),
    }
    controls = {'metallic': replace(neutral, roughness=.9),
                'roughness': replace(neutral, metallic=1., roughness=.9),
                'metallic_roughness_texture': replace(neutral, metallic=1., roughness=1.),
                'emissive_texture': replace(neutral, emissive=(.35, .35, .35))}
    pairs = dict(base=(neutral, neutral), **{field: (controls.get(field, neutral), replace(neutral, **patch))
                                            for field, patch in patches.items()})
    # Compare wells-separated but identically lit swatches, on the same render graph.
    # Reverse left/right for the second row if a camera-dependent effect is suspected.
    n = len(pairs)
    outputs = {'rgb': None, 'seg_link': None}
    cams = [CameraSpec(variant, (42*n, 84), Intrinsics(500., 500., (42*n-1)/2, 41.5),
                       pose=Pose((0, 0, 2.), (0, 1, 0, 0)),
                       outputs=dict.fromkeys(outputs, f'blender.{variant}')) for variant in ('cycles', 'eevee')]
    objects = []
    for i, (field, pair) in enumerate(pairs.items()):
        for row, material in enumerate(pair):
            name = f'{field}_{row}'
            ir = AssetIR(name, 'box', (Link('box', visuals=(VisualGeom('panel', Box((.108, .108, .02)), material=material),)),))
            source = Asset(ir)
            if target == 'usd':
                path = source.handle('blender', 'render').file('usd')
                source = Asset.load({'*': canonical.sources['*'], 'blender:render': path})
            objects.append(ObjectSpec(name, source, fixed=True, pose=Pose(((i - (n-1)/2)*.168, (.5-row)*.168, 0.))))
    # Small oblique directional radiance: no geometric falloff across the grid.
    lighting = Lighting(lights=[DistantLight('key', pose=Pose(quat=(.9848, 0., .17365, 0.)),
                                             illuminance=1300., angle=12., cast_shadows=False)], dome=None)
    frames, metadata = run(SceneSpec(.02, objects=objects, cameras=cams, lighting=lighting))
    differences = {}
    for variant, outputs in frames.items():
        means = [outputs['rgb'][0, y-4:y+4, x-4:x+4].mean(axis=(0, 1))
                 for x in range(21, 42*n, 42) for y in (21, 63)]
        by_field = {field: float(np.linalg.norm(means[2*i+1] - means[2*i])) for i, field in enumerate(pairs)}
        differences[variant] = by_field
        if target == 'gltf':
            # On the generated path UniEnv Sim bakes AO into base color before
            # Blender imports it; this is not native shader support for AO.
            reports = metadata[variant]['materials']['occlusion_texture_1']
            ao = [item for report in reports.values() for item in report['fallback_items']
                  if item['feature'] == 'material.occlusion_texture']
            assert [(item['rule_id'], item['category']) for item in ao] == [
                ('material.occlusion_texture.occlusion', 'baked')]
            i = list(pairs).index('occlusion_texture')
            assert np.all(means[2*i] - means[2*i+1] > 8), (variant, by_field)
        else:
            # The supplied native USD bypasses the portable material bake.
            assert by_field['occlusion_texture'] < 12, (variant, by_field)
        for field in set(pairs) - {'base', 'occlusion_texture'}:
            # Metallic and roughness can be close at certain view angles;
            # still require a delta appreciably larger than the unmodified pair.
            threshold = 2.5 if field in {'metallic', 'roughness'} else 8.
            assert by_field[field] > threshold, (variant, field, by_field)
    record_property('backend.blender.pbr_pixel_deltas', differences)


@pytest.mark.parametrize("as_backdrop", [False, True])
def test_splat_routing_explicit_geometry_exclusion(tmp_path, as_backdrop):
    from unienv_sim import Alternative, Alternatives, SplatBackdrop, SplatSpec

    path = tmp_path / 'cloud.ply'
    fields = 'x y z nx ny nz f_dc_0 f_dc_1 f_dc_2 opacity scale_0 scale_1 scale_2 rot_0 rot_1 rot_2 rot_3'
    path.write_text('ply\nformat ascii 1.0\nelement vertex 1\n' + ''.join(f'property float {k}\n' for k in fields.split())
                    + 'end_header\n0 0 0 0 0 0 1.77 -1.77 -1.77 8 -2 -2 -3 1 0 0 0\n')
    cam = CameraSpec('c', (40, 40), Intrinsics(40., 40., 20., 20.),
                     outputs={'rgb': 'blender.cycles', 'depth': 'blender.eevee'})
    splat = SplatSpec('gs', str(path), Pose((0, 0, 1.)))
    scene = SceneSpec(.02, cameras=[cam], lighting=Lighting(lights=[], dome=None))
    if as_backdrop:
        scene.backdrop = Alternatives(Alternative(10, SplatBackdrop(splat), 'cloud'),
                                      Alternative(0, None, 'rigid-only'),
                                      overrides={'blender.cycles': 'cloud'})
    else:
        scene.splats = [splat]
    for bad in [replace(cam, outputs={'rgb': 'blender.cycles', 'depth': 'blender.cycles'}),
                replace(cam, outputs={**cam.outputs, 'rgb_debug': 'overlay'})]:
        with pytest.raises(ValueError, match='splat'):
            make_world(replace(scene, cameras=[bad]), physics='reference', render='blender').freeze_scene()
    world = make_world(scene, physics='reference', render='blender')
    try:
        initialize(world)
        pipe = world.render_pipeline
        pixels = pipe.render(['c'])['c']
        assert pixels['rgb'][0, 20, 20, 0] > 100
        assert np.isposinf(pixels['depth'][0, 20, 20])
        assert pipe.output_metadata('c', 'rgb')['includes_splats']
        assert not pipe.output_metadata('c', 'depth').get('includes_splats', False)
    finally:
        world.close()


def test_native_spz_splats_rgb(tmp_path):
    """Generate a legacy v2 two-splat fixture (RUB, SH degree zero), no encoder dependency."""
    import gzip
    import struct
    from unienv_sim import SplatSpec

    path = tmp_path / 'red-green.spz'
    n, fractional_bits = 2, 12
    header = struct.pack('<4sIIBBBB', b'NGSP', 2, n, 0, fractional_bits, 0, 0)
    positions = [(-.17, 0., 0.), (.17, 0., 0.)]
    xyz = b''.join(round(p * 2**fractional_bits).to_bytes(3, 'little', signed=True)
                   for point in positions for p in point)
    opacity = bytes([254, 254])
    colors = bytes([207, 48, 48, 48, 207, 48])
    scales = bytes([112, 112, 112]) * n  # exp(112 / 16 - 10) ≈ 0.05 m
    rotations = bytes([128, 128, 128]) * n  # identity quaternion (xyz stored, w reconstructed)
    path.write_bytes(gzip.compress(header + xyz + opacity + colors + scales + rotations, mtime=0))
    cams = [CameraSpec(variant, (48, 40), Intrinsics(45., 45., 24., 20.), outputs={'rgb': f'blender.{variant}'})
            for variant in ('cycles', 'eevee')]
    scene = SceneSpec(.02, cameras=cams, splats=[SplatSpec('spz', str(path), Pose((0, 0, 1.)))],
                      lighting=Lighting(lights=[], dome=None))
    frames, metadata = run(scene)
    for variant, data in frames.items():
        rgb = data['rgb'][0]
        red = rgb[18:23, 14:20].mean(axis=(0, 1))
        green = rgb[18:23, 28:34].mean(axis=(0, 1))
        assert red[0] > red[1] + 75 and green[1] > green[0] + 75, (variant, red, green)
        assert metadata[variant]['includes_splats']
