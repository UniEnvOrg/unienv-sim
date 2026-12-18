"""The asset intermediate representation (IR): one simulator-independent model of a robot or object.

Every file format is an import or export target of this IR. The canonical on-disk form
is the IR itself as JSON (``to_dict`` / ``from_dict``) plus the mesh and texture files it
references: lossless, with no sidecar. USD is the main export format; backends get generated
exports (MJCF through mjSpec for MuJoCo, URDF + GLB for Genesis / PyRoki / cuRobo, USD for Isaac).

Canonical order: ``AssetIR.joints`` and ``AssetIR.links`` are in depth-first tree order as
authored. That order defines joint / body order in the state for every backend.
All quantities are SI; poses are relative to the parent link (joints) or the link (geoms).
"""

from __future__ import annotations

import hashlib
import json
from math import isfinite
from .mesh_options import MeshImport

from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any, Literal, Mapping, Optional, Tuple, Union

from ..scene.spec import Pose, Vec3

RGBA = Tuple[float, float, float, float]


# ---------------------------------------------------------------- geometry
@dataclass(frozen=True)
class SourceLocation:
    """Authored source coordinates (one-based line and column, when known)."""
    file: Optional[str] = None
    line: Optional[int] = None
    column: Optional[int] = None
    element_path: Optional[str] = None


@dataclass(frozen=True)
class Box:
    size: Vec3                     # full extents (m)

@dataclass(frozen=True)
class Sphere:
    radius: float

@dataclass(frozen=True)
class Capsule:
    radius: float
    length: float                  # cylinder part, along local z

@dataclass(frozen=True)
class Cylinder:
    radius: float
    length: float                  # along local z

@dataclass(frozen=True)
class Ellipsoid:
    radii: Vec3


@dataclass(frozen=True)
class Plane:
    size: Tuple[float, float] = (0.0, 0.0)   # 0: infinite

@dataclass(frozen=True)
class Mesh:
    """A mesh resolved relative to the asset. Readers map glTF Y-up into IR Z-up."""
    path: str
    scale: Vec3 = (1.0, 1.0, 1.0)
    #: Optional reference frame in the source mesh; its inverse is applied before scale.
    reference: Pose = field(default_factory=Pose)
    #: MuJoCo mesh inertia integration mode when authored; independent of the collision approximation.
    inertia_mode: Optional[Literal["convex", "exact", "legacy", "shell"]] = None

@dataclass(frozen=True)
class TriangleMesh:
    """Inline triangles in geometry coordinates (e.g. points on a USD Mesh prim)."""
    vertices: Tuple[Vec3, ...]
    faces: Tuple[Tuple[int, int, int], ...]
    #: Optional per-face-corner attributes, aligned with faces and winding.
    normals: Tuple[Tuple[Vec3, Vec3, Vec3], ...] = ()
    texcoords: Tuple[Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]], ...] = ()


Geometry = Union[Box, Sphere, Capsule, Cylinder, Ellipsoid, Plane, Mesh, TriangleMesh]


# ---------------------------------------------------------------- materials
@dataclass(frozen=True)
class TextureSample:
    """A static, repeat-wrapped sample for one PBR input.

    ``field`` identifies the existing material texture path. ``fallback`` is
    the source sampler's value when it has no image. ``uv`` maps the exported
    mesh's UV to the source sampler (two affine rows, with translation last).
    """
    field: str
    channel: Literal["rgb", "r", "g", "b", "a"]
    uv: Tuple[float, float, float, float, float, float] = (1., 0., 0., 0., 1., 0.)
    scale: RGBA = (1., 1., 1., 1.)
    bias: RGBA = (0., 0., 0., 0.)
    srgb: bool = False
    fallback: Optional[RGBA] = None


@dataclass(frozen=True)
class PBRMaterial:
    """glTF metallic-roughness material. Texture paths are resolved relative to the asset."""
    name: str = ""
    base_color: RGBA = (1.0, 1.0, 1.0, 1.0)
    base_color_texture: Optional[str] = None
    metallic: float = 0.0
    roughness: float = 1.0
    metallic_roughness_texture: Optional[str] = None   # glTF packing: G = roughness, B = metallic
    normal_texture: Optional[str] = None
    occlusion_texture: Optional[str] = None
    emissive: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    emissive_texture: Optional[str] = None
    alpha_mode: Literal["opaque", "mask", "blend"] = "opaque"
    alpha_cutoff: float = 0.5
    #: Separate single-channel inputs for sources that have not packed glTF textures.
    metallic_texture: Optional[str] = None
    roughness_texture: Optional[str] = None
    opacity_texture: Optional[str] = None
    source: Optional[SourceLocation] = field(default=None, compare=False)
    #: Explicit opt-in for meaning-changing bakes; currently only emissive.
    bake: Mapping[Literal["emissive"], bool] = field(default_factory=dict, hash=False)
    #: Derived MuJoCo classic specular, shininess and reflectance (unitless).
    classic: Optional[Tuple[float, float, float]] = None
    texture_samples: Tuple[TextureSample, ...] = ()
    #: Optical transmission is independent of alpha (surface coverage).
    transmission: float = 0.
    ior: float = 1.5

    def __post_init__(self):
        if not 0. <= self.transmission <= 1.:
            raise ValueError("PBRMaterial.transmission must be in [0, 1]")
        if not isfinite(self.ior) or self.ior < 1.:
            raise ValueError("PBRMaterial.ior must be finite and at least 1")
        if self.bake.keys() - {"emissive"} or any(type(value) is not bool for value in self.bake.values()):
            raise ValueError("PBRMaterial.bake accepts only {'emissive': bool}")


@dataclass(frozen=True)
class VisualGeom:
    name: str
    geometry: Geometry
    origin: Pose = field(default_factory=Pose)
    #: ``None``: the material embedded in the mesh file (GLB), or a neutral default.
    material: Optional[PBRMaterial] = None
    source: Optional[SourceLocation] = field(default=None, compare=False)


@dataclass(frozen=True)
class ContactParams:
    """Per-geom contact parameters; ``None`` keeps the backend default."""
    friction: Optional[float] = None
    restitution: Optional[float] = None
    #: Backend-specific extras, e.g. {"mujoco": {"solref": [...], "condim": 4}}.
    backends: Mapping[str, Mapping[str, object]] = field(default_factory=dict)


@dataclass(frozen=True)
class CollisionGeom:
    name: str
    geometry: Geometry
    origin: Pose = field(default_factory=Pose)
    contact: ContactParams = field(default_factory=ContactParams)
    #: Collision groups this geom belongs to (see CollisionFilter).
    groups: Tuple[str, ...] = ()
    #: Mesh collision representation requested by the source or importer.
    mesh_approximation: Optional[Literal["convex_hull", "convex_decomposition", "mesh"]] = None
    source: Optional[SourceLocation] = field(default=None, compare=False)


# ---------------------------------------------------------------- kinematics and dynamics
@dataclass(frozen=True)
class Inertial:
    mass: float
    com: Vec3 = (0.0, 0.0, 0.0)
    #: Inertia tensor about the COM in the link frame: (ixx, iyy, izz, ixy, ixz, iyz).
    inertia: Tuple[float, float, float, float, float, float] = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    #: Whether it came from the file or was recomputed from collision geometry.
    source: Literal["file", "computed"] = "file"


# Positive inertial floor used by the floating_6dof rails, and for otherwise
# massless links where a solver requires explicit positive mass properties.
MINIMAL_LINK_INERTIAL = Inertial(0.001, inertia=(1e-6, 1e-6, 1e-6, 0., 0., 0.))


@dataclass(frozen=True)
class Link:
    name: str
    inertial: Optional[Inertial] = None
    visuals: Tuple[VisualGeom, ...] = ()
    collisions: Tuple[CollisionGeom, ...] = ()
    source: Optional[SourceLocation] = field(default=None, compare=False)
    #: Fraction of gravity cancelled at the link's COM (MJCF gravcomp).
    gravity_compensation: float = 0.0
    #: Explicitly massless fixed-joint link: generated solvers use the common floor.
    fixed_massless: bool = False


@dataclass(frozen=True)
class JointLimits:
    lower: float
    upper: float
    effort: Optional[float] = None
    #: Physical joint speed cap, not a planner or actuator target clamp.
    velocity: Optional[float] = None
    #: Optional planning-only speed bound in m/s or rad/s. Never sent to physics.
    planning_velocity: Optional[float] = None
    #: Exact signed clamp for asymmetric actuator-routed gravity compensation.
    effort_range: Optional[Tuple[float, float]] = None


JointType = Literal["revolute", "continuous", "prismatic", "fixed", "spherical", "floating", "planar"]
SCALAR_JOINT_TYPES = frozenset({"revolute", "continuous", "prismatic"})


@dataclass(frozen=True)
class Joint:
    name: str
    type: JointType
    parent: str
    child: str
    origin: Pose = field(default_factory=Pose)     # child frame at default_position, in the parent link frame
    axis: Vec3 = (0.0, 0.0, 1.0)
    limits: Optional[JointLimits] = None
    damping: float = 0.0
    friction: float = 0.0  # Coulomb effort magnitude: N (slide), N*m (hinge).
    armature: float = 0.0  # Added joint-space inertia: kg (slide), kg*m^2 (hinge).
    default_position: float = 0.0
    #: Pivot in the child frame; motion is about this point, relative to default_position.
    pivot: Vec3 = (0.0, 0.0, 0.0)
    source: Optional[SourceLocation] = field(default=None, compare=False)
    #: Route body gravity compensation through this joint's actuator force clamp.
    actuator_gravity_compensation: bool = False
    #: Passive linear spring k*(springref - q), independent of any actuator.
    #: Scalar joints only; stiffness is N·m/rad or N/m, springref is rad or m.
    stiffness: float = 0.0
    springref: float = 0.0
    #: Dry friction should hold a resting part. Backends with soft friction
    #: constraints should stiffen them, without raising the breakaway effort.
    friction_hold: bool = False


@dataclass(frozen=True)
class Frame:
    """A named frame that is not a body (MJCF site, TCP, camera mount, contact pad)."""
    name: str
    link: str
    origin: Pose = field(default_factory=Pose)
    source: Optional[SourceLocation] = field(default=None, compare=False)


@dataclass(frozen=True)
class PIDDrive:
    """PID in transmission coordinates with zero state on reset.

    The derivative is on feedback, integral is updated before computing
    force, and slew limits the clamped setpoint after the first step. imax
    bounds the *force contribution*, not the raw accumulated error.
    """
    kp: float
    ki: float
    kd: float
    imax: Optional[float] = None
    slewmax: Optional[float] = None
    force_range: Optional[Tuple[float, float]] = None
    law: Literal["integrate_then_force_zero_reset"] = "integrate_then_force_zero_reset"

    def __post_init__(self):
        limits = tuple(x for x in (self.imax, self.slewmax) if x is not None)
        if (self.law != "integrate_then_force_zero_reset"
                or any(not isfinite(v) or v < 0 for v in (self.kp, self.ki, self.kd, *limits))
                or (self.force_range is not None and (len(self.force_range) != 2 or not all(map(isfinite, self.force_range))
                                                     or self.force_range[0] >= self.force_range[1]))):
            raise ValueError("PID law requires finite nonnegative gains and clamps and an ordered finite force range")

    @property
    def state_size(self):
        return int(bool(self.ki)) + int(self.slewmax is not None)


@dataclass(frozen=True)
class Actuator:
    """A joint actuator with physical gains (kp in N*m/rad or N/m, kd in N*m*s/rad or N*s/m)."""
    name: str
    joint: str
    kind: Literal["position", "velocity", "effort", "pid"]
    kp: float = 0.0
    kd: float = 0.0
    effort_limit: Optional[float] = None
    velocity_limit: Optional[float] = None
    #: Control range in transmission coordinates (gear * joint position/velocity for servos).
    ctrl_range: Optional[Tuple[float, float]] = None
    gear: float = 1.0
    #: Fixed force gain for effort control, before applying gear.
    effort_gain: float = 1.0
    #: Multiplier on the native control input for affine servos (before comparing to joint length/velocity).
    control_scale: float = 1.0
    #: Constant generalized effort added by the drive, after applying gear.
    effort_bias: float = 0.0
    source: Optional[SourceLocation] = field(default=None, compare=False)
    #: Original fixed-tendon transmission, when imported alongside its scalar reduction.
    tendon: Optional[str] = None
    pid: Optional[PIDDrive] = None

    def __post_init__(self):
        if (self.kind == "pid") != (self.pid is not None):
            raise ValueError("PID configuration must be present exactly for a PID actuator")

    @property
    def command_kind(self) -> Literal["position", "velocity", "effort"]:
        return "position" if self.kind == "pid" else self.kind


@dataclass(frozen=True)
class EqualitySolverParameters:
    """Authored MJCF equality reference and impedance (not contact tuning).

    Keep the native tuple convention, including the direct negative ``solref``
    form. Backends with a different constraint law do not infer equivalents.
    """
    solref: Tuple[float, float]
    solimp: Tuple[float, float, float, float, float]


@dataclass(frozen=True)
class FixedSumDrive:
    """Authored scalar position servo in actuator coordinates, x = gear * sum(c*q).

    Kept separate from joint-indexed Actuator rows: no individual output joint
    can stand in for this transmission. Discovery does not confer support.
    """

    name: str
    tendon: str
    terms: Tuple[Tuple[str, float], ...]
    gear: float
    kp: float
    kd: float = 0.
    ctrl_range: Optional[Tuple[float, float]] = None
    force_range: Optional[Tuple[float, float]] = None
    source: Optional[SourceLocation] = field(default=None, compare=False)

    def __post_init__(self):
        terms = dict(self.terms)
        if (not self.name or not self.tendon or len(terms) != len(self.terms) or len(terms) < 2
                or any(not name or not isfinite(coef) or coef == 0 for name, coef in self.terms)
                or not all(map(isfinite,(self.gear,self.kp,self.kd))) or not self.gear or self.kp <= 0 or self.kd < 0
                or any(len(r) != 2 or not all(map(isfinite,r)) or r[0] >= r[1]
                       for r in (self.ctrl_range,self.force_range) if r is not None)):
            raise ValueError('FixedSumDrive requires independent named terms, finite nonzero gear and valid servo gains/ranges')


@dataclass(frozen=True)
class SpatialTendonWrap:
    """A named native routing element, in path order (not a joint coefficient)."""

    kind: Literal['site', 'sphere', 'cylinder']
    name: str
    side_site: Optional[str] = None

    def __post_init__(self):
        if (self.kind not in ('site', 'sphere', 'cylinder') or not self.name
                or self.side_site == '' or (self.kind == 'site' and self.side_site is not None)):
            raise ValueError('Expected a named site or a named native wrap geometry with an optional side site')


@dataclass(frozen=True)
class SpatialTendonDrive:
    """Native routed scalar servo, x = signed gear * cable length (metres).

    This describes the command and checked routing topology only. The native
    MJCF still owns wrap geometry, tendon dynamics, springs and equalities.
    """

    name: str
    tendon: str
    route: Tuple[SpatialTendonWrap, ...]
    gear: float
    kp: float
    kd: float = 0.
    ctrl_range: Optional[Tuple[float, float]] = None
    force_range: Optional[Tuple[float, float]] = None
    source: Optional[SourceLocation] = field(default=None, compare=False)

    def __post_init__(self):
        if (not self.name or not self.tendon or len(self.route) < 2
                or self.route[0].kind != 'site' or self.route[-1].kind != 'site'
                or not all(map(isfinite, (self.gear, self.kp, self.kd))) or not self.gear or self.kp <= 0 or self.kd < 0
                or any(len(r) != 2 or not all(map(isfinite, r)) or r[0] >= r[1]
                       for r in (self.ctrl_range, self.force_range) if r is not None)):
            raise ValueError('SpatialTendonDrive requires a site-ended path, finite nonzero gear and valid servo gains/ranges')


@dataclass(frozen=True)
class JointCoupling:
    """``follower = multiplier * leader + offset`` (mimic joints, coupled fingers), stated explicitly
    because importers honour URDF ``<mimic>`` inconsistently."""
    follower: str
    leader: Optional[str]             # None: constrain follower to the constant offset
    multiplier: float = 1.0
    offset: float = 0.0
    source: Optional[SourceLocation] = field(default=None, compare=False)
    solver_parameters: Optional[EqualitySolverParameters] = None


@dataclass(frozen=True)
class LoopClosure:
    """Closes a kinematic loop (e.g. a four-bar gripper linkage) by constraining two frames to coincide."""
    name: str
    link_a: str
    link_b: str
    anchor_a: Pose = field(default_factory=Pose)
    anchor_b: Pose = field(default_factory=Pose)
    kind: Literal["point", "weld"] = "point"
    source: Optional[SourceLocation] = field(default=None, compare=False)
    solver_parameters: Optional[EqualitySolverParameters] = None


@dataclass(frozen=True)
class Tendon:
    """A fixed (joint-space) tendon: ``length = sum(coef * q_joint)``; spatial tendons are backend-specific."""
    name: str
    joints: Tuple[Tuple[str, float], ...]
    stiffness: float = 0.0
    damping: float = 0.0
    range: Optional[Tuple[float, float]] = None
    #: Rest-length interval (a point for an ordinary spring).
    spring_length: Optional[Tuple[float, float]] = None
    source: Optional[SourceLocation] = field(default=None, compare=False)

    def joint_terms(self) -> Mapping[str, float]:
        """Sum repeated axes and omit exact cancellations, in authored order."""
        terms: dict[str, float] = {}
        for name, coefficient in self.joints:
            terms[name] = terms.get(name, 0.) + coefficient
        return {name: coefficient for name, coefficient in terms.items() if coefficient}


@dataclass(frozen=True)
class CollisionFilter:
    """Explicit collision filtering, translated by each exporter.

    ``groups``: named groups of links; geoms can also join groups directly (``CollisionGeom.groups``).
    ``group_exclusions``: pairs of groups that never collide. ``exclude_pairs``: link pairs that never
    collide. Importers convert an asset's own bitmasks (MJCF contype / conaffinity, ``<exclude>``)
    into these. MJCF uses one group per complete (type, affinity) signature, not
    per bit. Groups are excluded exactly when both directed mask tests fail.
    """
    groups: Mapping[str, Tuple[str, ...]] = field(default_factory=dict)
    group_exclusions: Tuple[Tuple[str, str], ...] = ()
    exclude_pairs: Tuple[Tuple[str, str], ...] = ()
    #: Whether links connected by a joint collide (most simulators: no).
    parent_child_collisions: bool = False


@dataclass(frozen=True)
class Provenance:
    source_path: str
    source_format: str
    source_hash: str
    importer: str
    importer_version: str
    mesh: Optional[MeshImport] = None


def find_scene_base(root, links, joints):
    """Return the unique free root joint of an otherwise anchored scene tree."""
    if any(link.name == root and link.inertial is not None for link in links):
        return None
    free = [joint for joint in joints if joint.type == 'floating']
    if len(free) != 1 or free[0].parent != root:
        return None
    base, = free
    moving = {base.child}
    # Canonical joints are in parent-before-child order.
    for joint in joints:
        if joint.parent in moving:
            moving.add(joint.child)
        elif joint is not base and joint.type != 'fixed':
            return None
    return base, frozenset(moving)


@dataclass(frozen=True)
class AssetIR:
    """One robot or object. ``root`` is the root link; ``links`` / ``joints`` are in canonical order."""
    name: str
    root: str
    links: Tuple[Link, ...]
    joints: Tuple[Joint, ...] = ()
    frames: Tuple[Frame, ...] = ()
    actuators: Tuple[Actuator, ...] = ()
    couplings: Tuple[JointCoupling, ...] = ()
    loop_closures: Tuple[LoopClosure, ...] = ()
    tendons: Tuple[Tendon, ...] = ()
    collision_filter: CollisionFilter = field(default_factory=CollisionFilter)
    #: For deformables: the cached rest mesh (tri / tet) or particle sampling, by path.
    deformable_rest: Optional[str] = None
    provenance: Optional[Provenance] = None
    #: Authored named positions of scalar joints, in canonical coordinates.
    keyframes: Mapping[str, Mapping[str, float]] = field(default_factory=dict)
    default_keyframe: Optional[str] = None
    #: Free placement of a mobile subtree inside an otherwise anchored scene.
    scene_base: Optional[str] = None
    #: JSON-compatible defaults indexed by controller name.
    controllers: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    #: Authored drives without a one-to-one joint action column.
    fixed_sum_drives: Tuple[FixedSumDrive, ...] = ()
    spatial_tendon_drives: Tuple[SpatialTendonDrive, ...] = ()
    #: Build-time welds: original joint names and baked scalar coordinates.
    frozen_joints: Mapping[str, float] = field(default_factory=dict)

    @property
    def scene_base_joint(self) -> Optional[Joint]:
        return next((j for j in self.joints if j.name == self.scene_base), None) if self.scene_base is not None else None

    @property
    def mobile_links(self) -> frozenset[str]:
        if self.scene_base is None:
            return frozenset(link.name for link in self.links)
        scene = find_scene_base(self.root, self.links, self.joints)
        if scene is None or scene[0].name != self.scene_base:
            raise ValueError(f"Invalid scene base {self.scene_base!r} for {self.name!r}")
        return scene[1]

    @property
    def anchored_links(self) -> frozenset[str]:
        return frozenset(link.name for link in self.links) - self.mobile_links

    @property
    def standalone_scene_base(self) -> Optional[Joint]:
        """Placement edge of a single actor behind an empty scene origin, if any."""
        base = self.scene_base_joint
        if base is None or self.anchored_links != {self.root}:
            return None
        root = next(link for link in self.links if link.name == self.root)
        return base if not (root.inertial or root.visuals or root.collisions) else None

    def with_pinned_scene_base(self) -> "AssetIR":
        """Audit fixture: keep all reference frames but replace free motion by a weld."""
        from dataclasses import replace

        from ._resources import replace_ir

        base = self.scene_base_joint
        if base is None:
            return self
        return replace_ir(self, scene_base=None,
                          joints=tuple(replace(j, type='fixed') if j is base else j for j in self.joints))

    @property
    def movable_joints(self) -> Tuple[Joint, ...]:
        """Joints that carry state (everything but ``fixed``), in canonical order."""
        return tuple(j for j in self.joints if j.type != "fixed")

    def content_hash(self) -> str:
        """SHA-256 of typed IR data and directly referenced file contents, excluding provenance.

        Sequence order is significant; mapping insertion order and source location are not.
        References use bundle bindings when present; otherwise they are relative to
        the source file or cwd. Unreadable references get a distinct marker.
        """
        return self._content_hash(file_hash)

    def _content_hash(self, digest_file):
        return hashlib.sha256(self._content_bytes(digest_file)).hexdigest()

    def _content_bytes(self, digest_file):
        base = Path(self.provenance.source_path).parent if self.provenance else Path.cwd()
        bound = getattr(self, "_bundle_paths", {})
        dependencies: dict[str, Optional[str]] = {}

        def encode(value):
            # Inline mesh data is mostly built-in tuples and numbers. Keep it
            # out of dataclass/ABC dispatch, but use the same JSON encoder and
            # retain the general path for subclasses (including NumPy scalars).
            cls = type(value)
            if cls is float:
                return {"$float": (value + 0.0).hex()}
            if cls is int or cls is str or cls is bool or value is None:
                return value
            if cls is tuple or cls is list:
                return [encode(v) for v in value]
            if is_dataclass(value):
                data = {}
                for f in fields(value):
                    if (isinstance(value, AssetIR) and f.name == "provenance") or not f.compare:
                        continue
                    item = getattr(value, f.name)
                    if isinstance(value, AssetIR) and f.name in (
                            "keyframes", "default_keyframe", "controllers", "fixed_sum_drives",
                            "spatial_tendon_drives", "frozen_joints") and not item:
                        continue  # preserve existing hashes when optional metadata is absent
                    if isinstance(value, PBRMaterial) and (
                            f.name == "texture_samples" and not item or
                            f.name in ("transmission", "ior") and item == f.default):
                        continue  # preserve old material hashes at portable defaults
                    if isinstance(value, Link) and f.name in ("gravity_compensation", "fixed_massless") and not item:
                        continue  # preserve hashes of links that use the defaults
                    if isinstance(value, Joint) and f.name in (
                            "actuator_gravity_compensation", "stiffness", "springref", "friction_hold") and not item:
                        continue
                    if isinstance(value, JointLimits) and f.name in ("planning_velocity", "effort_range") and item is None:
                        continue  # keep canonical hashes when neither optional limit is authored
                    if f.name in ("solver_parameters", "tendon", "pid") and item is None:
                        continue  # maintain old hashes for equalities without tuning
                    if isinstance(value, AssetIR) and f.name == "scene_base" and item is None:
                        continue  # preserve the unmarked asset's hash
                    if item and (
                        (isinstance(value, Mesh) and f.name == "path")
                        or (isinstance(value, PBRMaterial) and f.name.endswith("_texture"))
                        or (isinstance(value, AssetIR) and f.name == "deformable_rest")
                    ):
                        if item not in dependencies:
                            try:
                                dependencies[item] = digest_file(bound[item] if item in bound else base / item)
                            except (OSError, ValueError):
                                dependencies[item] = None
                        item = [item, dependencies[item]]
                    data[f.name] = encode(item)
                return [type(value).__name__, data]
            if isinstance(value, Mapping):
                return {k: encode(v) for k, v in value.items()}
            if isinstance(value, (tuple, list)):
                return [encode(v) for v in value]
            if isinstance(value, float):
                return {"$float": (value + 0.0).hex()}
            return value

        data = json.dumps(encode(self), sort_keys=True, separators=(",", ":"), allow_nan=False)
        return data.encode("utf-8")


    def to_dict(self) -> dict:
        """Plain JSON-serializable form; with the mesh / texture files it references, a lossless store."""
        from ..scene._codec import encode

        data = encode(self)
        for link in data['links']:
            if not link['fixed_massless']:
                del link['fixed_massless']
            for visual in link['visuals']:
                if (mat := visual['material']) is not None and not mat['texture_samples']:
                    del mat['texture_samples']
        for joint in data['joints']:
            if not joint['friction_hold']:
                del joint['friction_hold']
        for drive in data['actuators']:
            if drive['pid'] is None:
                del drive['pid']
        if not self.fixed_sum_drives:
            data.pop("fixed_sum_drives")
        if not self.spatial_tendon_drives:
            data.pop("spatial_tendon_drives")
        if not self.controllers:
            data.pop("controllers")
        if not self.frozen_joints:
            data.pop("frozen_joints")
        if not self.keyframes:
            data.pop("keyframes")
        if self.default_keyframe is None:
            data.pop("default_keyframe")
        if self.scene_base is None:
            # Recorded episodes fingerprint the serialized IR, not content_hash().
            data.pop("scene_base")
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "AssetIR":
        from ..scene._codec import decode

        return decode(data, cls)


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
