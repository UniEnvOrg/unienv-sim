"""Record L1 state with UniEnv's ReplayBuffer, then replay it by state on another backend."""

import json
from pathlib import Path
import tempfile

import numpy as np

from unienv_data.replay_buffer import ReplayBuffer
from unienv_data.storages.hdf5 import HDF5Storage
from unienv_interface.space.space_utils import batch_utils as sbu
from unienv_sim import Asset, CameraSpec, Intrinsics, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.nodes import ActuatorTargetNode, CameraNode, IMUNode

from _paths import ASSETS

camera = CameraSpec("front", resolution=(96, 64), intrinsics=Intrinsics(80, 80, 48, 32),
                    pose=Pose((0.2, -1.2, 0.7), (0.7071068, -0.7071068, 0, 0)),
                    runtime_control=True, outputs={"rgb": None, "seg_link": None})
scene = SceneSpec(0.02, robots=[RobotSpec("arm", Asset.load(ASSETS / "arm.xml"), base_pose=Pose((0, 0, 0.5)))],
                  cameras=[camera])

# Record L1 physics and camera state from env 0 on MuJoCo.
world = make_world(scene, physics="mujoco", num_envs=2, seed=0)
env = make_env(world, [ActuatorTargetNode(world, "targets", "arm"), IMUNode(world, "imu", mount=("arm", "base"))])
env.reset(seed=0)

# The buffer stores one env's state per step: the per-env schema of the batched state space.
single = next(iter(sbu.unbatch_spaces(world.record_state_space())))
episode = Path(tempfile.mkdtemp())
buffer = ReplayBuffer.create(HDF5Storage, single, cache_path=str(episode / "episode"), capacity=1000)
# Save the frozen scene, not the base SceneSpec, with the state data.
manifest = episode / "scene.json"
manifest.write_text(json.dumps({"scene": world.recorded_scene().to_dict(), "build": world.build_report()}, allow_nan=False))

actions = np.stack([np.linspace([0, 0], [0.8, -1.0], 40)] * 2, axis=1).astype(np.float32)   # (T, N, A)
for i, action in enumerate(actions):
    env.step(action)
    world.render_pipeline.set_camera_pose("front", Pose((.2 + i * .01, -1.2, .7), (.7071068, -.7071068, 0, 0)))
    buffer.extend(world.record_state(mask=[True, False]))
buffer.mark_segment_end()
print("recorded steps:", len(buffer))
env.close()

# State replay: write the recorded states back on another backend and render them.
# Exact on any backend, since nothing is re-simulated.
recording = json.loads(manifest.read_text())
replay = make_world(SceneSpec.from_dict(recording["scene"]), physics="reference", num_envs=1)
cam_env = make_env(replay, [CameraNode(replay, "cam", camera="front")])
cam_env.reset(seed=0)
frames = []
for t in range(len(buffer)):
    replay.write_record_state(buffer[t:t + 1])                       # a batch of one row: env 0
    replay.render_pipeline.schedule("front", ("rgb", "seg_link"))  # what CameraNode does after a step
    frames.append(replay.render_pipeline.observation("front", ("rgb", "seg_link"))["seg_link"][0])
recorded = buffer[len(buffer) - 1]["physics"]["arm"]["joint_pos"]
print("replayed:", replay.state()["arm"]["joint_pos"][0].round(3), "recorded:", recorded.round(3))
print("frames:", len(frames), frames[-1].shape)
print("replayed camera x:", round(float(replay.render_pipeline.camera_pose("front")[0, 0]), 2))
cam_env.close()
