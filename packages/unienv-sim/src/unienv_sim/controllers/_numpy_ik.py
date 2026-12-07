"""Analytic TCP pose derivatives in canonical coordinates for the NumPy solver."""

import numpy as np
from unienv_interface.backends import NumpyComputeBackend as NP

from ..state.kinematics import _joint_motion, _rotate, compose_pose
from ._ik_model import IDENTITY


class NumpyIKKinematics:
    def __init__(self, model):
        self.model = model
        columns = {start: col for col, start in enumerate(model.selected)}
        chain_columns = {model.ir.root: ()}
        self.chain = []
        for joint in model.ir.joints:
            start, width = model.slices.get(joint.name, (None, 0))[:2]
            col = columns.get(start)
            chain_columns[joint.child] = chain_columns[joint.parent] + (() if col is None else (col,))
            self.chain.append((joint, slice(start, start + width) if width else None, col,
                               np.array((*joint.origin.position, *joint.origin.quat)), np.array(joint.axis),
                               np.array(joint.pivot)))
        self.ancestors = tuple(chain_columns[name] for name in model.bodies)

    def forward(self, q, fixed, *, jacobian=False):
        """TCP poses, optionally with translational/spatial angular Jacobians."""
        n, width = q.shape
        full = fixed.astype(np.float64, copy=True)
        full[:, self.model.selected] = q
        poses = {self.model.ir.root: np.broadcast_to(IDENTITY, (n, 7))}
        axes = {}
        for joint, coordinates, col, origin, axis, pivot in self.chain:
            parent = compose_pose(poses[joint.parent], origin)
            if jacobian and col is not None:
                direction = _rotate(parent[:, 3:], axis, NP)
                center = (parent[:, :3] + _rotate(parent[:, 3:], pivot, NP)
                          if joint.type != "prismatic" else None)
                axes[col] = direction, center
            poses[joint.child] = (parent if coordinates is None else
                                  compose_pose(parent, _joint_motion(joint, full[:, coordinates], NP, None)))
        tcp = compose_pose(np.stack([poses[name] for name in self.model.bodies], axis=1), self.model.offsets)
        if not jacobian:
            return tcp
        linear = np.zeros((*tcp.shape[:2], 3, width))
        angular = np.zeros_like(linear)
        for i, chain in enumerate(self.ancestors):
            for col in chain:
                direction, center = axes[col]
                if center is None:
                    linear[:, i, :, col] = direction
                else:
                    linear[:, i, :, col] = np.cross(direction, tcp[:, i, :3] - center)
                    angular[:, i, :, col] = direction
        return tcp, linear, angular


def residual_jacobian(error, linear, angular, rotation_weight):
    """Differentiate the shortest-arc SO(3) log away from its cut at pi.

    The error is target * actual^-1. A spatial perturbation of the actual
    orientation is a **negative right** perturbation of the error rotation.
    Apply the inverse right Jacobian without materializing skew matrices.
    """
    phi = error[..., 3:] / rotation_weight
    theta = np.linalg.norm(phi, axis=-1)
    coeff = np.full_like(theta, 1 / 12)
    large = theta > 1e-4
    half = theta[large] * .5
    coeff[large] = (1 - half / np.tan(half)) / theta[large]**2
    coeff[~large] += theta[~large]**2 / 720
    w = angular.swapaxes(-1, -2)
    cross = np.cross(phi[..., None, :], w)
    dlog = w + .5 * cross + coeff[..., None, None] * np.cross(phi[..., None, :], cross)
    return np.concatenate((linear, -rotation_weight * dlog.swapaxes(-1, -2)), axis=-2)
