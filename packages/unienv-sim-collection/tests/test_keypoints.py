"""B7: follow a rigid surface, exercise same-link self-occlusion, and mask a parked slot."""
from contextlib import closing
from math import cos, sin

import numpy as np
import pytest

from unienv_sim import Asset, CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec, make_env, make_world
from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Inertial, Link, VisualGeom
from unienv_sim.conformance.scenes import host
from unienv_sim.scene import ObjectSlot, PhysicsSpec
from unienv_sim.state import fields as f
from unienv_sim_collection.sensors.keypoints import KeypointTrackerNode, UniformPixelProposer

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
            np.testing.assert_array_equal(vis_occluded[1], vis[1])
            if park:
                slot_visibility = observed(occult["slot_track"])[2]
                assert not slot_visibility[0].any()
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
