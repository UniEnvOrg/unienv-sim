"""Generic nodes, written once against the World interface (``state()``, ``write_state``,
``set_joint_targets``, ``index``) and the render pipeline, so they work on every backend.
A backend may replace one with a native override held to the same contract.

Spaces are final after ``after_reload`` (when the world has compiled and ``index`` is known).
"""

from __future__ import annotations

from typing import Any, Literal, Optional, Sequence

from unienv_interface.world import WorldNode

from ..world.sim_world import JointTargetKind, SimWorld


class JointStateNode(WorldNode):
    """Observation: ``joint_position`` and ``joint_velocity`` (N, J) of the selected joints of ``entity``
    (canonical order; ``joints``: names or regexes, ``None``: all movable joints). Metadata: joint names,
    units (rad / m)."""

    def __init__(self, world: SimWorld, name: str, entity: str, joints: Optional[Sequence[str]] = None):
        raise NotImplementedError


class LinkPoseNode(WorldNode):
    """Observation: ``position`` (N, L, 3) and ``orientation`` (N, L, 4, wxyz) of links or frames of
    ``entity`` in ``frame`` ("world" or "base")."""

    def __init__(self, world: SimWorld, name: str, entity: str, links: Sequence[str],
                 frame: Literal["world", "base"] = "world"):
        raise NotImplementedError


class RootPoseNode(WorldNode):
    """Observation: ``pose`` (N, 7) and ``twist`` (N, 6) of an entity's root, world frame."""

    def __init__(self, world: SimWorld, name: str, entity: str):
        raise NotImplementedError


class JointTargetNode(WorldNode):
    """Action: joint targets (N, J) for the selected joints of ``entity``, applied through
    ``set_joint_targets``. ``normalized``: actions in [-1, 1] mapped to joint ranges. Action metadata
    states control="joint", mode="absolute" or "delta", units."""

    def __init__(self, world: SimWorld, name: str, entity: str, joints: Optional[Sequence[str]] = None,
                 kind: JointTargetKind = "position", mode: Literal["absolute", "delta"] = "absolute",
                 normalized: bool = False):
        raise NotImplementedError


class CameraNode(WorldNode):
    """Observation: the outputs of one camera of the SceneSpec (e.g. ``rgb`` (N, H, W, 3) uint8,
    ``depth`` (N, H, W) float metres, ``seg`` (N, H, W) int), from the render pipeline, which picks the
    renderer per output (CameraSpec.outputs). Metadata: image / depth metadata, ``source`` (camera name),
    ``renderer``, intrinsics; ``seg`` carries the id -> name labels. Rendered every ``period`` seconds."""

    def __init__(self, world: SimWorld, name: str, camera: str, outputs: Optional[Sequence[str]] = None):
        raise NotImplementedError
