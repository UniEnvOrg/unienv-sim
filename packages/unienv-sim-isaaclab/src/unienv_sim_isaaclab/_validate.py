"""Isaac physics preflight; only supplied native USD needs a USD reader."""

import math

from unienv_sim.assets.ir import SCALAR_JOINT_TYPES
from unienv_sim.scene.dist import Choice, Dist, Fixed, Uniform

from ._drives import physical_speed_cap
from ._refusals import NEWTON_RESTITUTION, NEWTON_SPEED_CAP, refuse
from .spec import KIT, NEWTON


def _always_zero(value):
    if isinstance(value, Fixed):
        return _always_zero(value.value)
    if isinstance(value, Choice):
        return bool(len(value.options)) and all(_always_zero(option) for option in value.options)
    if isinstance(value, Uniform):
        return _always_zero(value.low) and _always_zero(value.high)
    return not isinstance(value, Dist) and bool(value == 0.)


def _validate_joints(assets, backend):
    for name, asset in assets.items():
        for joint in asset.ir.movable_joints:
            label = f"{name}/{joint.name}"
            speed = physical_speed_cap(joint)
            for field, value in (("damping", joint.damping), ("armature", joint.armature), ("friction", joint.friction), ("velocity_limit", speed)):
                if value is not None and (not math.isfinite(value) or value < 0.):
                    raise ValueError(f"{backend}: {label} {field} must be finite and nonnegative")
            if (joint.armature or joint.friction or joint.damping or speed is not None) and joint.type not in SCALAR_JOINT_TYPES:
                refuse(backend, "physics.isaac.joint_dynamics.unsupported", f"entity/{label}", f"{backend}: {label} joint dynamics mapping requires a scalar joint")
            if speed is not None and backend == "isaaclab-newton":
                refuse(backend, "physics.isaac.speed.unsupported", f"entity/{label}", f"{NEWTON_SPEED_CAP}: {label}; actuator target clamps are independent")


def _validate_tendons(assets, backend):
    caps = (NEWTON if backend == "isaaclab-newton" else KIT).physics.capabilities
    for name, asset in assets.items():
        joints = {j.name: j for j in asset.ir.movable_joints}
        for eq in asset.ir.couplings:
            label = f"{name}/{eq.follower}"
            if eq.leader is None or eq.multiplier == 0.:
                refuse(backend, "physics.isaac.coupling.unsupported", f"entity/{label}", f"{backend}: {label} constant joint coupling is not supported")
            if any(key not in joints or joints[key].type not in SCALAR_JOINT_TYPES for key in (eq.follower, eq.leader)):
                refuse(backend, "physics.isaac.coupling.unsupported", f"entity/{label}", f"{backend}: {label} affine mimic needs scalar joints")
            if (joints[eq.follower].type == "prismatic") != (joints[eq.leader].type == "prismatic"):
                refuse(backend, "physics.isaac.coupling.unsupported", f"entity/{label}", f"{backend}: {label} affine mimic needs axes with the same coordinate units")
        for t in asset.ir.tendons:
            label = f"{name}/{t.name}"
            if not t.joints or len(t.joints) != len({key for key, _ in t.joints}):
                raise ValueError(f"{backend}: {label} requires distinct tendon axes")
            if any(key not in joints or not math.isfinite(coef) for key, coef in t.joints):
                raise ValueError(f"{backend}: {label} requires movable tendon axes and finite coefficients")
            if any(joints[key].type not in SCALAR_JOINT_TYPES for key, _ in t.joints):
                refuse(backend, "physics.isaac.tendon.unsupported", f"entity/{label}", f"{backend}: {label} requires scalar tendon axes")
            if not all(math.isfinite(gain) and gain >= 0. for gain in (t.stiffness, t.damping)):
                raise ValueError(f"{backend}: {label} tendon gains must be finite and nonnegative")
            for interval in (t.range, t.spring_length):
                if interval is not None and (not all(math.isfinite(v) for v in interval) or interval[0] > interval[1]):
                    raise ValueError(f"{backend}: {label} requires finite ordered tendon limits and rest lengths")
            if t.range is not None and "limits" not in caps.fixed_tendon_features:
                refuse(backend, "physics.isaac.tendon.unsupported", f"entity/{label}", f"{backend}: {label} fixed tendon limits are not supported")
            if t.spring_length is not None and t.stiffness and t.spring_length[0] != t.spring_length[1]:
                if "rest_interval" not in caps.fixed_tendon_features:
                    refuse(backend, "physics.isaac.tendon.unsupported", f"entity/{label}", f"{backend}: {label} cannot express an interval of spring rest lengths")
            if backend == "isaaclab" and (t.stiffness or t.damping or t.range is not None):
                selected = [joints[key] for key, _ in t.joints]
                children = {j.child for j in selected}
                if sum(j.parent not in children for j in selected) != 1:
                    refuse(backend, "physics.isaac.tendon.unsupported", f"entity/{label}", f"{backend}: {label} fixed tendon axes must form one connected subtree")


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
                if joints[draw.target].type not in SCALAR_JOINT_TYPES:
                    refuse(backend, "physics.isaac.override_target.unsupported", f"entity/{name}/{draw.target}/{draw.scope}.{draw.field}", f"{backend}: sampled {draw.scope}.{draw.field} needs a scalar joint on {name}/{draw.target}")
            if draw.scope == "link" and draw.field in {"mass", "com", "inertia"}:
                if fixed.get(name) and len(ir.links) > 1 and not joints:
                    refuse(backend, "physics.isaac.override_target.unsupported", f"entity/{name}/{draw.target}/{draw.scope}.{draw.field}", f"{backend}: cannot sample link.{draw.field} on a welded assembly {name!r}")


def _validate_deformables(scene, assets, backend):
    from ._deformables import material_parameters, newton_contact_settings, refuse as refuse_deformable

    from unienv_sim.assets.runtime_overrides import bind_overrides

    if not scene.deformables:
        return
    if backend == "isaaclab-newton":
        newton_contact_settings(scene.deformables)
        names = [item.name for item in (*scene.robots, *scene.objects)]
        names.extend(f"{slot.name}/{obj.name}" for slot in scene.slots for obj in slot.choices)
        for name in names:
            handle = assets[name]
            ir = handle.ir
            if ir.couplings or ir.tendons or ir.loop_closures:
                refuse_deformable(backend, scene.deformables[0], "rigid_coupling",
                                  f"requires VBD-compatible joints: {name!r} asks for a mimic, tendon or loop")
            if (any(j.armature or j.friction for j in ir.movable_joints)
                    or any(d.field in {"armature", "friction", "damping"} and d.scope == "joint"
                           for d in bind_overrides(ir, handle.overrides, name))):
                refuse_deformable(backend, scene.deformables[0], "rigid_coupling",
                                  f"VBD cannot preserve joint armature, friction or sampled damping on {name!r}")
    robots = {r.name for r in scene.robots}
    rigid = {item.name: item for item in (*scene.objects, *scene.robots)}

    def sampled(value):
        return isinstance(value, Dist) and not isinstance(value, Fixed)

    for spec in scene.deformables:
        material_parameters(backend, spec)
        for attachment in spec.attachments:
            target = rigid[attachment.entity]
            pose = target.base_pose if attachment.entity in robots else target.pose
            handle = assets[attachment.entity]
            if (sampled(pose) or sampled(spec.pose) or getattr(target, "initial_joint_positions", {})
                    or any(d.field == "default_position" for d in bind_overrides(handle.ir, handle.overrides, attachment.entity))
                    or any(j.default_position for j in handle.ir.movable_joints)):
                refuse_deformable(backend, spec, "attachment",
                                  "needs a fixed bind pose and zero authored initial joint positions")
            if not handle.ir.movable_joints and attachment.link != handle.ir.root:
                refuse_deformable(backend, spec, "attachment", "cannot attach to a welded-away non-root rigid link")


def kit_scene(scene, assets):
    _validate_deformables(scene, assets, "isaaclab")
    _validate_joints(assets, "isaaclab")
    _validate_tendons(assets, "isaaclab")
    _validate_draw_targets(scene, assets, "isaaclab")


def newton_scene(scene, assets):
    _validate_deformables(scene, assets, "isaaclab-newton")
    _validate_joints(assets, "isaaclab-newton")
    _validate_tendons(assets, "isaaclab-newton")
    _validate_draw_targets(scene, assets, "isaaclab-newton")
    specs = {obj.name: obj for obj in scene.objects}
    specs.update({f"{slot.name}/{obj.name}": obj for slot in scene.slots for obj in slot.choices})
    for name, obj in specs.items():
        if obj.restitution is not None and not _always_zero(obj.restitution):
            refuse("isaaclab-newton", "physics.isaac.restitution.unsupported", f"entity/{name}", f"{NEWTON_RESTITUTION}: {name!r}, ObjectSpec.restitution")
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
                    refuse("isaaclab-newton", "physics.isaac.restitution.unsupported", f"entity/{subject}", f"{NEWTON_RESTITUTION}: {subject}")
