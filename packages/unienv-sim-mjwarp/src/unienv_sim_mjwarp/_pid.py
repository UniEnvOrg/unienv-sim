"""Exact no-slew PID mapping and simulator-free MJWarp physics preflight."""

from unienv_sim.assets._mujoco_pid import read_pid
from unienv_sim.assets.loss_policy import ASSET_RULES
from unienv_sim.errors import UnsupportedError
from unienv_sim.world._speed_limits import UnsupportedPhysicalSpeed


physics_speed = UnsupportedPhysicalSpeed("mjwarp")


def _refusal(subject, detail):
    return ASSET_RULES.decide('asset.actuator.unsupported', f'actuator/{subject}', subject=subject,
                             detail=detail, consumer='mjwarp:physics', role='physics')


def _refuse(subject, detail):
    raise UnsupportedError(f'mjwarp: unsupported PID semantics for {subject}: {detail}',
                           items=(_refusal(subject, detail),))


def validate_drives(handle):
    drives = [a for a in handle.ir.actuators if a.kind == 'pid']
    if drives and handle.composition is not None:
        _refuse(handle.ir.name, 'the exact native MJCF leaf is required')
    slew = [a.name for a in drives if a.pid.slewmax is not None]
    if slew:
        detail = 'builtin slew clamps the first command after reset; the plugin does not'
        raise UnsupportedError(f"mjwarp: unsupported PID semantics for {', '.join(slew)}: {detail}",
                               items=tuple(_refusal(name, detail) for name in slew))
    return drives


def validate_scene(scene, assets):
    physics_speed.validate_scene(scene, assets)
    for handle in assets.values():
        validate_drives(handle)


def lower(spec, part, handle):
    from unienv_sim_mujoco.model import mj

    drives = validate_drives(handle)
    if not drives:
        return
    if not handle.native:
        _refuse(part.key, 'the exact native MJCF leaf is required')
    canonical = spec.compile()
    indices = {canonical.actuator(a.name).id for a in drives}
    plugins = {int(canonical.actuator_plugin[i]) for i in indices}
    if (indices != {i for i in range(canonical.nactuator) if canonical.actuator_plugin[i] >= 0}
            or plugins != set(range(canonical.nplugin))):
        _refuse(part.key, 'unrepresented additional native plugins')
    for a in drives:
        if read_pid(canonical, canonical.actuator(a.name).id) != (a.gear, a.ctrl_range, a.pid):
            _refuse(a.name, 'loaded PID data differs from the canonical drive')
        native = spec.actuator(a.name)
        native.plugin.active = False
        law = a.pid
        native.set_to_pid(kp=law.kp, kv=law.kd, ki=law.ki, ctrlspec=int(mj.mjtCtrlInput.mjINPUT_POS))
        native.actearly = True
        native.actdim = int(bool(law.ki))
        # Built-in imax stops further growth on a later step; it does not
        # clamp the just-advanced integral. Native activation bounds clamp
        # both the value used this step and the saved value for the next.
        native.dynprm[0] = 0.
        native.actlimited = bool(law.ki and law.imax is not None)
        if native.actlimited:
            integral_max = law.imax / law.ki
            native.actrange = (-integral_max, integral_max)
        part.mapped_pid.add(a.name)
    for plugin in reversed(list(spec.plugins)):
        spec.delete(plugin)


def bind(model, aid, drive, jid):
    from unienv_sim.assets._mujoco_pid import compiled_ranges
    from unienv_sim_mujoco.model import mj

    law = drive.pid
    control, force = compiled_ranges(model, aid)
    bounds = (-law.imax/law.ki, law.imax/law.ki) if law.ki and law.imax is not None else None
    active_bounds = tuple(model.actuator_actrange[aid]) if model.actuator_actlimited[aid] else None
    if (model.actuator_plugin[aid] >= 0 or model.actuator_trnid[aid, 0] != jid
            or model.actuator_gear[aid, 0] != drive.gear or model.actuator_ctrladr[aid] != aid
            or model.actuator_ctrlnum[aid] != 1 or model.actuator_ctrlspec[aid] != int(mj.mjtCtrlInput.mjINPUT_POS)
            or model.actuator_gaintype[aid] != int(mj.mjtGain.mjGAIN_PID)
            or model.actuator_actnum[aid] != int(bool(law.ki)) or control != drive.ctrl_range or force != law.force_range
            or tuple(model.actuator_biasprm[aid, :3]) != (0., -law.kp, -law.kd)
            or (law.ki and (not model.actuator_actearly[aid] or model.actuator_gainprm[aid, 0] != law.ki
                            or model.actuator_dyntype[aid] != int(mj.mjtDyn.mjDYN_PID)
                            or model.actuator_dynprm[aid, 0] or model.actuator_dynprm[aid, 1]))
            or active_bounds != bounds):
        _refuse(drive.name, 'compiled builtin PID differs from the canonical drive or state layout')
    return aid, drive.gear
