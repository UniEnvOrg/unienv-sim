"""Isaac physics preflight. This module does not import Isaac Lab, Kit or USD."""
import math

from unienv_sim.scene.alternatives import SelectionError
from unienv_sim.scene.dist import Choice, Dist, Fixed, Uniform

from ._parity import PHYSICS_RULES


NEWTON_RESTITUTION = "isaaclab-newton: the MuJoCo Warp solver does not consume rigid restitution"


def _refuse(backend, rule, subject, message):
    item = PHYSICS_RULES.decide(f"physics.isaac.{rule}.unsupported", subject, detail=message,
                                consumer=f"{backend}:physics", role="physics")
    raise SelectionError(message, items=(item,))


def _always_zero(value):
    if isinstance(value, Fixed):
        return _always_zero(value.value)
    if isinstance(value, Choice):
        return bool(len(value.options)) and all(_always_zero(option) for option in value.options)
    if isinstance(value, Uniform):
        return _always_zero(value.low) and _always_zero(value.high)
    return not isinstance(value, Dist) and bool(value == 0.)


SCALAR_DOF = frozenset({"revolute", "continuous", "prismatic"})
NEWTON_SPEED_CAP = "isaaclab-newton: MuJoCo Warp does not enforce a physical joint.velocity_limit"


def physical_speed_cap(joint):
    value = joint.limits.velocity if joint.limits is not None else None
    return value if value is not None and value != math.inf else None


def _validate_joints(assets, backend):
    for name, asset in assets.items():
        for joint in asset.ir.movable_joints:
            label = f"{name}/{joint.name}"
            speed = physical_speed_cap(joint)
            for field, value in (("damping", joint.damping), ("armature", joint.armature), ("friction", joint.friction), ("velocity_limit", speed)):
                if value is not None and (not math.isfinite(value) or value < 0.):
                    _refuse(backend, "joint_dynamics", f"entity/{label}", f"{backend}: {label} {field} must be finite and nonnegative")
            if (joint.armature or joint.friction or joint.damping or speed is not None) and joint.type not in SCALAR_DOF:
                _refuse(backend, "joint_dynamics", f"entity/{label}", f"{backend}: {label} joint dynamics mapping requires a scalar joint")
            if speed is not None and backend == "isaaclab-newton":
                _refuse(backend, "speed", f"entity/{label}", f"{NEWTON_SPEED_CAP}: {label}; actuator target clamps are independent")


def _validate_tendons(assets, backend):
    from .spec import KIT, NEWTON

    caps = (NEWTON if backend == "isaaclab-newton" else KIT).physics.capabilities
    for name, asset in assets.items():
        joints = {j.name: j for j in asset.ir.movable_joints}
        for eq in asset.ir.couplings:
            label = f"{name}/{eq.follower}"
            if eq.leader is None or eq.multiplier == 0.:
                _refuse(backend, "coupling", f"entity/{label}", f"{backend}: {label} constant joint coupling is not supported")
            if any(key not in joints or joints[key].type not in SCALAR_DOF for key in (eq.follower, eq.leader)):
                _refuse(backend, "coupling", f"entity/{label}", f"{backend}: {label} affine mimic needs scalar joints")
            if (joints[eq.follower].type == "prismatic") != (joints[eq.leader].type == "prismatic"):
                _refuse(backend, "coupling", f"entity/{label}", f"{backend}: {label} affine mimic needs axes with the same coordinate units")
        for t in asset.ir.tendons:
            label = f"{name}/{t.name}"
            if not t.joints or len(t.joints) != len({key for key, _ in t.joints}):
                _refuse(backend, "tendon", f"entity/{label}", f"{backend}: {label} requires distinct scalar tendon axes")
            if any(key not in joints or joints[key].type not in SCALAR_DOF or not math.isfinite(coef)
                   for key, coef in t.joints):
                _refuse(backend, "tendon", f"entity/{label}", f"{backend}: {label} requires finite scalar tendon axes")
            if not all(math.isfinite(gain) and gain >= 0. for gain in (t.stiffness, t.damping)):
                _refuse(backend, "tendon", f"entity/{label}", f"{backend}: {label} tendon gains must be finite and nonnegative")
            for interval in (t.range, t.spring_length):
                if interval is not None and (not all(math.isfinite(v) for v in interval) or interval[0] > interval[1]):
                    _refuse(backend, "tendon", f"entity/{label}", f"{backend}: {label} requires finite ordered tendon limits and rest lengths")
            if t.range is not None and "limits" not in caps.fixed_tendon_features:
                _refuse(backend, "tendon", f"entity/{label}", f"{backend}: {label} fixed tendon limits are not supported")
            if t.spring_length is not None and t.stiffness and t.spring_length[0] != t.spring_length[1]:
                if "rest_interval" not in caps.fixed_tendon_features:
                    _refuse(backend, "tendon", f"entity/{label}", f"{backend}: {label} cannot express an interval of spring rest lengths")
            if backend == "isaaclab" and (t.stiffness or t.damping or t.range is not None):
                selected = [joints[key] for key, _ in t.joints]
                children = {j.child for j in selected}
                if sum(j.parent not in children for j in selected) != 1:
                    _refuse(backend, "tendon", f"entity/{label}", f"{backend}: {label} fixed tendon axes must form one connected subtree")


def _validate_draw_targets(scene, assets, backend):
    from unienv_sim.assets.runtime_overrides import bind_overrides

    fixed = {obj.name: obj.fixed for obj in scene.objects}
    fixed.update({f"{slot.name}/{obj.name}": obj.fixed for slot in scene.slots for obj in slot.choices})
    for name, asset in assets.items():
        ir = asset.ir
        joints = {j.name: j for j in ir.movable_joints}
        for draw in bind_overrides(ir, asset.overrides, name):
            if ((draw.scope == "joint" and draw.field in {"armature", "friction", "damping"})
                    or (draw.scope == "actuator" and draw.field in {"kp", "kd", "effort_limit", "ctrl_range"})):
                if joints[draw.target].type not in SCALAR_DOF:
                    _refuse(backend, "override_target", f"entity/{name}/{draw.target}/{draw.scope}.{draw.field}", f"{backend}: sampled {draw.scope}.{draw.field} needs a scalar joint on {name}/{draw.target}")
            if draw.scope == "link" and draw.field in {"mass", "com", "inertia"}:
                if fixed.get(name) and len(ir.links) > 1 and not joints:
                    _refuse(backend, "override_target", f"entity/{name}/{draw.target}/{draw.scope}.{draw.field}", f"{backend}: cannot sample link.{draw.field} on a welded assembly {name!r}")


def kit_scene(scene, assets):
    _validate_joints(assets, "isaaclab")
    _validate_tendons(assets, "isaaclab")
    _validate_draw_targets(scene, assets, "isaaclab")


def newton_scene(scene, assets):
    _validate_joints(assets, "isaaclab-newton")
    _validate_tendons(assets, "isaaclab-newton")
    _validate_draw_targets(scene, assets, "isaaclab-newton")
    specs = {obj.name: obj for obj in scene.objects}
    specs.update({f"{slot.name}/{obj.name}": obj for slot in scene.slots for obj in slot.choices})
    for name, obj in specs.items():
        if obj.restitution is not None and not _always_zero(obj.restitution):
            _refuse("isaaclab-newton", "restitution", f"entity/{name}", f"{NEWTON_RESTITUTION}: {name!r}, ObjectSpec.restitution")
    for name, asset in assets.items():
        source = asset.source_path
        if source is not None and source.suffix.lower() in {".usd", ".usda", ".usdc", ".usdz"}:
            # Inspect supplied native physics opinions before constructing the
            # kit-less context. Do not import the plugin runtime on a host.
            try:
                from pxr import Usd
            except ImportError:
                pass  # The runtime also checks the actual selected file.
            else:
                from ._usd import validate_newton_usd

                native = Usd.Stage.Open(str(source))
                if native and native.GetDefaultPrim():
                    validate_newton_usd(source, native)
        for link in asset.ir.links:
            for geom in link.collisions:
                if geom.contact.restitution not in (None, 0.):
                    subject = f"{name}/{link.name}/{geom.name}"
                    _refuse("isaaclab-newton", "restitution", f"entity/{subject}", f"{NEWTON_RESTITUTION}: {subject}")
