"""CPU MuJoCo joint-speed eligibility; no simulator import at freeze."""
from math import inf, isfinite

from unienv_sim.assets.ir import SCALAR_JOINT_TYPES
from unienv_sim.errors import UnsupportedError
from unienv_sim.scene.fallbacks import VELOCITY_LIMIT, fallback_choices
from unienv_sim.scene.parity import ParityRule, ParityRules

_BACKEND = 'mujoco'
CLAMP = 'device_substep_clamp'
_RULE = f'physics.{_BACKEND}.speed.'
rules = ParityRules('physics.mujoco', (
    ParityRule(_RULE + 'unsupported', VELOCITY_LIMIT, 'refused', 'reject'),
    ParityRule(_RULE + CLAMP, VELOCITY_LIMIT, 'approximated', CLAMP),
))


def _item(rule, entity, joint, limit, detail):
    return rules.decide(_RULE + rule, f'entity/{entity}/joint/{joint}', consumer='mujoco:physics', role='physics',
                        detail=f'mujoco: {entity}/{joint} physical joint.velocity_limit={limit} (SI); {detail}')


def refuse(entity, joint, limit, detail):
    item = _item('unsupported', entity, joint, limit, detail)
    raise UnsupportedError(item.detail, items=(item,))


def decision(entity, joint, limit):
    return _item(CLAMP, entity, joint, limit, 'CPU-resident scalar qvel clamp at substep boundaries; '
                 'intra-substep solver overshoot and last-solve forces are not constrained')


def _caps(ir):
    return {j.name: (j, j.limits.velocity) for j in ir.movable_joints if j.limits is not None
            and j.limits.velocity is not None and j.limits.velocity != inf}


def transport(ir):
    names = _caps(ir)
    return lambda loss: ('asset.joint_velocity_limit.runtime_binding', 'carry the authored cap in IR to CPU physics binding; '
                         'the MJCF file itself does not enforce it') if (
                             loss.feature == 'joint_velocity_limit' and loss.item in names) else None


def _validate(scene, entity, ir):
    caps = _caps(ir)
    if not caps:
        return {}
    choices = fallback_choices(scene.fallback_policy, _BACKEND, VELOCITY_LIMIT)
    coupled = {j for c in ir.couplings for j in (c.follower, c.leader)}
    tendon = {j for t in ir.tendons for j, _ in t.joints}
    for name, (joint, limit) in caps.items():
        if CLAMP not in choices:
            refuse(entity, name, limit, f'no implemented fallback in policy {choices!r}')
        if not isfinite(limit) or limit < 0:
            refuse(entity, name, limit, 'requires a nonnegative finite speed')
        if joint.type not in SCALAR_JOINT_TYPES:
            refuse(entity, name, limit, 'requires a single hinge or slide velocity coordinate')
        if name in coupled or name in tendon or ir.loop_closures or scene.deformables:
            refuse(entity, name, limit, 'coupled/tendon coordinates, loop closures and deformable scenes are unsupported')
    return {name: limit for name, (_, limit) in caps.items()}


def validate_scene(scene, assets):
    for entity, handle in assets.items():
        _validate(scene, entity, handle.canonical_ir)


def validate_build(scene, assets):
    caps = {}
    for entity, handle in assets.items():
        authored = _validate(scene, entity, getattr(handle, "canonical_ir", handle.ir))
        effective = _validate(scene, entity, handle.ir)
        for name, limit in authored.items():
            if effective.get(name) != limit:
                refuse(entity, name, limit, 'authored speed does not match the selected physics representation')
        if effective:
            caps[entity] = effective
    return caps
