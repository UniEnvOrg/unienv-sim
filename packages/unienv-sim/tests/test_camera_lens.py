"""Camera geometry independent of any renderer, including rays behind the focal plane."""
import json
from hashlib import sha256

import numpy as np
import pytest
from unienv_sim import (
    CameraSpec,
    Distortion,
    Intrinsics,
    SceneSpec,
    make_env,
    make_world,
)
from unienv_sim.cameras.lens import limited_camera, rays, rays_project
from unienv_sim.conformance.helpers import projection_scene
from unienv_sim.errors import UnsupportedError
from unienv_sim.nodes import CameraNode
from unienv_sim.world.image_passes import (
    mask_lens,
    normals_from_depth,
    position_from_depth,
)

IDEAL = Distortion('equidistant', (0.,) * 4)
KB4 = Distortion('equidistant', (.05, -.01, 0., 0.))
K = Intrinsics(25., 18., 39., 19.)


def test_camera_codec_and_resize():
    k = Intrinsics(24., 24., 15.5, 11.5)
    assert k.cropped(2, 5).scaled(.5) == Intrinsics(12., 12., 6.5, 3.)
    camera = CameraSpec('cam', (32, 24), k)
    scene = SceneSpec(.02, cameras=[camera])
    before = json.dumps(scene.to_dict(), sort_keys=True)
    assert 'distortion' not in before
    # Golden from origin/main, including the defaults of the old pinhole camera.
    assert sha256(before.encode()).hexdigest() == 'aae0af56a8bc07dcbd1b2bdeeb1d07b60e730a7488622fda1109e353ed9d47e7'
    assert SceneSpec.from_dict(json.loads(before)).cameras[0] == camera
    camera.distortion = Distortion('equidistant', KB4.coefficients, 92., np.eye(24, 32, dtype=bool))
    assert SceneSpec.from_dict(json.loads(json.dumps(scene.to_dict()))).cameras[0] == camera


@pytest.mark.parametrize('lens', [Distortion(), IDEAL, KB4])
@pytest.mark.parametrize('backend', ['numpy', 'torch'])
def test_inverse_cache_round_trip(lens, backend):
    xp = pytest.importorskip(backend)
    dirs, valid = rays((79, 39), K, lens, xp)
    assert dirs is rays((79, 39), K, lens, xp)[0]
    assert dirs.dtype == xp.float32 and np.asarray(valid).dtype == bool
    np.testing.assert_array_equal(dirs[19, 39], [0, 0, 1])
    np.testing.assert_allclose(np.linalg.norm(dirs, axis=-1), 1., atol=1e-6)
    y, x = np.nonzero(np.asarray(valid))
    pixels = rays_project(dirs[valid], K, lens)
    np.testing.assert_allclose(pixels, np.stack((x, y), -1), atol=2e-5)
    assert bool((dirs[..., 2] < 0).any()) == (lens.model == 'equidistant')


def test_angular_domains_and_masked_output_semantics():
    camera = CameraSpec('cam', (79, 39), K, distortion=Distortion('equidistant', IDEAL.coefficients, 95.))
    dirs, valid = rays(camera.resolution, K, camera.distortion)
    front, info = limited_camera(camera, 'front')
    _, mask = rays(front.resolution, K, front.distortion)
    np.testing.assert_array_equal(mask, valid & (dirs[..., 2] > 0))
    assert info['clipped_pixels'] == (valid & ~mask).sum() > 0
    _, info = limited_camera(camera, 'horizontal_radius')
    assert info['backend_max_angle_deg'] == pytest.approx(np.degrees(79 / 50))
    distance = np.ones((1, 39, 79), np.float32)
    z = mask_lens(distance * dirs[..., 2], camera, 'depth')
    np.testing.assert_array_equal(np.isnan(z[0]), ~mask)
    assert np.isinf(mask_lens(distance * np.inf, camera, 'depth')[0, valid]).all()
    assert (mask_lens(distance.astype('int32'), camera, 'seg_entity')[0, ~valid] == -1).all()
    rgb = np.ones(distance.shape + (3,), dtype=np.uint8)
    assert not mask_lens(rgb, camera, 'rgb')[0, ~valid].any()
    assert np.isnan(mask_lens(distance, camera, 'range')[0, ~valid]).all()
    points = position_from_depth(distance, camera, [[0., 0., 0., 1., 0., 0., 0.]])[0]
    np.testing.assert_allclose(points[valid], dirs[valid])
    assert np.isnan(points[~valid]).all()
    normals = normals_from_depth(distance, camera)[0]
    assert np.isnan(normals[~valid]).all()
    assert (np.sum(normals * dirs, axis=-1)[valid] < -.99).all()


@pytest.mark.parametrize('lens,exception,message', [
    (IDEAL, UnsupportedError, 'equidistant'),
    (Distortion('brown_conrady'), NotImplementedError, 'not implemented'),
    (Distortion('equidistant', (1.,)), ValueError, '4 finite'),
    (Distortion('equidistant', (-1., 0., 0., 0.), 40.), ValueError, 'monotonic'),
    (Distortion(mask=np.zeros((3, 2), bool)), ValueError, 'shape'),
])
def test_lens_rejected_at_build(lens, exception, message):
    scene = projection_scene('reference-camera', ('depth',))
    scene.cameras[0].distortion = lens
    with pytest.raises(exception, match=message):
        world = make_world(scene, physics='reference', render='reference-camera')
        try:
            world.freeze_scene()
        finally:
            world.close()


def test_node_range_and_mask_metadata():
    scene = projection_scene('reference-camera', ('range', 'depth'))
    camera = scene.cameras[0]
    camera.distortion = Distortion(max_angle=28.)
    dirs, valid = rays(camera.resolution, camera.intrinsics, camera.distortion)
    world = make_world(scene, physics='reference', render='reference-camera')
    node = CameraNode(world, 'camera', 'camera')
    with make_env(world, [node]) as env:
        env.reset()
        meta = node.observation_space['range'].metadata
        assert meta['distance'] == 'euclidean' and meta['distortion']['max_angle'] == 28.
        np.testing.assert_array_equal(meta['valid'], valid)
        obs = node.get_observation()
        assert np.isfinite(obs['range']).any()
        np.testing.assert_allclose(obs['range'] * dirs[..., 2], obs['depth'], rtol=1.e-6)
