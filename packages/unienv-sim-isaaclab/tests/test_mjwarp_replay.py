"""Control-rate rigid playback from MJWarp on a Kit-less Isaac renderer."""

import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest


def _record(directory):
    import torch
    from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec, make_env, make_world
    from unienv_sim.conformance.scenes import arm_scene, asset
    from unienv_sim.nodes import ActuatorTargetNode, RecordingNode

    camera = CameraSpec("cam", (640, 480), Intrinsics(640, 640, 319.5, 239.5),
                        pose=Pose((.25, -1., .93), (.5, -np.sqrt(.75), 0., 0.)), outputs={})
    scene = SceneSpec(.02, robots=arm_scene().robots, objects=[
        ObjectSpec("left", asset("box.urdf"), pose=Pose((.14, -.1, .34))),
        ObjectSpec("right", asset("box.urdf"), pose=Pose((.4, .05, .38)))], cameras=[camera])
    world = make_world(scene, physics="mjwarp", seed=17)
    recorder = RecordingNode(world, directory=directory, level="L0")
    env = make_env(world, [ActuatorTargetNode(world, "targets", "arm"), recorder])
    try:
        env.reset()
        for i in range(12):
            env.step(torch.tensor([[.3 + i*.05, .2]], device=world.device))
    finally:
        env.close()
    return recorder.episodes[0]


@pytest.mark.gpu
@pytest.mark.ovrtx
def test_mjwarp_rigid_playback(tmp_path, isaac_backend):
    """Set UNIENV_TEST_MJWARP_PYTHON when Isaac pins an older MuJoCo Warp."""
    from importlib.util import find_spec
    from unienv_sim.conformance.scenes import host
    from unienv_sim.recording import Episode, EpisodeRenderer
    from unienv_sim.state.kinematics import body_poses_from_joints

    torch = pytest.importorskip("torch")
    runtime = "ovphysx" if isaac_backend == "ovphysx" else "newton"
    if not torch.cuda.is_available() or any(find_spec(k) is None for k in (runtime, "ovrtx", "ovstage")):
        pytest.skip("requires OVRTX and CUDA")
    if python := os.getenv("UNIENV_TEST_MJWARP_PYTHON"):
        subprocess.run([python, __file__, str(tmp_path)], check=True)
        source = tmp_path / "episode"
    else:
        pytest.importorskip("unienv_sim_mjwarp")
        pytest.importorskip("mujoco_warp", minversion="4.1")
        source = _record(tmp_path)

    outputs = {"cam": {"rgb": None, "depth": None, "seg_link": None}}
    with Episode(source) as ep, EpisodeRenderer(ep, f"{isaac_backend}.ovrtx", outputs=outputs, local=True) as replay:
        assert len(ep) == 12
        pipe = replay.world.render_pipeline
        mirror = pipe.renderer_for_route((isaac_backend, "ovrtx"))._mirror
        labels = pipe.segmentation_labels("cam", "link")
        assert [link.name for link in mirror.irs["arm"].links] == ["world", "base", "upper", "lower"]
        assert [j.name for j in mirror.irs["arm"].joints] == ["__mj_fixed_base", "shoulder", "elbow"]
        box_id = next(k for k, link in labels.items() if link == "left/box")
        box_y = {}
        for i in (0, 11, 5):  # backwards seek must not depend on the preceding pose
            images = replay.seek(i)["cam"]
            recorded = ep.frame(i)["state"]["physics"]
            assert mirror.state.keys() == recorded.keys() == {"arm", "left", "right"}
            for name, fields in recorded.items():
                np.testing.assert_array_equal(host(mirror.state[name])[0], fields["body_pose"])
                np.testing.assert_array_equal(fields["body_pose"][0], fields["root_pose"])
            # Verify the kinematic bodies themselves, not just the input cache.
            for (name, link), obj in mirror.visuals.items():
                physical = host(obj.data.root_link_pose_w.torch)[0]
                local = physical[[0, 1, 2, 6, 3, 4, 5]]  # Lab xyzw -> canonical wxyz
                local[:3] -= host(mirror.world._origins)[0]
                np.testing.assert_allclose(local, recorded[name]["body_pose"][link], atol=1e-6)
            arm = recorded["arm"]
            np.testing.assert_array_equal(replay.world.state()["arm"]["joint_pos"][0], arm["joint_pos"])
            # The fixture's actuators are in reverse joint order and its elbow
            # has a nonzero reference and pivot. Reconstruct the link frames.
            poses = body_poses_from_joints(mirror.irs["arm"], arm["root_pose"][None], arm["joint_pos"][None])
            np.testing.assert_allclose(poses[0], arm["body_pose"], atol=1e-6)
            seg, depth = host(images["seg_link"])[0], host(images["depth"])[0]
            assert {labels[k] for k in np.unique(seg)} == {
                "background", "arm/base", "arm/upper", "arm/lower", "left/box", "right/box"}
            assert np.all((depth[seg != 0] > .7) & (depth[seg != 0] < 1.7))
            assert host(images["rgb"])[0].std() > 1
            box_y[i] = np.nonzero(seg == box_id)[0].mean()
        assert box_y[0] < box_y[5] < box_y[11]  # rendered free fall, including after a backward seek


if __name__ == "__main__":
    from unienv_sim.recording import export_episode

    directory = Path(sys.argv[1])
    export_episode(_record(directory), directory / "episode")
