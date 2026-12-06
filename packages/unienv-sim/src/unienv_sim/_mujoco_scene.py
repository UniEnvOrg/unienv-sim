"""MJCF composition and compiled entity address maps."""

from dataclasses import dataclass, field

import mujoco as mj
import numpy as np

from unienv_sim.state.kinematics import compose_pose, relative_pose
from unienv_sim.state.layout import joint_slices, slot_asset_key, slot_entity
from unienv_sim.world import EntityIndex


def native_id(model, kind, name):
    code = getattr(mj.mjtObj, f"mjOBJ_{kind.upper()}")
    idx = mj.mj_name2id(model, code, name)
    if idx < 0:
        raise ValueError(f"mujoco: missing canonical {kind} {name!r} in composed MJCF")
    return idx


def _name_unnamed(elements, kind):
    # Match the MJCF importer's fallback names, in authored traversal order.
    names = {item.name for item in elements if item.name}
    for i, item in enumerate(elements):
        if not item.name:
            stem = name = f"__mj_{kind}_{i}"
            suffix = 2
            while name in names:
                name = f"{stem}_{suffix}"
                suffix += 1
            item.name = name
            names.add(name)


def native_spec(path):
    spec = mj.MjSpec.from_file(str(path))
    # Keep canonical bodies and align free-joint coordinates to authored link frames.
    spec.compiler.fusestatic = False
    spec.compiler.alignfree = False
    for kind, elements in (("body", spec.bodies), ("joint", spec.joints), ("actuator", spec.actuators)):
        _name_unnamed(elements, kind)
    return spec


@dataclass
class Part:
    key: str
    entity: str
    ir: object
    prefix: str
    wrapper: str
    slot: str = ""
    choice: int = 0
    fixed: bool = False
    has_separate_visuals: bool = False
    present: bool = True
    root: int = -1
    qroot: int = -1
    vroot: int = -1
    mocap: int = -1
    index: EntityIndex = None
    q: np.ndarray = field(default_factory=lambda: np.empty(0, np.intp))
    v: np.ndarray = field(default_factory=lambda: np.empty(0, np.intp))
    gids: np.ndarray = None
    root_name: str = ""
    control: tuple = ()
    parked: np.ndarray = None
    floating: dict = field(default_factory=dict)
    body_map: dict = field(default_factory=dict)
    joint_map: dict = field(default_factory=dict)
    values: dict = field(default_factory=dict)

    def body_id(self, model, link):
        return native_id(model, "body", self.wrapper if link == self.root_name else self.prefix + self.body_map.get(link, link))

    def bind(self, model):
        self.root = native_id(model, "body", self.wrapper)
        self.mocap = model.body_mocapid[self.root]
        if not self.fixed:
            j = native_id(model, "joint", self.wrapper + ":free")
            self.qroot, self.vroot = model.jnt_qposadr[j], model.jnt_dofadr[j]
        joints = tuple(j.name for j in self.ir.movable_joints)
        links = tuple(link.name for link in self.ir.links)
        jids = tuple(native_id(model, "joint", self.prefix + self.joint_map.get(j, j)) for j in joints)
        bids = []
        for link in links:
            try:
                bids.append(self.body_id(model, link))
            except ValueError:
                if not link.startswith("__mj_intermediate_"):
                    raise
                bids.append(-1)  # virtual frame in a supplied multi-joint body
        bids = tuple(bids)
        self.index = EntityIndex(joints, links, jids, bids)
        q, v = [], []
        types = {j.name: j.type for j in self.ir.movable_joints}
        for (name, (_, nq, _, nv)), jid in zip(joint_slices(self.ir).items(), jids):
            native_width = {int(mj.mjtJoint.mjJNT_FREE): (7, 6), int(mj.mjtJoint.mjJNT_BALL): (4, 3)}.get(
                model.jnt_type[jid], (1, 1))
            if name in self.floating:
                # The one canonical index names the ball; three slide coordinates
                # precede its quaternion and child-frame angular velocity.
                sliders = [native_id(model, "joint", self.prefix + n) for n in self.floating[name]]
                q.extend(model.jnt_qposadr[j] for j in sliders)
                v.extend(model.jnt_dofadr[j] for j in sliders)
                nq, nv = 4, 3
            if types[name] == "planar":
                label = self.prefix + self.joint_map.get(name, name)
                sliders = [native_id(model, "joint", label + suffix) for suffix in ("__u", "__v")]
                if (any(model.jnt_type[j] != int(mj.mjtJoint.mjJNT_SLIDE) for j in sliders)
                        or model.jnt_type[jid] != int(mj.mjtJoint.mjJNT_HINGE)):
                    raise ValueError(f"mujoco: invalid planar transmission {self.key}/{name}")
                q.extend(model.jnt_qposadr[j] for j in sliders)
                v.extend(model.jnt_dofadr[j] for j in sliders)
                nq, nv = 1, 1
            if native_width != (nq, nv):
                raise ValueError(f"mujoco: joint widths disagree with IR for {self.key}/{name}")
            q.extend(range(model.jnt_qposadr[jid], model.jnt_qposadr[jid] + nq))
            v.extend(range(model.jnt_dofadr[jid], model.jnt_dofadr[jid] + nv))
        self.q, self.v = np.array(q, np.intp), np.array(v, np.intp)
        self.gids = np.flatnonzero(np.isin(model.geom_bodyid, bids))
        self.control = tuple(self._control(model, a) for a in self.ir.actuators)

    def _control(self, m, actuator):
        name = actuator.name
        aid = native_id(m, "actuator", self.prefix + name)
        jid = self.index.native_joint_ids[self.index.joint_names.index(actuator.joint)]
        if (m.actuator_trntype[aid] not in (int(mj.mjtTrn.mjTRN_JOINT), int(mj.mjtTrn.mjTRN_JOINTINPARENT))
                or m.actuator_trnid[aid, 0] != jid
                or m.jnt_type[jid] not in (int(mj.mjtJoint.mjJNT_HINGE), int(mj.mjtJoint.mjJNT_SLIDE))
                or m.actuator_gaintype[aid] != int(mj.mjtGain.mjGAIN_FIXED)
                or m.actuator_dyntype[aid] != int(mj.mjtDyn.mjDYN_NONE)
                or m.actuator_biastype[aid] not in (int(mj.mjtBias.mjBIAS_NONE), int(mj.mjtBias.mjBIAS_AFFINE))):
            raise ValueError(f"mujoco: unsupported transmission for {self.key}/{name}; expected stateless scalar joint drive")
        gear, gain = m.actuator_gear[aid, 0], m.actuator_gainprm[aid, 0]
        _, kp, kd = (-m.actuator_biasprm[aid, :3] if m.actuator_biastype[aid] == int(mj.mjtBias.mjBIAS_AFFINE)
                     else (0., 0., 0.))
        if gear == 0 or gain == 0:
            raise ValueError(f"mujoco: zero control gain/gear for {self.key}/{name}")
        if actuator.kind == "effort":
            # Effort commands are generalized effort; authored bias remains an additive drive term.
            scale = 1 / (gear * gain)
        else:
            # tau = gear * (gain * ctrl - kp * gear * q - kd * gear * qdot + bias).
            scale = gear * (kp if actuator.kind == "position" else kd) / gain
        if scale == 0:
            raise ValueError(f"mujoco: actuator kind differs from the MJCF drive for {self.key}/{name}")
        return aid, scale


def attach_physics(parent, path, part, pose, handle):
    child = native_spec(path)
    if child.flexes or child.skins:
        raise ValueError(f"mujoco: flex/skin in {part.key!r} is not supported by this backend")
    part.body_map = {canonical: source for source, canonical in handle.body_map.items()
                     if child.body(source) is not None and child.body(canonical) is None}
    part.joint_map = {canonical: source for source, canonical in handle.joint_map.items()
                      if child.joint(source) is not None and child.joint(canonical) is None}
    native_root = part.body_map.get(part.ir.root, part.ir.root)
    root = child.body(native_root)
    part.root_name = part.ir.root if native_root == child.worldbody.name else ""
    for key in list(child.keys):
        child.delete(key)  # canonical initial state, not asset-global keyframes
    movable = {part.joint_map.get(j.name, j.name): j for j in part.ir.movable_joints}
    for j in list(child.joints):
        if j.type == int(mj.mjtJoint.mjJNT_FREE):
            canonical = movable.get(j.name)
            if root is not None and j.parent == root and canonical is None:
                child.delete(j)  # native free base is represented by the scene wrapper
            elif canonical is not None and canonical.type == "floating":
                body, name = j.parent, j.name
                # Re-express a native top-level free joint as relative translation
                # and a ball so MjSpec can attach it under the entity placement.
                labels = tuple(f"{name}__local_{i}" for i in range(3))
                if any(child.joint(label) is not None for label in labels):
                    raise ValueError(f"mujoco: reserved floating-joint name collision on {part.key}/{name}")
                child.delete(j)
                for label, axis in zip(labels, np.eye(3)):
                    body.add_joint(name=label, type=mj.mjtJoint.mjJNT_SLIDE, axis=axis,
                                   damping=canonical.damping, armature=canonical.armature,
                                   frictionloss=canonical.friction)
                body.add_joint(name=name, type=mj.mjtJoint.mjJNT_BALL, damping=canonical.damping,
                               armature=canonical.armature, frictionloss=canonical.friction)
                part.floating[canonical.name] = labels
            else:
                raise ValueError(f"mujoco: unmapped free joint {j.name!r} in {part.key!r}")
    # MuJoCo's XML writer may omit the tiny inertial authored by the exporter
    # for an intermediate link; restore it when the link is a real native body.
    for link in part.ir.links:
        body = child.body(part.body_map.get(link.name, link.name))
        if (link.name.startswith("__mj_intermediate_") and link.inertial is None
                and body is not None and body.joints and not body.geoms and not body.explicitinertial):
            body.mass, body.inertia, body.ipos = 1e-8, (1e-10,) * 3, (0.,) * 3
            body.explicitinertial = True
    wrapper = parent.worldbody.add_body(name=part.wrapper, mocap=part.fixed, pos=pose[:3], quat=pose[3:])
    if not part.fixed:
        wrapper.add_freejoint(name=part.wrapper + ":free", align=False)
    frame = wrapper.add_frame()
    if root is not None and not part.root_name:
        if root.parent != child.worldbody or root.frame is not None or root.joints:
            raise ValueError(f"mujoco: canonical root of {part.key!r} must be a top-level fixed body or world")
        quat = np.asarray(root.quat if root.alt.type == mj.mjtOrientation.mjORIENTATION_QUAT else
                          child.resolve_orientation(root.compiler.degree, root.compiler.eulerseq, root.alt))
        offset = relative_pose(np.r_[root.pos, quat], np.array([0., 0, 0, 1, 0, 0, 0]))
        frame.pos, frame.quat = offset[:3], offset[3:]
    # World-level excludes/actuators/assets must come with the tree, not just its bodies.
    first_exclude, first_eq = len(parent.excludes), len(parent.equalities)
    parent.attach(child, prefix=part.prefix, frame=frame)
    if part.root_name:
        for exclude in parent.excludes[first_exclude:]:
            for field in ("bodyname1", "bodyname2"):
                if getattr(exclude, field) == "world":
                    setattr(exclude, field, part.wrapper)
        for eq in parent.equalities[first_eq:]:
            if eq.objtype == mj.mjtObj.mjOBJ_BODY:
                if eq.name1 == "world":
                    eq.name1 = part.wrapper
                if eq.name2 in ("world", ""):
                    eq.name2 = part.wrapper


@dataclass
class Visual:
    part: object
    prefix: str
    root_name: str
    # (geom ids, canonical body ids), bound after compile
    ids: tuple = ()
    body_map: dict = None


def attach_visual(parent, path, part, handle):
    spec = native_spec(path)
    if spec.flexes or spec.skins:
        raise ValueError(f"mujoco.gl: flex/skin visuals are unsupported for {part.key!r}")
    prefix = part.prefix + "vis:"
    for attr in ("keys", "sensors", "actuators", "equalities", "tendons", "excludes", "pairs", "joints", "cameras", "lights", "sites"):
        for element in list(getattr(spec, attr)):
            spec.delete(element)
    for body in spec.bodies:
        body.mocap = False
    for geom in spec.geoms:
        geom.contype = geom.conaffinity = 0
    wrapper = parent.worldbody.add_body(name=prefix + "root")
    parent.attach(spec, prefix=prefix, frame=wrapper.add_frame())
    body_map = {canonical: source for source, canonical in handle.body_map.items()
                if spec.body(source) is not None and spec.body(canonical) is None}
    return Visual(part, prefix, spec.worldbody.name, body_map=body_map)


def validate_scale(key, values):
    if "scale" in values and not np.all(np.asarray(values["scale"].tolist()) == 1):
        raise ValueError(f"mujoco: non-unit scale is unsupported for {key!r}")


def attach_entities(spec, scene, sample, physics_assets, visual_assets, roles, *,
                    render_only, split_slots, slot_modes):
    """Compose native role assets, leaving MjSpec editable for reload_stage2."""
    parts, ordinary, slots, split_owner, visuals = {}, {}, {}, {}, []

    def add(key, entity, fixed, values, pose, slot="", choice=0, present=True):
        prefix = f"__entity{len(parts)}:"
        handle = physics_assets[key]
        part = Part(key, entity, handle.ir, prefix, prefix + "root", slot, choice, fixed, present=present)
        parts[key] = part
        if not present:
            return part
        if not render_only:
            validate_scale(key, values)
            path = handle.file("mjcf")
            attach_physics(spec, path, part, pose, handle)
        if "render" in roles:
            visual = visual_assets[key].file("mjcf")
            if render_only or visual != path:
                visuals.append(attach_visual(spec, visual, part, visual_assets[key]))
                part.has_separate_visuals = True
        return part

    for entity in (*scene.robots, *scene.objects):
        values = sample.values[entity.name]
        ordinary[entity.name] = add(entity.name, entity.name,
            entity.fixed_base if hasattr(entity, "fixed_base") else entity.fixed, values,
            values["base_pose" if "base_pose" in values else "pose"][0])
    for slot in scene.slots:
        if not render_only and slot_modes[slot.name] == "native":
            raise ValueError(f"mujoco: native slots are unsupported ({slot.name!r})")
        slots[slot.name] = []
        values = sample.values[slot.name]
        for i, obj in enumerate(slot.choices):
            entity = slot_entity(slot.name, obj.name) if slot.name in split_slots else slot.name
            if entity != slot.name:
                split_owner[entity] = slot.name, i
            local = values["choices"][obj.name]
            slots[slot.name].append(add(slot_asset_key(slot.name, obj.name), entity, obj.fixed,
                local, compose_pose(values["pose"][0], local["pose"][0]), slot.name, i,
                present=render_only or slot.mode != "reload" or i == values["choice"][0]))
    return parts, ordinary, slots, split_owner, visuals
