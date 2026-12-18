"""Fisheye alignment on real pinhole renderers, including all twelve cube edges."""
import numpy as np
import pytest

from unienv_sim.cameras import rays
from unienv_sim.plugins import get_backend
from unienv_sim.world.graphics import GraphicsUnavailable


@pytest.fixture
def cubemap_render(sim_backend, graphics_path):
    if not graphics_path or not get_backend(sim_backend).render.capabilities.for_variant(graphics_path[0]).cubemap_faces:
        pytest.skip('cubemap renderers')
    pytest.importorskip('scipy')
    from .fisheye import capture

    variant, api, device, forced = graphics_path
    route = f'{sim_backend}.{variant}'

    def draw(scene):
        try:
            return capture(scene, sim_backend, render_options={sim_backend: {'graphics': api, 'device': device}})
        except GraphicsUnavailable as exc:
            if not forced:
                pytest.skip(str(exc))
            raise

    return route, draw


def test_alignment(cubemap_render, sim_backend, record_property):
    route, draw = cubemap_render
    if get_backend(sim_backend).purpose == 'testing':
        pytest.skip('reference draws boxes and points only')
    pytest.importorskip('trimesh')
    from .fisheye import alignment_scene, metrics

    scene = alignment_scene(route, 1., (.05, -.01, 0., 0.))
    frames, labels = draw(scene)
    camera, = scene.cameras
    m = metrics(camera, frames, labels)
    record_property('alignment', m)
    assert m['corners'] >= 75 and m['median_px'] <= .5 and m['max_px'] <= 1, m
    assert np.linalg.norm(m['offset']) <= .05, m
    assert m['median_mm'] <= 1 and m['p99_mm'] <= 5 and m['z_relative'] <= 1e-4, m
    assert min(m['iou'].values()) >= .97 and m['masked'], m


def test_seams(cubemap_render):
    from .fisheye import seam_grids, seam_scene

    route, draw = cubemap_render
    scene = seam_scene(route)
    frames, labels = draw(scene)
    camera, = scene.cameras
    dirs, valid = rays(camera.resolution, camera.intrinsics, camera.distortion)
    seg, distance, depth = (frames[key] for key in ('seg_entity', 'range', 'depth'))
    assert np.all(seg[~valid] == -1) and np.isnan(distance[~valid]).all() and np.isnan(depth[~valid]).all()
    assert not frames['rgb'][~valid].any()
    np.testing.assert_array_equal(np.isposinf(distance), seg == 0)
    np.testing.assert_array_equal(np.isposinf(depth), seg == 0)
    rear = (seg > 0) & (dirs[..., 2] <= 0)
    assert rear.any() and np.isnan(depth[rear]).all()
    for i, (rotation, normal) in enumerate(seam_grids()):
        # Project each analytic grid, requiring continuous RGB, ID and range
        # across the entire bar interior and clean background in the gaps.
        near = (dirs @ normal) > .96
        x, y, z = (dirs[near] @ rotation.as_matrix()).T
        u, v = x/z, y/z
        for center in (-.1, 0., .1):
            bar = (abs(u) < .19) & (abs(v - center) < .010)
            assert u[bar].min() < -.17 and u[bar].max() > .17
            assert (seg[near][bar] == labels[f'grid{i}']).all(), i
            np.testing.assert_allclose(distance[near][bar], 1/z[bar], atol=.002)
            # Compare adjacent pixels across the seam, not the two far ends
            # of a bar (where view-dependent shading can legitimately differ).
            seam = bar & (abs(u) < .015)
            assert u[seam].min() < 0 < u[seam].max()
            rgb = frames['rgb'][near][seam].astype(float)
            assert rgb.max() > 0 and np.ptp(rgb, axis=0).max() <= 4, i
        gap = (abs(u) < .19) & (abs(abs(v) - .05) < .01)
        assert (seg[near][gap] == 0).all()
