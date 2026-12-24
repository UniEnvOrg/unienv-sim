"""Nyx camera, lens and lighting checks."""
from types import SimpleNamespace as NS

import numpy as np
import pytest
from unienv_sim import CameraSpec, DomeLight, Intrinsics, Lighting, Pose, SceneSpec
from unienv_sim.conformance.scenes import host, initialize


def test_nyx_dome_rows_share_files_and_collapse_equal_maps(monkeypatch, tmp_path):
    from unienv_sim_genesis._render import nyx

    monkeypatch.setattr(nyx, '_nyx_environment', lambda dome, texture: (dome.rotation, texture))
    monkeypatch.setattr(nyx, '_nyx_dome_texture', lambda texture, layout: tmp_path / texture)
    for name in ('a.png', 'b.png'):
        (tmp_path / name).write_bytes(name.encode())
    adapter = nyx.Nyx.__new__(nyx.Nyx)
    adapter.cameras = NS(world=NS(_files=NS(name=tmp_path)))
    adapter._dome_textures = {}
    a = Lighting(dome=DomeLight(texture='a.png'))
    b = Lighting(dome=DomeLight(texture='b.png'))
    rotated = Lighting(dome=DomeLight(texture='a.png', rotation=1.))
    shared, = adapter._env_maps((a, a, a))
    maps = adapter._env_maps((a, b, rotated))
    assert maps[0] == shared and maps[1][1] != shared[1]
    assert maps[2] == (1., shared[1])
    assert len(adapter._dome_textures) == 2


@pytest.mark.gpu
@pytest.mark.nyx
def test_nyx_per_env_dome_yaw_and_masked_edit(world_factory, tmp_path):
    from PIL import Image

    # Longitudes +X,+Y,-X,-Y. Looking at +X samples them in reverse order as yaw increases.
    palette = np.array([(1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0)], np.uint8)
    path = tmp_path / 'sectors.png'
    band = palette[((np.arange(256) + 32) // 64 + 2) % 4]
    Image.fromarray(np.tile(band, (128, 1, 1)) * 255).save(path)
    dome = DomeLight(texture=str(path), intensity=160., runtime_control=True)
    camera = CameraSpec('sky', (64, 48), Intrinsics(60., 60., 32., 24.),
                        pose=Pose((0., 0., 2.), (.5, -.5, .5, -.5)), outputs={'rgb': 'genesis.nyx'})
    scene = SceneSpec(.02, cameras=[camera], lighting=Lighting(dome=dome, lights=()))
    opts = {'genesis': {'nyx_spp': 4, 'nyx_denoise': False}}
    pipe = initialize(world_factory(scene, num_envs=4, render_options=opts)).render_pipeline

    def patches():
        return host(pipe.render(['sky'])['sky']['rgb'])[:, 20:28, 28:36].mean((1, 2))

    shared = patches()
    pipe.set_dome(rotation=np.arange(4) * (np.pi / 2))
    before = patches()
    np.testing.assert_array_equal(before > 80., palette[[0, 3, 2, 1]])
    saved = pipe.render_state()
    mask = np.array([False, True, False, False])
    pipe.set_dome(mask=mask, color=(1., 1., .5), intensity=80., rotation=np.pi)
    after = patches()
    np.testing.assert_array_equal(after[~mask], before[~mask])
    assert max(after[1, :2]) < 5 and 30 < after[1, 2] < before[2, 2] - 30
    pipe.write_render_state(saved)
    np.testing.assert_array_equal(patches(), before)
    pipe.set_dome(rotation=0.)
    np.testing.assert_array_equal(patches(), shared)


def test_nyx_optics_require_verified_layout(monkeypatch):
    from unienv_sim_genesis import spec

    versions = {'genesis-world': '1.7.0', 'gs-nyx-plugin': '0.2.1', 'gs-nyx': '0.2.1'}
    monkeypatch.setattr(spec, 'version', versions.__getitem__)
    assert spec._nyx_optics() == {'exposure', 'focus'}
    versions['gs-nyx'] = '0.2.2'
    assert not spec._nyx_optics()


@pytest.mark.gpu
@pytest.mark.nyx
def test_nyx_camera_optics_same_tick(world_factory):
    from dataclasses import replace

    from unienv_sim import CameraOptics
    from unienv_sim.world.light_texture import srgb_to_linear

    fixed = CameraSpec('fixed', (64, 48), Intrinsics(48., 48., 32., 24.),
                       pose=Pose((0., 0., 1.)), outputs={'rgb': 'genesis.nyx'})
    edited = replace(fixed, name='edited', optics=CameraOptics(exposure_ev100=8.))
    dome = DomeLight(intensity=120., runtime_control=True)
    scene = SceneSpec(.02, cameras=[fixed, edited], lighting=Lighting(dome=dome, lights=(), exposure_ev100=9.))
    opts = {'genesis': {'nyx_spp': 4, 'nyx_denoise': False}}
    pipe = initialize(world_factory(scene, num_envs=2, render_options=opts)).render_pipeline
    pipe.set_dome(color=(1., .4, .3), mask=np.array([False, True]))
    poses = {name: pipe.camera_pose(name) for name in ('fixed', 'edited')}
    original = pipe.render_state()

    def images():
        frames = pipe.render(['fixed', 'edited'])
        return tuple(host(frames[name]['rgb']).copy() for name in ('fixed', 'edited'))

    def linear(frame):
        return srgb_to_linear(frame[..., 0] / 255.).mean((1, 2))

    reference, bright = images()
    assert not np.array_equal(reference[0], reference[1])
    np.testing.assert_allclose(linear(bright), linear(reference)*2, rtol=.02)
    pipe.set_camera_optics('edited', exposure_ev100=10.)
    untouched, dark = images()
    np.testing.assert_array_equal(untouched, reference)
    np.testing.assert_allclose(linear(dark), linear(reference)*.5, rtol=.02)
    for name, before in poses.items():
        np.testing.assert_array_equal(pipe.camera_pose(name), before)
    pipe.write_render_state(original)
    np.testing.assert_array_equal(images(), (reference, bright))

    def check_restored(expected):
        untouched, restored = images()
        np.testing.assert_array_equal(untouched, reference)
        np.testing.assert_allclose(restored, expected, atol=5, rtol=0)
        assert np.abs(restored.astype(float) - expected).mean() < .02

    pipe.set_camera_optics('edited', exposure_ev100=None, f_stop=1., focus_distance=.3)
    np.testing.assert_allclose(linear(images()[1]), linear(reference), rtol=.02)
    pipe.set_camera_optics('edited', f_stop=None, focus_distance=None)
    check_restored(reference)
    pipe.write_render_state(original)
    check_restored(bright)


@pytest.mark.gpu
@pytest.mark.nyx
def test_nyx_focus_plane(world_factory):
    from unienv_sim import CameraOptics
    from unienv_sim.assets import Box, PBRMaterial, VisualGeom
    from unienv_sim.conformance.fisheye import _object

    # Three bar patterns with identical projected spacing at different depths.
    distances = (.16, .32, 1.28)
    objects = []
    for i, depth in enumerate(distances):
        scale = depth / 192
        box = Box((4 * scale, 56 * scale, .0005))
        bars = tuple(VisualGeom(f'bar{j}', box, Pose(((j - 3.5) * 8 * scale, 0., 0.)),
                                PBRMaterial(base_color=(0., 0., 0., 1.))) for j in range(8))
        objects.append(_object(f'target{i}', box, ((i-1)*96*scale, 0., depth), visuals=bars))
    optics = CameraOptics(f_stop=1., focus_distance=distances[0])
    camera = CameraSpec('focus', (288, 128), Intrinsics(192., 192., 144., 64.),
                        outputs={'rgb': 'genesis.nyx'}, optics=optics)
    scene = SceneSpec(.02, objects=objects, cameras=[camera],
                      lighting=Lighting(dome=DomeLight(intensity=240.), lights=()))
    opts = {'genesis': {'nyx_spp': 32, 'nyx_denoise': False}}
    pipe = initialize(world_factory(scene, num_envs=1, render_options=opts)).render_pipeline

    def contrast():
        image = host(pipe.render(['focus'])['focus']['rgb'])[0].mean(-1)
        return [image[48:80, x-24:x+24].std() for x in (48, 144, 240)]

    scores = [contrast()]
    for distance in distances[1:]:
        pipe.set_camera_optics('focus', focus_distance=distance)
        scores.append(contrast())
    scores = np.array(scores)
    assert (scores.diagonal() > 1.5 * (scores - np.diag(scores.diagonal())).max(0)).all(), scores
    pipe.set_camera_optics('focus', f_stop=None, focus_distance=None)
    assert (np.array(contrast()) > .9 * scores.diagonal()).all()
