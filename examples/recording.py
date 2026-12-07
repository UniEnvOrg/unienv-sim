"""Record, gate, re-render and optionally export a portable task demonstration."""
import argparse
from pathlib import Path
from tempfile import mkdtemp

import numpy as np

from unienv_sim import CameraSpec, HostConfig, Intrinsics, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode, RecordingNode, TaskNode, TaskSignals
from unienv_sim.recording import Episode, EpisodeRenderer, StateReplay, export_lerobot, replay_gate

from _paths import ASSETS


class Reach(TaskNode):
    def evaluate(self, state):
        elbow = state["arm"]["joint_pos"][:, 1]
        lifted = elbow > .25
        return TaskSignals(lifted.astype(float), lifted & False, lifted)


def setup(scene, directory=None, *, video=False):
    world = make_world(scene, physics="reference", seed=17)
    nodes = [ActuatorTargetNode(world, "targets", "arm"), JointStateNode(world, "joints", "arm"), Reach(world, "reach")]
    recorder = None
    if directory is not None:
        recorder = RecordingNode(world, directory=directory, observations=True,
                                 video=("front",) if video else (), task="Reach the joint target")
        nodes.append(recorder)
    return make_env(world, nodes), recorder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--video", action="store_true")
    parser.add_argument("--lerobot", action="store_true")
    parser.add_argument("--renderer", default="reference-camera")
    parser.add_argument("--render-python", help="Host the renderer in this Python interpreter (e.g. Blender's)")
    args = parser.parse_args()
    directory = args.directory or Path(mkdtemp(prefix="unienv-recording-"))
    scene = SceneSpec(.02, robots=[RobotSpec("arm", ASSETS / "arm.xml", Pose((0., 0., 1.4)))], cameras=[
        CameraSpec("front", (96, 64), Intrinsics(80, 80, 48, 32), runtime_control=True, outputs={"rgb": None})])
    env, recording = setup(scene, directory, video=args.video)
    try:
        env.reset()
        for i in range(3):
            env.world.render_pipeline.set_camera_pose("front", Pose((i*.02, 0, 0)))
            env.step(np.array([[.2 + i*.1, 0.]]))  # actuator order, not canonical joint order
    finally:
        env.close()

    with Episode(recording.episodes[0]) as episode:
        print("episode:", episode.path, "steps:", len(episode), "outcome:", episode.metadata["outcome"])
        replay_env, _ = setup(episode.scene())
        try:
            StateReplay(replay_env.world, episode).seek(len(episode) - 1)
            print("replayed joints:", replay_env.world.state()["arm"]["joint_pos"][0])
        finally:
            replay_env.close()
        result = replay_gate(lambda ep: setup(ep.scene())[0], [episode],
                             noop_action=lambda env: env.world.state()["arm"]["joint_pos"][:, [1, 0]])
        print("gate:", result)
        host = HostConfig(interpreter=args.render_python) if args.render_python else None
        with EpisodeRenderer(episode, args.renderer, render_host=host) as playback:
            print("render-only RGB:", playback.seek(0)["front"]["rgb"].shape)
        if args.lerobot:
            export_lerobot([episode], directory / "lerobot", videos=args.video)


if __name__ == "__main__":
    main()
