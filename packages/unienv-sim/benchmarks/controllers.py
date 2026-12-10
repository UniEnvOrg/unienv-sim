"""FR3 IK throughput or closed-loop tracking. Set JAX_PLATFORMS=cpu or cuda."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path

import numpy as np

from unienv_sim.assets.cache_store import cache_home
from unienv_sim import Asset, ObjectSpec, Pose, RobotSpec, SceneSpec, make_world
from unienv_sim.conformance.controllers import benchmark_solver, track_reference_trajectories
from unienv_sim.controllers import MinkIK, PortableIK, PyRokiIK
from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solver", choices=("portable", "mink", "pyroki"), default="portable")
    parser.add_argument("--batches", type=int, nargs="+", default=[1, 64, 1024])
    parser.add_argument("--asset", type=Path, default=cache_home() /
                        "corpus/mujoco_menagerie/franka_fr3/fr3.xml")
    parser.add_argument("--tracking-backend", help="track circle/line/orientation in this backend instead of timing IK")
    parser.add_argument("--settle-steps", type=int, nargs="+", default=[1], help="control ticks per tracking sample")
    args = parser.parse_args()
    asset = Asset.load(args.asset)
    ir = asset.ir
    q_start = np.array([0., -.25, .1, -1.8, -.15, 1.65, -.78], dtype=np.float32)
    solver_cls = {"portable": PortableIK, "mink": MinkIK, "pyroki": PyRokiIK}[args.solver]
    if args.tracking_backend is not None:
        track(asset, q_start, args.tracking_backend, args.settle_steps, solver_cls)
        return
    root = np.array([[0., 0., 0., 1., 0., 0., 0.]], dtype=np.float32)
    poses = body_poses_from_joints(ir, root, q_start[None])
    frame = next(f for f in ir.frames if f.name == "attachment_site")
    body = next(i for i, link in enumerate(ir.links) if link.name == frame.link)
    center = compose_pose(poses[:, body], np.array((*frame.origin.position, *frame.origin.quat), dtype=np.float32))
    sequence = np.repeat(center[None], 48, axis=0)
    theta = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    sequence[:, 0, 0] += .065 * np.sin(theta)
    sequence[:, 0, 1] += .065 * (1 - np.cos(theta))
    solver = solver_cls()
    solver.setup(ir, [frame.name], [j.name for j in ir.movable_joints])
    def tcp(q):
        return compose_pose(body_poses_from_joints(ir, np.broadcast_to(root, (len(q), 7)), q)[:, body:body + 1],
                            np.array((*frame.origin.position, *frame.origin.quat)))

    print(json.dumps(benchmark_solver(solver, sequence, q_start, batches=args.batches, forward=tcp), indent=2))


def track(asset, q_start, backend, settle_steps, solver_cls):
    from unienv_sim.conformance.scenes import asset as fixture

    robot = RobotSpec("arm", asset, initial_joint_positions=dict(zip(
        (j.name for j in asset.ir.movable_joints), map(float, q_start))))
    # The dropped box exercises the world's contact path without obstructing the FR3 TCP.
    scene = SceneSpec(.02, robots=[robot], objects=[ObjectSpec("floor", fixture("floor.xml"), fixed=True),
                      ObjectSpec("box", fixture("box.urdf"), pose=Pose((.5, .65, .13)))])
    results = {}
    for steps in settle_steps:
        world = make_world(scene, physics=backend, num_envs=2)
        rows = track_reference_trajectories(world, "arm", "attachment_site", solver=solver_cls(),
                                            settle_steps=steps, position_tol=None, rotation_tol=None)
        row = {"metrics": {name: asdict(result) for name, result in rows.items()}}
        if backend == "mujoco":
            _, data = world.native
            row["final_contacts"] = [item.ncon for item in data]
        results[steps] = row
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
