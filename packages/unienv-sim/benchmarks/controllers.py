"""FR3 IK throughput. Set JAX_PLATFORMS=cpu or cuda before running."""
import argparse
import json
from pathlib import Path

import numpy as np

from unienv_sim import Asset
from unienv_sim.conformance.controllers import benchmark_solver
from unienv_sim.controllers import NumpyDampedLeastSquaresIK, PyRokiIK
from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solver", choices=("pyroki", "numpy"), default="pyroki")
    parser.add_argument("--asset", type=Path, default=Path.home() /
                        ".cache/unienv_sim/corpus/mujoco_menagerie/franka_fr3/fr3.xml")
    args = parser.parse_args()
    ir = Asset.load(args.asset).ir
    q_start = np.array([0., -.25, .1, -1.8, -.15, 1.65, -.78], dtype=np.float32)
    root = np.array([[0., 0., 0., 1., 0., 0., 0.]], dtype=np.float32)
    poses = body_poses_from_joints(ir, root, q_start[None])
    frame = next(f for f in ir.frames if f.name == "attachment_site")
    body = next(i for i, link in enumerate(ir.links) if link.name == frame.link)
    center = compose_pose(poses[:, body], np.array((*frame.origin.position, *frame.origin.quat), dtype=np.float32))
    sequence = np.repeat(center[None], 48, axis=0)
    theta = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    sequence[:, 0, 0] += .065 * np.sin(theta)
    sequence[:, 0, 1] += .065 * (1 - np.cos(theta))
    solver = PyRokiIK() if args.solver == "pyroki" else NumpyDampedLeastSquaresIK()
    solver.setup(ir, [frame.name], [j.name for j in ir.movable_joints])
    print(json.dumps(benchmark_solver(solver, sequence, q_start), indent=2))


if __name__ == "__main__":
    main()
