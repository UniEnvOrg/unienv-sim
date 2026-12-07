"""Compare Menagerie gripper rollouts on Genesis and MuJoCo (run without cameras)."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from unienv_sim import Asset, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.scene import PhysicsSpec
from unienv_sim.state.layout import joint_slices


MODELS = {
    "panda": ("franka_emika_panda/panda.xml", "actuator8", ("finger_joint1", "finger_joint2"),
              .04, 0., {"joint4": -1.57, "joint6": 1.57}),
    "robotiq": ("robotiq_2f85/2f85.xml", "fingers_actuator", ("left_driver_joint", "right_driver_joint"),
                0., .70, {}),
}


def rollout(asset, backend, actuator_name, pair, start, end, rest):
    positions = {**rest, **dict.fromkeys(pair, start)}
    scene = SceneSpec(.02, robots=[RobotSpec("gripper", asset, initial_joint_positions=positions)],
                      physics=PhysicsSpec(gravity=(0., 0., 0.)))
    world = make_world(scene, physics=backend, num_envs=1)
    env = make_env(world, [], render_mode=None)
    act_id = next(i for i, actuator in enumerate(asset.ir.actuators) if actuator.name == actuator_name)
    joint_ids = [joint_slices(asset.ir)[joint][0] for joint in pair]
    timing = perf_counter()
    try:
        env.reset()
        build = perf_counter() - timing
        states = []
        # Close slowly to avoid comparing backend-specific transients at a joint stop.
        for position in np.r_[np.linspace(start, end, 36), np.full(30, end)]:
            world.set_actuator_targets("gripper", "position", [[position]], [act_id])
            for _ in range(round(scene.control_dt / world.world_timestep)):
                world.step()
            states.append(world.backend.to_numpy(world.state()["gripper"]["joint_pos"])[0, joint_ids].copy())
        return np.array(states), build
    finally:
        env.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path.home() / ".cache/unienv_sim/corpus/mujoco_menagerie")
    parser.add_argument("--model", choices=[*MODELS, "all"], default="all")
    args = parser.parse_args()
    for model in MODELS if args.model == "all" else (args.model,):
        file, *settings = MODELS[model]
        asset = Asset.load(args.corpus / file)
        traces, report = {}, {}
        for backend in ("mujoco", "genesis"):
            traces[backend], build = rollout(asset, backend, *settings)
            states = traces[backend]
            report[backend] = {"reset_seconds": build, "first": states[0].tolist(), "last": states[-1].tolist(),
                               "max_asymmetry": float(np.abs(states[:, 0] - states[:, 1]).max())}
        diff = traces["genesis"] - traces["mujoco"]
        report["drift"] = {"rms": float(np.sqrt(np.mean(diff**2))), "max": float(np.abs(diff).max())}
        print(json.dumps({model: report}), flush=True)


if __name__ == "__main__":
    main()
