"""Check that the standalone Warp wheel can solve the compiled MJCF tendon law."""

import numpy as np

from unienv_sim.errors import unsupported
from unienv_sim_mujoco.model import mj

from .spec import SPATIAL_TENDON_RULES


def validate_spatial_tendons(model: mj.MjModel) -> None:
    spatial = np.flatnonzero(model.tendon_type == mj.mjtTendon.mjTENDON_SPATIAL)
    if not spatial.size:
        return

    damped = np.zeros(model.ntendon, dtype=bool)
    if not model.opt.disableflags & mj.mjtDisableBit.mjDSBL_DAMPER:
        damped = (model.tendon_damping != 0) | np.any(model.tendon_dampingpoly != 0, axis=1)
        actuators = ((model.actuator_trntype == mj.mjtTrn.mjTRN_TENDON) & (model.actuator_gear[:, 0] != 0)
                     & ((model.actuator_damping != 0) | np.any(model.actuator_dampingpoly != 0, axis=1)))
        damped[model.actuator_trnid[actuators, 0]] = True

    springs_enabled = not model.opt.disableflags & mj.mjtDisableBit.mjDSBL_SPRING
    cylinder = mj.mjtWrap.mjWRAP_CYLINDER
    for i in spatial:
        start, size = model.tendon_adr[i], model.tendon_num[i]
        wraps = model.wrap_type[start:start + size]
        lower, upper = model.tendon_lengthspring[i]
        if np.any(wraps == mj.mjtWrap.mjWRAP_SPOOL):
            feature = "spool wraps"
        elif np.any((wraps[:-1] == cylinder) & (wraps[1:] == cylinder)):
            feature = "consecutive cylinder idlers"
        elif lower == 0 < upper and damped[i]:
            feature = 'damped pull-only cables (springlength="0 L")'
        elif lower == 0 < upper and springs_enabled and _can_push(model, i):
            feature = 'pull-only cables with a compressive stiffness region'
        else:
            continue
        name = model.tendon(int(i)).name or f"#{i}"
        raise unsupported(SPATIAL_TENDON_RULES, "physics.mjwarp.spatial_tendon.unsupported", f"tendon/{name}",
                          f"Standalone MuJoCo Warp adapter does not support {feature} in tendon {name!r}; "
                          "use MuJoCo or MJX for physics.", consumer="mjwarp:physics", role="physics")


def _can_push(model, tendon) -> bool:
    # The standalone spring does not clamp negative tension. For positive
    # extension, the sign is that of the quadratic a + bx + cx².
    a = model.tendon_stiffness[tendon]
    b, c = model.tendon_stiffnesspoly[tendon]
    return a < 0 or c < 0 or (b < 0 and (c == 0 or b * b > 4 * a * c))
