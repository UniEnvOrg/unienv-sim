"""Mass properties of a fixed set of links in their shared root frame."""
import numpy as np

from ._kinematics import tensor as inertia_matrix
from .importers.primitives import rotation


def aggregate_inertial(parts):
    """Combine (Inertial, root-from-link Pose) pairs; tensor is about the COM."""
    entries = []
    for inertial, pose in parts:
        if inertial is None:
            continue
        r = rotation(pose.quat)
        center = np.asarray(pose.position) + r @ inertial.com
        entries.append((inertial.mass, center, r @ inertia_matrix(inertial.inertia) @ r.T))
    mass = sum(m for m, _, _ in entries)
    if mass <= 0.:
        return None
    com = sum(m * c for m, c, _ in entries) / mass
    # Shift directly from each link COM to the combined COM. Shifting via
    # the root origin first would subtract large terms for off-axis welds.
    tensor = np.zeros((3, 3))
    for m, c, i in entries:
        d = c - com
        tensor += i + m * ((d @ d) * np.eye(3) - np.outer(d, d))
    return mass, com, tensor
