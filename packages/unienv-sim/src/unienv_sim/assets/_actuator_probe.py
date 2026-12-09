"""Bounded signal selection and measured deadband evidence for loaded parity."""
import math

import numpy as np


def larger_command(delta, span, room, cap, gain):
    """One larger sample, still local and bounded by half the available room.

    The first probe can use up to 10% of a finite effort cap. Only if its
    canonical signal is too small may the second probe use up to 20%.
    """
    bound = min(2. * span, .5 * room, .2 * cap / abs(gain)) if gain else 0.
    return math.copysign(min(2. * abs(delta), bound), delta) if bound > abs(delta) else delta


def native_effort(world, entity):
    """Read the solved actuator effort, not a command or an IR prediction."""
    from ._loaded_model import array

    if world.backend_name not in ('mujoco', 'mjwarp'):
        return None
    binding = world.native_binding(entity)
    ids = binding.model.jnt_dofadr[list(binding.index.native_joint_ids)]
    return {'effort': array(world.sensor_field('qfrc_actuator'))[0, ids].tolist(),
            'friction': binding.model.dof_frictionloss[ids].tolist()}


def measured_deadband(before, after, index, predicted_effort, friction, expected_velocity, observed_velocity, atol):
    """Evidence of deadband requires both native excitation and native stiction.

    A merely sub-resolution prediction, a frictionless joint, or a drive that
    did not actually deliver the requested effort cannot prove a deadband.
    """
    if before is None or after is None or friction <= 0. or abs(expected_velocity) > 1e-8:
        return None
    if not 0. < abs(predicted_effort) <= friction:
        return None
    actual = after['effort'][index] - before['effort'][index]
    native_friction = after['friction'][index]
    force_atol = 1e-6
    if (not np.isclose(native_friction, friction, atol=force_atol, rtol=1e-4)
            or not np.isclose(actual, predicted_effort, atol=force_atol, rtol=.01)
            or abs(actual) > native_friction + force_atol
            or not math.isfinite(observed_velocity) or abs(observed_velocity) > atol):
        return None
    return {'commanded_effort_delta': float(predicted_effort), 'native_effort_delta': float(actual),
            'authored_friction': float(friction), 'native_friction': float(native_friction),
            'native_velocity_delta': float(observed_velocity)}
