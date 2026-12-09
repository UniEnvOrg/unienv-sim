"""Exact scalar PID subset carried by Newton native actuator USD schemas."""

from collections import Counter
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from unienv_sim.assets.loss_policy import ASSET_RULES
from unienv_sim.assets.overrides import AssetOverrides
from unienv_sim.errors import UnsupportedError
from unienv_sim.scene.parity import ParityRule, ParityRules

RULES = ParityRules('physics.isaaclab-newton.pid', (
    ParityRule('physics.isaaclab-newton.pid.native', 'actuator.pid', 'mapped',
               'Newton native DrivePID with integral and symmetric force clamps'),
))


def validate_pid(handle, ir):
    drives = [a for a in ir.actuators if a.kind == 'pid']
    if not drives:
        return
    from unienv_sim.assets.ir import SCALAR_JOINT_TYPES

    joints = {j.name: j for j in ir.movable_joints}
    counts = Counter(a.joint for a in ir.actuators)
    findings = []
    for a in drives:
        law = a.pid
        issues = []
        j = joints.get(a.joint)
        if handle.composition is not None or handle.overrides != AssetOverrides():
            issues.append('PID compositions and asset overrides are not represented on this route')
        if law.slewmax is not None:
            issues.append('DrivePID has no equivalent setpoint slew')
        if law.force_range and law.force_range[0] != -law.force_range[1]:
            issues.append('NewtonMaxEffortClampingAPI only has symmetric force limits')
        if j is not None and j.limits and (j.limits.effort is not None or j.limits.effort_range is not None):
            issues.append('a separate joint effort clamp changes actuator/plant integration semantics')
        if j is None or j.type not in SCALAR_JOINT_TYPES or not math.isfinite(a.gear) or not a.gear:
            issues.append('only a finite nonzero scalar joint transmission is represented')
        if any(joint.type not in SCALAR_JOINT_TYPES for joint in joints.values()):
            issues.append('Newton PID dispatch currently requires an all-scalar joint layout')
        if counts[a.joint] != 1:
            issues.append('the Newton target buffers cannot give multiple independent drives on one joint')
        if a.control_scale != 1. or a.effort_bias or a.tendon is not None:
            issues.append('the typed PID subset needs an unmodified position command and direct output')
        if issues:
            findings.append((a.name, '; '.join(issues)))
    if findings:
        items = tuple(ASSET_RULES.decide('asset.actuator.unsupported', f'actuator/{name}', subject=name,
                      detail=detail, consumer='isaaclab-newton:physics', role='physics') for name, detail in findings)
        raise UnsupportedError('isaaclab-newton: unsupported PID semantics: ' +
                               '; '.join(f'{name}: {detail}' for name, detail in findings), items=items)
    return drives


def plant_layer(handle):
    """Keep drive authority in the later native Newton prims, not USD DriveAPI."""
    from pxr import Usd, UsdGeom
    from unienv_sim.assets._resources import replace_ir
    from unienv_sim.assets.exporters.primitives import Output
    from unienv_sim.assets.exporters.usd import add_asset

    ir = replace_ir(handle.ir, actuators=tuple(a for a in handle.ir.actuators if a.kind != 'pid'))
    # Output bookkeeping requires a directory; this anonymous, physics-only
    # source uses the usual exporter resource resolution. The owning world
    # retains the stage while the referenced native layer is in use.
    tmp = TemporaryDirectory(prefix='unienv-newton-pid-')
    try:
        out = Output(ir, Path(tmp.name), 'physics', False, 'usd')
        stage = Usd.Stage.CreateInMemory()
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
        UsdGeom.SetStageMetersPerUnit(stage, 1.)
        stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, '/World').GetPrim())
        add_asset(stage, out, '/World/Asset')
    except BaseException:
        tmp.cleanup()
        raise
    return (stage.GetRootLayer().identifier, stage, ()), tmp


def author(stage, root, joint_prims, drives):
    from pxr import Sdf

    for i, a in enumerate(drives):
        law = a.pid
        prim = stage.DefinePrim(root.GetPath().AppendChild(f'UniEnvPID_{i}'), 'NewtonActuator')
        # Newton drive runs in generalized coordinates, where multiplying
        # both transmission length and output force by gear gives gear².
        g2 = a.gear**2
        props = dict(kp=law.kp*g2, ki=law.ki*g2, kd=law.kd*g2,
                     integralMax=(law.imax / law.ki / abs(a.gear) if law.ki and law.imax is not None else math.inf))
        schemas = ['NewtonPIDControlAPI']
        if law.force_range:
            props['maxEffort'] = law.force_range[1] * abs(a.gear)
            schemas.append('NewtonMaxEffortClampingAPI')
        prim.SetMetadata('apiSchemas', Sdf.TokenListOp.CreateExplicit(schemas))
        prim.CreateRelationship('newton:targets').SetTargets([joint_prims[a.joint].GetPath()])
        for field, value in props.items():
            prim.CreateAttribute('newton:' + field, Sdf.ValueTypeNames.Float).Set(float(value))
        prim.SetCustomDataByKey('unienvSimActuatorName', a.name)
