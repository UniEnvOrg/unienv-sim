"""Shared joint measurements for SimReady intake, motion review and loaded parity."""
from math import isfinite, radians

# SimReady release-check decision approved 2026-12-11. These are absolute
# bounds, not fractions of joint travel. They do not apply to authored limits.
JOINT_LIMIT_OVERSHOOT_PRISMATIC_M = 0.002
JOINT_LIMIT_OVERSHOOT_REVOLUTE_RAD = radians(2.0)

# SimReady release-check decision approved 2026-12-11 for joint anchor/pose error.
JOINT_POSE_MISMATCH_M = 0.002
JOINT_POSE_MISMATCH_DEG = 2.0
JOINT_POSE_MISMATCH_RAD = radians(JOINT_POSE_MISMATCH_DEG)


def joint_pose_within_tolerance(position_m, angle_rad):
    return (0 <= position_m <= JOINT_POSE_MISMATCH_M
            and 0 <= angle_rad <= JOINT_POSE_MISMATCH_RAD)


def measure_limit_push(joint_type, direction, peak_excess, final_excess):
    """Return the verdict and retain peak and signed final excess in native SI units."""
    tolerance_si = {
        'prismatic': JOINT_LIMIT_OVERSHOOT_PRISMATIC_M,
        'revolute': JOINT_LIMIT_OVERSHOOT_REVOLUTE_RAD,
    }[joint_type]
    peak_excess, final_excess = float(peak_excess), float(final_excess)
    return dict(direction=direction, peak_excess=peak_excess, final_excess=final_excess,
                tolerance_si=tolerance_si,
                within_tolerance=(isfinite(peak_excess) and isfinite(final_excess)
                                  and 0 <= peak_excess <= tolerance_si and final_excess <= tolerance_si))
