"""Approximate a restitution request with a positive-format MuJoCo solref."""
import math

from unienv_sim.state.restitution import damping_ratio, restitution_coefficient

TIME_CONSTANT = .02
# MuJoCo divides by the squared damping ratio in positive solref format.
# Bound the near-elastic endpoint to avoid a singular or arbitrarily stiff contact.
MIN_RATIO = .01
# Reference fixture only, not a correction to arbitrary contact pairs.
REBOUND_PROBE = {
    "drop_height_m": .6, "physics_dt_s": .005, "coefficient_requested": .9,
    "impact_speed_m_s": 3.14, "rebound_speed_m_s": .5326,
    "effective_coefficient": .170, "absolute_error": .730,
    "mujoco_reference_effective_coefficient": .268,
}
REBOUND_NOTE = "0.6 m / 5 ms reference drop: requested 0.9, effective 0.170 (absolute error 0.730); MuJoCo 0.268"


def solref_ratio(value, xp):
    log = -xp.log(value.clip(min=1e-30))
    return xp.where(value == 0., 1., damping_ratio(log, hypot=xp.hypot, half_period_angle=xp.full_like(log, math.pi)).clip(min=MIN_RATIO))


def solref_restitution(ratio, torch):
    relative_frequency = (1. - ratio.square()).clamp_min(1e-12).sqrt()
    return torch.where(ratio >= 1., 0., restitution_coefficient(ratio, relative_frequency, exp=torch.exp))


def author_restitution(prim, value):
    import numpy as np
    from isaaclab_newton.sim.schemas import MujocoCollisionCfg, apply_mujoco_collision

    if not math.isfinite(value) or not 0. <= value <= 1.:
        raise ValueError(f"isaaclab-newton: restitution must lie in [0, 1] on {prim.GetPath()}")
    # Positive format is interpreted by MuJoCo (including its own time step
    # safety clamp and contact mixing). e=1 is bounded to a finite underdamped contact.
    cfg = MujocoCollisionCfg(solref=(TIME_CONSTANT, float(solref_ratio(np.asarray(value), np))))
    if not apply_mujoco_collision(cfg, str(prim.GetPath()), stage=prim.GetStage()):
        raise RuntimeError(f"isaaclab-newton: could not author restitution reference at {prim.GetPath()}")
