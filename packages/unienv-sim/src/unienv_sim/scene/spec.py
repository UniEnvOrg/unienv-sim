"""The simulator-independent scene description.

A ``SceneSpec`` says *what* is in the world: robots, objects, object slots,
deformables, cameras, lights, environment maps and Gaussian splats, plus physics
settings. It holds no reward, task or algorithm logic (those are nodes), and it is
plain data: it serializes to and from JSON / YAML.

Conventions, fixed for every backend (each backend converts to its own):
- SI units: m, kg, s, rad, N, N*m. Gains are physical (kp in N*m/rad, kd in N*m*s/rad).
- World frame Z-up, right-handed. Poses are position + quaternion ``wxyz``.
- Cameras use the OpenCV convention (x right, y down, z forward).
- Joint and body order inside an entity is the asset's canonical order (see ``assets.ir``).
- Fields typed ``Value[...]`` may hold a ``Dist``; the core samples them per environment
  from seeded streams at the time given by the spec's ``resample_on``.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field, replace
from numbers import Real
from typing import Any, Dict, Literal, Mapping, Optional, Sequence, Tuple, Union

import numpy as np

from .._quality import Quality, validate_floor
from .alternatives import Alternatives
from .dist import ResampleOn, Value
from .native import NativeElement

Vec3 = Tuple[float, float, float]
QuatWXYZ = Tuple[float, float, float, float]


@dataclass(frozen=True)
class Pose:
    """A rigid transform: ``position`` (m) and ``quat`` (w, x, y, z) in the parent frame."""
    position: Vec3 = (0.0, 0.0, 0.0)
    quat: QuatWXYZ = (1.0, 0.0, 0.0, 0.0)


AssetSourceValue = Union[str, Alternatives[str]]
#: A file, ranked files, a mapping from consumer keys to either, or a loaded Asset.
AssetSource = Union[AssetSourceValue, Mapping[str, AssetSourceValue], "Asset"]  # noqa: F821


@dataclass
class RobotSpec:
    """An articulated robot."""
    name: str
    asset: AssetSource
    base_pose: Value[Pose] = field(default_factory=Pose)
    #: Weld a standalone actor's root at ``base_pose``. For a scene asset
    #: with anchored content plus a floating actor (``scene_base``), anchor
    #: the outer scene only; the contained actor keeps its authored DoFs.
    fixed_base: bool = True
    #: A scalar or the full generalized position of a named joint (wxyz for spherical joints).
    #: Unnamed joints start at the asset's default, or the identity for multi-DOF joints.
    initial_joint_positions: Mapping[str, Value[Union[float, Tuple[float, ...]]]] = field(default_factory=dict)
    #: Patches of the asset (materials, masses, joint damping, actuator gains, added frames, ...);
    #: see ``assets.overrides.AssetOverrides``. Serialized with the scene.
    overrides: Optional["AssetOverrides"] = None  # noqa: F821
    resample_on: ResampleOn = "reset"
    #: Default semantic class for rendered links. None leaves them unclassed.
    semantic: Optional[str] = None
    #: Cancel gravity on this robot at build time. False preserves authored asset settings.
    disable_gravity: bool = False
    #: None inherits the scene's export quality for this entity.
    visual_quality: Optional[Quality] = None
    collision_quality: Optional[Quality] = None
    #: None imposes no floor; lossless prevents optimization for this role.
    min_visual_quality: Optional[Quality] = None
    min_collision_quality: Optional[Quality] = None
    #: Ramp stock joint-position commands over one update. Velocity and effort are unchanged.
    target_interpolation: Literal["linear"] | None = None

    def __post_init__(self):
        if self.target_interpolation not in (None, 'linear'):
            raise ValueError("target_interpolation must be 'linear' or None")
        validate_floor('min_visual_quality', self.min_visual_quality)
        validate_floor('min_collision_quality', self.min_collision_quality)


@dataclass
class ObjectSpec:
    """A rigid object or articulated prop.

    With ``fixed=False`` the physical root floats freely. A sole fixed or
    floating joint to an empty ``world`` link becomes a local offset from ``pose``
    to the initial root pose. Internal joints are unchanged. Use ``fixed=True`` to keep the
    authored world attachment and anchor the object in place.
    """
    name: str
    asset: AssetSource
    pose: Value[Pose] = field(default_factory=Pose)
    fixed: bool = False
    #: Local geometry scale: MuJoCo, MJWarp and Genesis require one positive uniform factor per build.
    scale: Value[Union[float, Vec3]] = 1.0
    #: Object mass in kg, replacing the density-scaled mass if supplied.
    #: Anything finer (e.g. per-link mass) goes in ``overrides``.
    mass: Optional[Value[float]] = None
    friction: Optional[Value[float]] = None
    restitution: Optional[Value[float]] = None
    overrides: Optional["AssetOverrides"] = None  # noqa: F821
    resample_on: ResampleOn = "reset"
    #: Default semantic class for rendered links. None leaves them unclassed.
    semantic: Optional[str] = None
    #: Cancel gravity on this object at build time. False preserves authored asset settings.
    disable_gravity: bool = False
    #: None inherits the scene's export quality for this entity.
    visual_quality: Optional[Quality] = None
    collision_quality: Optional[Quality] = None
    #: None imposes no floor; lossless prevents optimization for this role.
    min_visual_quality: Optional[Quality] = None
    min_collision_quality: Optional[Quality] = None
    #: OVRTX can hide primary RGB hits while keeping depth, labels and indirect lighting.
    #: Other renderers warn and leave the object visible.
    render_visibility: Literal["normal", "hidden_from_camera"] = "normal"

    def __post_init__(self):
        if self.render_visibility not in ("normal", "hidden_from_camera"):
            raise ValueError("ObjectSpec.render_visibility must be 'normal' or 'hidden_from_camera'")
        validate_floor('min_visual_quality', self.min_visual_quality)
        validate_floor('min_collision_quality', self.min_collision_quality)


SlotMode = Literal["native", "park", "reload"]


@dataclass
class ObjectSlot:
    """A place in the scene filled by one of several objects, chosen per environment.

    ``mode``:
    - ``"native"``: the backend's own per-environment assets (for example,
      MJWarp rigid variants). Requires ``"native"`` in ``PhysicsCapabilities.slot_modes``.
    - ``"park"``: every choice is built in every environment; the active one is placed,
      the others are frozen, parked apart out of reach and hidden from cameras.
    - ``"reload"``: one choice for all environments per reload (no variety within a batch).
    - ``None``: the first declared mode in ``("park", "native", "reload")``.

    In the state, the slot is one entity (the active object's fields) plus ``"choice"``,
    the index of the active choice per environment. With ``allow_empty=True``,
    writing ``choice=-1`` parks all choices in the selected rows. This is
    supported in park and native modes, not reload mode. Ordinary scene
    sampling still selects one of the authored choices.
    """
    name: str
    choices: Sequence[ObjectSpec]
    p: Optional[Sequence[float]] = None
    mode: Optional[SlotMode] = None
    pose: Value[Pose] = field(default_factory=Pose)
    resample_on: ResampleOn = "reset"
    allow_empty: bool = False


DeformableRepresentation = Literal["rod", "cloth", "volume", "particles"]
ParticleKind = Literal["liquid", "granular", "snow", "elastoplastic"]


@dataclass(frozen=True)
class Rod:
    """A straight rest centerline from the origin along +X (metres)."""
    length: float
    vertices: int


@dataclass(frozen=True)
class ClothGrid:
    """A rectangular grid centred on the origin in XY, wound toward +Z."""
    size: Tuple[float, float]
    shape: Tuple[int, int]


@dataclass(frozen=True)
class VolumeGrid:
    """A rectangular volume centred at the origin, divided into tetrahedra."""
    size: Vec3
    shape: Tuple[int, int, int]


@dataclass(frozen=True)
class ParticleBlock:
    """A rectangular seed region centred on the origin (metres)."""
    size: Vec3


DeformableSource = Union[AssetSource, Rod, ClothGrid, VolumeGrid, ParticleBlock]


@dataclass
class DeformableMaterial:
    """Physical material parameters in SI units; only those relevant to the representation are used.

    ``overrides`` holds per-backend native parameters (e.g. ``{"genesis": {...}}``), including
    the calibrated overrides produced by the calibration suite.
    """
    density: float = 1000.0
    damping: float = 0.0
    youngs_modulus: Optional[float] = None       # rods, volumes
    poisson_ratio: Optional[float] = None        # rods, volumes
    stretch_stiffness: Optional[float] = None    # cloth membrane (N/m); rod EA (N)
    shear_stiffness: Optional[float] = None      # cloth (N/m)
    bend_stiffness: Optional[float] = None       # cloth (N*m)
    thickness: Optional[float] = None            # cloth (m)
    radius: Optional[float] = None               # rod cross section or particle radius (m)
    viscosity: Optional[float] = None            # liquids (Pa*s)
    surface_tension: Optional[float] = None      # liquids (N/m)
    friction_angle: Optional[float] = None       # granular (rad)
    cohesion: Optional[float] = None             # granular (Pa)
    overrides: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    #: Reference cases, native fitted values and measured residuals, keyed by backend.
    calibration: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    #: Cloth only: full collision thickness (m). A rigid surface is one half-thickness
    #: away from the midsurface. Independent of mass/elastic thickness; replaces radius.
    contact_thickness: Optional[float] = None


@dataclass
class Attachment:
    """Bind vertices (or particle indices) at their initial rest positions in the link frame.

    The offset follows the link; an attachment does not snap vertices to its origin.
    """
    vertex_ids: Sequence[int]
    entity: str
    link: str


@dataclass
class DeformableSpec:
    """A deformable body or a particle system. Its rest mesh / particle sampling is generated
    once by the asset pipeline and cached, so every backend uses the same topology."""
    name: str
    representation: DeformableRepresentation
    asset: DeformableSource
    material: DeformableMaterial = field(default_factory=DeformableMaterial)
    pose: Value[Pose] = field(default_factory=Pose)
    #: Particles: the fixed capacity (state arrays are ``(N, max_particles, 3)`` with an ``active`` mask).
    max_particles: Optional[int] = None
    attachments: Sequence[Attachment] = ()
    self_collision: bool = False
    resample_on: ResampleOn = "reset"
    #: Default semantic class for rendered links. None leaves them unclassed.
    semantic: Optional[str] = None
    particle_kind: ParticleKind = "liquid"
    #: Number of initially active particles. Defaults to source count (authored NPZ)
    #: or max_particles (generated). Inactive slots are zeroed on reset.
    initial_particles: Optional[int] = None
    topology_seed: int = 0
    friction: Optional[float] = None
    coupling: Literal["two_way", "one_way"] = "two_way"
    color: Tuple[float, float, float, float] = (0.35, 0.55, 0.75, 1.0)
    #: ClothGrid only. Replaces color, not the mechanical material. Paths are local texture files.
    visual_material: PBRMaterial | None = None  # noqa: F821
    #: Square texture tile in rest-plane metres; required with visual_material.
    uv_tile_m: float | None = None
    #: Phase in UV tiles, measured from minimum local rest X,Y.
    uv_offset: tuple[float, float] = (0., 0.)


SegmentationLevel = Literal["entity", "link", "visual"]
#: Depth is in metres along the optical axis. Segmentation outputs are int32 ID images.
CameraOutput = Literal["rgb", "depth", "range", "position", "seg_entity", "seg_link", "seg_visual", "seg_class", "normals", "rgb_debug"]


@dataclass
class Intrinsics:
    """Pixel scale and principal point; the projection is ``CameraSpec.distortion``."""
    fx: float
    fy: float
    cx: float
    cy: float

    def cropped(self, x0: int, y0: int) -> Intrinsics:
        """Rebase at the upper-left pixel of a crop."""
        return replace(self, cx=self.cx - x0, cy=self.cy - y0)

    def scaled(self, s: float) -> Intrinsics:
        """Resize with integer pixel centres and fixed image edges."""
        if not np.isfinite(s) or s <= 0:
            raise ValueError("Camera scale must be finite and positive")
        return Intrinsics(s * self.fx, s * self.fy, s * (self.cx + .5) - .5, s * (self.cy + .5) - .5)


@dataclass(eq=False)
class Distortion:
    """Projection applied to Intrinsics. Equidistant coefficients are OpenCV fisheye k1..k4."""
    model: Literal["none", "equidistant", "brown_conrady", "inverse_brown_conrady", "rational_polynomial"] = "none"
    coefficients: Tuple[float, ...] = ()
    #: Maximum off-axis angle in degrees, within the monotonic domain.
    max_angle: Optional[float] = None
    #: H x W boolean array or path to a 1- or 8-bit grayscale PNG.
    mask: Optional[Union[str, np.ndarray]] = None

    def __post_init__(self):
        self.coefficients = tuple(self.coefficients)
        if isinstance(self.mask, list):  # JSON scene document
            self.mask = np.asarray(self.mask)

    def __eq__(self, other):
        if not isinstance(other, Distortion):
            return NotImplemented
        return (self.model == other.model and self.coefficients == other.coefficients
                and self.max_angle == other.max_angle and np.array_equal(self.mask, other.mask))

    @property
    def is_default(self) -> bool:
        return self.model == "none" and not self.coefficients and self.max_angle is None and self.mask is None


@dataclass(frozen=True)
class CameraOptics:
    """RGB optics shared by all environments of one camera.

    Exposure defaults to the scene lighting. Increasing EV100 by one halves
    linear brightness. Set both f-number and focus distance (metres) to enable
    depth of field without changing exposure, or neither for a sharp image.

    Nyx uses thin-lens blur with a 24 mm sensor height, so focal length
    is ``24 * fy / image_height`` mm. At equal fields of view and for
    subjects much farther away than the focal length, use the real
    f-number times ``24 / real_sensor_height_mm``. For exact thin-lens
    scaling also multiply by ``(S - f_real) / (S - f_sim)``, where focus
    distance S and both focal lengths are in the same units.
    """
    exposure_ev100: Optional[float] = None
    f_stop: Optional[float] = None
    focus_distance: Optional[float] = None

    def __post_init__(self):
        for name in ("exposure_ev100", "f_stop", "focus_distance"):
            value = getattr(self, name)
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, Real) or not np.isfinite(value):
                raise ValueError(f"Camera {name} must be a finite number")
            if name != "exposure_ev100" and value <= 0:
                raise ValueError(f"Camera {name} must be positive")
        if (self.f_stop is None) != (self.focus_distance is None):
            raise ValueError("Camera f_stop and focus_distance must be given together")


@dataclass
class CameraSpec:
    """A camera. ``outputs`` maps each output to the renderer that produces it
    (``"<backend>"`` or ``"<backend>.<renderer>"``, e.g. ``"genesis.nyx"``); ``None`` means the
    world's default renderer. ``"rgb_debug"`` maps to ``"overlay"`` or a renderer that declares
    ``debug_draw_separate_pass``. With ``None``, use the default renderer if it supports
    a separate debug pass, otherwise use the overlay (requires ``rgb`` and ``depth``).
    ``"range"`` is Euclidean distance in metres. ``"position"`` unprojects
    optical depth (fisheye: range) to world XYZ; its selector defaults to the
    corresponding route or the default renderer. Neither source needs publishing.
    """
    name: str
    resolution: Tuple[int, int]                  # (width, height)
    intrinsics: Union[Intrinsics, str]           # or a registered preset name
    pose: Value[Pose] = field(default_factory=Pose)
    #: Attach to a link: the pose is then relative to ``(entity, link)``.
    mount: Optional[Tuple[str, str]] = None
    outputs: Mapping[CameraOutput, Optional[str]] = field(default_factory=lambda: {"rgb": None})
    near: float = 0.01
    far: float = 100.0
    #: Render period in seconds (``None``: every control step).
    period: Optional[float] = None
    resample_on: ResampleOn = "reset"
    #: Keep the initial sample and subsequent runtime poses and optics across resets and reloads.
    runtime_control: bool = False
    distortion: Distortion = field(default_factory=Distortion)
    #: Cubemap face resolution multiplier. Ignored by native lens paths.
    oversample: float = 1.0
    optics: Optional[CameraOptics] = None

    @classmethod
    def from_sensor(cls, asset_ref, sensor, *, entity, mode=None, name=None, frame=None, **overrides):
        """Mount a package's sensor mode at its optical frame, or a grafted assembly Frame."""
        from ..cameras.calibration import sensor_camera

        return sensor_camera(asset_ref, sensor, entity=entity, mode=mode, name=name, frame=frame, **overrides)


Vec2 = Tuple[float, float]


# --- Lighting -------------------------------------------------------------------------------
# Modelled on UsdLux (USD is the main export), with physical units:
#   * DistantLight: illuminance in lux on a surface facing the light (a light at infinity has
#     no finite total power).
#   * Point, spot, rect and disk lights: total emitted power in lumens, so a light keeps its
#     brightness when its shape or radius changes.
#   * Backgrounds and dome lights: radiance in nits (cd/m^2) per texel value (or per unit of
#     ``color`` when untextured).
# Lights emit along their local -Z axis (as in USD). Colors are linear RGB.
# ``Lighting.exposure_ev100`` is the shared camera exposure that maps these units to pixels;
# renderers with unitless lights convert through it so that a grey card under the same light
# gives about the same pixel value everywhere. Lighting values are sampled per environment at
# build and reload.


@dataclass
class Light:
    """Fields shared by every light. Not used on its own: use one of the subclasses."""
    name: str
    pose: Value[Pose] = field(default_factory=Pose)
    color: Vec3 = (1.0, 1.0, 1.0)
    #: Color temperature in kelvin; when set it replaces ``color`` (converted to linear RGB).
    temperature_k: Optional[float] = None
    cast_shadows: bool = True
    #: Keep runtime light values across subsequent reloads.
    runtime_control: bool = field(default=False, kw_only=True)


@dataclass
class DistantLight(Light):
    """A light at infinity (the sun): parallel rays along the pose's -Z axis."""
    illuminance: Value[float] = 1000.0           # lux
    #: Angular diameter in degrees (the sun is about 0.53); 0 gives hard shadows.
    angle: float = 0.53


@dataclass
class PointLight(Light):
    """A sphere light; ``radius = 0`` is an ideal point light."""
    power: Value[float] = 800.0                  # lumens (about a 60 W incandescent bulb)
    radius: float = 0.0                          # m


@dataclass
class SpotLight(PointLight):
    """A sphere light restricted to a cone around the pose's -Z axis."""
    cone_angle: float = 45.0                     # half-angle, degrees
    #: 0 is a hard cone edge; 1 fades from the axis to the edge.
    cone_softness: float = 0.0


@dataclass
class RectLight(Light):
    """A one-sided rectangular area light in the pose's XY plane, emitting along -Z."""
    power: Value[float] = 800.0                  # lumens
    size: Vec2 = (0.5, 0.5)                      # m, along local X and Y


@dataclass
class DiskLight(Light):
    """A one-sided disk area light in the pose's XY plane, emitting along -Z."""
    power: Value[float] = 800.0                  # lumens
    radius: float = 0.25                         # m


AnyLight = Union[DistantLight, SpotLight, PointLight, RectLight, DiskLight]


@dataclass
class Gradient:
    """A vertical sky gradient (linear RGB): zenith to horizon above, horizon to ground below."""
    zenith: Vec3 = (0.25, 0.45, 0.85)
    horizon: Vec3 = (0.8, 0.85, 0.9)
    ground: Vec3 = (0.3, 0.28, 0.25)


@dataclass
class Background:
    """What camera rays that hit nothing see (a skybox). Exactly one of ``color``, ``gradient`` or
    ``texture``. It never lights the scene; use a ``DomeLight`` for that."""
    color: Optional[Vec3] = None
    gradient: Optional[Gradient] = None
    #: An image file: lat-long (equirectangular) by default, or a cubemap cross.
    texture: Optional[Value[str]] = None
    layout: Literal["latlong", "cubemap"] = "latlong"
    rotation: Value[float] = 0.0                 # about +Z, rad
    intensity: Value[float] = 1.0                # nits per texel value / color unit

    def __post_init__(self):
        if sum(x is not None for x in (self.color, self.gradient, self.texture)) != 1:
            raise ValueError("Background needs exactly one of color, gradient or texture")


@dataclass
class DomeLight:
    """Image-based lighting from a surrounding environment (an HDRI), or a uniform sky without a
    texture (equivalent to an ambient term). With ``visible`` and no ``Lighting.background``,
    cameras also see it as the background."""
    texture: Optional[Value[str]] = None
    layout: Literal["latlong", "cubemap"] = "latlong"
    color: Vec3 = (1.0, 1.0, 1.0)                # tint (or the uniform sky color without a texture)
    intensity: Value[float] = 1.0                # nits per texel value / color unit
    rotation: Value[float] = 0.0                 # about +Z, rad
    visible: bool = True
    #: Occlusion of the dome's light. ``None`` (default): the renderer's own behaviour, never a
    #: fallback item; ``True`` / ``False``: required, so a renderer that can't honor it needs a fallback.
    cast_shadows: Optional[bool] = None
    #: Keep runtime dome values across subsequent reloads.
    runtime_control: bool = False


def _default_lights() -> Tuple[AnyLight, ...]:
    # A key light 45 degrees above the horizon, shining from the +X+Y side toward the origin.
    return (DistantLight("key", pose=Pose(quat=(0.9238795, -0.2705981, 0.2705981, 0.0)), illuminance=1000.0),)


@dataclass
class Lighting:
    """One complete lighting setup. ``SceneSpec.lighting`` takes one, or ranked ``Alternatives``
    of several, chosen per renderer (see ``scene.alternatives``). The default is a key light
    plus a dim uniform sky; the resolved rig reports restrictions on those features.

    A renderer gets the highest-priority option it supports natively; otherwise the option
    needing the fewest fallbacks, approximated through the fixed table documented in the design
    (rect / disk light -> spot, dome texture -> ambient + key light, background texture ->
    average color, ...). Every choice and approximation is reported in the build report and in
    each camera output's metadata (``"lighting"``)."""
    background: Optional[Background] = None
    dome: Optional[DomeLight] = field(default_factory=lambda: DomeLight(intensity=60.0))
    lights: Sequence[AnyLight] = field(default_factory=_default_lights)
    #: Camera exposure (EV at ISO 100); saturation luminance is 1.2 * 2**exposure_ev100 nits.
    exposure_ev100: float = 9.0

    def __post_init__(self):
        names = [light.name for light in self.lights]
        if len(set(names)) != len(names) or not all(names):
            raise ValueError(f"Light names must be unique and non-empty, got {names}")


@dataclass
class SplatSpec:
    """A Gaussian-splat asset (3DGS ``.ply`` or a USD ParticleField) placed in the scene; render-only."""
    name: str
    file: str
    pose: Value[Pose] = field(default_factory=Pose)


@dataclass(frozen=True)
class SplatBackdrop:
    """A Gaussian-splat scene used as a visual-only backdrop."""
    splat: SplatSpec


@dataclass(frozen=True)
class MeshBackdrop:
    """A render-only asset placed at a fixed pose, outside the physics tree."""
    asset: AssetSource
    pose: Value[Pose] = field(default_factory=Pose)
    semantic: str | None = None
    visual_layer: Mapping[str, str] | None = None

    def __post_init__(self):
        if self.semantic is not None and (not isinstance(self.semantic, str) or not self.semantic):
            raise ValueError("Backdrop semantic must be a nonempty string or None")


@dataclass(frozen=True)
class HDRIBackdrop:
    """Replace the visible sky without changing scene illumination."""
    background: Background

    def __post_init__(self):
        if self.background.texture is None:
            raise ValueError("HDRIBackdrop requires a textured Background")


@dataclass(frozen=True)
class CompositeBackdrop:
    """Simultaneous backdrops; one static asset per renderer slot."""
    items: tuple[Union[SplatBackdrop, MeshBackdrop, HDRIBackdrop], ...]

    def __post_init__(self):
        if not self.items or any(not isinstance(i, (SplatBackdrop, MeshBackdrop, HDRIBackdrop)) for i in self.items):
            raise ValueError("Expected a nonempty sequence of simple backdrops")
        if len({type(i) for i in self.items}) != len(self.items):
            raise ValueError("Duplicate backdrop kind")


Backdrop = Union[SplatBackdrop, MeshBackdrop, HDRIBackdrop, CompositeBackdrop]


def with_backdrop(existing, item):
    """Add a simple backdrop to every alternative, preserving ranks and overrides."""
    from .alternatives import as_alternatives

    def append(value):
        if value is None:
            return item
        items = value.items if isinstance(value, CompositeBackdrop) else (value,)
        return CompositeBackdrop((*items, item))

    choices = as_alternatives(existing)
    return replace(choices, options=tuple(replace(o, value=append(o.value)) for o in choices.options))


_SCENE_VERSION = 2


def _group_physics_options(sections, *, migrate=True, encoded=False, stacklevel=3):
    """Upgrade V1's flat adapter keys without resolving or importing any backend."""
    if not isinstance(sections, Mapping):
        return sections  # The native-option validator diagnoses malformed section tables.
    grouped = dict(sections)
    moved = []
    for backend, options in sections.items():
        if not isinstance(options, Mapping):
            continue
        flat = {key: value for key, value in options.items() if key != "adapter"
                and (not isinstance(value, Mapping) or (encoded and value.keys() in ({"_float"}, {"_tuple"})))}
        if not flat:
            continue
        path = f"physics.backends[{backend!r}]"
        message = f"{path}: move flat adapter settings {sorted(flat)} into {path}['adapter']"
        if not migrate or not isinstance(options.get("adapter", {}), Mapping):
            raise ValueError(message)
        moved.append(message)
        grouped[backend] = {key: value for key, value in options.items() if key not in flat}
        grouped[backend]["adapter"] = {**flat, **options.get("adapter", {})}
    if moved:
        warnings.warn("; ".join(moved), DeprecationWarning, stacklevel=stacklevel)
        return grouped
    return sections


@dataclass
class PhysicsSpec:
    """Shared gravity and native backend options.

    Put solver settings in native groups, e.g. ``{"mujoco": {"option": {"iterations": 50}}}``.
    Put adapter settings such as ``timestep`` under the active backend's ``adapter`` group.
    Unknown options for the matched backend are errors. The shared period is ``SceneSpec.control_dt``.
    """
    gravity: Vec3 = (0.0, 0.0, -9.81)
    backends: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    def __post_init__(self):
        self.backends = _group_physics_options(self.backends, stacklevel=4)


@dataclass
class RenderSpec:
    """Native render settings; graphics path and output placement remain composition options."""
    backends: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)


@dataclass(frozen=True)
class ContactPairsSpec:
    """Opt in to geom pairs, with a per-environment canonical pair budget.

    ``union`` also tracks transient pairs between reads. ``union_forces=False``
    skips the union force calculation (NaN), not the solved snapshot forces.
    """
    capacity: int = 512
    union: bool = True
    union_forces: bool = True

    def __post_init__(self):
        if type(self.capacity) is not int or self.capacity <= 0:
            raise ValueError('contact_pairs.capacity must be a positive integer')
        if type(self.union) is not bool:
            raise ValueError('contact_pairs.union must be a boolean')
        if type(self.union_forces) is not bool:
            raise ValueError('contact_pairs.union_forces must be a boolean')


STAIN_CELL_SIZE = .005


@dataclass(frozen=True)
class StainSpec:
    """Static visual-only surface; generated from portable parameters, never a physics asset."""
    name: str
    pose: Pose
    kind: Literal["coffee_ring", "sauce_smear", "water_spill"]
    size: tuple[float, float]
    seed: int
    tint: Vec3
    strength: float = 1.

    def __post_init__(self):
        if not .25 <= self.strength <= 2:
            raise ValueError("Stain strength must be in [0.25, 2]")
        if self.name in ("cameras", "options", "optics", "_lighting") or not self.name:
            raise ValueError("Stain name must not shadow render state groups")
        if self.kind not in ("coffee_ring", "sauce_smear", "water_spill"):
            raise ValueError(f"Unknown stain kind {self.kind!r}")
        if len(self.size) != 2 or not all(0 < x <= .4 for x in self.size):
            raise ValueError("Stain size must be positive and at most 0.4 × 0.4 m")
        if len(self.tint) != 3 or not all(0 <= x <= 1 for x in self.tint):
            raise ValueError("Stain tint must be an RGB multiplier in [0, 1]")
        if not isinstance(self.seed, int) or self.seed < 0:
            raise ValueError("Stain seed must be a nonnegative integer")

    @property
    def shape(self):
        from math import ceil
        return tuple(ceil(x / STAIN_CELL_SIZE) for x in reversed(self.size))

    @property
    def roughness(self):
        return {"coffee_ring": .51, "sauce_smear": .155, "water_spill": .04}[self.kind]


@dataclass
class SceneSpec:
    """Everything in the world, independent of the simulator."""
    control_dt: float
    robots: Sequence[RobotSpec] = ()
    objects: Sequence[ObjectSpec] = ()
    slots: Sequence[ObjectSlot] = ()
    deformables: Sequence[DeformableSpec] = ()
    cameras: Sequence[CameraSpec] = ()
    lighting: Union[Lighting, Alternatives[Lighting]] = field(default_factory=Lighting)
    splats: Sequence[SplatSpec] = ()
    physics: PhysicsSpec = field(default_factory=PhysicsSpec)
    metadata: Mapping[str, Any] = field(default_factory=dict)

    native_elements: Sequence[NativeElement] = ()
    owners: Mapping[str, str] = field(default_factory=dict)
    backdrop: Optional[Alternatives[Optional[Backdrop]]] = None
    render: RenderSpec = field(default_factory=RenderSpec)
    # Serialized with the scene so a remote simulator uses the same policy.
    fallback_policy: Mapping[str, Mapping[str, Tuple[str, ...]]] = field(default_factory=dict)

    #: Portable export quality (also used for generated backend assets).
    visual_quality: Quality = "lossless"
    collision_quality: Quality = "lossless"
    contact_pairs: Optional[ContactPairsSpec] = None
    stains: Sequence[StainSpec] = ()

    def __post_init__(self):
        from .fallbacks import normalize_fallback_policy
        from .._quality import validate_quality

        validate_quality(self.visual_quality, self.collision_quality)

        self.fallback_policy = normalize_fallback_policy(self.fallback_policy)

    def entity_names(self) -> Tuple[str, ...]:
        """Robots, objects, slots and deformables, in that order; names are unique across all of them."""
        return tuple(e.name for group in (self.robots, self.objects, self.slots, self.deformables) for e in group)

    def to_dict(self) -> Dict[str, Any]:
        """Plain JSON-serializable form (distributions and assets included by reference)."""
        from ._codec import encode

        # Authors may have replaced the editable backend table since construction.
        sections = _group_physics_options(self.physics.backends)
        scene = self if sections is self.physics.backends else replace(self, physics=replace(self.physics, backends=sections))
        body = encode(scene)
        if not scene.fallback_policy:
            del body["fallback_policy"]
        # Optional default fields must not alter lossless scene bundles.
        for key in ("visual_quality", "collision_quality"):
            if body[key] == "lossless":
                del body[key]
        return {"schema_version": _SCENE_VERSION, **body}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SceneSpec":
        from ._codec import decode

        body = dict(data)
        version = body.pop("schema_version", 1)  # legacy documents had no version field
        if type(version) is not int or version not in (1, _SCENE_VERSION):
            raise ValueError(f"Unsupported SceneSpec schema version {version!r}")
        physics = body.get("physics")
        if isinstance(physics, Mapping) and "backends" in physics:
            body["physics"] = {**physics, "backends": _group_physics_options(
                physics["backends"], migrate=version == 1, encoded=True)}
        return decode(body, cls)
