"""Version-pinned Filament lighting tests (NVIDIA Vulkan)."""
from contextlib import contextmanager
from os import environ

import numpy as np
import pytest

from unienv_sim import (Asset, Background, CameraSpec, ClothGrid, DeformableMaterial, DeformableSpec, DistantLight,
                        DomeLight, Intrinsics, Lighting, ObjectSpec, PhysicsSpec, PointLight, Pose, SceneSpec,
                        SpotLight, make_world)
from unienv_sim.assets.ir import AssetIR, Box, Link, PBRMaterial, Sphere, VisualGeom
from unienv_sim.conformance.scenes import initialize
from unienv_sim.world.graphics import GraphicsUnavailable
from unienv_sim.world.light_texture import generated_texture, srgb_to_linear


@contextmanager
def _gpu_world(scene, **kwargs):
    # Graphics paths are negotiated at the first reload, not at make_world().
    world = None
    try:
        world = make_world(scene, physics='mujoco', **kwargs)
        initialize(world)
    except GraphicsUnavailable as exc:
        if environ.get('UNIENV_SIM_REQUIRE_GPU') == '1':
            raise
        pytest.skip(str(exc))
    else:
        yield world
    finally:
        if world is not None:
            world.close()


def _object(name, geometry, position, *, color=(.6, .6, .6, 1), roughness=1.):
    visual = VisualGeom(name, geometry, material=PBRMaterial(base_color=color, roughness=roughness))
    ir = AssetIR(name, name, (Link(name, visuals=(visual,)),))
    return ObjectSpec(name, Asset(ir), fixed=True, pose=Pose(position))


def _draw(lighting, caster):
    floor = _object('floor', Box((3., 3., .08)), (0., 0., -.04))
    camera = CameraSpec('camera', (192, 192), Intrinsics(170, 170, 96, 96), pose=Pose((0, 0, 3), (0, 1, 0, 0)),
                        outputs=dict.fromkeys(('rgb', 'depth', 'seg_link'), 'mujoco.filament'))
    with _gpu_world(SceneSpec(.02, objects=[floor, caster], lighting=lighting, cameras=[camera]),
                    render='mujoco', num_envs=2,
                    render_options={'mujoco': {'device': {'filament': 'gpu:vulkan'}}}) as world:
        pipe = world.render_pipeline
        frame = {channel: np.asarray(value).copy() for channel, value in pipe.render(['camera'])['camera'].items()}
        assert pipe.output_metadata('camera', 'rgb')['render_device'] == 'gpu:vulkan'
        for value in frame.values():
            np.testing.assert_array_equal(value[0], value[1])
        return frame, world.build_report()['decisions']


def test_filament_panel_fill_tracks_enclosure_and_power():
    import mujoco as mj
    from unienv_sim_mujoco._ibl import image_light

    # A floor alone is not a room. Add the other five faces via group 1.
    spec = mj.MjSpec()
    for normal in np.vstack((np.eye(3), -np.eye(3))):
        spec.worldbody.add_geom(type=mj.mjtGeom.mjGEOM_BOX, pos=normal * 2.05,
                                size=np.where(normal, .05, 2.), group=int(normal[2] != -1))
    model = spec.compile()
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    panel = SpotLight('panel', pose=Pose((0., 0., 1.9)), cone_angle=90., cone_softness=1., power=5000.)
    groups = mj.MjvOption().geomgroup.copy()
    groups[1] = 0
    assert image_light(model, data, groups, [panel], None) == (None, 0.)
    groups[1] = 1
    key, _ = image_light(model, data, groups, [panel], None)
    assert key.bounce[0][1][0] > 0.
    panel.power = 0.
    assert image_light(model, data, groups, [panel], DomeLight(intensity=100.)) == (None, 0.)


def test_filament_hdr_image_light_preserves_mirror_peak_and_filters_reflections():
    import struct
    from unienv_sim_mujoco._ibl import image_ktx, image_light

    image = np.full((256, 512, 3), .25, np.float32)
    image[:2] = 100000.  # Beyond the range of float16 without the light's intensity scale.
    dome = DomeLight(texture=generated_texture(image, exr=False))
    key, _ = image_light(None, None, None, [], dome)
    payload, scale = image_ktx(key)
    header = struct.unpack_from('<13I', payload, 12)
    assert header[4] == 0x881A  # GL_RGBA16F
    faces, levels, metadata = header[-3:]
    assert (faces, levels) == (6, 5)
    assert payload[68:71] == b'sh\0'
    offset = 64 + metadata
    peaks = []
    for level in range(levels):
        face_bytes, = struct.unpack_from('<I', payload, offset)
        pixels = np.frombuffer(payload, '<f2', count=faces*face_bytes//2, offset=offset+4)
        rgb = pixels.reshape(-1, 4)[:, :3].astype(np.float32) * scale
        assert np.isfinite(rgb).all()
        if level == 0:
            assert np.median(rgb) == pytest.approx(.25, rel=.001)
        peaks.append(rgb.max())
        offset += 4 + faces*face_bytes
    assert peaks[0] == pytest.approx(100000., rel=.001)
    assert .25 < peaks[-1] < peaks[0] / 100


def test_filament_hdr_dome_lights_unlit_side_of_panel():
    # A small sun at the zenith must not quantize the rest of the IBL
    # to zero. The camera sees the face pointing away from the sun.
    image = np.full((256, 512, 3), .25, np.float32)
    image[:2] = 50000.
    dome = DomeLight(texture=generated_texture(image, exr=False), intensity=120., visible=False)
    panel = _object('panel', Box((1., 1., .04)), (0., 0., 1.))
    camera = CameraSpec('camera', (64, 64), Intrinsics(64, 64, 32, 32))
    lighting = Lighting(dome=dome, lights=[DistantLight('sun', illuminance=1000.)])
    with _gpu_world(SceneSpec(.02, objects=[panel], cameras=[camera], lighting=lighting), renderer='filament') as world:
        pipe = world.render_pipeline

        def brightness():
            pixels = pipe.render(['camera'])['camera']['rgb'][0, 24:40, 24:40]
            return srgb_to_linear(pixels / 255.).mean()

        assert brightness() == pytest.approx(.6 * .25 * 120. / (1.2 * 2**9), rel=.35)
        pipe.set_dome(intensity=0.)
        assert brightness() < .002


def test_filament_screen_space_dome_occlusion_vulkan():
    texture = generated_texture(np.ones((24, 48, 3), np.float32), exr=False)
    caster = _object('sphere', Sphere(.33), (0., 0., .34))
    dark, report = _draw(Lighting(dome=DomeLight(texture=texture, intensity=110., visible=False, cast_shadows=True),
                                  lights=()), caster)
    clear, _ = _draw(Lighting(dome=DomeLight(texture=texture, intensity=110., visible=False, cast_shadows=False),
                              lights=()), caster)
    assert any(r['rule_id'] == 'lighting.dome.shadows.screen_space' and r['category'] == 'approximated' for r in report)
    assert not any(r['rule_id'] == 'lighting.dome.shadows.off' for r in report)
    for channel in ('depth', 'seg_link'):
        np.testing.assert_array_equal(dark[channel], clear[channel])
    delta = clear['rgb'].astype(int) - dark['rgb']
    assert (delta[..., 0] > 2).sum() > 500


def test_filament_directional_bulb_softens_shadow_vulkan():
    caster = _object('block', Box((.45, .5, .12)), (0., 0., .85))

    def scene(angle):
        return Lighting(dome=None, lights=(DistantLight('sun', pose=Pose(quat=(.9238795, 0, .3826834, 0)),
                                                         illuminance=2400., angle=angle),))

    hard, _ = _draw(scene(0.), caster)
    soft, report = _draw(scene(12.), caster)
    assert not any(r['rule_id'] == 'lighting.angle' for r in report)
    np.testing.assert_array_equal(hard['depth'], soft['depth'])
    np.testing.assert_array_equal(hard['seg_link'], soft['seg_link'])
    floor = hard['seg_link'] == 1
    # The larger bulb produces more intermediate values at the penumbra,
    # not merely a uniform luminance change on the floor.
    def midtones(frame):
        value = frame['rgb'][..., 0][floor]
        return np.count_nonzero((value > 16) & (value < .85 * value.max()))

    assert midtones(soft) > midtones(hard) + 100


@pytest.mark.parametrize("light_type", [PointLight, SpotLight])
def test_filament_local_bulb_softens_shadow_vulkan(light_type):
    caster = _object('block', Box((.45, .5, .12)), (0., 0., .65))

    def scene(radius):
        # Point power is spread over the full sphere, unlike spot power.
        emitter = light_type('bulb', pose=Pose((.75, .4, 2.)),
                             power=4000. if light_type is PointLight else 2000., radius=radius)
        return Lighting(dome=None, lights=(emitter,))

    hard, _ = _draw(scene(.001), caster)
    soft, report = _draw(scene(.30), caster)
    assert not any(row['rule_id'] == 'lighting.radius' for row in report)
    for key in ('seg_link', 'depth'):
        np.testing.assert_array_equal(hard[key], soft[key])
    delta = np.abs(hard['rgb'].astype(np.int16) - soft['rgb'].astype(np.int16)).max(axis=-1)
    assert np.count_nonzero(delta[hard['seg_link'] == 1] > 3) > 100


@pytest.mark.parametrize('variant,depth', [('gl', .399), ('filament', .400)])
def test_cloth_front_and_back_do_not_render_the_contact_envelope(variant, depth):
    cloth = DeformableSpec('cloth', 'cloth', ClothGrid((.10, .10), (5, 5)), pose=Pose((0., 0., .6)),
                           material=DeformableMaterial(thickness=.002, contact_thickness=.008))
    camera = CameraSpec('cam', (112, 100), Intrinsics(230., 230., 56., 50.),
                        pose=Pose((0., 0., 1.), (0., 1., 0., 0.)), outputs=dict.fromkeys(('rgb', 'depth')))
    light = Lighting(dome=None, lights=[DistantLight('sun', illuminance=900., cast_shadows=False)])
    scene = SceneSpec(.002, deformables=[cloth], cameras=[camera], lighting=light)
    with _gpu_world(scene, renderer=variant) as world:
        model, _ = world.native
        vertices = world.state()['cloth']['vertex_pos'].copy()
        colors = []
        for side in (1, -1):
            vertices[..., 0] *= side
            world.write_state({'cloth': {'vertex_pos': vertices}})
            frame = world.render_pipeline.render(['cam'])['cam']
            # GL extrudes a 1 mm half-skin; Filament draws the mid-surface.
            np.testing.assert_allclose(frame['depth'][0, 40:60, 46:66], depth, atol=1e-4)
            np.testing.assert_allclose(model.flex_radius, [.004])
            colors.append(frame['rgb'][0, 50, 56].copy())
        assert colors[0].min() > 60
        np.testing.assert_allclose(colors[0], colors[1], atol=2)


@pytest.mark.parametrize('variant', ['gl', 'filament'])
def test_deformable_shading_default_and_override_pixels(variant):
    cloth = DeformableSpec('cloth', 'cloth', ClothGrid((.62, .58), (8, 8)), pose=Pose((0, 0, .7)),
                           color=(.34, .66, .93, 1.))
    camera = CameraSpec('cam', (144, 128), Intrinsics(148., 148., 71.5, 63.5),
                        pose=Pose((0., 0., 1.64), (0., 1., 0., 0.)),
                        outputs=dict.fromkeys(('rgb', 'seg_link'), f'mujoco.{variant}'))
    scene = SceneSpec(.01, deformables=[cloth], cameras=[camera], physics=PhysicsSpec(gravity=(0, 0, 0)))
    images = {}
    for mode in ('default', 'flat', 'smooth'):
        options = {'device': {variant: ('gpu:opengl' if variant == 'gl' else 'gpu:vulkan')}}
        if mode != 'default':
            options['deformable_shading'] = mode
        with _gpu_world(scene, render_options={'mujoco': options}) as world:
            pos = world.state()['cloth']['vertex_pos'].copy()
            pos[..., 2] += .092 * np.sin(12 * pos[..., 0] + .46) * np.cos(8 * pos[..., 1] - .31)
            world.write_state({'cloth': {'vertex_pos': pos}})
            outputs = world.render_pipeline.render(['cam'])['cam']
            frame = outputs['rgb'][0].copy()
            assert np.count_nonzero(outputs['seg_link']) > 4000
            images[mode] = frame
    np.testing.assert_array_equal(images['default'], images['smooth' if variant == 'gl' else 'flat'])
    delta = np.abs(images['smooth'].astype(np.int16) - images['flat']).max(axis=-1)
    assert np.count_nonzero(delta[36:92, 35:110] > 4) > 500


def test_filament_smooth_cloth_gradients_use_full_rgb8():
    cloth = DeformableSpec('cloth', 'cloth', ClothGrid((.62, .58), (8, 8)), pose=Pose((0, 0, .7)),
                           color=(.34, .66, .93, 1.))
    camera = CameraSpec('cam', (360, 320), Intrinsics(370., 370., 179.5, 159.5),
                        pose=Pose((0, 0, 1.64), (0, 1, 0, 0)),
                        outputs=dict.fromkeys(('rgb', 'seg_link'), 'mujoco.filament'))
    sun = DistantLight('sun', pose=Pose(quat=(.9238795325, -.2705980501, .2705980501, 0)),
                       illuminance=1700., cast_shadows=False)
    scene = SceneSpec(.01, deformables=[cloth], cameras=[camera], physics=PhysicsSpec(gravity=(0, 0, 0)),
                      lighting=Lighting(lights=[sun], dome=DomeLight(intensity=120.)))
    with _gpu_world(scene, render_options={'mujoco': {'device': {'filament': 'gpu:vulkan'}, 'deformable_shading': 'smooth'}}) as world:
        pos = world.state()['cloth']['vertex_pos'].copy()
        x, y = pos[..., 0], pos[..., 1]
        pos[..., 2] += .092 * np.sin(12*x + .46) * np.cos(8*y - .31) + .035 * np.sin(17*y)
        world.write_state({'cloth': {'vertex_pos': pos}})
        frame = world.render_pipeline.render(['cam'])['cam']
        assert np.all(frame['seg_link'][0, 94:220, 82:275] == 1)
        green = frame['rgb'][0, 94:220, 82:275, 1].astype(np.int16)
        jumps = np.abs(np.diff(green, axis=1))
        # The old post-readback gain capped all intensities at ~32 distinct
        # values and produced stair steps (21 levels and p95 jumps of 6 here).
        assert np.unique(green).size > 64
        assert np.quantile(jumps, .95) <= 3


@pytest.mark.parametrize('variant', ['gl', 'filament'])
def test_linear_base_color_on_rigid_card_and_cloth(variant):
    color = (.34, .66, .93, 1.)
    card = _object('card', Box((.40, .44, .02)), (-.26, 0, .67), color=color, roughness=.8)
    cloth = DeformableSpec('cloth', 'cloth', ClothGrid((.40, .44), (8, 8)), pose=Pose((.26, 0, .68)), color=color)
    camera = CameraSpec('cam', (360, 240), Intrinsics(300., 300., 179.5, 119.5),
                        pose=Pose((0, 0, 1.64), (0, 1, 0, 0)), outputs=dict.fromkeys(('rgb', 'seg_link'), f'mujoco.{variant}'))
    lighting = Lighting(dome=None, lights=[DistantLight('sun', illuminance=750., cast_shadows=False)],
                        background=Background(color=(.25, .25, .25), intensity=110.))
    scene = SceneSpec(.01, objects=[card], deformables=[cloth], cameras=[camera], lighting=lighting,
                      physics=PhysicsSpec(gravity=(0, 0, 0)))
    with _gpu_world(scene, render_options={'mujoco': {'device': {variant: 'gpu:opengl' if variant == 'gl' else 'gpu:vulkan'}}}) as world:
        frame = world.render_pipeline.render(['cam'])['cam']
        rgb, ids = (frame[key][0] for key in ('rgb', 'seg_link'))
        for x, label in [(100, 1), (260, 2)]:
            assert np.all(ids[100:140, x-6:x+6] == label)
            pixel = np.median(rgb[100:140, x-6:x+6], axis=(0, 1))
            assert np.all((pixel > 30) & (pixel < 240))
            linear = srgb_to_linear(pixel / 255.)
            # Separate precision and achromatic specular differences from the
            # large hue shift caused by decoding linear factors as sRGB.
            np.testing.assert_allclose(linear[:2] / linear[2], np.array(color[:2]) / color[2], atol=.04, rtol=0)
        # Independent solid sky keeps the original photometric calibration.
        assert ids[120, 10] == 0
        np.testing.assert_allclose(rgb[120, 10], 60, atol=3, rtol=0)
