"""Bind observation paths and controller metadata at construction, not at step time."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from unienv_interface.space import BoxSpace, DictSpace
from unienv_sim.state.kinematics import compose_pose, relative_pose

from .motion import canonical_quat, rotation_delta, rotation_vector

Path = str | tuple[str, ...]


def _path(path):
    return (path,) if isinstance(path, str) else tuple(path)


def _read(tree, path):
    for key in path:
        tree = tree[key]
    return tree


@dataclass(frozen=True)
class PoseObservation:
    """Read ``(N,7)`` or a LinkPoseNode's split pose; ``index`` selects a link in ``(N,L,…)``.

    For a base-frame source provide its world-frame base pose separately in the ObsMap.
    """

    path: Path
    index: int | None = None
    frame: str | None = None  # default: use observation metadata, otherwise world

    def bind(self, space, n):
        path = _path(self.path)
        leaf = _read(space, path)
        split = isinstance(leaf, DictSpace)
        source = leaf["position"] if split else leaf
        frame = self.frame or source.metadata.get("frame", "world")
        if frame not in {"world", "base"}:
            raise ValueError(f"Unsupported pose frame {frame!r} at {path!r}")
        orientation = leaf["orientation"] if split else source
        if orientation.metadata.get("rotation", "quat_wxyz") != "quat_wxyz":
            raise ValueError(f"Expected wxyz quaternion orientation at {path!r}")
        index = self.index
        if index is None and len(source.shape) == 3 and source.shape[1] == 1:
            index = 0
        for box, width in ((source, 3), (orientation, 4)) if split else ((source, 7),):
            valid = (box.shape == (n, width) if index is None else
                     len(box.shape) == 3 and box.shape[0] == n and box.shape[2] == width
                     and 0 <= index < box.shape[1])
            if not valid:
                raise ValueError(f"Invalid batched pose shape at {path!r}: {box.shape}, link index {index}")
        return _PoseReader(path, index, split, frame), source.dtype


@dataclass(frozen=True)
class _PoseReader:
    path: tuple[str, ...]
    index: int | None
    split: bool
    frame: str

    def __call__(self, xp, observation):
        data = _read(observation, self.path)
        data = xp.concat((data["position"], data["orientation"]), axis=-1) if self.split else data
        return data if self.index is None else data[:, self.index]


def _pose(path):
    return path if isinstance(path, PoseObservation) else PoseObservation(path)


@dataclass(frozen=True)
class ObsMap:
    """Paths used by the program. ``base`` and ``gripper`` are keyed by arm; poses are world-frame
    unless declared otherwise. ``slots`` seed per-episode pose slots from the initial observation.

    ``required_leaves`` declares any privileged leaves the environment builder must expose; the
    policy itself never reads simulator state. Fn and Check callbacks receive observation data only.
    """

    tcp: Mapping[str, Path | PoseObservation] = field(default_factory=dict)
    base: Mapping[str, Path | PoseObservation] = field(default_factory=dict)
    gripper: Mapping[str, Path] = field(default_factory=dict)
    slots: Mapping[str, Path | PoseObservation] = field(default_factory=dict)
    required_leaves: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class ActionMap:
    """Name the arms in each controller action leaf, in its metadata ``links`` order.

    ``{(): ('arm',)}`` is the default for a single EEF Box. Controller leaves may be nested
    paths. An integrated gripper uses the first arm name for its observed joint positions;
    pose phases can set all those absolute targets to one value or pass one per joint.
    A separate, normalized gripper action uses ``grippers={path: arm}`` and does
    not require an observation unless the program must hold an initial command.
    Repeat-only programs need no motion bindings.
    """

    controllers: Mapping[Path, tuple[str, ...]] = field(default_factory=lambda: {(): ("arm",)})
    grippers: Mapping[Path, str] = field(default_factory=dict)

    def bind_grippers(self, action_space, n):
        outputs = []
        for path, arm in self.grippers.items():
            path = _path(path)
            box = _read(action_space, path)
            if (not isinstance(box, BoxSpace) or box.shape != (n, 1)
                    or box.metadata.get("control") != "gripper" or box.metadata.get("mode") != "absolute"
                    or box.metadata.get("normalized") is not True):
                raise ValueError(f"Expected one normalized gripper action at {path!r}")
            outputs.append((path, arm, box.dtype))
        return tuple(outputs)

    def bind(self, action_space, n):
        codecs = []
        for path, names in self.controllers.items():
            path, names = _path(path), tuple(names)
            box = _read(action_space, path)
            meta = box.metadata
            mode, frame, rotation = (meta.get(k) for k in ("mode", "frame", "rotation"))
            if (not isinstance(box, BoxSpace) or meta.get("control") != "eef_pose"
                    or mode not in {"absolute", "delta"} or frame not in {"base", "world"}
                    or rotation not in {"quat_wxyz", "axis_angle"}):
                raise ValueError(f"Expected EEF pose controller metadata at action path {path!r}")
            width = 7 if rotation == "quat_wxyz" else 6
            grip = len(meta.get("gripper_joints") or ())
            links = meta.get("links")
            home = meta.get("home_joints")
            if (not names or (links is not None and len(links) != len(names))
                    or box.shape != (n, len(names) * width + grip + bool(home))
                    or (grip and meta.get("gripper_mode") != "absolute")):
                raise ValueError(f"Controller layout at {path!r} does not match arms {names!r}")
            codecs.append(_Codec(path, names, mode, frame, rotation, grip, home, box.dtype))
        return tuple(codecs)


@dataclass(frozen=True)
class _Codec:
    path: tuple[str, ...]
    arms: tuple[str, ...]
    mode: str
    frame: str
    rotation: str
    grip: int
    home: Mapping | None
    dtype: object

    def encode(self, xp, cmd, tcp, base, grip):
        if self.frame == "base":
            cmd = relative_pose(base, cmd, xp)
            if self.mode == "delta":
                tcp = relative_pose(base, tcp, xp)
        pos, quat = cmd[..., :3], cmd[..., 3:]
        if self.mode == "delta":
            pos = pos - tcp[..., :3]
            quat = rotation_delta(xp, tcp[..., 3:], quat)
        else:
            quat = canonical_quat(xp, quat)
        if self.rotation == "axis_angle":
            quat = rotation_vector(xp, quat)
        pose = xp.concat((pos, quat), axis=-1).reshape(cmd.shape[0], -1)
        return xp.astype(xp.concat((pose, grip), axis=-1) if self.grip else pose, self.dtype, copy=False)


def _world_tcp(xp, read, observation, base):
    tcp = read(xp, observation)
    return compose_pose(base, tcp, xp) if read.frame == "base" else tcp
