"""Build-time robot composition and portable action/observation nodes."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Mapping

from packaging.version import Version

from unienv_sim import Asset, Pose, RobotSpec
from unienv_sim.assets import Frame, JointLimits
from unienv_sim.assets._kinematics import rotation
from unienv_sim.assets.composition import Composition, Mount, PartInterface
from unienv_sim.assets.manifest import read_local_package
from unienv_sim.assets.overrides import ActuatorOverride, AssetOverrides, JointOverride, merge_overrides
from unienv_sim.controllers import EEFPoseController
from unienv_sim.controllers.ik_model import link_paths
from unienv_sim.nodes import ActuatorTargetNode, CommandLatency, JointStateNode, LinkPoseNode
from unienv_sim.plugins import resolve_component
from unienv_sim.scene import Value
from unienv_sim.state.kinematics import link_pose_map

if TYPE_CHECKING:
    from unienv_sim.world.sim_world import SimWorld

    from ..scenes import Footprint

from . import _marvin
from ._body import BodyTargetNode
from ._gripper import GripperActionNode
from ._hand_links import DigitLinks, HandLinks, hand_links
from ._profiles import (
    A50_ADAPTERS, ARMS, ARM_EEF_SEATS, BODY_GROUPS, EEF_SEATS, EEFS, R1D_ID, R1D_SEAT_OVERLAPS,
    R1D_SLOTS, R1D_SUPPORTED_EEFS,
    ArmControl, BodyGroup, EefControl, GripperProfile, HandProfile, arm_profiles,
)

__all__ = ["ARMS", "EEFS", "R1D_PARK", "R1D_SLOTS", "r1d", "r1d_workstation",
           "ArmControl", "BodyGroup", "DigitLinks", "EefControl", "Embodiment", "EmbodimentHandle",
           "GripperActionNode", "GripperProfile", "HandLinks", "HandProfile", "assemble", "fr3", "hand_links",
           "marvin_ccs_696", "marvin_ccs_696_command_latency", "marvin_ccs_696_workstation",
           "GEN3_STAND", "IIWA14_STAND", "UR5E_STAND", "XARM7_STAND",
           "gen3_workstation", "iiwa14_workstation", "ur5e_workstation", "xarm7_workstation"]


def _load(ref):
    if isinstance(ref, Asset):
        return ref
    if isinstance(ref, Path) or "://" in ref or Path(ref).exists():
        return Asset.load(ref)
    # Short library selectors are not URIs; resolve them at build time.
    from unienv_sim_assets import load

    return load(ref)


def _children(asset):
    c = asset.composition
    prefixes = {c.root: "", **{mount.child: mount.prefix for mount in c.mounts}}
    for part, child in c.parts.items():
        yield part, child, prefixes[part]


def _parts(asset, path=(), prefix=""):
    """Walk leaf control profiles, using the graft prefix in each namespace."""
    if asset.composition is None:
        yield asset, path, prefix
        return
    for part, child, local in _children(asset):
        yield from _parts(child, (*path, part), prefix + local)


def _interface_frames(asset, role, stem):
    interface = asset.interface
    if interface is not None and interface.role == role:
        return {name: replace(frame, name=name) for name, frame in interface.frames.items()
                if name == stem or name.startswith(stem + "_")}
    return {}


def _flanges(asset, prefix=""):
    if exports := _interface_frames(asset, "arm", "flange"):
        return {prefix + name: name for name in exports}
    return {name: source for _, child, local in _children(asset) for name, source in
            _flanges(child, prefix + local).items()} if asset.composition else {}


def _tcps(asset, path=(), prefix="", side=None):
    """Walk TCP ownership outward; an ancestor may re-export its child's TCP."""
    interface = asset.interface
    links = {prefix + link.name for link in asset.ir.links}
    if asset.composition is None:
        return [(path, prefix + "tcp", links, side)] if interface is not None and interface.role == "eef" else []
    mounts = {m.child: m for m in asset.composition.mounts}
    rows = []
    for part, child, local in _children(asset):
        child_side = side
        if part in mounts:
            # A sided attachment assigns its station even through non-EEF
            # wrappers. A local, unsided flange/child does not erase it.
            at_side = _side(mounts[part].at)
            if at_side != "arm":
                child_side = at_side
        rows.extend(_tcps(child, (*path, part), prefix + local, child_side))

    interface_exports = {} if interface is None else interface.frames
    if interface is not None and interface.role == "eef":
        if len(rows) != 1:
            raise ValueError(f"EEF {asset.name!r} must expose one hand or gripper profile")
        return [(rows[0][0], prefix + "tcp", links, side)]

    exports = {f.name: f for f in asset.composition.frames}
    result = []
    for owner, tcp, owned_links, target_side in rows:
        # Only semantic names determined by the mounting interface are eligible.
        # A free-standing frame (e.g. fixture_tcp) is not an EEF export.
        key = f"{target_side}_tcp" if target_side and target_side != "arm" else "tcp"
        names = ("tcp", key) if len(rows) == 1 and key != "tcp" else (key,)
        for name in names:
            explicit = interface_exports.get(name)
            exported = explicit or exports.get(name)
            if exported is not None and (prefix + exported.link in owned_links or explicit is not None and len(rows) == 1):
                tcp = prefix + name
                break
        result.append((owner, tcp, owned_links, target_side))
    return result


def _frames(asset):
    frames = {f.name: f for f in asset.ir.frames}
    if asset.interface is not None:
        frames.update({name: replace(frame, name=name) for name, frame in asset.interface.frames.items()})
    return frames


def _package(asset):
    return (asset.manifest.package or {}) if asset.manifest else {}


def _identity(asset):
    return _package(asset).get("id", asset.name).rsplit("/", 1)[-1]


def _side(frame):
    return frame.partition("_")[2] or "arm"


def _gripper_axes(gripper, part, prefix, tcp, home):
    """Express the EEF's mount-frame declaration in its final exported TCP."""
    # Resolved manifests can contain just identity and provenance. Local
    # fixtures without a package use the registry's TCP-relative defaults.
    metadata = _package(part)
    if "frame" not in metadata and part.manifest is not None:
        try:
            _, metadata = read_local_package(part.manifest.path.parent)
        except FileNotFoundError:
            return gripper
    frame = metadata.get("frame", {})
    if "approach" not in frame and "open" not in frame:
        return gripper
    mount = part.interface.frames["mount"]
    mount_rotation = rotation(home[prefix + mount.link].quat) @ rotation(mount.origin.quat)
    tcp_rotation = rotation(home[tcp.link].quat) @ rotation(tcp.origin.quat)
    to_tcp = tcp_rotation.T @ mount_rotation

    def axis(key):
        value = frame.get(key)
        if value not in ("+x", "-x", "+y", "-y", "+z", "-z"):
            raise ValueError(f"{part.name}: frame.{key} must be a signed axis")
        sign = 1 if value[0] == "+" else -1
        return tuple(map(float, sign * to_tcp[:, "xyz".index(value[1])]))

    return replace(gripper, approach_axis=axis("approach"), open_axis=axis("open"))


def _gripper_defaults(gripper, row):
    """Use the effective targets without changing the geometric/contact profile."""
    joints = tuple(row.get("joints", gripper.joints))
    op, cl = row.get("open_targets"), row.get("close_targets")
    if joints != gripper.joints and (op is None or cl is None):
        raise ValueError("Gripper joint overrides need open and close targets")
    if op is None and cl is None:
        return gripper
    if op is None:
        op = {j: m * gripper.open + b for j, m, b in zip(joints, gripper.scale, gripper.offset)}
    if cl is None:
        cl = {j: m * gripper.close + b for j, m, b in zip(joints, gripper.scale, gripper.offset)}
    if op.keys() != set(joints) or cl.keys() != set(joints):
        raise ValueError("Gripper defaults require an open and close target for each commanded joint")
    scale = tuple((cl[j] - op[j]) / (gripper.close - gripper.open) for j in joints)
    offset = tuple(op[j] - gripper.open * m for j, m in zip(joints, scale))
    return replace(gripper, joints=joints, scale=scale, offset=offset)


@dataclass(frozen=True)
class Embodiment:
    name: str
    asset: Asset
    arms: Mapping[str, ArmControl]
    eefs: Mapping[str, EefControl]
    frames: Mapping[str, str]
    flanges: Mapping[str, str] = field(default_factory=dict)
    hands: Mapping[str, HandLinks] = field(default_factory=dict)
    groups: Mapping[str, BodyGroup] = field(default_factory=dict)

    @classmethod
    def from_assembled(cls, ref: str | Path | Asset, *, name="robot", render="default") -> "Embodiment":
        """Bind authored control profiles to the final joint, pad and frame names."""
        if render != "default":
            raise ValueError(f"Unsupported embodiment render variant {render!r}")
        asset = _load(ref)
        if asset.composition is None:
            raise ValueError(f"Embodiment {asset.name!r} needs a composition with part interfaces")
        ir = asset.ir
        canonical_frames = _frames(asset)
        tcps = _tcps(asset)
        tcp_by_part = {owner: canonical_frames[tcp] for owner, tcp, _, _ in tcps}
        home = None
        arm_parts, mounts, eef_parts = [], [], {}
        groups = {}
        for part, path, prefix in _parts(asset):
            rename = prefix.__add__
            interface = part.interface
            identity = _identity(part)
            if interface.role == "arm":
                if identity not in ARMS:
                    raise ValueError(f"No arm control profile for {identity!r}")
                for arm in arm_profiles(identity):
                    arm_parts.append(replace(arm, joints=tuple(map(rename, arm.joints)),
                                             flange_excludes=arm.excludes_for(_package(part).get("version"))))
                for group, profile in BODY_GROUPS.get(identity, {}).items():
                    joints = tuple(map(rename, profile.joints))
                    if group == "lift":
                        leader = next(j for j in ir.joints if j.name == joints[0])
                        if leader.limits and leader.limits.upper - leader.limits.lower < .001:
                            continue  # Locked slides are holds, not actions.
                    groups[rename(group)] = replace(profile, joints=joints)
            elif interface.role == "mount":
                # A servo-actuated mount can be the TCP's motion chain without an arm.
                drives = {a.joint for a in part.ir.actuators if a.kind == "position"}
                mounts.extend(rename(j.name) for j in part.ir.movable_joints if j.name in drives)
            elif interface.role == "eef":
                if identity not in EEFS:
                    raise ValueError(f"No EEF control profile for {identity!r}")
                eef = EEFS[identity]
                gripper, hand = eef.gripper, eef.hand
                links = None
                if gripper:
                    gripper = replace(gripper, joints=tuple(map(rename, gripper.joints)),
                                      pads=tuple(map(rename, gripper.pads)))
                    gripper = _gripper_defaults(gripper, ir.controllers.get(rename("gripper"), {}))
                    if home is None:
                        home = link_pose_map(ir, ir.keyframes.get("home"))
                    gripper = _gripper_axes(gripper, part, prefix, tcp_by_part[path], home)
                if hand:
                    joints = ir.controllers.get(rename("hand"), {}).get("joints", tuple(map(rename, hand.joints)))
                    hand = replace(hand, joints=tuple(joints), pads={k: rename(v) for k, v in hand.pads.items()},
                                   digits={k: rename(v) for k, v in hand.digits.items()})
                    if hand.digits:
                        links = hand_links(ir, rename(part.ir.root), hand.digits)
                eef_parts[path] = EefControl(gripper, hand), links

        arms, eefs, hands, frames, flange_frames = {}, {}, {}, {}, {}
        parents = {j.child: j.parent for j in ir.joints}
        flanges = _flanges(asset)
        targets = [(tcp, *eef_parts[owner], side) for owner, tcp, _, side in tcps]
        # Process actual EEFs first, then expose the remaining bare arms.
        targets.extend((flange, None, None, _side(source)) for flange, source in flanges.items())
        for tcp, eef, links, side in targets:
            if eef is None:
                if tcp in flange_frames.values():
                    continue
                alias = "tcp" if side == "arm" else f"{side}_tcp"
                declared = canonical_frames.get(alias)
                if declared is not None and declared.link == canonical_frames[tcp].link:
                    tcp = alias
            target = canonical_frames[tcp]
            chain = [target.link]
            while chain[-1] in parents:
                chain.append(parents[chain[-1]])
            candidates = [f for f in flanges if canonical_frames[f].link in chain]
            flange = min(candidates, key=lambda f: chain.index(canonical_frames[f].link), default=None)
            side = side or (_side(flanges[flange]) if flange else "arm")
            if side in frames:
                raise ValueError(f"Ambiguous embodiment side {side!r}; export distinct <side>_tcp frames")
            frames[side] = tcp
            if flange:
                flange_frames[side] = flange
            if eef:
                eefs[side] = eef
            if links is not None:
                hands[side] = links
            ancestors, _, _ = link_paths(ir, (target,))
            selected = [arm for arm in arm_parts if set(arm.joints) <= ancestors]
            if selected:
                if len(selected) != 1:
                    raise ValueError(f"Multiple arm profiles upstream of {tcp!r}")
                arms[side] = selected[0]
            elif joints := tuple(j for j in mounts if j in ancestors):
                arms[side] = ArmControl(joints)
        return cls(name, asset, arms, eefs, frames, flange_frames, hands, groups)

    def robot_spec(self, *, base_pose: Value[Pose] = Pose(), keyframe="home", resample_on="reset",
                   disable_gravity=False, target_interpolation: Literal["linear"] | None = None) -> RobotSpec:
        """Use the assembled keyframe; optionally ramp joint position targets over one update."""
        if keyframe is None:
            positions = {}
        else:
            try:
                positions = dict(self.asset.ir.keyframes[keyframe])
            except KeyError:
                raise ValueError(f"No keyframe {keyframe!r} for {self.asset.name!r}") from None
        return RobotSpec(self.name, self.asset, base_pose=base_pose, initial_joint_positions=positions,
                         resample_on=resample_on, disable_gravity=disable_gravity,
                         target_interpolation=target_interpolation)

    def attach(self, world, *, base_pose=Pose(), keyframe="home", owner=None, disable_gravity=False,
               target_interpolation: Literal["linear"] | None = None) -> "EmbodimentHandle":
        """Contribute the robot before the scene freezes; does not load the simulator."""
        spec = self.robot_spec(base_pose=base_pose, keyframe=keyframe, disable_gravity=disable_gravity,
                               target_interpolation=target_interpolation)
        world.scene.add_robot(spec, owner="base" if owner is None else owner)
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
              rotation="quat_wxyz", solver=None, rate_cap=False, home_joint_speed=None,
              observe=("joints", "tcp", "pads")):
        """Build named controls and observations; multi-arm keys carry a side prefix."""
        if action not in {"eef_abs", "eef_delta", "joint"} or set(observe) - {"joints", "tcp", "pads"}:
            raise ValueError("Unknown embodiment action or observation kind")
        if action == "joint" and home_joint_speed is not None:
            raise ValueError("home_joint_speed is for EEF actions")
        emb, world, entity = self.embodiment, self._world, self.entity
        if action != "joint" and len(emb.arms) > 1 and solver is not None and not isinstance(solver, str):
            raise ValueError("A multi-arm embodiment needs a solver name, not one shared solver instance")
        nodes = []
        # A registered controller may still implement the pre-home-lane constructor.
        home_options = {} if home_joint_speed is None else {"home_joint_speed": home_joint_speed}
        frames = _frames(emb.asset)
        for side, tcp_name in emb.frames.items():
            tcp = frames[tcp_name]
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
                                                   frame=frame, rotation=rotation, solver=solver, max_joint_speed=rate,
                                                   **home_options))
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
                links = (tcp, frames[flange]) if flange and flange != tcp_name else (tcp,)
                nodes.append(LinkPoseNode(world, prefix + "tcp", entity, links, frame=frame))
            if pads and "pads" in observe:
                contact = resolve_component(world, "Contact")
                nodes.append(contact(world, prefix + "pads", entity, pads))
        for group, profile in emb.groups.items():
            joints = profile.joints
            speed = emb.asset.ir.controllers.get(group, {}).get("max_joint_speed")
            nodes.append(BodyTargetNode(world, f"{entity}_{group}", entity, joints, coupled=profile.coupled,
                                        max_joint_speed=speed))
            if "joints" in observe:
                nodes.append(JointStateNode(world, f"{entity}_{group}_joints", entity, joints))
        return nodes


def assemble(body: str | Path | Asset, eefs: str | Path | Asset | Mapping[str, str | Path | Asset], *,
             mount: str | Path | Asset | None = None, eef_poses: Mapping[str, Pose] | None = None,
             overrides: AssetOverrides | None = None, name="robot") -> Embodiment:
    """Mount EEFs on a body's flange(s) or directly on a mount's child frame(s).

    ISO 9409 A50 arms (including FR3 and Panda) now seat known EEFs as in
    their packaged FR3 recipes rather than assuming an identity transform.
    This includes the seat's exclusions and actuator overrides, but not
    recipe keyframes. Gen3 inserts the 30 mm Kinova-to-A50 adapter and
    applies the same rules at its child frame: use the known seat, otherwise
    identity. EEFs requiring a further A50 adapter raise on all these arms.
    R1-D also rejects default seats known to intersect its wrist.

    An explicit ``eef_poses`` entry is relative to the native flange and
    bypasses all seat defaults for its side, including the Gen3 adapter.
    Arm-level flange exclusions still apply to the EEF mount link, even for
    explicit or unseated placements. Other pairings default to identity.
    Arm-specific seats take precedence over A50 defaults, including on
    assumed A50 flanges. Explicit ``overrides`` apply last, in the assembled
    namespace.
    """
    body = _load(body)
    interface = body.interface
    if interface is None or interface.role not in {"arm", "mount"}:
        raise ValueError("Assembly body must export an arm or mount interface")
    stem = "flange" if interface.role == "arm" else "child"
    parts, mounts, frames = {"body": body}, [], []
    root, export = "body", interface
    body_prefix = "b_" if mount is not None else ""
    if mount is not None:
        mount = _load(mount)
        support = mount.interface
        if support is None or support.role not in {"mount", "base"}:
            raise ValueError("The optional support must export a mount or base interface")
        parts["mount"] = mount
        mounts.append(Mount("body", "mount", "child" if support.role == "mount" else "mount", prefix=body_prefix))
        exported = {key: replace(frame, link=body_prefix + frame.link) for key, frame in interface.frames.items()
                    if key != "base" and (key != "parent" or support.role == "mount")}
        if interface.role == "mount" and support.role == "mount":
            exported["parent"] = support.frames["parent"]
        export = None if interface.role == "mount" and support.role == "base" else PartInterface(interface.role, exported)
        root = "mount"
    selected = eefs if isinstance(eefs, Mapping) else {"arm": eefs}
    if not selected:
        raise ValueError("Assembly needs at least one EEF")
    placements = {} if eef_poses is None else eef_poses
    if placements.keys() - selected.keys():
        raise ValueError("EEF poses must name selected sides")
    arm_id = _identity(body)
    version = _package(body).get("version")
    profiles = arm_profiles(arm_id) if interface.role == "arm" else ()
    drives = {}
    for side, ref in selected.items():
        at = stem if side == "arm" else f"{stem}_{side}"
        if at not in interface.frames:
            raise ValueError(f"No body attachment frame {at!r}")
        hand = _load(ref)
        if hand.interface is None or hand.interface.role != "eef":
            raise ValueError(f"{hand.name!r} is not an EEF part")
        key = f"eef_{side}"
        prefix = "g_" if side == "arm" else f"{side}_g_"
        parent = "body"
        pose = placements.get(side, Pose())
        exclude = ()
        seat = None
        arm = profiles[0] if len(profiles) == 1 else next((p for p in profiles if p.flange_frame == at), None)
        if side not in placements and arm and (arm.flange in {"iso9409_a50", "a50_assumed"} or arm.a50_adapter):
            eef = _identity(hand)
            if arm_id == R1D_ID and eef in R1D_SEAT_OVERLAPS:
                raise ValueError(f"{eef} has a measured visual hull overlap on the default R1-D seat "
                                 f"({R1D_SEAT_OVERLAPS[eef]}); use a supported EEF "
                                 f"({', '.join(R1D_SUPPORTED_EEFS)}) or supply an explicit eef_poses "
                                 f"entry for {side!r} in assemble()")
            if required := A50_ADAPTERS.get(eef):
                raise ValueError(f"{eef} requires {required} on an A50 flange; use the fr3__{eef} recipe "
                                 f"or supply an explicit eef_poses entry for {side!r}")
            flange = body_prefix + interface.frames[at].link
            links = ()
            if arm.a50_adapter:
                adapter = _load_package(arm.a50_adapter)
                parent = "adapter" if side == "arm" else f"adapter_{side}"
                parts[parent] = adapter
                adapter_prefix = "a_" if side == "arm" else f"{side}_a_"
                # The adapter's IR root may be world, not the physical plate.
                plate = adapter_prefix + adapter.interface.frames["parent"].link
                mounts.append(Mount(parent, "body", at, prefix=adapter_prefix, exclude=((flange, plate),)))
                at = "child"
                flange = adapter_prefix + adapter.interface.frames[at].link
                links = (hand.interface.frames["mount"].link,)
            if seat := ARM_EEF_SEATS.get((arm_id, eef), EEF_SEATS.get(eef)):
                pose = seat.pose
                drives.update({prefix + j: replace(row) for j, row in seat.overrides.items()})
                links += seat.exclude
                if (arm_id, eef) == ("kuka_iiwa_14", "dex3_right"):
                    # The pre-0.2 link7 sphere protrudes 16 mm; retire this when 0.1.x pins are gone.
                    if not version or Version(version) < Version("0.2.0"):
                        links += ("thumb_base",)
            # Composition already excludes the IR root against the flange.
            exclude = tuple((flange, prefix + link) for link in dict.fromkeys(links) if link != hand.ir.root)
        if arm and (neighbors := arm.excludes_for(version)):
            links = seat.exclude if seat else ()
            mounted = dict.fromkeys((hand.interface.frames["mount"].link, *links))
            exclude += tuple((body_prefix + neighbor, prefix + link)
                             for neighbor in neighbors for link in mounted)
        parts[key] = hand
        mounts.append(Mount(key, parent, at, pose, prefix, exclude=exclude))
        tcp = hand.interface.frames["tcp"]
        alias = "tcp" if side == "arm" else f"{side}_tcp"
        frames.append(Frame(alias, prefix + tcp.link, tcp.origin))
    patches = AssetOverrides(actuators=drives)
    if overrides is not None:
        patches = merge_overrides(patches, overrides)
    asset = _compose(Composition(root, parts, tuple(mounts), tuple(frames), interface=export), name, patches)
    return Embodiment.from_assembled(asset, name=name)


def _compose(recipe, name, patches):
    asset = Asset.compose(recipe, name=name, overrides=patches)
    if not any(row.default_position is not None for row in patches.joints.values()):
        return asset
    # Keep the reset key and joint references in sync. Use the resolved IR:
    # a selector may be a regex, and only static defaults belong in a key.
    home = asset.ir.keyframes.get(recipe.default_keyframe, {})
    initial = {j.name: j.default_position for j in asset.ir.joints
               if j.name in home and j.default_position != home[j.name]}
    if not initial:
        return asset
    recipe = replace(recipe, keyframes={recipe.default_keyframe: initial})
    return Asset.compose(recipe, name=name, overrides=patches)


def _r1d_locks(lift_height, lock_lift, lock_wheels):
    if not lock_wheels:
        raise ValueError("R1-D mobile-base motion is not supported; wheels must stay locked")
    if not 0 <= lift_height <= .840:
        raise ValueError("R1-D lift_height must be in [0, 0.840] m")

    def hold(value):
        # Equal bounds are invalid in MuJoCo. Use narrow stops plus the
        # position servos (damping alone for the unactuated casters).
        return JointOverride(limits=JointLimits(value - .0001, value + .0001), default_position=value)

    joints = {R1D_SLOTS[slot]: hold(0.) for slot in (0, 1)}
    for end in ("front", "rear"):
        for side in ("left", "right"):
            for axis in ("Yaw", "Roll"):
                joints[f"{end}_{side}_caster_{axis}_joint"] = hold(0.)
    drives = {}
    for stage in ("lift_stage1_joint", "lift_stage2_joint"):
        joints[stage] = hold(lift_height / 2) if lock_lift else JointOverride(default_position=lift_height / 2)
    if lock_lift:
        # Keep the measured stage-2 hold gains when the lock is engaged.
        drives["lift_stage2_joint"] = ActuatorOverride(kind="position", kp=500000., kd=4000.,
                                                       effort_limit=3000., ctrl_range=(0., .42))
    return AssetOverrides(joints=joints, actuators=drives)


# Bump both selectors when a hand and its FR3 assembly change. The bare
# Wuji 2 parts had a minor release before their FR3 recipes did.
_HAND_MINOR = {
    "allegro_right": "0.2",
    "dex3_left": "0.5", "dex3_right": "0.5",
    "franka_hand": "0.4",
    "leap_v1_right": "0.2",
    "leap_v2_adv_right": "0.2",
    "robotiq_2f85": "0.3",
    "shadow_hand_left": "0.2", "shadow_hand_right": "0.2",
    "sharpa_wave_left": "0.3", "sharpa_wave_right": "0.3",
    "tetheria_aero_hand_open_left": "0.2", "tetheria_aero_hand_open_right": "0.2",
    "umi_gripper": "0.2",
    "wuji2_left": "0.4", "wuji2_right": "0.4",
    "wuji2_cover_left": "0.3", "wuji2_cover_right": "0.3",
    "wuji2_glove_left": "0.3", "wuji2_glove_right": "0.3",
    "wuji2_fabric_left": "0.1", "wuji2_fabric_right": "0.1",
    "wuji2_fabric_glove_left": "0.1", "wuji2_fabric_glove_right": "0.1",
    "wuji2_3_left": "0.1", "wuji2_3_right": "0.1",
    "wuji2_3_cover_left": "0.1", "wuji2_3_cover_right": "0.1",
    "wuji2_3_glove_left": "0.1", "wuji2_3_glove_right": "0.1",
}
_FR3_MINOR = {**_HAND_MINOR, "wuji2_left": "0.3", "wuji2_right": "0.3"}


def r1d(left="dex3_left", right="dex3_right", *, lift_height=0., lock_lift=True, lock_wheels=True,
        name="robot") -> Embodiment:
    """Floor-mounted Unitree R1-A7-D. Pass None for either bare wrist.

    ``lift_height`` is total extension in metres from the mechanical stop.
    One lift action targets both stages (half the total each), at ≤0.04 m/s.
    Use an EEF package name, full selector, path or Asset for each side.
    """
    locks = _r1d_locks(lift_height, lock_lift, lock_wheels)
    body = _load(f"robots/parts/arms/{R1D_ID}@^0.1")
    hands = {}
    for side, hand in (("left", left), ("right", right)):
        if hand is None:
            continue
        if isinstance(hand, str) and "/" not in hand and "@" not in hand:
            version = _HAND_MINOR.get(hand, "0.1")
            hand = f"robots/parts/eefs/{hand}@^{version}"
        hands[side] = hand
    if hands:
        return assemble(body, hands, overrides=locks, name=name)
    bare = Composition("body", {"body": body}, (), interface=body.interface)
    return Embodiment.from_assembled(_compose(bare, name, locks), name=name)


def fr3(eef="franka_hand", *, name="robot", render="default") -> Embodiment:
    """Resolve the packaged FR3 with its authored EEF, home and mounting frames.

    Pass the full sided hand name, e.g. ``dex3_right``. The ``leap_v2_adv_right``
    hand and its FR3 assembly are published in the gated non-commercial (NC) repo.
    """
    version = _FR3_MINOR.get(eef, "0.1")
    package = f"robots/assembled/fr3__{eef}@^{version}"
    if eef == "leap_v2_adv_right":
        package = "hf://UniEnvOrg/unienv-sim-assets-nc/" + package
    return Embodiment.from_assembled(package, name=name, render=render)


_MARVIN_BODY = "robots/assembled/marvin_ccs_696_dual"


def _load_package(selector, *, nc=False):
    from unienv_sim_assets.errors import PackageNotFound

    repo = "UniEnvOrg/unienv-sim-assets" + ("-nc" if nc else "")
    try:
        return _load(f"hf://{repo}/{selector}")
    except PackageNotFound:
        # Published selectors in offline mode search the cache, not the stage.
        return _load(f"local://{selector}")


_TABLE_SIZE_RANGE = ((1., 1.8), (.6, .9))
_TABLE_HEIGHT_RANGE = (.65, 1.02)


def _table_options(probability, sizes, heights, stand_range, column_offset):
    if probability == 0:
        return {}  # Do not include the factory ranges in the legacy spec hash.
    low, high = stand_range
    if heights is not None and not all(low - 1e-9 <= h + column_offset <= high + 1e-9 for h in heights):
        raise ValueError("Table height range exceeds stand travel")
    return dict(table_probability=probability, table_size_range=sizes, table_height_range=heights)


def marvin_ccs_696_workstation(*, keep_out=(), surface_kinds=("counter", "desk", "dining_table"),
                               table_probability=.25, table_size_range=_TABLE_SIZE_RANGE,
                               table_height_range=_TABLE_HEIGHT_RANGE, flush_neighbors=None):
    """Opt into a right-sized stand and reserved worktop (requires unienv-sim-procgen).

    Pass surface kinds in preference order. Opt into measured mattress
    tops with "bed", or low living-room tables with "coffee_table".
    A dedicated table is tried first with probability 0.25. Size and height
    ranges apply also to fallback tables. Pass table_probability=0 for the
    original furniture-first order and fixed calibrated fallback.

    Swept volumes: UCMA swept_volume.json (240 episodes), SHA-256
    a6c5cae2b00c6cd152da3114f28560d824b9052a0d5e7ed5f64702d75e1b08ea.
    Observed layers symmetrized in Y and padded by 50 mm except at the floor.
    Not a reach guarantee; callers still check the actual task trajectory.
    """
    from math import cos, pi, sin

    from unienv_sim_procgen import WorkstationSpec, WorkVolume

    from ..scenes import TableRecipe

    kinds = tuple(surface_kinds)
    heights = (.65, 1.02)
    bases = (.915, 1.315)  # Preserve the original calibration and spec hash.
    low = {"coffee_table": (.30, .55), "bed": (.40, .70)}
    if any(kind in low for kind in kinds):
        ranges = [low.get(kind, heights) for kind in kinds]
        heights = (min(r[0] for r in ranges), max(r[1] for r in ranges))
        bases = (heights[0] + .286573 - .02, heights[1] + .286573 + .02)

    return WorkstationSpec(
        footprint=tuple((.2*cos(i*pi/32), .2*sin(i*pi/32)) for i in range(64)),
        setback=.244, lateral=0., keep_out=keep_out, flush_neighbors=flush_neighbors,
        swept=(
            WorkVolume((-0.250, 0.300), (-0.288, 0.288), (("floor", 0.000000000), ("base", -0.286573167))),
            WorkVolume((-0.136, 0.897), (-0.703, 0.703), (("surface", -0.100000000), ("base", 0.090000000)), clip_wall=True),
            WorkVolume((-0.153, 0.841), (-0.691, 0.691), (("base", -0.010000000), ("base", 0.350000000)), clip_wall=True),
            WorkVolume((-0.084, 0.540), (-0.577, 0.577), (("base", 0.250000000), ("base", 0.534000000))),
        ),
        approach=WorkVolume((-1., -.2), (-.6, .6), (("floor", 0.), ("base", -.015))),
        surface_kinds=kinds, surface_height=heights, min_free=(.95, .55),
        calibrated_surface_height=.968, calibrated_base_z=1.254573, base_z_range=bases,
        fallback_table=TableRecipe(size=(1.20, .75, .968)),
        **_table_options(table_probability, table_size_range, table_height_range, (.55, 1.3), .286573 - .015),
    )


# The mounting plane of each bare arm is its base datum (no Marvin plate).
GEN3_STAND = dict(style="lift", column_radius=.055, mount_offset=0., height_range=(.65, 1.02))
# The iiwa base extends 90 mm below that datum. Leave 11 mm at minimum height.
IIWA14_STAND = dict(style="lift", column_radius=.151, mount_offset=0., height_range=(.65, 1.02), sleeve_top=.549)
UR5E_STAND = dict(style="lift", column_radius=.076, mount_offset=0., height_range=(.65, 1.02))
XARM7_STAND = dict(style="lift", column_radius=.095, mount_offset=0., height_range=(.65, 1.02))


def _arm_workstation(setback, *, station, keep_out, work, arms, upper, zmax, table_options, flush_neighbors,
                     below=None, separation=0., inward_yaw=0., park=(None, None)):
    """Bare arm mounted level with the worktop. Sweep bounds in base coordinates.

    One valid IK solution per 25 mm cell at surface +100 mm, flange within
    60 degrees of downward and 10 mm of target. Include home and five joint
    interpolation samples per solution. For a pair, also include both parks
    and the paths there from home. Bounds use link origins and collision
    AABBs, symmetrized in Y and padded 50 mm except at floor. Not a path
    guarantee: no self-collision test and no tool attached.
    """
    from math import cos, pi, sin
    from unienv_sim_procgen import Mount as StationMount
    from unienv_sim_procgen import WorkstationSpec, WorkVolume
    from ..scenes import TableRecipe

    def layer(bounds, z, *, clip=False):
        xmin, xmax, y = bounds
        return WorkVolume((xmin, xmax), (-y, y), z, clip_wall=clip)

    half = separation / 2
    mounts = ()
    if separation:
        mounts = (StationMount("left", (0., half), -inward_yaw, park[0]),
                  StationMount("right", (0., -half), inward_yaw, park[1]))
        # Outer semicircles, including both ends of each tangent.
        footprint = tuple((.2*cos(i*pi/32), y + .2*sin(i*pi/32))
                          for y, start in ((half, 0), (-half, 32)) for i in range(start, start + 33))
    else:
        footprint = tuple((.2*cos(i*pi/32), .2*sin(i*pi/32)) for i in range(64))
    spec = WorkstationSpec(
        footprint=footprint, mounts=mounts, keep_out=keep_out,
        setback=setback, lateral=0.,
        swept=(
            layer(below or (-.250, .250, half + .250), (("floor", 0.), ("base", 0.))),
            layer(work, (("surface", -.100), ("base", .090)), clip=True),
            layer(arms, (("base", -.010), ("base", .350)), clip=True),
            layer(upper, (("base", .250), ("base", zmax))),
        ),
        approach=layer((-1., -.2, half + .6), (("floor", 0.), ("base", 0.))),
        surface_kinds=("counter", "desk", "dining_table"), surface_height=(.65, 1.02), min_free=(.95, .55),
        calibrated_surface_height=.75, calibrated_base_z=.75, base_z_range=(.65, 1.02),
        fallback_table=TableRecipe(size=(1.20, .75, .75)),
        **table_options,
    )
    if mounts and keep_out:
        from unienv_sim_procgen._station_search import repark

        spec = repark(station, spec)
    # Room placement policy is not a park-search input.
    return replace(spec, flush_neighbors=flush_neighbors)


# Independent, controller-order parks for the idle arm of an R1-D.
R1D_PARK = {
    "left": (1.666847, .301697, .144047, .209724, -.460157, -.157933, .119970),
    "right": (.222347, -1.793988, 1.335458, .216686, -.537587, .028236, 1.019890),
}


def r1d_workstation(*, lift=None, table_probability=.25, table_size_range=_TABLE_SIZE_RANGE,
                    table_height_range=_TABLE_HEIGHT_RANGE, flush_neighbors=None):
    """Floor-mounted Unitree R1-A7-D. No separate stand or arm mounts.

    Put the robot at the station base XY and yaw, but on the floor. Base Z
    denotes pelvis height. By default use ``lift_height=ws.base.z - ws.floor_z
    - .315`` (.275–.645 m lift for .65–1.02 m surfaces). With a fixed ``lift``
    (0–.840 m), use that extension. Furniture must be within 1 cm of the
    target height (.375 + lift); dedicated/fallback tables use it exactly,
    overriding table_height_range even outside the usual catalogue range.

    At .250 m setback, the bare flanges reach 409/836 cells at surface +.10 m
    with waist zero (left 277, right 275, both 143). Allowing waist yaw adds
    87 cells (496/836). Reservations use waist zero and include both paths to
    R1D_PARK. Park the idle arm before a single-arm task. The park is a
    collision-free endpoint, not a path: straight interpolation from home
    takes the bare left/right arms about 32/53 mm into the worktop. Plan
    the transition with the actual tools and obstacles in the scene.
    """
    from unienv_sim_procgen import WorkstationSpec, WorkVolume
    from ..scenes import TableRecipe

    height, surfaces = .75, (.65, 1.02)
    if lift is not None:
        if not 0 <= lift <= .840:
            raise ValueError("R1-D lift must be in [0, 0.840] m")
        height = .375 + lift
        surfaces = (height - .01, height + .01)
        table_height_range = None
    options = _table_options(table_probability, table_size_range, table_height_range, surfaces, 0.)
    return WorkstationSpec(
        footprint=((-.3026, -.2421), (.2273, -.2421), (.2273, .2421), (-.3026, .2421)),
        setback=.250, lateral=0., flush_neighbors=flush_neighbors,
        swept=(
            WorkVolume((-.359, .543), (-.546, .546), (("floor", 0.), ("surface", 0.))),
            WorkVolume((-.335, .543), (-.546, .546), (("surface", -.100), ("base", .090)), clip_wall=True),
            WorkVolume((-.335, .616), (-.593, .593), (("base", -.010), ("base", .350)), clip_wall=True),
            WorkVolume((-.268, .464), (-.502, .502), (("base", .250), ("base", .521))),
        ),
        approach=WorkVolume((-1., -.2), (-.6, .6), (("floor", 0.), ("base", 0.))),
        surface_kinds=("counter", "desk", "dining_table"), surface_height=surfaces, min_free=(.95, .55),
        calibrated_surface_height=height, calibrated_base_z=height - .06, base_z_range=(.315, 1.155),
        fallback_table=TableRecipe(size=(1.20, .75, height)), **options,
    )


def ur5e_workstation(dual=False, *, keep_out=(), table_probability=.25, table_size_range=_TABLE_SIZE_RANGE,
                       table_height_range=_TABLE_HEIGHT_RANGE, flush_neighbors=None):
    """UR5e bare arm, 836/836 cells in the flange IK sweep.

    Pass table_probability=0 for furniture first and a fixed fallback instead
    of sampled tables.

    Use ``workstation_stand(world, ws, name="stand", **UR5E_STAND)`` and mount
    the robot separately at ``ws.base.pose``. With ``dual=True`` mount one arm
    per ``ws.mounts`` entry at its ``pose``: 0.500 m separation, 0.395 m setback,
    0° inward yaw. Each reaches 750/836 cells; overlap 664/836, union 836/836.
    Before a single-arm reach, move the idle arm from home to its ``park_q``
    (controller order, radians). Independent parks clear the sampled reaches
    by at least 126 mm. Mirroring the left pose would reduce right-side
    clearance and require a much longer move from home. Check actual paths.
    """
    table_options = _table_options(table_probability, table_size_range, table_height_range,
                                   UR5E_STAND["height_range"], 0.)
    if dual:
        return _arm_workstation(
            .395, separation=.500, work=(-.135, .979, .385), arms=(-.269, 1.026, .695),
            upper=(-.283, 1.022, .676), zmax=.906,
            station="ur5e", keep_out=keep_out, flush_neighbors=flush_neighbors, table_options=table_options,
            park=((2.916858, -1.945209, 1.466777, -1.551461, -1.583775, 0.),
                  (3.176980, -1.940516, 1.546123, -1.575933, -1.571883, 0.)),
        )
    return _arm_workstation(.320, work=(-.135, .919, .543), arms=(-.251, .977, .637),
                            upper=(-.221, .977, .627), zmax=.709,
                            station="ur5e", keep_out=keep_out, table_options=table_options,
                            flush_neighbors=flush_neighbors)


def xarm7_workstation(dual=False, *, keep_out=(), table_probability=.25, table_size_range=_TABLE_SIZE_RANGE,
                       table_height_range=_TABLE_HEIGHT_RANGE, flush_neighbors=None):
    """xArm7 bare arm, 749/836 cells (89.6% IK coverage), far corners uncovered.

    Pass table_probability=0 for furniture first and a fixed fallback instead
    of sampled tables.

    Use ``workstation_stand(world, ws, name="stand", **XARM7_STAND)`` and mount
    the robot separately at ``ws.base.pose``. With ``dual=True`` mount one arm
    per ``ws.mounts`` entry at its ``pose``: 0.450 m separation, 0.220 m setback,
    20° inward yaw. Left/right reach 679/680 cells out of 836; overlap 547/836,
    union 812/836. This coverage-first choice requires runtime arm-arm checks:
    with the other arm at home, 220/679 left and 171/680 right reaches come
    within 10 mm (minimum gaps -69 mm and -82 mm respectively). Before a
    single-arm reach, move the idle arm from home to its ``park_q`` (controller
    order, radians). No samples came within 10 mm then. Parks are independent:
    mirroring the left park would collide with the other arm during the move.
    """
    table_options = _table_options(table_probability, table_size_range, table_height_range,
                                   XARM7_STAND["height_range"], 0.)
    if dual:
        from math import radians

        return _arm_workstation(
            .220, separation=.450, inward_yaw=radians(20), work=(-.162, .768, .472),
            arms=(-.247, .842, .603), upper=(-.594, .839, .671), zmax=.921,
            station="xarm7", keep_out=keep_out, flush_neighbors=flush_neighbors, table_options=table_options,
            park=((-0.778553, -0.652999, 0.053817, 1.065617, 0.240555, 1.191190, -0.014792),
                  (0.064071, -0.714614, -0.873037, 1.301568, -0.019093, 1.062588, 0.027949)),
        )
    return _arm_workstation(.220, work=(-.148, .667, .458), arms=(-.210, .843, .791),
                            upper=(-.525, .839, .791), zmax=.942,
                            station="xarm7", keep_out=keep_out, table_options=table_options,
                            flush_neighbors=flush_neighbors)


def gen3_workstation(dual=False, *, keep_out=(), table_probability=.25, table_size_range=_TABLE_SIZE_RANGE,
                      table_height_range=_TABLE_HEIGHT_RANGE, flush_neighbors=None):
    """Kinova Gen3 7-DoF bare arm, 834/836 cells in the flange IK sweep.

    Use ``workstation_stand(world, ws, name="stand", **GEN3_STAND)`` and mount
    the robot at ``ws.base.pose``. Pass table_probability=0 for furniture first
    and a fixed fallback instead of sampled tables. The single-arm below layer
    extends to ±0.423 m in Y to include a low elbow behind the table edge.

    With ``dual=True`` mount one arm per ``ws.mounts`` entry at its ``pose``:
    0.600 m separation, 0.295 m setback, 10° inward yaw. Each reaches 705/836
    cells; overlap 574/836, union 836/836. The below layer reaches X=0.416 m.
    Before a single-arm reach, move the idle arm from home to its ``park_q``
    (controller order, radians). The collision hulls are not mirror symmetric,
    so the parks were optimized independently. Sampled reaches clear the other
    arm by at least 16 mm at home and 83 mm at park. Check actual paths.
    """
    table_options = _table_options(table_probability, table_size_range, table_height_range,
                                   GEN3_STAND["height_range"], 0.)
    if dual:
        from math import radians

        return _arm_workstation(
            .295, separation=.600, inward_yaw=radians(10), below=(-.250, .416, .550),
            work=(-.110, .519, .476), arms=(-.177, .953, .940), upper=(-.357, .921, 1.141),
            zmax=1.249, station="gen3", keep_out=keep_out, table_options=table_options,
            flush_neighbors=flush_neighbors,
            park=((-1.603014, 0.286070, 3.141634, -2.268742, 0.000113, 0.960054, 1.570811),
                  (-0.857129, -0.533646, 2.965136, -1.863142, -0.032878, 0.925888, 1.567471)),
        )
    return _arm_workstation(.220, below=(-.250, .250, .423), work=(-.105, .456, .492),
                            arms=(-.198, .902, .644), upper=(-.471, .893, .926), zmax=1.247,
                            station="gen3", keep_out=keep_out, table_options=table_options,
                            flush_neighbors=flush_neighbors)


def iiwa14_workstation(dual=False, *, keep_out=(), table_probability=.25, table_size_range=_TABLE_SIZE_RANGE,
                        table_height_range=_TABLE_HEIGHT_RANGE, flush_neighbors=None):
    """KUKA iiwa 14 bare arm, 836/836 cells in the flange IK sweep.

    Use ``workstation_stand(world, ws, name="stand", **IIWA14_STAND)`` and mount
    the robot at ``ws.base.pose``. Pass table_probability=0 for furniture first
    and a fixed fallback instead of sampled tables.

    With ``dual=True`` mount one arm per ``ws.mounts`` entry at its ``pose``:
    0.700 m separation, 0.220 m setback, 0° inward yaw. Each reaches 747/836
    cells; overlap 658/836, union 836/836. The below layer reaches X=0.512 m.
    One cell per arm needed a fallback IK solution. The endpoint clears the
    table, but straight interpolation from home reaches a signed gap of
    -28.32 mm to the table enlarged by 10 mm (-18.32 mm to the actual table).
    The opposite arm clears that cell in both cases. Check paths at runtime.

    Before a single-arm reach, move the idle arm from home to its ``park_q``
    (controller order, radians). Mirroring the left park would enter the free
    work area, so the parks were optimized independently. Sampled reaches clear
    the other arm by at least 19 mm at home and 30 mm at park.
    """
    table_options = _table_options(table_probability, table_size_range, table_height_range,
                                   IIWA14_STAND["height_range"], 0.)
    if dual:
        return _arm_workstation(
            .220, separation=.700, below=(-.250, .512, .600), work=(-.210, .879, .880),
            arms=(-.242, .915, .988), upper=(-.345, .909, .988), zmax=.944,
            station="iiwa14", keep_out=keep_out, flush_neighbors=flush_neighbors, table_options=table_options,
            park=((0.836065, 0.913590, 0.054134, -1.564629, 0.001816, -0.000070, 0.000230),
                  (-0.670901, 0.278032, -0.258693, -1.531056, -0.000030, -0.000030, -0.000030)),
        )
    return _arm_workstation(.245, work=(-.210, .201, .201), arms=(-.210, .894, .559),
                            upper=(-.166, .862, .525), zmax=.782,
                            station="iiwa14", keep_out=keep_out, table_options=table_options,
                            flush_neighbors=flush_neighbors)


def marvin_ccs_696_command_latency(world: SimWorld, handle: EmbodimentHandle, *, delay_s: float = .011,
                                   jitter_s: float = .002, name: str = "marvin_ccs_696_arm_latency") -> CommandLatency:
    """Return the optional lab arm delay node; pass it alongside ``handle.nodes()``.

    Uniform jitter is shared by the seven joints of each arm, independently
    across arms. Hand and gripper actuators are not selected.
    """
    bus = {"delay_s": delay_s, "jitter": {"kind": "uniform", "width_s": jitter_s}}
    return CommandLatency(world, handle.entity, {"arms.left": bus, "arms.right": bus},
                          embodiment=handle.embodiment, name=name)


def marvin_ccs_696(left: str | None = "wuji2", right: str | None = "wuji2", *, name="robot") -> Embodiment:
    """Tianji Marvin CCS 696 with a named hand family or a bare flange per side.

    Standard equal-hand rigs prefer the gated, pinned assembly. Otherwise the
    wrists use the same Link7-relative mounting and expose ``<side>_tcp`` and
    ``<side>_palm`` for Cartesian control. Standard dexterous hands have
    palms down at zero arm joint angles.

    The lab arm command path has nominal latency ≈ 11 ms (±2 ms). The asset
    does not model it. Opt in by adding the ``unienv_sim.nodes.CommandLatency``
    node returned by ``marvin_ccs_696_command_latency(world, handle)``.
    """
    from unienv_sim_assets.errors import PackageNotFound

    for family in (left, right):
        if family is not None and (family in {"wuji", "shadow4f"} or not family.replace("_", "").isalnum()):
            raise ValueError("Tianji Marvin CCS 696 requires a supported hand family name")
    if left is not None and left == right and left in _marvin.PARTS:
        try:
            minimum = {"dex3": "0.7.0", "sharpa_wave": "0.5.0", "wuji2": "0.5.0"}.get(left, "0.4.0")
            packed = _load_package(f"{_MARVIN_BODY}__{left}@^{minimum}", nc=True)
        except PackageNotFound:
            pass
        else:
            return Embodiment.from_assembled(packed, name=name)
    # Keep bare and mixed wrists on the same fitted arm plant as the packed rigs.
    body = _load_package(f"{_MARVIN_BODY}@^0.2.0", nc=True)
    if left is None and right is None:
        return Embodiment.from_assembled(body, name=name)
    parts, mounts, frames = {"body": body}, [], []
    for side, family in (("left", left), ("right", right)):
        if family is None:
            continue
        stem = "robots/parts/eefs/"
        if family in _marvin.PARTS:
            hand = _load_package(stem + _marvin.PARTS[family][side == "right"])
        else:
            try:
                sided = f"{family}_{side}"
                hand = _load_package(f"{stem}{sided}@^{_HAND_MINOR.get(sided, '0.1')}")
            except PackageNotFound:
                hand = _load_package(f"{stem}{family}@^{_HAND_MINOR.get(family, '0.1')}")
        if hand.interface is None or hand.interface.role != "eef":
            raise ValueError(f"{hand.name!r} is not an EEF part")
        key, prefix, at = f"eef_{side}", f"{side}_g_", f"flange_{side}"
        parts[key] = hand
        flange, mount = body.interface.frames[at], hand.interface.frames["mount"]
        mounts.append(Mount(key, "body", at, _marvin.wrist_pose(family, side), prefix,
                            exclude=((flange.link, prefix + mount.link),
                                     (f"{side}_Link6_{side[0].upper()}", prefix + mount.link))))
        link, pose = _marvin.control_frame(hand, family, side)
        frames.extend(Frame(f"{side}_{alias}", prefix + link, pose) for alias in ("palm", "tcp"))
    recipe = Composition("body", parts, tuple(mounts), tuple(frames), interface=body.interface)
    asset = Asset.compose(recipe, name=name)
    return Embodiment.from_assembled(asset, name=name)
