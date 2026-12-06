"""MJCF composition and compiled entity address maps."""

import os
from dataclasses import dataclass, field

os.environ.setdefault("MUJOCO_GL", "egl")  # before importing the renderer
import mujoco as mj
import numpy as np

from unienv_sim.state.kinematics import relative_pose
from unienv_sim.state.layout import joint_slices
from unienv_sim.world import EntityIndex


def native_id(model, kind, name):
    code = getattr(mj.mjtObj, f"mjOBJ_{kind.upper()}")
    idx = mj.mj_name2id(model, code, name)
    if idx < 0:
        raise ValueError(f"mujoco: missing canonical {kind} {name!r} in composed MJCF")
    return idx


def native_spec(path):
    spec = mj.MjSpec.from_file(str(path))
    # Keep canonical bodies and align free-joint coordinates to authored link frames.
    spec.compiler.fusestatic = False
    spec.compiler.alignfree = False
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
    values: dict = field(default_factory=dict)

    def body_id(self, model, link):
        return native_id(model, "body", self.wrapper if link == self.root_name else self.prefix + link)

    def bind(self, model):
        self.root = native_id(model, "body", self.wrapper)
        self.mocap = model.body_mocapid[self.root]
        if not self.fixed:
            j = native_id(model, "joint", self.wrapper + ":free")
            self.qroot, self.vroot = model.jnt_qposadr[j], model.jnt_dofadr[j]
        joints = tuple(j.name for j in self.ir.movable_joints)
        links = tuple(link.name for link in self.ir.links)
        jids = tuple(native_id(model, "joint", self.prefix + j) for j in joints)
        bids = tuple(self.body_id(model, link) for link in links)
        self.index = EntityIndex(joints, links, jids, bids)
        q, v = [], []
        for (name, (_, nq, _, nv)), jid in zip(joint_slices(self.ir).items(), jids):
            native_width = {int(mj.mjtJoint.mjJNT_FREE): (7, 6), int(mj.mjtJoint.mjJNT_BALL): (4, 3)}.get(
                model.jnt_type[jid], (1, 1))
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


def attach_physics(parent, path, part, pose):
    child = native_spec(path)
    if child.flexes or child.skins:
        raise ValueError(f"mujoco: flex/skin in {part.key!r} is not supported by this backend")
    root = child.body(part.ir.root)
    part.root_name = part.ir.root if part.ir.root == child.worldbody.name else ""
    for j in list(child.joints):
        if j.type == int(mj.mjtJoint.mjJNT_FREE):
            if root is not None and j.parent == root and j.name not in joint_slices(part.ir):
                child.delete(j)  # native free base is represented by the scene wrapper
            else:
                raise ValueError(f"mujoco: internal free joint {j.name!r} in {part.key!r} cannot be nested in MJCF")
    wrapper = parent.worldbody.add_body(name=part.wrapper, mocap=part.fixed, pos=pose[:3], quat=pose[3:])
    if not part.fixed:
        wrapper.add_freejoint(name=part.wrapper + ":free", align=False)
    frame = wrapper.add_frame()
    if root is not None and not part.root_name:
        if root.parent != child.worldbody or root.frame is not None or root.joints:
            raise ValueError(f"mujoco: canonical root of {part.key!r} must be a top-level fixed body or world")
        quat = np.asarray(root.quat)
        offset = relative_pose(np.r_[root.pos, quat], np.array([0., 0, 0, 1, 0, 0, 0]))
        frame.pos, frame.quat = offset[:3], offset[3:]
    # World-level excludes/actuators/assets must come with the tree, not just its bodies.
    parent.attach(child, prefix=part.prefix, frame=frame)
