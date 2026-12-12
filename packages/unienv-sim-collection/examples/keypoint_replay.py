"""Track without rendering steps; project from L0 and fresh depth after collection."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from unienv_sim import (
    Asset,
    CameraSpec,
    Intrinsics,
    Pose,
    RobotSpec,
    SceneSpec,
    make_env,
    make_world,
)
from unienv_sim.nodes import ActuatorTargetNode, RecordingNode
from unienv_sim.recording import Episode, EpisodeRenderer
from unienv_sim_collection.sensors.keypoints import (
    KeypointBindings,
    KeypointTrackerNode,
    LinkCatalog,
    project_keypoints,
    update_keypoints,
)

ROUTE = "mujoco.filament"


def collect(directory):
    asset = Asset.load(Path(__file__).with_name("assets") / "rail_boxes")
    robot = RobotSpec("slider", asset, base_pose=Pose((0., 0., 2.)))
    camera = CameraSpec("cam", (160, 120), Intrinsics(110., 110., 80., 60.),
                        outputs={"depth": ROUTE, "seg_link": ROUTE})
    world = make_world(SceneSpec(.02, robots=[robot], cameras=[camera]), physics="mujoco", seed=42)
    drive = ActuatorTargetNode(world, "drive", "slider", ("slide",))
    tracker = KeypointTrackerNode(world, "track", "cam", entities="slider", max_points=8, visibility="none")
    record = RecordingNode(world, directory=directory, level="L0")  # no recorded images
    segments = {}
    with make_env(world, [drive, tracker, record], render_mode=None) as env:
        env.reset()
        segments[0] = tracker.bindings.to_dict()
        for step in range(10):
            if step == 5:
                # Replace one point with an unseen anchor on the back face.
                tracker.set_anchors("slider/box", [0., 0., .12], points=np.arange(8)[None] == 0)
                segments[step] = tracker.bindings.to_dict()
            env.step(np.array([[.25]]))
    return record.episodes[0], segments


def project(path, segments):
    with Episode(path) as episode, EpisodeRenderer(episode, ROUTE, outputs={"cam": {"depth": None}}) as replay:
        world = replay.world
        catalog = LinkCatalog.from_world(world, "slider")
        camera = world.scene.cameras[0]
        for step in range(len(episode)):
            if step in segments:
                bindings = KeypointBindings.from_dict(segments[step], catalog)
            depth = replay.seek(step)["cam"]["depth"]
            poses, active = catalog.pose_table(world, world.state())
            xyz, valid = update_keypoints(bindings, poses, active)
            pose = world.render_pipeline.camera_world_poses(camera, world.env_ids(None))
            xy, seen = project_keypoints(xyz, pose, camera.intrinsics, valid=valid, depth=depth,
                                         near=camera.near, far=camera.far, tolerance=.02, mode="depth")
            print(f"{step}: {valid.sum()} valid, {seen.sum()} visible; first pixel {xy[0, 0]}")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        project(*collect(directory))
