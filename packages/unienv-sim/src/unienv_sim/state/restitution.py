"""Math for the underdamped, linear oscillator restitution model.

Cutoffs for zero restitution, squaring, and device arithmetic are selected by
adapters. These functions neither clamp nor convert their input arrays.
"""
from math import pi


def damping_ratio(log_decrement, *, hypot, half_period_angle=pi):
    """Convert a nonnegative log decrement to a dimensionless damping ratio.

    ``hypot`` is the elementwise operation for the input array type. The
    undamped half-period angle defaults to pi, or may be supplied as an array
    of the same value if the device operation requires like operands.
    """
    return log_decrement / hypot(half_period_angle, log_decrement)


def restitution_coefficient(ratio, damped_frequency_fraction, *, exp):
    """Compute restitution from damping ratio and relative damped frequency.

    The caller passes sqrt(1 - ratio²) and decides where that expression is
    defined. ``exp`` is the elementwise exponential for the input array type.
    """
    return exp(-pi * ratio / damped_frequency_fraction)
