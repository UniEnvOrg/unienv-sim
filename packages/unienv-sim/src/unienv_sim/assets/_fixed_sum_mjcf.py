"""Exact compiled checks for ordinary native fixed-sum position servos."""
from math import isfinite

import numpy as np

from ._actuator_input_mjcf import scalar_control_address
from ._mujoco_pid import compiled_ranges


def read_fixed_sum_servo(model, aid):
    """Read only u -> kp*(u - g*L) - kd*g*dL; do not infer other drives."""
    import mujoco as mj

    scalar_control_address(model, aid, 'position')
    g = float(model.actuator_gear[aid, 0])
    bias, x_gain, speed_gain = map(float, model.actuator_biasprm[aid, :3])
    kp, kd = -x_gain, -speed_gain
    if (model.actuator_trntype[aid] != mj.mjtTrn.mjTRN_TENDON
            or model.actuator_dyntype[aid] != mj.mjtDyn.mjDYN_NONE
            or model.actuator_gaintype[aid] != mj.mjtGain.mjGAIN_FIXED
            or model.actuator_biastype[aid] != mj.mjtBias.mjBIAS_AFFINE
            or model.actuator_plugin[aid] >= 0 or model.actuator_actnum[aid]
            or model.actuator_delay[aid] or model.actuator_armature[aid] or model.actuator_damping[aid]
            or np.any(model.actuator_dampingpoly[aid]) or np.any(model.actuator_gear[aid, 1:])
            or model.opt.disableactuator & (1 << int(model.actuator_group[aid]))
            or model.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_ACTUATION | mj.mjtDisableBit.mjDSBL_CLAMPCTRL)
            or not all(map(isfinite, (g, kp, kd))) or not g or kp <= 0 or kd < 0 or bias
            or float(model.actuator_gainprm[aid, 0]) != kp):
        raise ValueError('not an enabled stateless fixed-gain tendon position servo')
    return g, kp, kd, *compiled_ranges(model, aid)
