#!/usr/bin/env python3
"""Compare three authored Newton lift tasks with portable Isaac adapter scenes.

Requires Isaac Lab's task and optional tetrahedralization packages. Uses one world
at a time. Downloads the task's Franka asset using Isaac Lab's stock USD resolver.
"""
import argparse
from contextlib import chdir
from pathlib import Path
import tempfile

import numpy as np


def _native(name, steps):
    import gymnasium as gym
    import isaaclab_tasks  # noqa: F401  # Gym task registration
    import torch
    from isaaclab_tasks.utils import parse_env_cfg
    from isaaclab.utils.assets import retrieve_file_path
    from pxr import Usd

    task = f"Isaac-Lift-{name}-Franka-Camera"
    cfg = parse_env_cfg(task, device="cuda:0", num_envs=1)
    cfg.seed = 42
    env = gym.make(task, cfg=cfg)
    try:
        env.reset(seed=42)
        native = env.unwrapped
        lab_scene = native.scene
        soft = lab_scene["cable" if name == "Cable" else "deformable"]
        fields = soft.data.segment_pose_w if name == "Cable" else soft.data.nodal_pos_w
        initial = fields.torch[..., :3].mean((0, 1)).cpu().numpy().copy()
        joints = dict(zip(lab_scene["robot"].joint_names, lab_scene["robot"].data.joint_pos.torch[0].cpu().tolist(),
                          strict=True))
        actions = torch.zeros((1, native.action_manager.total_action_dim), device=native.device)
        for _ in range(steps):
            env.step(actions)
        final = fields.torch[..., :3].mean((0, 1)).cpu().numpy()
        rgb = lab_scene["base_camera"].data.output["rgb"].torch
        print(f"native {name}: rows={fields.torch.shape[1]}, delta={final - initial}, RGB={int(rgb.min())}..{int(rgb.max())}")
        assert np.isfinite(final).all() and torch.max(rgb) > torch.min(rgb)
        dt, decimation = native.physics_dt, cfg.decimation
        url = cfg.scene.robot.spawn.usd_path
    finally:
        env.close()
    stage = Usd.Stage.Open(retrieve_file_path(url))
    assert stage.GetDefaultPrim().GetVariantSet("Physics").SetVariantSelection("mujoco")
    return stage, joints, dt, decimation, final - initial


def _portable(name, stage, joints, dt, ticks, tmp):
    from unienv_sim import (Asset, CameraSpec, ClothGrid, DeformableMaterial, DeformableSpec, Intrinsics,
                            ObjectSpec, PhysicsSpec, Pose, RobotSpec, Rod, SceneSpec, VolumeGrid, make_world)
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Link, VisualGeom
    from unienv_sim.conformance.scenes import host, initialize

    path = tmp / "franka-mjwarp.usdc"
    assert stage.Export(str(path))
    robot = RobotSpec("robot", Asset.load(str(path)), initial_joint_positions=joints)

    def box(label, size, pos):
        shape = Box(size)
        link = Link("base", Inertial(1., inertia=(.1, .1, .1, 0., 0., 0.)),
                    visuals=(VisualGeom("surface", shape),), collisions=(CollisionGeom("face", shape),))
        return ObjectSpec(label, Asset(AssetIR(label, "base", (link,))), pose=Pose(pos), fixed=True)

    objects = [box("table", (1.3, .9, 1.05), (.5, 0., -.525))]
    if name == "Soft":
        soft = DeformableSpec("soft", "volume", VolumeGrid((.3, .04, .04), (7, 2, 2)),
                              DeformableMaterial(radius=.0025, youngs_modulus=2e5, poisson_ratio=.3),
                              Pose((.5, 0., .05)), friction=10.)
    elif name == "Cloth":
        objects += [box("support_left", (.1, .02, .15), (.4, -.02, .075)),
                    box("support_right", (.1, .02, .15), (.4, .02, .075))]
        soft = DeformableSpec("soft", "cloth", ClothGrid((.2, .2), (9, 9)),
                              DeformableMaterial(radius=.002, density=1000., thickness=.001,
                                overrides={"isaaclab-newton": {"tri_ke": 500., "tri_ka": 500., "tri_kd": .001,
                                                             "edge_ke": .5, "edge_kd": .001}}),
                              Pose((.4, 0., .102), (.70710678, 0., 0., .70710678)), friction=10.)
    else:
        # The task and procedural rod both author vertices from x=0.
        soft = DeformableSpec("soft", "rod", Rod(.36, 13), DeformableMaterial(radius=.005,
                             overrides={"isaaclab-newton": {"stretch_stiffness": 1.e6, "bend_stiffness": 1.e5,
                                                          "shear_stiffness": 1.e6, "twist_stiffness": 1.e5}}),
                              Pose((.32, 0., .011)), friction=10.)
    camera = CameraSpec("camera", (128, 128), Intrinsics(115, 115, 64, 64),
                        pose=Pose((.85, -.55, .42), (-.2114, .5080, .7720, -.318)),
                        outputs={"rgb": None, "depth": None})
    scene = SceneSpec(ticks * dt, robots=[robot], objects=objects, deformables=[soft], cameras=[camera],
                      physics=PhysicsSpec(backends={"isaaclab-newton": {"solver": {
                          "cone": "elliptic", "ls_iterations": 50, "integrator": "implicitfast"}}}))
    world = make_world(scene, physics="isaaclab-newton", device="cuda:0", options={"timestep": dt})
    try:
        initialize(world)
        pos = host(world.state()["soft"]["vertex_pos"])
        initial = pos.mean((0, 1))
        for _ in range(ticks):
            world.step()
        final = host(world.state()["soft"]["vertex_pos"])
        rgb = host(world.render_pipeline.render(["camera"])["camera"]["rgb"])
        delta = final.mean((0, 1)) - initial
        print(f"adapter {name}: rows={pos.shape[1]}, delta={delta}, RGB={rgb.min()}..{rgb.max()}")
        assert np.isfinite(final).all() and rgb.max() > rgb.min() and np.linalg.norm(delta) < .25
        return delta
    finally:
        world.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=3)
    parser.add_argument("--tasks", nargs="+", default=("Soft", "Cloth", "Cable"), choices=("Soft", "Cloth", "Cable"))
    args = parser.parse_args()
    if not 1 <= args.steps <= 10:
        parser.error("--steps must be between 1 and 10")
    from isaaclab.app import launch_simulation
    from isaaclab.sim import SimulationCfg
    from isaaclab_newton.physics import NewtonCfg

    device = "cuda:0"
    # Some pytetwild builds write a temporary surface file in their CWD.
    with tempfile.TemporaryDirectory(prefix="unienv-isaac-smoke-") as tmp, chdir(tmp):
        with launch_simulation(SimulationCfg(physics=NewtonCfg(), device=device),
                               dict(headless=True, device=device, require_kit=False, enable_cameras=True)):
            for name in args.tasks:
                stage, joints, dt, decimation, native_delta = _native(name, args.steps)
                delta = _portable(name, stage, joints, dt, decimation * args.steps, Path(tmp))
                print(f"{name}: centroid displacement difference {np.linalg.norm(delta - native_delta):.5f} m "
                      "(different rest discretizations and reset policies)", flush=True)


if __name__ == "__main__":
    main()
