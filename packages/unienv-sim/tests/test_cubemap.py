"""Camera lowering, device-local filtering, and logical camera lifecycle."""
import json

import numpy as np
import pytest
from unienv_sim import CameraSpec, Distortion, HostConfig, Intrinsics, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.conformance.scenes import asset, host, initialize
from unienv_sim.world._cubemap import Cubemap, render_cameras


@pytest.mark.parametrize('oversample', [0., -1., np.inf, np.nan, True, '2'])
def test_invalid_oversample(oversample):
    camera = CameraSpec('cam', (10, 10), Intrinsics(5, 5, 5, 5), oversample=oversample)
    with pytest.raises(ValueError, match='oversample'):
        make_world(SceneSpec(.02, cameras=[camera]), physics='reference', render='reference').freeze_scene()


@pytest.mark.parametrize('backend', ['numpy', 'torch'])
def test_shared_samples_and_linear_filtering(backend):
    # A single +X ray exactly between four texels on the right face.
    xp = pytest.importorskip(backend)
    lens = Distortion('equidistant', (0.,)*4)
    cam = CameraSpec('cam', (1, 1), Intrinsics(4., 4., -2*np.pi, 0.), distortion=lens, oversample=1.5)
    assert SceneSpec.from_dict(json.loads(json.dumps(SceneSpec(.02, cameras=[cam]).to_dict()))).cameras[0] == cam
    cube = Cubemap(cam)
    assert cube.faces == (0,)
    face, = render_cameras([cam], {'cam': cube.faces})
    assert face.resolution == (16, 16) and face.intrinsics == Intrinsics(6., 6., 7.5, 7.5)
    assert face.distortion.is_default
    rgb = np.zeros((2, 16, 16, 3), np.uint8)
    rgb[:, 8:] = 255
    normals = np.zeros_like(rgb, dtype=np.float32)
    normals[..., 2] = -1
    depth = np.ones(rgb.shape[:3], np.float32)
    ids = np.zeros(depth.shape, np.int32)
    ids[:, 8, 8] = 17
    depth[:, 8, 8] = (2., cam.far - .1)  # second hit beyond radial far plane
    image = dict(rgb=rgb, normals=normals, depth=depth, seg_link=ids)
    out = cube.remap(cam, [{k: xp.asarray(v) for k, v in image.items()}])
    assert (host(out['rgb']) == 188).all()  # linear 0.5, not 128
    np.testing.assert_array_equal(host(out['seg_link']).ravel(), [17, 0])
    np.testing.assert_allclose(host(out['range']).ravel(), [2*np.sqrt(1+.5/36), np.inf])
    np.testing.assert_array_equal(host(out['normals'])[0, 0, 0], [-1, 0, 0])
    assert np.isnan(host(out['normals'])[1]).all()


@pytest.mark.parametrize('renderer', ['reference', 'reference-camera'])
def test_mounted_camera_control(renderer):
    route = renderer + '.points'
    camera = CameraSpec('cam', (257, 129), Intrinsics(64., 64., 128., 64.),
                        mount=('marker', 'box'), pose=Pose((-1., 0., 0.)), period=.04, runtime_control=True,
                        outputs=dict.fromkeys(('range', 'depth', 'position', 'seg_link', 'seg_entity'), route),
                        distortion=Distortion('equidistant', (0.,)*4, 110.))
    scene = SceneSpec(.02, objects=[ObjectSpec('marker', asset('box.urdf'), pose=Pose((1., 2., 3.)), fixed=True)],
                      cameras=[camera])
    split = renderer != 'reference'
    world = make_world(scene, physics='reference', render=renderer, num_envs=2,
                       render_mask=np.array([False, True]) if split else None)
    try:
        initialize(world)
        pipe = world.render_pipeline
        assert [c.name for c in world.scene.cameras] == ['cam']
        assert set(world.sampled_scene().values) >= {'cam', 'marker'}
        assert not any('/face_' in key for key in world.sampled_scene().values)
        meta = pipe.output_metadata('cam', 'position')
        assert meta['lens_route'] == 'cubemap'
        assert meta['cubemap_faces'] == 5 and meta['computed'] == 'range_unprojection'
        before = pipe.render(['cam'])['cam']
        assert len(before['depth']) == (1 if split else 2)
        assert before['seg_entity'][-1, 64, 229] > 0
        assert before['position'][-1, 64, 229, 0] == pytest.approx(.96, abs=.001)
        # Rotate the camera 180 degrees around Y: right becomes left.
        pipe.set_camera_pose('cam', Pose((-1., 0., 0.), (0., 0., 1., 0.)), [False, True])
        for _ in range(2):
            after = pipe.render(['cam'])['cam']
            assert after['seg_link'][-1, 64, 27] > 0 and after['seg_link'][-1, 64, 229] == 0
            assert np.isnan(after['depth'][-1, 64, 27])  # rear hit
            assert np.isposinf(after['depth'][-1, 64, 229])  # rear miss
            if not split:
                np.testing.assert_array_equal(before['seg_link'][0], after['seg_link'][0])
            initialize(world)
    finally:
        world.close()


@pytest.mark.parametrize('visible', [False, True])
def test_face_culling_and_empty_lens(visible):
    mask = np.zeros((30, 32), bool)
    mask[12:16, 15:17] = visible
    cam = CameraSpec('cam', (32, 30), Intrinsics(7., 7., 15., 14.), distortion=Distortion('equidistant', (0.,)*4, mask=mask),
                     outputs=dict.fromkeys(('rgb', 'depth', 'range', 'seg_entity'), 'reference.flat'))
    world = make_world(SceneSpec(.02, cameras=[cam]), physics='reference', render='reference')
    try:
        initialize(world)
        pipe = world.render_pipeline
        assert pipe.output_metadata('cam', 'rgb')['cubemap_faces'] == int(visible)
        frame = pipe.render(['cam'])['cam']
        assert not frame['rgb'].any()
        np.testing.assert_array_equal(frame['seg_entity'][0], np.where(mask, 0, -1))
        for key in ('depth', 'range'):
            np.testing.assert_array_equal(frame[key][0], np.where(mask, np.inf, np.nan))
    finally:
        world.close()


@pytest.mark.hosting
def test_hosted_faces():
    camera = CameraSpec('cam', (80, 60), Intrinsics(26., 26., 39.5, 29.5),
                        outputs={'range': 'reference-camera', 'seg_entity': 'reference-camera'},
                        distortion=Distortion('equidistant', (0.,)*4))
    scene = SceneSpec(.02, objects=[ObjectSpec('target', asset('box.urdf'), pose=Pose((.6, 0., .6)), fixed=True)],
                      cameras=[camera])
    world = make_world(scene, physics='reference', render='reference-camera', render_host=HostConfig())
    try:
        initialize(world)
        frame = world.render_pipeline.render(['cam'])['cam']
        assert (frame['seg_entity'] > 0).any()
        np.testing.assert_array_equal(np.isfinite(frame['range']), frame['seg_entity'] > 0)
    finally:
        world.close()


def test_segmentation_only_uses_its_own_variant_depth():
    # Two variants on one renderer need distinct internal depth outputs. In
    # particular the segmentation-only request must not depend on range being
    # published or accidentally borrow another variant's geometric source.
    camera = CameraSpec('cam', (128, 64), Intrinsics(40., 40., 63.5, 31.5),
                        outputs={'range': 'reference.points', 'seg_link': 'reference.flat'},
                        near=.7, far=1., distortion=Distortion('equidistant', (0.,)*4))
    scene = SceneSpec(.02, objects=[
        ObjectSpec('near', asset('box.urdf'), pose=Pose((0., 0., .6)), fixed=True),
        ObjectSpec('far', asset('box.urdf'), pose=Pose((-.84, 0., .9)), fixed=True),
        ObjectSpec('hit', asset('box.urdf'), pose=Pose((.6, 0., .6)), fixed=True),
    ], cameras=[camera])
    world = make_world(scene, physics='reference', render='reference')
    try:
        initialize(world)
        pipe = world.render_pipeline
        all_passes = pipe.render(['cam'])['cam']
        only_seg, _ = pipe.render_with_rows({'cam': ('seg_link',)})
        assert set(only_seg['cam']) == {'seg_link'}
        ids = only_seg['cam']['seg_link']
        np.testing.assert_array_equal(ids, all_passes['seg_link'])
        np.testing.assert_array_equal(np.isposinf(all_passes['range']), ids == 0)
        assert ids[0, 32, 95] > 0 and not ids[0, 32, 64] and not ids[0, 32, 34]
    finally:
        world.close()


def test_lens_planning_requires_opt_in_and_prefers_native():
    from dataclasses import replace

    from unienv_sim.errors import UnsupportedError
    from unienv_sim.world import RenderCapabilities
    from unienv_sim.world._routes import geometry_source, plan_routes

    camera = CameraSpec('eye', (4, 3), Intrinsics(2., 2., 1., 1.), outputs={'range': 'test.pinhole'},
                        distortion=Distortion('equidistant', (0.,)*4))
    scene = SceneSpec(.02, cameras=[camera])
    unsupported = RenderCapabilities(renderers=('pinhole',))
    with pytest.raises(UnsupportedError, match='test.pinhole.*equidistant'):
        plan_routes(scene, {'test': unsupported}, 'test', 1)
    cube = replace(unsupported, cubemap_faces=True)
    assert plan_routes(scene, {'test': cube}, 'test', 1)['eye']['range'] == ('test', 'pinhole')
    assert geometry_source(camera, 'range', cube) == 'depth'
    native = replace(cube, outputs=cube.outputs | {'range'}, lens_models=frozenset({'none', 'equidistant'}))
    assert geometry_source(camera, 'range', native) == 'range'
