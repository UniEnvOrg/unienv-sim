"""Projection of known 3D targets through the symmetric-FOV renderers."""

import numpy as np
import pytest
from unienv_sim import CameraSpec, DistantLight, Intrinsics, Lighting, Pose, SceneSpec
from unienv_sim.assets import Box, PBRMaterial, VisualGeom
from unienv_sim.cameras.lens import rays_project
from unienv_sim.conformance.fisheye import _object
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.world.light_texture import srgb_to_linear


@pytest.mark.gpu
@pytest.mark.parametrize('variant', [pytest.param('batch', marks=pytest.mark.madrona),
                                     pytest.param('nyx', marks=pytest.mark.nyx)])
def test_pixel_centres(world_factory, variant):
    # Front faces at 2 m. At 192 px focal length each square spans 12 pixels.
    # Eight symmetric subpixel phases per axis average out edge sampling.
    face = Box((.125, .125, .0005))
    white = PBRMaterial(base_color=(.8, .8, .8, 1.))
    visuals, points = [], []
    for i, j in np.ndindex(8, 8):
        x = (i - 3.5) * (36 + 1/8) / 96
        y = (j - 3.5) * (26 + 1/8) / 96
        visuals.append(VisualGeom(f'square{i}{j}', face, Pose((x, -y, -.00025)), white))
        points.append((x, y, 2.))
    chart = _object('chart', face, (0., 0., 0.), visuals=tuple(visuals))
    sun = DistantLight('sun', illuminance=1450., angle=0., cast_shadows=False)
    # Mixed parity exercises Madrona's single shared canvas too.
    lenses = {'integer': Intrinsics(192., 192., 160., 120.),
              'center': Intrinsics(192., 192., 159.5, 119.5),
              'offset': Intrinsics(192., 192., 151., 127.5),
              'quarter': Intrinsics(192., 192., 160.25, 120.25),
              'aniso': Intrinsics(192., 160., 160., 120.)}
    pose = Pose((0., 0., 2.), (0., 1., 0., 0.))
    cameras = [CameraSpec(n, (320, 240), k, pose=pose, outputs={'rgb': f'genesis.{variant}'})
               for n, k in lenses.items()]
    scene = SceneSpec(.02, objects=[chart], cameras=cameras, lighting=Lighting(dome=None, lights=[sun]))
    opts = {'genesis': {'nyx_spp': 16, 'nyx_denoise': False}} if variant == 'nyx' else None
    pipe = initialize(world_factory(scene, num_envs=1, render_options=opts)).render_pipeline
    images = pipe.render(list(lenses))
    yy, xx = np.indices((240, 320))
    for name, k in lenses.items():
        gray = srgb_to_linear(host(images[name]['rgb'])[0].mean(-1) / 255.)
        errors = []
        for u, v in rays_project(np.asarray(points), k):
            patch = (abs(xx - u) < 11) & (abs(yy - v) < 11)
            intensity = gray[patch]
            weights = np.maximum(intensity - np.median(intensity), 0.)
            assert weights.max() > .01, name
            errors.append(np.average([xx[patch] - u, yy[patch] - v], axis=1, weights=weights))
        np.testing.assert_allclose(np.mean(errors, axis=0), 0., atol=.1, err_msg=name)
