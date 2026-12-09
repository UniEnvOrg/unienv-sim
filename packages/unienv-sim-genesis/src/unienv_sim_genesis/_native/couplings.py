"""Translate canonical tendon coordinates without importing the simulator."""

from collections import defaultdict

import numpy as np

from unienv_sim.assets import JointCoupling
from unienv_sim.assets._resources import replace_ir
from unienv_sim.assets.ir import SCALAR_JOINT_TYPES


def tendon_couplings(ir, entity):
    """Translate supported fixed tendon equations without inventing a constraint for a passive transmission."""
    joints = {joint.name: joint for joint in ir.movable_joints}
    rows = [(f"couple_{c.follower}", c) for c in ir.couplings]
    def unsupported(tendon, why):
        raise ValueError(f"Genesis {entity!r}: tendon {tendon.name!r}: {why}")

    for tendon in ir.tendons:
        coeffs = defaultdict(float)
        for name, value in tendon.joints:
            if name not in joints or joints[name].type not in SCALAR_JOINT_TYPES or not np.isfinite(value):
                unsupported(tendon, f"requires finite coefficients on scalar joints, got {name!r}")
            coeffs[name] += value
        coeffs = {name: value for name, value in coeffs.items() if value}
        if tendon.stiffness or tendon.damping:
            unsupported(tendon, "passive tendon springs and damping are not joint equalities")
        if tendon.range is None:
            # Unlimited force-free fixed tendon defines a coordinate, not a constraint.
            # The importer encodes supported actuator transmissions in IR actuators.
            continue
        lower, upper = tendon.range
        if not np.isfinite(lower) or lower != upper:
            unsupported(tendon, "only an exact fixed length can become an equality; a length interval needs unilateral limits")
        if not coeffs and lower == 0:
            continue
        if not 1 <= len(coeffs) <= 2:
            unsupported(tendon, "an exact fixed length requires one or two nonzero joint coefficients")
        # Compare any existing equation on the same coordinates before adding a
        # duplicate. A different two-joint equation may be independent of it.
        follower = max(coeffs, key=lambda name: abs(coeffs[name]))
        leader = next((name for name in coeffs if name != follower), None)
        coeff = coeffs[follower]
        constraint = JointCoupling(follower, leader, -coeffs[leader] / coeff if leader else 0., lower / coeff)
        exists = False
        for _, c in rows:
            terms = {c.follower: 1.}
            if c.leader is not None and c.multiplier:
                terms[c.leader] = -c.multiplier
            if terms.keys() == coeffs.keys() and all(np.isclose(terms[k] / terms[follower], v / coeff,
                    atol=1e-10, rtol=1e-10) for k, v in coeffs.items()):
                if not np.isclose(c.offset / terms[follower], constraint.offset, atol=1e-10, rtol=1e-10):
                    unsupported(tendon, "fixed length conflicts with an existing joint coupling")
                exists = True
                break
        if not exists:
            rows.append((f"tendon_{tendon.name}", constraint))
    return rows


def eef_solver_ir(ir):
    """Expose Genesis's fixed-length tendon equalities to open-tree IK guards."""
    if not ir.tendons:
        return ir
    return replace_ir(ir, couplings=tuple(c for _, c in tendon_couplings(ir, ir.name)))
