"""Grasp a fixture handle and pull its prismatic joint open."""
from math import hypot, isfinite

from unienv_sim import ParityRule, ParityRules, UnsupportedError

from .grasp_providers import GraspTable
from .obs import _path, _read
from .pick_place import grasp
from .program import Carry, Check, Fn, Graph, MoveTo, Obs

_RULES = ParityRules('policy', (
    ParityRule('policy.open_joint.prismatic_only', 'policy.open_joint', 'refused', 'require a prismatic joint'),
))


def open_joint(joint, axis, provider: GraspTable, *, gripper, pad_force, arm='arm',
               handle=('task', 'handle_pose'), open_fraction=('task', 'open_fraction'),
               target_fraction=('task', 'params', 'target'), open_direction=1,
               fraction_tol=.025, grasp_options=None, **motion):
    """Build a checked handle grasp followed by a straight, measured pull.

    ``joint`` is the fixture's canonical IR joint. ``axis`` is the positive-q
    axis in world coordinates for this fixed fixture (before ``open_direction``).
    Fractions and the handle are observations, not reset-time constants. The
    P2 candidates are expressed relative to that handle frame. ``pad_force``
    must measure contacts with the fixture, preferably its moving link.
    """
    if joint.type != 'prismatic':
        detail = f'Cannot pull {joint.type!r} joint along a straight axis'
        raise UnsupportedError(detail, items=(_RULES.decide('policy.open_joint.prismatic_only', joint.name,
                                                            detail=detail, consumer='reference-policy'),))
    limits = joint.limits
    if limits is None or not all(map(isfinite, (limits.lower, limits.upper))) or limits.lower >= limits.upper:
        raise ValueError('open_joint requires finite, distinct limits')
    axis = tuple(axis)
    length = hypot(*axis)
    if len(axis) != 3 or not isfinite(length) or not length:
        raise ValueError('axis must be a finite, nonzero world vector')
    if type(open_direction) is not int or open_direction not in (-1, 1):
        raise ValueError('open_direction must be +1 or -1')
    if not isfinite(fraction_tol) or not 0 < fraction_tol < 1:
        raise ValueError('fraction_tol must be in (0, 1)')
    displacement = tuple(x * open_direction * (limits.upper - limits.lower) / length for x in axis)
    current, target = _path(open_fraction), _path(target_fraction)
    handle = _path(handle)

    def goal(xp, obs, _):
        pose = _read(obs, handle)
        remaining = xp.maximum(_read(obs, target) - _read(obs, current), 0.)
        delta = xp.asarray(displacement, dtype=pose.dtype, device=xp.device(pose))
        return xp.concat((pose[:, :3] + remaining[:, None] * delta, pose[:, 3:]), axis=-1)

    def reached(xp, obs, _):
        return _read(obs, current) >= _read(obs, target) - fraction_tol

    acquire = grasp(handle, provider, gripper=gripper, pad_force=pad_force, arm=arm,
                    **{**motion, **(grasp_options or {})})
    pull = {'max_lin': .10, **motion, 'arm': arm, 'gripper': gripper.close}
    return acquire.then(Graph((MoveTo('pull', Carry(Fn(goal), Obs(handle)), **pull),
                               Check('opened', reached, .35)), {'pull': 'opened'}))
