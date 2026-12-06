"""Structured overrides on top of an imported asset, like Genesis's surface / material objects.

An ``AssetOverrides`` patches the IR after import: every field left ``None`` keeps the imported
value. Targets are addressed by name or by a regular expression (a key starting with ``"re:"``),
e.g. ``links={"re:finger_.*": LinkOverride(friction=1.2)}``. Overrides are plain data: they
serialize to and from JSON with the rest of the SceneSpec.

Scalar physical properties may be distributions (``Value[...]``); those are sampled per
environment by the core like any SceneSpec field and applied through the world's components
(e.g. ``BodyProperties``) at the spec's ``resample_on`` time. Structural overrides (geometry,
joint types, added frames) are build-time only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from ..scene.dist import Value
from ..scene.spec import Pose, Vec3
from .ir import CollisionFilter, Frame, Geometry, JointLimits, PBRMaterial


@dataclass
class MaterialOverride:
    """Patch of a ``PBRMaterial``; ``None`` keeps the imported value. Texture fields take file paths
    (or a ``Choice`` of paths for per-environment textures)."""
    base_color: Optional[Value[Tuple[float, float, float, float]]] = None
    base_color_texture: Optional[Value[str]] = None
    metallic: Optional[Value[float]] = None
    roughness: Optional[Value[float]] = None
    metallic_roughness_texture: Optional[Value[str]] = None
    normal_texture: Optional[Value[str]] = None
    occlusion_texture: Optional[Value[str]] = None
    emissive: Optional[Value[Tuple[float, float, float]]] = None
    emissive_texture: Optional[Value[str]] = None


@dataclass
class LinkOverride:
    mass: Optional[Value[float]] = None
    com: Optional[Vec3] = None
    #: (ixx, iyy, izz, ixy, ixz, iyz); ``None`` keeps it (scaled with mass when only mass changes).
    inertia: Optional[Tuple[float, float, float, float, float, float]] = None
    #: Applied to every collision geom of the link.
    friction: Optional[Value[float]] = None
    restitution: Optional[Value[float]] = None
    #: Applied to every visual geom of the link.
    material: Optional[MaterialOverride] = None


@dataclass
class GeomOverride:
    """Patch of one visual or collision geom, addressed as ``"link/geom"`` (or ``"re:..."``)."""
    geometry: Optional[Geometry] = None
    origin: Optional[Pose] = None
    material: Optional[MaterialOverride] = None
    friction: Optional[Value[float]] = None
    restitution: Optional[Value[float]] = None
    groups: Optional[Tuple[str, ...]] = None
    enabled: Optional[bool] = None


@dataclass
class JointOverride:
    limits: Optional[JointLimits] = None
    damping: Optional[Value[float]] = None
    friction: Optional[Value[float]] = None
    armature: Optional[Value[float]] = None
    default_position: Optional[Value[float]] = None


@dataclass
class ActuatorOverride:
    """Patch of the actuator on a joint (addressed by joint name); created if the joint has none
    and ``kind`` is given."""
    kind: Optional[str] = None
    kp: Optional[Value[float]] = None
    kd: Optional[Value[float]] = None
    effort_limit: Optional[float] = None
    velocity_limit: Optional[float] = None
    ctrl_range: Optional[Tuple[float, float]] = None


@dataclass
class AssetOverrides:
    links: Mapping[str, LinkOverride] = field(default_factory=dict)
    geoms: Mapping[str, GeomOverride] = field(default_factory=dict)
    joints: Mapping[str, JointOverride] = field(default_factory=dict)
    actuators: Mapping[str, ActuatorOverride] = field(default_factory=dict)
    #: Frames to add (TCPs, camera mounts).
    add_frames: Sequence[Frame] = ()
    #: Merged into the imported filter (groups extended, pairs added).
    collision_filter: Optional[CollisionFilter] = None
    #: Uniform scale of the whole asset.
    scale: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        """JSON-safe patch, using the same distribution and geometry tags as SceneSpec."""
        from ..scene._codec import encode

        return encode(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AssetOverrides":
        from ..scene._codec import decode

        return decode(data, cls)


def apply_overrides(ir: "AssetIR", overrides: AssetOverrides) -> Tuple["AssetIR", Tuple["Diagnostic", ...]]:  # noqa: F821
    """Apply the build-time part of ``overrides`` to ``ir`` (a new IR; the input is unchanged).
    Distribution-valued fields are left for the core's per-environment sampling. A key that matches
    nothing is a warning diagnostic (a likely typo), never silent."""
    raise NotImplementedError
