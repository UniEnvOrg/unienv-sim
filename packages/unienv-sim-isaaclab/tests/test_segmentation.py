"""Newton camera regressions for native USD visuals and optical clipping."""
import os

import numpy as np
import pytest

from unienv_sim import Asset, CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec
from unienv_sim.conformance.scenes import host, initialize

pytestmark = [pytest.mark.gpu, pytest.mark.newton]


@pytest.fixture(params=['warp', 'ovrtx'])
def variant(request, isaac_backend):
    paths = request.config.getoption('--graphics-path', default=None)
    if paths and not any(path.startswith(f'{isaac_backend}.{request.param}/') for path in paths):
        pytest.skip('not the requested graphics path')
    return request.param


def _render(world, route):
    initialize(world)
    pipeline = world.render_pipeline
    assert pipeline.output_metadata('camera', 'seg_link')['renderer'] == route
    labels = pipeline.segmentation_labels('camera', 'link')
    frames = pipeline.render([c.name for c in world.scene.cameras])
    return {name: i for i, name in labels.items()}, frames


def test_simready_visual_labels(variant, isaac_backend, isaac_world):
    """Native office desk and converted kitchen mug/plate, in separate image strips."""
    if not os.getenv('UNIENV_TEST_SIMREADY'):
        pytest.skip('Set UNIENV_TEST_SIMREADY=1 with the pinned SimReady assets cached')
    route = f'{isaac_backend}.{variant}'
    camera = CameraSpec('camera', (960, 320), Intrinsics(1600, 1600, 480, 160),
                        pose=Pose((0., 0., 10.), (0., 1., 0., 0.)),
                        outputs={'seg_visual': route, 'seg_link': route, 'depth': route})
    world = isaac_world(SceneSpec(.01, cameras=[camera]), physics=isaac_backend, render=isaac_backend)
    pins = [
        ('desk', 'desk_a01@0.2.1', 'desk_01_obj_00', True,
         '8e8ff27b38d7233fbd910e072fec2aefee14a31054cc2256082e799b08262070'),
        ('mug', 'dishware_mug_a01@0.1.2', 'dishware_mug_a01_obj_00', False,
         '46ec3c76308af79a974d8bb8e98fd534b4ef991cfb5fd97a2aa6e5dc05fdbbe4'),
        ('plate', 'dishware_plate_a02@0.1.1', 'plate_01_obj_00', False,
         '62ca40f5ec4b3b23d6ff0b2a184e9cd6fc4d1a2b29ec1fb7727e399039c3dc82'),
    ]
    for i, (name, key, _, native, digest) in enumerate(pins):
        asset = Asset.load(f'hf://UniEnvOrg/unienv-sim-assets/objects/simready/{key}#sha256:{digest}')
        handle = asset.handle(isaac_backend, 'render', variant=variant)
        handle.file('usd')  # Selection is lazy; resolve before checking which route was taken.
        assert handle.native is native
        assert bool(handle.canonical_rebased_usd()) is not native
        world.scene.add_object(ObjectSpec(name, asset, fixed=True, pose=Pose(((i - 1) * 2., 0., 0.))))
    ids, frames = _render(world, route)
    seg = host(frames['camera']['seg_link'])[0]
    for i, (name, _, link, _, _) in enumerate(pins):
        expected = ids[f'{name}/{link}']
        assert expected == i + 1
        assert (seg[:, i*320:(i+1)*320] == expected).any()
    np.testing.assert_array_equal(seg > 0, np.isfinite(host(frames['camera']['depth'])[0]))
    pipe = world.render_pipeline
    labels = pipe.segmentation_labels('camera', 'visual')
    desk = tuple(sorted((i for i, name in labels.items() if name.startswith('desk/')), key=labels.get))
    assert len(desk) == 3
    assert pipe.output_metadata('camera', 'seg_visual')['merged_visual_ids'][desk[0]] == desk
    np.testing.assert_array_equal(host(frames['camera']['seg_visual'])[0] == desk[0], seg == 1)


def test_pinhole_clip_mask(variant, isaac_backend, isaac_world):
    from unienv_sim.assets import AssetIR, Box, Inertial, Link, VisualGeom

    route = f'{isaac_backend}.{variant}'
    keys = ('seg_link', 'depth', 'range', 'position', 'normals')
    cameras = [CameraSpec(name, (256, 128), Intrinsics(128, 128, 128, 64), near=.1, far=2.,
                          outputs=dict.fromkeys(outputs, route))
               for name, outputs in [('camera', keys), ('labels', ['seg_link'])]]
    world = isaac_world(SceneSpec(.01, cameras=cameras), physics=isaac_backend, render=isaac_backend)
    # Both left cards lie entirely below near in Z, but their centre rays
    # exceed near in Euclidean distance. The right two should stay visible.
    for i, z in enumerate((.09, .099, .101, .11)):
        shape = Box((.02, .02, .0001))
        body = Link('body', Inertial(.1, inertia=(.001, .001, .001, 0., 0., 0.)),
                    visuals=(VisualGeom('card', shape),))
        pose = Pose(((i - 1.5) * .5 * z, 0., z + .00005))
        world.scene.add_object(ObjectSpec(f'card{i}', Asset(AssetIR('card', 'body', (body,))), pose=pose, fixed=True))
    ids, frames = _render(world, route)
    images = {k: host(v)[0] for k, v in frames['camera'].items()}
    seg = images['seg_link']
    np.testing.assert_array_equal(seg[64, 32::64], [0, 0, ids['card2/body'], ids['card3/body']])
    np.testing.assert_array_equal(host(frames['labels']['seg_link'])[0], seg)
    for key in ('depth', 'range'):
        np.testing.assert_array_equal(np.isfinite(images[key]), seg > 0)
    for key in ('position', 'normals'):
        np.testing.assert_array_equal(np.isfinite(images[key]).all(axis=-1), seg > 0)
