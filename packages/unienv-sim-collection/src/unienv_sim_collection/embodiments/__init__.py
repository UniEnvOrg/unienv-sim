"""Build-time robot composition and portable action/observation nodes."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal, Mapping, TYPE_CHECKING

from unienv_sim import Asset, Pose, RobotSpec
from unienv_sim.assets import Frame
from unienv_sim.assets.composition import Composition, Mount, PartInterface
from unienv_sim.controllers import EEFPoseController
from unienv_sim.controllers.ik_model import link_paths
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode, LinkPoseNode
from unienv_sim.plugins import resolve_component
from unienv_sim.scene import Value

if TYPE_CHECKING:
    from unienv_sim.world.sim_world import SimWorld
    from ..scenes import Footprint

from ._gripper import GripperActionNode
from ._profiles import ARMS, EEFS, ArmControl, EefControl, GripperProfile, HandProfile

__all__ = ["ARMS", "EEFS", "ArmControl", "EefControl", "Embodiment", "EmbodimentHandle",
           "GripperActionNode", "GripperProfile", "HandProfile", "assemble", "fr3"]


def _load(ref):
    if isinstance(ref, Asset):
        return ref
    if isinstance(ref, Path) or "://" in ref or Path(ref).exists():
        return Asset.load(ref)
    # Short library selectors are not URIs; resolve them at build time.
    from unienv_sim_assets import load

    return load(ref)


def _parts(asset, rename):
    """Walk leaf parts with their final names, even inside nested assemblies."""
    if asset.composition is None:
        yield asset, rename
        return
    inverse = {source: name for name, source in asset.composition_names.items()}
    for part, child in asset.composition.parts.items():
        yield from _parts(child, lambda name: rename(inverse[part, name]))


def _identity(asset):
    package = (asset.manifest.package or {}) if asset.manifest else {}
    return package.get("id", asset.name).rsplit("/", 1)[-1]


def _side(frame):
    return frame.partition("_")[2] or "arm"


@dataclass(frozen=True)
class Embodiment:
    name: str
    asset: Asset
    arms: Mapping[str, ArmControl]
    eefs: Mapping[str, EefControl]
    frames: Mapping[str, str]
    flanges: Mapping[str, str] = field(default_factory=dict)

    @classmethod
    def from_assembled(cls, ref: str | Path | Asset, *, name="robot", render="default") -> "Embodiment":
        """Bind authored control profiles to the final joint, pad and frame names."""
        if render != "default":
            raise ValueError(f"Unsupported embodiment render variant {render!r}")
        asset = _load(ref)
        if asset.composition is None:
            raise ValueError(f"Embodiment {asset.name!r} needs a composition with part interfaces")
        ir = asset.ir
        canonical_frames = {f.name: f for f in ir.frames}
        arm_parts, mounts, eef_parts, flanges = [], [], [], {}
        for part, rename in _parts(asset, lambda name: name):
            interface = part.interface
            identity = _identity(part)
            if interface.role == "arm":
                if identity not in ARMS:
                    raise ValueError(f"No arm control profile for {identity!r}")
                arm = ARMS[identity]
                arm_parts.append(replace(arm, joints=tuple(map(rename, arm.joints))))
                for local in interface.frames:
                    if local == "flange" or local.startswith("flange_"):
                        flanges[rename(local)] = local
            elif interface.role == "mount":
                # A servo-actuated mount can be the TCP's motion chain without an arm.
                drives = {a.joint for a in part.ir.actuators if a.kind == "position"}
                mounts.extend(rename(j.name) for j in part.ir.movable_joints if j.name in drives)
            elif interface.role == "eef":
                if identity not in EEFS:
                    raise ValueError(f"No EEF control profile for {identity!r}")
                eef = EEFS[identity]
                gripper, hand = eef.gripper, eef.hand
                if gripper:
                    gripper = replace(gripper, joints=tuple(map(rename, gripper.joints)), pads=tuple(map(rename, gripper.pads)))
                if hand:
                    hand = replace(hand, joints=tuple(map(rename, hand.joints)), pads={k: rename(v) for k, v in hand.pads.items()})
                eef_parts.append((rename("tcp"), EefControl(gripper, hand)))

        arms, eefs, frames, flange_frames = {}, {}, {}, {}
        # Use exported aliases when present, otherwise follow the grafted link path.
        parents = {j.child: j.parent for j in ir.joints}
        for tcp, eef in eef_parts or [(f, None) for f in flanges]:
            chain = [canonical_frames[tcp].link]
            while chain[-1] in parents:
                chain.append(parents[chain[-1]])
            candidates = [f for f in flanges if canonical_frames[f].link in chain]
            flange = min(candidates, key=lambda f: chain.index(canonical_frames[f].link), default=None)
            aliases = [f for f in ir.frames if (f.name == "tcp" or f.name.endswith("_tcp")) and f.link == canonical_frames[tcp].link
                       and f.origin == canonical_frames[tcp].origin and f.name != tcp]
            if len(aliases) > 1:
                raise ValueError(f"Multiple exported TCP aliases for {tcp!r}")
            alias = aliases[0].name if aliases else None
            side = ("arm" if alias == "tcp" else alias.removesuffix("_tcp")) if alias else (
                _side(flanges[flange]) if flange else "arm")
            if side in frames:
                raise ValueError(f"Ambiguous embodiment side {side!r}; export distinct <side>_tcp frames")
            frames[side] = alias or tcp
            if flange:
                flange_frames[side] = flange
            if eef:
                eefs[side] = eef
            ancestors, _, _ = link_paths(ir, (tcp,))
            selected = [arm for arm in arm_parts if set(arm.joints) <= ancestors]
            if selected:
                if len(selected) != 1:
                    raise ValueError(f"Multiple arm profiles upstream of {tcp!r}")
                arms[side] = selected[0]
            elif joints := tuple(j for j in mounts if j in ancestors):
                arms[side] = ArmControl(joints)
        return cls(name, asset, arms, eefs, frames, flange_frames)

    def robot_spec(self, *, base_pose: Value[Pose] = Pose(), keyframe="home", resample_on="reset") -> RobotSpec:
        """Use the assembled keyframe in canonical joint coordinates."""
        if keyframe is None:
            positions = {}
        else:
            try:
                positions = dict(self.asset.ir.keyframes[keyframe])
            except KeyError:
                raise ValueError(f"No keyframe {keyframe!r} for {self.asset.name!r}") from None
        return RobotSpec(self.name, self.asset, base_pose=base_pose, initial_joint_positions=positions,
                         resample_on=resample_on)

    def attach(self, world, *, base_pose=Pose(), keyframe="home", owner=None) -> "EmbodimentHandle":
        """Contribute the robot before the scene freezes; does not load the simulator."""
        world.scene.add_robot(self.robot_spec(base_pose=base_pose, keyframe=keyframe),
                              owner="base" if owner is None else owner)
        return EmbodimentHandle(self.name, self, world, base_pose)


@dataclass(frozen=True)
class EmbodimentHandle:
    entity: str
    embodiment: Embodiment
    _world: SimWorld
    _base_pose: Value[Pose] = Pose()

    def footprint(self) -> Footprint:
        """World-XY bounds of the fixed base collision geometry (not the moving arm)."""
        from ._footprint import footprint

        return footprint(self.embodiment.asset.ir, self._base_pose)

    def nodes(self, *, action: Literal["eef_abs", "eef_delta", "joint"] = "eef_abs", frame="base",
              rotation="quat_wxyz", solver=None, rate_cap=False, observe=("joints", "tcp", "pads")):
        """Build named controls and observations; multi-arm keys carry a side prefix."""
        if action not in {"eef_abs", "eef_delta", "joint"} or set(observe) - {"joints", "tcp", "pads"}:
            raise ValueError("Unknown embodiment action or observation kind")
        emb, world, entity = self.embodiment, self._world, self.entity
        if action != "joint" and len(emb.arms) > 1 and solver is not None and not isinstance(solver, str):
            raise ValueError("A multi-arm embodiment needs a solver name, not one shared solver instance")
        nodes = []
        for side, tcp in emb.frames.items():
            prefix = f"{entity}_" + (f"{side}_" if side != "arm" else "")
            arm, eef = emb.arms.get(side), emb.eefs.get(side, EefControl())
            joints, pads = (), ()
            if arm:
                joints = arm.joints
                rate = arm.reference_speed if rate_cap else None
                if action == "joint":
                    nodes.append(ActuatorTargetNode(world, prefix + "arm", entity, joints, max_joint_speed=rate))
                else:
                    nodes.append(EEFPoseController(world, prefix + "arm", entity, tcp, joints,
                                                   mode="absolute" if action == "eef_abs" else "delta",
                                                   frame=frame, rotation=rotation, solver=solver, max_joint_speed=rate))
            if g := eef.gripper:
                nodes.append(GripperActionNode(world, prefix + "gripper", entity, g))
                joints, pads = joints + g.joints, g.pads
            elif hand := eef.hand:
                nodes.append(ActuatorTargetNode(world, prefix + "hand", entity, hand.joints))
                joints, pads = joints + hand.joints, tuple(hand.pads.values())
            if joints and "joints" in observe:
                nodes.append(JointStateNode(world, prefix + "joints", entity, joints))
            if "tcp" in observe:
                flange = emb.flanges.get(side)
                links = (tcp, flange) if flange and flange != tcp else (tcp,)
                nodes.append(LinkPoseNode(world, prefix + "tcp", entity, links, frame=frame))
            if pads and "pads" in observe:
                contact = resolve_component(world, "Contact")
                nodes.append(contact(world, prefix + "pads", entity, pads))
        return nodes


def assemble(body: str | Path | Asset, eefs: str | Path | Asset | Mapping[str, str | Path | Asset], *,
             mount: str | Path | Asset | None = None, name="robot") -> Embodiment:
    """Mount EEFs on a body's flange(s) or directly on a mount's child frame(s)."""
    body = _load(body)
    interface = body.interface
    if interface is None or interface.role not in {"arm", "mount"}:
        raise ValueError("Assembly body must export an arm or mount interface")
    stem = "flange" if interface.role == "arm" else "child"
    parts, mounts, frames = {"body": body}, [], []
    root, export = "body", interface
    if mount is not None:
        mount = _load(mount)
        support = mount.interface
        if support is None or support.role not in {"mount", "base"}:
            raise ValueError("The optional support must export a mount or base interface")
        parts["mount"] = mount
        mounts.append(Mount("body", "mount", "child" if support.role == "mount" else "mount", prefix="b_"))
        exported = {key: replace(frame, link="b_" + frame.link) for key, frame in interface.frames.items()
                    if key != "base" and (key != "parent" or support.role == "mount")}
        if interface.role == "mount" and support.role == "mount":
            exported["parent"] = support.frames["parent"]
        export = None if interface.role == "mount" and support.role == "base" else PartInterface(interface.role, exported)
        root = "mount"
    selected = eefs if isinstance(eefs, Mapping) else {"arm": eefs}
    if not selected:
        raise ValueError("Assembly needs at least one EEF")
    for side, ref in selected.items():
        at = stem if side == "arm" else f"{stem}_{side}"
        if at not in interface.frames:
            raise ValueError(f"No body attachment frame {at!r}")
        hand = _load(ref)
        if hand.interface is None or hand.interface.role != "eef":
            raise ValueError(f"{hand.name!r} is not an EEF part")
        key = f"eef_{side}"
        prefix = "g_" if side == "arm" else f"{side}_g_"
        parts[key] = hand
        mounts.append(Mount(key, "body", at, prefix=prefix))
        tcp = hand.interface.frames["tcp"]
        alias = "tcp" if side == "arm" else f"{side}_tcp"
        frames.append(Frame(alias, prefix + tcp.link, tcp.origin))
    recipe = Composition(root, parts, tuple(mounts), tuple(frames), interface=export)
    return Embodiment.from_assembled(Asset.compose(recipe, name=name), name=name)


def fr3(eef="franka_hand", *, name="robot", render="default") -> Embodiment:
    """Resolve the packaged FR3 with its authored EEF, home and mounting frames."""
    return Embodiment.from_assembled(f"robots/assembled/fr3__{eef}@^1", name=name, render=render)
