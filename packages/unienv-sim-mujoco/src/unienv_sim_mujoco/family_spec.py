"""Lightweight friend API for MuJoCo-family discovery and runtime bootstrap."""
from unienv_sim._mujoco_gl import default_mujoco_gl

from unienv_sim.assets import OverridePath as P

PER_ENV_OVERRIDES = frozenset(p.value for p in (
    P.LINK_MASS, P.LINK_COM, P.LINK_INERTIA, P.LINK_FRICTION, P.LINK_RESTITUTION,
    P.GEOM_FRICTION, P.GEOM_RESTITUTION,
    P.JOINT_DAMPING, P.JOINT_ARMATURE, P.JOINT_FRICTION, P.JOINT_DEFAULT_POSITION,
    P.ACTUATOR_KP, P.ACTUATOR_KD, P.ACTUATOR_EFFORT_LIMIT, P.ACTUATOR_CTRL_RANGE,
))


__all__ = ("PER_ENV_OVERRIDES", "default_gl")


def default_gl() -> None:
    """Set the default before the first MuJoCo engine import."""
    default_mujoco_gl()
