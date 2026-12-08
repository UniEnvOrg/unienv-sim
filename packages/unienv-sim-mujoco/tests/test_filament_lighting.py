"""Version-pinned Filament lighting tests (NVIDIA Vulkan)."""
from os import environ

import numpy as np
import pytest

from unienv_sim import Asset, CameraSpec, DistantLight, DomeLight, Intrinsics, Lighting, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.assets.ir import AssetIR, Box, Link, PBRMaterial, Sphere, VisualGeom
from unienv_sim.conformance.scenes import initialize
from unienv_sim.world.graphics import GraphicsUnavailable
from unienv_sim.world.light_texture import generated_texture


def _object(name, geometry, position):
    visual = VisualGeom(name, geometry, material=PBRMaterial(base_color=(.6, .6, .6, 1)))
    ir = AssetIR(name, name, (Link(name, visuals=(visual,)),))
    return ObjectSpec(name, Asset(ir), fixed=True, pose=Pose(position))


def _draw(lighting, caster):
    floor = _object('floor', Box((3., 3., .08)), (0., 0., -.04))
    camera = CameraSpec('camera', (192, 192), Intrinsics(170, 170, 96, 96), pose=Pose((0, 0, 3), (0, 1, 0, 0)),
                        outputs=dict.fromkeys(('rgb', 'depth', 'seg_link'), 'mujoco.filament'))
    try:
        world = make_world(SceneSpec(.02, objects=[floor, caster], lighting=lighting, cameras=[camera]),
                           physics='mujoco', render='mujoco', num_envs=2,
                           render_options={'mujoco': {'device': {'filament': 'gpu:vulkan'}}})
    except GraphicsUnavailable as exc:
        if environ.get('UNIENV_SIM_REQUIRE_GPU') == '1':
            raise
        pytest.skip(str(exc))
    try:
        initialize(world)
        pipe = world.render_pipeline
        frame = {channel: np.asarray(value).copy() for channel, value in pipe.render(['camera'])['camera'].items()}
        assert pipe.output_metadata('camera', 'rgb')['render_device'] == 'gpu:vulkan'
        for value in frame.values():
            np.testing.assert_array_equal(value[0], value[1])
        return frame, world.build_report()['decisions']
    finally:
        world.close()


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


@pytest.mark.parametrize('variant', ['gl', 'filament'])
def test_deformable_shading_default_and_override_pixels(variant):
    from unienv_sim import ClothGrid, DeformableSpec, PhysicsSpec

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
        try:
            world = make_world(scene, physics='mujoco', render_options={'mujoco': options})
        except GraphicsUnavailable as exc:
            if environ.get('UNIENV_SIM_REQUIRE_GPU') == '1':
                raise
            pytest.skip(str(exc))
        try:
            initialize(world)
            pos = world.state()['cloth']['vertex_pos'].copy()
            pos[..., 2] += .092 * np.sin(12 * pos[..., 0] + .46) * np.cos(8 * pos[..., 1] - .31)
            world.write_state({'cloth': {'vertex_pos': pos}})
            outputs = world.render_pipeline.render(['cam'])['cam']
            frame = outputs['rgb'][0].copy()
            assert np.count_nonzero(outputs['seg_link']) > 4000
            images[mode] = frame
        finally:
            world.close()
    np.testing.assert_array_equal(images['default'], images['smooth' if variant == 'gl' else 'flat'])
    delta = np.abs(images['smooth'].astype(np.int16) - images['flat']).max(axis=-1)
    assert np.count_nonzero(delta[36:92, 35:110] > 4) > 500
