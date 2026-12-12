"""B7: follow a rigid surface, exercise same-link self-occlusion, and mask a parked slot."""
import json
import sys
from contextlib import closing, contextmanager
from math import cos, sin

import numpy as np
import pytest
from unienv_sim import (
    Asset,
    CameraSpec,
    Intrinsics,
    ObjectSpec,
    Pose,
    SceneSpec,
    make_env,
    make_world,
)
from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Inertial, Link, VisualGeom
from unienv_sim.conformance.scenes import host
from unienv_sim.scene import ObjectSlot, PhysicsSpec
from unienv_sim.state import fields as f
from unienv_sim_collection.sensors.keypoints import (
    KeypointBindings,
    KeypointTrackerNode,
    LinkCatalog,
    UniformPixelProposer,
    project_keypoints,
    update_keypoints,
)

_ROUTES = {"mujoco": "mujoco.filament", "mjwarp": "mjwarp.raytrace", "mjx": "mujoco.filament",
           "genesis": "genesis.raster", "isaaclab": "isaaclab.rtx", "isaaclab-newton": "isaaclab-newton.warp",
           "ovphysx": "ovphysx.ovrtx"}


def _box(name, size, xyz, *, fixed=False):
    geom = Box(size)
    link = Link("base", inertial=Inertial(.1, inertia=(.01, .01, .01, 0., 0., 0.)),
                visuals=(VisualGeom("face", geom),), collisions=(CollisionGeom("collider", geom),))
    return ObjectSpec(name, Asset(AssetIR(name, "base", (link,))), pose=Pose(xyz), fixed=fixed)


@pytest.mark.b7
def test_rigid_keypoints(collection_backend, record_property):
    backend = collection_backend
    camera = CameraSpec("cam", (96, 80), Intrinsics(80., 80., 48., 40.), Pose((0., 0., .2)),
                        mount=("camera_base", "base"), outputs=dict.fromkeys(("depth", "seg_link"), _ROUTES[backend]))
    objects = [_box("target", (.55, .50, .30), (0., 0., 2.)),
               _box("camera_base", (.05, .05, .05), (0., 0., -.2))]
    scene = SceneSpec(.02, cameras=[camera], objects=objects, physics=PhysicsSpec(gravity=(0., 0., 0.)))
    park = backend != "mjx"  # C4 park is slot.unsupported on MJX; its split camera is still tested.
    if park:
        spec = _box("sample", (.28, .35, .20), (0., 0., 0.), fixed=True)
        scene.slots = [ObjectSlot("slot", (spec,), mode="park", pose=Pose((-.75, 0., 1.9)), allow_empty=True)]
    # RTX has temporal depth reconstruction at this small resolution. The
    # near and far box faces are .30 m apart, above the 8 cm test tolerance.
    tolerance = .08 if backend in {"isaaclab", "ovphysx"} else .02
    counts = []
    uniform = UniformPixelProposer()

    def proposer(depth, seg, eligible, scores, **kwargs):
        counts.append(depth.shape[0])
        return uniform(depth, seg, eligible, scores, **kwargs)

    def observed(data):
        return tuple(host(data[key]).copy() for key in ("points_2d", "points_world", "visibility"))

    with closing(make_world(scene, physics=backend, num_envs=2, seed=36,
                           device=None if backend == "mujoco" else "cuda:0")) as world:
        tracker = KeypointTrackerNode(world, "track", "cam", max_points=12, entities=("target",), proposer=proposer,
                                      depth_tolerance=tolerance)
        slot_tracker = KeypointTrackerNode(world, "slot_track", "cam", max_points=8, entities=("slot",),
                                           depth_tolerance=tolerance) if park else None
        with make_env(world, [tracker, slot_tracker] if park else [tracker], render_mode=None, direct_return=False) as env:
            def write_pose(name, xyz, quat=(1., 0., 0., 0.), mask=None):
                rows = world.env_ids(mask)
                world.write_state({name: {f.ROOT_POSE: np.tile((*xyz, *quat), (len(rows), 1))}}, mask=mask)

            _, initial, _ = env.reset()
            xy, points, visible = observed(initial["track"])
            assert xy.shape == (2, 12, 2) and points.shape == (2, 12, 3) and visible.all()
            if park:
                assert observed(initial["slot_track"])[2].all()
            moved = np.array([.15, .04, 2.])
            angle = .23
            c, s = cos(angle), sin(angle)
            rot = np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])
            write_pose("target", moved, (cos(angle / 2), 0., 0., sin(angle / 2)))
            write_pose("camera_base", (.04, 0., -.2))
            motion, *_ = env.step(None)
            xy, points_now, vis = observed(motion["track"])
            if park:
                slot_motion = observed(motion["slot_track"])[2]
                assert slot_motion.sum(axis=1).min() >= 5
            expected = (points - (0., 0., 2.)) @ rot.T + moved
            optical = expected - (.04, 0., 0.)
            projected = 80. * optical[..., :2] / optical[..., 2:3] + (48., 40.)
            error = np.linalg.norm(xy - projected, axis=-1).max()
            np.testing.assert_allclose(points_now, expected, atol=2e-5)
            assert error < 1. and vis.sum(axis=1).min() >= 8, vis

            only_first = np.array([True, False])
            # Self-occlusion: flip the box so the seeded front face is now
            # its back face. Segmentation still says target/base.
            write_pose("target", moved, (0., 0., 1., 0.), mask=only_first)
            if park:
                world.write_state({"slot": {f.SLOT_CHOICE: np.array([-1], dtype=np.int32)}}, mask=only_first)
            occult, *_ = env.step(None)
            pixels, behind, vis_occluded = observed(occult["track"])
            np.testing.assert_allclose(behind[1], points_now[1], atol=2e-5)
            pipeline = world.render_pipeline
            frame = pipeline.observation("cam", ("depth", "seg_link"))
            label = next(i for i, name in pipeline.segmentation_labels("cam", "link").items() if name == "target/base")
            x, y = np.floor(pixels[0] + .5).astype(int).T
            np.testing.assert_array_equal(host(frame["seg_link"])[0, y, x], label)
            gaps = behind[0, :, 2] - host(frame["depth"])[0, y, x]
            assert np.min(gaps) > tolerance, gaps
            assert not vis_occluded[0].any()
            assert host(occult["track"]["valid"]).all()  # occluded, still bound
            np.testing.assert_array_equal(vis_occluded[1], vis[1])
            if park:
                slot_visibility = observed(occult["slot_track"])[2]
                assert not slot_visibility[0].any()
                assert not host(occult["slot_track"]["valid"])[0].any()
                assert host(occult["slot_track"]["link_ids"])[0].all()
                assert slot_tracker.catalog.keys == ("", "slot:sample/base")
                assert slot_visibility[1].sum() >= 5
            before_reset = len(counts)
            _, reset, _ = env.reset(mask=only_first)
            for last, current in zip(observed(occult["track"]), observed(tracker.get_observation())):
                np.testing.assert_array_equal(last[1], current[1])
            assert counts[before_reset:] == [1]
            assert observed(reset["track"])[2][0].all()
            if park:
                assert observed(reset["slot_track"])[2][0].all()
                np.testing.assert_array_equal(observed(slot_tracker.get_observation())[2][1], slot_visibility[1])
            record_property("max_error_px", float(error))
            record_property("motion_visible", vis.sum(axis=1).tolist())
            record_property("occluded_visible", vis_occluded.sum(axis=1).tolist())
            record_property("min_same_link_depth_gap_m", float(np.min(gaps)))
            record_property("slot_mask", "parked only in selected row" if park else "not applicable: slot.unsupported (C4 park)")
            record_property("masked_seed_rows", counts[before_reset:])


def test_depth_legacy_zbuffer_and_segmentation():
    # Ties to even (including out-of-bounds 3.5), strictly positive depths,
    # strict tolerance, and no clipping except z > 0 in legacy depth mode.
    points = np.array([[-.5, 0., 1.], [1., 0., 1.], [2.5, 0., 1.], [3., 0., 1.], [3.5, 0., 1.],
                       [0., 0., 0.], [0., 0., -1.], [0., 0., 1.], [0., .0625, .0625]], np.float32)
    world = np.stack((points, points + [1., 0., 0.])).astype(np.float32)
    camera = np.array([[0, 0, 0, 1, 0, 0, 0], [1, 0, 0, 1, 0, 0, 0]], np.float32)
    k = Intrinsics(1., 1., 0., 0.)
    depth = np.tile(np.array([[1., 1.125, 1., 0.], [0., 0., 0., 0.]], np.float32), (2, 1, 1))
    depth[1, 1, 0] = .0625
    valid = np.ones(world.shape[:2], bool)
    valid[:, 7] = False
    options = {"valid": valid, "depth": depth, "near": .1, "far": 10., "tolerance": .125}
    pixels, visible = project_keypoints(world, camera, k, mode="depth", **options)
    np.testing.assert_array_equal(pixels[0], pixels[1])
    np.testing.assert_array_equal(visible, [[1, 0, 1, 0, 0, 0, 0, 0, 0], [1, 0, 1, 0, 0, 0, 0, 0, 1]])
    seg = np.full(depth.shape, 2, dtype=np.int32)
    seg[1, 0, 0] = 4  # occluder at the same depth
    _, visible = project_keypoints(world, camera, k, mode="seg_depth", link_ids=np.ones_like(valid, dtype=np.int32),
                                   seg_link=seg, seg_lookup=np.array([0, 0, 1, 0, 3]), **options)
    np.testing.assert_array_equal(visible[:, 0], [1, 0])
    assert not visible[:, 7:].any()


def _scene(camera=True, backend="mujoco"):
    cameras = [CameraSpec("cam", (64, 48), Intrinsics(60., 60., 32., 24.),
                          outputs=dict.fromkeys(("depth", "seg_link"), _ROUTES[backend]))] if camera else []
    return SceneSpec(.02, cameras=cameras, physics=PhysicsSpec(gravity=(0., 0., 0.)), objects=[
        _box("other", (.1, .1, .1), (2., 0., 2.)), _box("target", (.6, .6, .3), (0., 0., 2.))])


@pytest.mark.b7
def test_render_free_masked_proposal(collection_backend):
    backend = collection_backend
    draws = []
    uniform = UniformPixelProposer()

    def capture(depth, seg, eligible, scores, *, max_points, backend, context):
        assert context.intrinsics.fx == 60.
        assert context.catalog.keys == ("", "target/base")
        assert (host(context.seg_lookup)[host(seg)][host(eligible)] == 1).all()
        draws.append((context.env_ids.copy(), host(scores).copy()))
        return uniform(depth, seg, eligible, scores, max_points=max_points, backend=backend)

    def legacy(depth, seg, eligible, uniform_scores, *, max_points, backend):
        return uniform(depth, seg, eligible, uniform_scores, max_points=max_points, backend=backend)

    @contextmanager
    def render_calls(pipe):
        # Count public API calls on the real pipeline, without replacing it.
        calls = []
        methods = {pipe.schedule.__code__, pipe.observation.__code__}

        def observe(frame, event, arg):
            if event == "call" and frame.f_code in methods:
                calls.append(frame.f_code.co_name)

        previous = sys.getprofile()
        sys.setprofile(observe)
        try:
            yield calls
        finally:
            sys.setprofile(previous)

    with closing(make_world(_scene(backend=backend), physics=backend, num_envs=2, seed=9,
                            device=None if backend == "mujoco" else "cuda:0")) as world:
        tracker = KeypointTrackerNode(world, "track", "cam", max_points=4, entities="target",
                                      proposer=legacy, visibility="none")
        with make_env(world, [tracker], render_mode=None) as env:
            _, initial, _ = env.reset()
            assert set(initial) == {"points_world", "link_ids", "valid"}
            assert host(initial["valid"]).all()
            pipe = world.render_pipeline
            world.write_state({"target": {f.ROOT_POSE: np.tile([.1, 0, 2, 1, 0, 0, 0], (2, 1))}})
            with render_calls(pipe) as calls:
                moved, *_ = env.step(None)
                tracker.get_observation()
            assert not calls
            np.testing.assert_allclose(host(moved["points_world"]), host(initial["points_world"]) + [.1, 0., 0.], atol=1e-5)
            with render_calls(pipe) as calls:
                env.reset(seed=17)
            assert calls == ["schedule", "observation"]
            before = tracker.bindings
            first = np.array([True, False])
            points = np.array([[False, True, False, True], [True] * 4])
            with render_calls(pipe) as calls:
                tracker.propose(mask=first, points=points, proposer=capture)
            assert calls == ["schedule", "observation"]
            np.testing.assert_array_equal(draws[0][0], [0])
            changed = points & first[:, None]
            after = tracker.bindings
            np.testing.assert_array_equal(host(before.local)[~changed], host(after.local)[~changed])
            assert not np.array_equal(host(before.local)[changed], host(after.local)[changed])
            tracker.propose(mask=first, proposer=capture)
            tracker.propose(mask=~first, proposer=capture)
            assert not np.array_equal(draws[0][1], draws[1][1])
            env.reset(seed=17)
            tracker.propose(proposer=capture)
            np.testing.assert_array_equal(draws[-1][1], np.concatenate((draws[0][1], draws[2][1])))


def test_anchor_templates_and_named_snapshots_without_camera():
    with closing(make_world(_scene(camera=False), physics="mujoco", num_envs=2)) as world:
        tracker = KeypointTrackerNode(world, "hand", None, seed="anchors", entities="target", max_points=2)
        blank = KeypointTrackerNode(world, "blank", None, seed="none", entities=("target", "other"), max_points=2)
        with make_env(world, [tracker, blank], render_mode=None) as env:
            _, initial, _ = env.reset()
            assert not initial["hand"]["valid"].any()
            assert blank.catalog.keys == ("", "other/base", "target/base")
            np.testing.assert_array_equal(blank.catalog.seg_lookup({0: "background", 1: "target/base", 4: "other/base"}),
                                          [0, 2, 0, 0, 1])
            tracker.set_anchors("target/base", [0., 0., .15])
            first = np.array([True, False])
            points = np.array([[False, True], [False, True]])
            tracker.set_anchors(0, [0., 0., 0.], mask=first, points=points)
            original = tracker.bindings
            packet = json.loads(json.dumps(original.to_dict()))
            assert packet["link"][0] == ["target/base", ""]
            original.local.fill(9.)  # mutating a copy must not affect the tracker
            assert tracker.bindings.to_dict() == packet
            blank.load_bindings(KeypointBindings.from_dict(packet))
            np.testing.assert_array_equal(blank.bindings.link, [[2, 0], [2, 2]])
            tracker.load_bindings(KeypointBindings.from_dict(packet), mask=first)
            tracker.load_bindings(original, points=points, mask=~first)
            assert tracker.bindings.local[1, 1, 2] == 9.
            env.reset(mask=first)
            assert tracker.bindings.local[1, 1, 2] == 9.
            np.testing.assert_array_equal(blank.bindings.link, [[0, 0], [2, 2]])
            _, rebuilt, _ = env.reset(reload=True)
            assert tracker.bindings.to_dict() == packet
            assert not rebuilt["blank"]["valid"].any()
            blank.load_bindings(KeypointBindings.from_dict(packet, blank.catalog))
            np.testing.assert_array_equal(blank.get_observation()["points_world"], rebuilt["hand"]["points_world"])
            np.testing.assert_allclose(rebuilt["hand"]["points_world"][0], [[0., 0., 2.15], [0., 0., 0.]])


def test_deferred_l0_rerender_with_binding_changes(tmp_path):
    pytest.importorskip("unienv_data.replay_buffer")
    pytest.importorskip("h5py")
    from unienv_sim.nodes import RecordingNode
    from unienv_sim.recording import Episode, EpisodeRenderer

    world = make_world(_scene(), physics="mujoco", seed=10)
    tracker = KeypointTrackerNode(world, "track", "cam", max_points=4, entities="target", visibility="depth")
    record = RecordingNode(world, directory=tmp_path, level="L0")
    snapshots = []
    with make_env(world, [tracker, record], render_mode=None) as env:
        env.reset()
        for i in range(2):
            if i:
                tracker.propose()
            world.write_state({"target": {f.ROOT_POSE: np.array([[.05 * (i + 1), 0., 2., 1., 0., 0., 0.]])}})
            online, *_ = env.step(None)
            snapshots.append((tracker.bindings.to_dict(), {k: v.copy() for k, v in online.items()}))
    assert snapshots[0][0] != snapshots[1][0]
    with Episode(record.episodes[0]) as episode, EpisodeRenderer(
            episode, _ROUTES["mujoco"], outputs={"cam": {"depth": None}}) as replay:
        world = replay.world
        catalog = LinkCatalog.from_world(world, ["target"])
        camera = world.scene.cameras[0]
        for index, (saved, online) in enumerate(snapshots):
            frame = replay.seek(index)["cam"]
            pose = world.render_pipeline.camera_world_poses(camera, world.env_ids(None))
            b = KeypointBindings.from_dict(saved, catalog)
            points, valid = update_keypoints(b, *catalog.pose_table(world, world.state()))
            xy, visible = project_keypoints(points, pose, camera.intrinsics, valid=valid, depth=frame["depth"],
                                            near=camera.near, far=camera.far, tolerance=.02, mode="depth")
            np.testing.assert_allclose(points, online["points_world"], atol=1e-6)
            np.testing.assert_allclose(xy, online["points_2d"], atol=1e-5)
            np.testing.assert_array_equal(valid, online["valid"])
            np.testing.assert_array_equal(visible, online["visibility"])
            assert visible.all()


def test_anchor_depth_only_camera():
    scene = _scene()
    scene.cameras[0].outputs.pop("seg_link")
    with closing(make_world(scene, physics="mujoco")) as world:
        tracker = KeypointTrackerNode(world, "track", "cam", seed="anchors", visibility="depth",
                                      entities="target", max_points=2)
        with make_env(world, [tracker], render_mode=None) as env:
            tracker.set_anchors("target/base", [[0., 0., -.15], [0., 0., .15]])
            env.reset()
            _, obs, _ = env.reset()
            assert obs["valid"].all()
            np.testing.assert_array_equal(obs["visibility"], [[True, False]])
            with pytest.raises(ValueError, match="seg_link"):
                tracker.propose()
