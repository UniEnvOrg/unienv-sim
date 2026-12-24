"""Measure a signed pinhole offset against known geometry, not reconstructed positions."""

import numpy as np
import pytest
from unienv_interface.remote import RemoteError

from unienv_sim import Asset, CameraSpec, DistantLight, Intrinsics, Lighting, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Link, PBRMaterial, VisualGeom
from unienv_sim.cameras.lens import rays_project
from unienv_sim.plugins import get_backend
from unienv_sim.world.graphics import GraphicsUnavailable
from unienv_sim.world.light_texture import srgb_to_linear

from .helpers import physics_for_render
from .scenes import host, initialize


def _chart(k, route, outputs):
    # Eight symmetric subpixel phases on each axis cancel hard-edge rounding.
    # Scale the chart with the focal lengths so the front faces stay 12 px wide and high.
    face = Box((24 / k.fx, 24 / k.fy, .0005))
    white = PBRMaterial(base_color=(.8, .8, .8, 1.))
    visuals, points = [], []
    for i in range(8):
        x = (i - 3.5) * (36 + 1/8) * 2 / k.fx
        y = (i - 3.5) * (26 + 1/8) * 2 / k.fy
        visuals.append(VisualGeom(f'square{i}', face, Pose((x, -y, -.00025)), white))
        points.append((x, y, 2.))
    link = Link('body', Inertial(1., inertia=(.04, .04, .04, 0., 0., 0.)),
                visuals=tuple(visuals), collisions=(CollisionGeom('shape', face),))
    chart = ObjectSpec('chart', Asset(AssetIR('chart', 'body', (link,))), fixed=True)
    sun = DistantLight('sun', illuminance=1450., angle=0., cast_shadows=False)
    camera = CameraSpec('eye', (320, 240), k, pose=Pose((0., 0., 2.), (0., 1., 0., 0.)),
                        outputs=dict.fromkeys(outputs, route))
    scene = SceneSpec(.02, objects=[chart], cameras=[camera], lighting=Lighting(dome=None, lights=[sun]))
    return scene, rays_project(np.asarray(points), k)


def _offset(frame, output, points):
    image = host(frame)[0]
    if output == 'rgb':
        image = srgb_to_linear(image.mean(-1) / 255.)
    elif output == 'depth':
        image = abs(image - 2.) < .02
    else:
        image = image > 0
    y, x = np.indices(image.shape)
    errors = []
    for u, v in points:
        patch = (abs(x - u) < 11) & (abs(y - v) < 11)
        weights = image[patch]
        if output == 'rgb':
            weights = np.maximum(weights - np.median(weights), 0.)
        assert weights.max() > .01, (output, u, v)
        errors.append(np.average([x[patch] - u, y[patch] - v], axis=1, weights=weights))
    return np.mean(errors, axis=0)


@pytest.mark.parametrize('k', [Intrinsics(192., 192., 160., 120.), Intrinsics(192., 192., 159.5, 119.5),
                               Intrinsics(216., 180., 170., 113.)], ids=['integer', 'centred', 'off-axis'])
def test_pinhole_pixel_centres(sim_backend, render_role, graphics_path, k):
    if graphics_path is None or get_backend(sim_backend).purpose == 'testing':
        pytest.skip('requires a renderer of the chart visuals')
    variant, api, device, forced = graphics_path
    route = f'{sim_backend}.{variant}'
    outputs = render_role.capabilities.for_variant(variant).outputs & {'rgb', 'depth', 'seg_link'}
    scene, points = _chart(k, route, outputs)
    settings = {'graphics': api, 'device': device} if api else {}
    try:
        world = make_world(scene, physics=physics_for_render(sim_backend), render=sim_backend,
                           num_envs=1, render_options={sim_backend: settings})
        try:
            pipe = initialize(world).render_pipeline
            frames = pipe.render(['eye'])['eye']
            for output in outputs:
                assert pipe.output_camera('eye', output).intrinsics == k
                # Eevee 5.3's film shader selects a single jittered Z sample, not
                # the RGB filter centre: (0, +.25) at 16 samples, varying with TAA.
                if route == 'blender.eevee' and output == 'depth':
                    continue
                offset = _offset(frames[output], output, points)
                np.testing.assert_allclose(offset, 0., atol=.1, err_msg=f'{route} {output}')
        finally:
            world.close()
    except GraphicsUnavailable as exc:
        if not forced:
            pytest.skip(str(exc))
        raise
    except RemoteError as exc:
        if not forced and exc.type == GraphicsUnavailable.__name__:
            pytest.skip(exc.message)
        raise
