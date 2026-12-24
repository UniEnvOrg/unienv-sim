"""Range keeps its distance-only result when richer ray hits are requested."""

import numpy as np
import pytest


def test_offset_ray_hits():
    wp = pytest.importorskip('warp')
    pytest.importorskip('trimesh')
    from types import SimpleNamespace

    from unienv_sim.conformance.scenes import contact_scene
    from unienv_sim.nodes._raycast import RayScene

    scene = contact_scene()
    values = {'floor': {}, 'box': {'scale': [(2., 1., 1.)]}}
    world = SimpleNamespace(scene=scene, device='cpu', batch_size=1,
                            sampled_scene=lambda: SimpleNamespace(values=values),
                            physics_assets={o.name: o.asset for o in scene.objects})
    rays = RayScene(world, None, [(0., 0., -1.)] * 3, 2.,
                    origins=[(0., 0., 0.), (.12, 0., 0.), (10., 0., 0.)])
    sensor = wp.array([[.06, 0., 1., 1., 0., 0., 0.]], dtype=wp.float32, device='cpu')
    poses = wp.array([[[0., 0., z, 1., 0., 0., 0.] for z in (0., .2)]], dtype=wp.float32, device='cpu')
    dist, links, normals = [wp.empty((1, 3), dtype=t, device='cpu') for t in (wp.float32, wp.int32, wp.vec3)]
    rays.cast_hits(sensor, poses, None, dist, links, normals)
    np.testing.assert_array_equal(links.numpy(), [[1, 0, -1]])
    np.testing.assert_allclose(dist.numpy(), [[.71, 1., np.inf]])
    np.testing.assert_allclose(normals.numpy(), [[[0, 0, 1], [0, 0, 1], [0, 0, 0]]])
