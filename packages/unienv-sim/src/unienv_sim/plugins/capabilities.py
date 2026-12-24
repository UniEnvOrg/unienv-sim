"""Capability declarations, one per role. The composer checks a scene and its nodes against them
before importing the simulator, and the generated support matrix is built from them."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import FrozenSet, Literal, Mapping, Optional, Tuple

from ..scene.material_channels import (
    BASE_COLOR_CHANNELS,
    MATERIAL_CHANNELS,
    MaterialChannel,
)
from ..scene.spec import ParticleKind, SegmentationLevel, SlotMode

_SLOT_PRIORITY = ("park", "native", "reload")

DeformableKind = Literal["rod", "cloth", "volume"]
LightKind = Literal["distant", "point", "spot", "rect", "disk"]


@dataclass(frozen=True)
class PhysicsCapabilities:
    #: How environments run in parallel: one only, one process each, or batched in one call.
    parallel_envs: Literal["single", "processes", "batched"] = "batched"
    devices: Tuple[str, ...] = ("cuda",)
    #: The seeding the simulator itself supports for its internal randomness: "none", "global" (one seed for
    #: the whole batch) or "per_env". The core seeds it at that granularity and never emulates a finer one
    #: (no splitting batches, no one-by-one resets), so reproducibility is best effort at no performance cost.
    seeding: Literal["none", "global", "per_env"] = "global"
    #: Best-effort determinism the backend offers (tests never rely on more):
    #: "none", "per_process" (same results in one process for the same seed), "bitwise".
    deterministic: Literal["none", "per_process", "bitwise"] = "none"
    #: Supported object-slot implementations. Empty means no object slots.
    slot_modes: FrozenSet[SlotMode] = frozenset()
    #: Ordered (kind, feature, rule ID, detail) declarations. Kind is "slot"
    #: or "deformable"; feature is the mode or representation respectively.
    adapter_rules: tuple[tuple[Literal["slot", "deformable"], str, str, str], ...] = field(default=(), kw_only=True)
    #: Whether reload(mask=...) can rebuild only some environments.
    masked_reload: bool = False
    #: Opt-in state(include_native=True) can branch a live compiled world, including on a mask.
    native_checkpoint: bool = False
    #: Query local CPU MuJoCo state from a compiled Newton or MJWarp world.
    mujoco_sidecar: bool = field(default=False, kw_only=True)
    #: Matching compiled model and complete batch; does not imply masked L2 restore.
    native_batch_checkpoint: bool = False
    #: Whether state() fills the optional body_pose field (otherwise the core uses forward kinematics).
    body_pose_in_state: bool = False
    #: Whether collisions can be switched per environment (parking slot choices needs it or spacing).
    per_env_collision_toggle: bool = False
    #: ``None`` permits any actuator kind. An empty set permits none.
    actuator_kinds: Optional[FrozenSet[str]] = None
    tick_scheduled_targets: bool = field(default=False, kw_only=True)
    tick_interpolated_targets: bool = field(default=False, kw_only=True)
    #: Portable kinds: empty disables the feature; None is unrestricted.
    loop_closure_kinds: Optional[FrozenSet[str]] = frozenset()
    tendon_kinds: Optional[FrozenSet[str]] = frozenset()
    deformables: FrozenSet[DeformableKind] = frozenset()
    particles: FrozenSet[ParticleKind] = frozenset()
    #: Features are representation-specific, including the "particles" representation.
    deformable_attachments: FrozenSet[str] = frozenset()
    #: Representations whose pins follow a fixed rigid mount after a root-pose write.
    #: None inherits deformable_attachments. This does not describe driven joints.
    deformable_fixed_attachment_motion: Optional[FrozenSet[str]] = None
    deformable_self_collision: FrozenSet[str] = frozenset()
    deformable_one_way: FrozenSet[str] = frozenset()
    #: Local per-environment activation of IR joint couplings.
    coupling_active: bool = field(default=False, kw_only=True)
    #: Local solved collision geom pair snapshots and substep unions.
    contact_pairs: bool = field(default=False, kw_only=True)
    #: Whether Contact can filter forces between distinct ordinary rigid entities (not slots or slot choices).
    contact_partner_filter: bool = field(default=False, kw_only=True)
    #: Runtime body-property edits may differ per environment.
    body_properties_per_env: bool = False

    #: Sampled asset fields that can differ by row and be rewritten on a mask without rebuilding.
    per_env_overrides: FrozenSet[str] = frozenset()
    #: Upper bound on simultaneous live native worlds of this backend in one process.
    #: None means no declared bound. Sequential build/close is supported regardless.
    worlds_per_process: Optional[int] = None
    #: Explicit exceptions to the canonical internal joint-coordinate contract.
    #: Floating entity roots are not internal joints.
    unsupported_internal_joints: FrozenSet[Literal["planar", "floating"]] = frozenset()
    #: Lower a marked scene placement onto a native free articulation root.
    scene_base_lowering: bool = False

    #: Sensor node kinds supported by core derived implementations. Native kinds are role overrides.
    derived_sensors: FrozenSet[str] = frozenset()
    #: Generalized force channels supported by JointForceNode, distinct from actuator effort.
    joint_force_quantities: FrozenSet[Literal["smooth", "constraint", "projected"]] = frozenset()
    #: Native overrides whose measurement physics is only an approximation of the contract.
    native_sensor_approximations: FrozenSet[str] = frozenset()
    #: Detailed fixed-tendon features where a provider declares them.
    fixed_tendon_features: FrozenSet[Literal["spring", "damping", "limits", "rest_point", "rest_interval"]] = frozenset()
    #: Supported equality couplings. Does not imply support for passive tendons.
    mimic_forms: FrozenSet[Literal["affine_scalar", "constant"]] = frozenset()

    def __post_init__(self):
        from typing import get_args

        if (self.deformables - set(get_args(DeformableKind)) or self.particles - set(get_args(ParticleKind))):
            raise ValueError("Unknown deformable representation or particle material family")
        for name in ("loop_closure_kinds", "tendon_kinds"):
            kinds = getattr(self, name)
            if kinds is not None:
                object.__setattr__(self, name, frozenset(kinds))
        motion = self.deformable_fixed_attachment_motion
        if motion is None:
            object.__setattr__(self, "deformable_fixed_attachment_motion", self.deformable_attachments)
        elif motion - self.deformable_attachments:
            raise ValueError("Fixed attachment motion requires attachment support")
        claimed = self.deformables | ({"particles"} if self.particles else set())
        for name in ("deformable_attachments", "deformable_self_collision", "deformable_one_way"):
            if unknown := getattr(self, name) - claimed:
                raise ValueError(f"{name} requires a supported representation: {sorted(unknown)}")
        if self.worlds_per_process is not None and (type(self.worlds_per_process) is not int or self.worlds_per_process < 1):
            raise ValueError("worlds_per_process must be a positive integer or None")
        if unknown := self.unsupported_internal_joints - {"planar", "floating"}:
            raise ValueError(f"Unknown unsupported_internal_joints: {sorted(unknown)}")
        if self.per_env_overrides:
            from ..assets.runtime_overrides import OVERRIDE_PATHS

            if unknown := self.per_env_overrides - OVERRIDE_PATHS:
                raise ValueError(f"Unknown per_env_overrides: {sorted(unknown)}")
        unknown = self.slot_modes - set(_SLOT_PRIORITY)
        if unknown:
            raise ValueError(f"Unknown slot_modes: {sorted(unknown)}")


@dataclass(frozen=True)
class LightingCapabilities:
    """What a renderer variant draws natively. Anything else in a ``Lighting`` option is a
    fallback item (see ``scene.alternatives``), resolved through the core's fixed table."""
    #: Report that photometric values are mapped through EV100.
    maps_exposure: bool = field(default=False, kw_only=True)
    #: Light types drawn natively.
    lights: FrozenSet[LightKind] = frozenset({"distant", "point", "spot"})
    #: Most lights drawn at once (``None``: no limit). Extra lights are a fallback (dimmest dropped).
    max_lights: Optional[int] = None
    shadows: bool = True
    #: Honors a light's size (``PointLight.radius``, ``DistantLight.angle``) for soft shadows.
    soft_shadows: bool = False
    #: Background kinds drawn natively; a gradient is baked into a texture by the core (exact).
    background: FrozenSet[Literal["color", "texture"]] = frozenset({"color"})
    #: Dome lighting: "uniform" (an ambient term, no texture) and/or "texture" (image-based lighting).
    dome: FrozenSet[Literal["uniform", "texture"]] = frozenset({"uniform"})
    #: Which lighting parts may differ between environments. Per-environment variation the
    #: renderer can't express changes meaning, so an option that needs it is never chosen.
    per_env: FrozenSet[Literal["lights", "background", "dome"]] = frozenset()
    #: Optional restriction when only some native types cast shadows.
    shadow_lights: Optional[FrozenSet[LightKind]] = None
    #: The native environment map is also visible to camera rays and cannot be hidden.
    dome_background_coupled: bool = False
    #: A visible dome supplies the sky natively, but an independent sky can replace it.
    native_dome_background: bool = field(default=False, kw_only=True)
    #: Whether occlusion of image-based lighting can be controlled.
    texture_dome_shadows: Literal["always", "never", "toggle"] = "toggle"
    uniform_dome_shadows: Literal["always", "never", "toggle"] = "toggle"
    #: Native angular profile relative to the portable cosine-power cone.
    spot_profile: Literal["cosine_power", "cutoff", "inner_outer"] = "cosine_power"
    #: Native bounds of editable angular fields, in portable degrees.
    light_angle_limits: Tuple[Tuple[LightKind, str, float, float], ...] = field(default=(), kw_only=True)
    #: A single shared shadow switch for all lights of the supported types.
    shared_shadow_switch: bool = False
    #: Optional restriction on which native light types honor emitter size.
    soft_shadow_lights: Optional[FrozenSet[LightKind]] = None
    #: Environment occlusion uses screen-space geometry, not traced visibility.
    screen_space_dome_shadows: FrozenSet[Literal["uniform", "texture"]] = frozenset()


@dataclass(frozen=True)
class Graphics:
    """One drawing API, its upstream device families, and the verified subset."""
    api: str
    devices: Tuple[str, ...]
    verified: Tuple[str, ...] = ()

    def __post_init__(self):
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", self.api):
            raise ValueError(f"Invalid graphics API {self.api!r}")
        if not self.devices or len(set(self.devices)) != len(self.devices) or any(
            d != "cpu" and not re.fullmatch(r"[a-z][a-z0-9_-]*:[a-z][a-z0-9_-]*", d) for d in self.devices
        ):
            raise ValueError(f"Invalid graphics devices for {self.api!r}: {self.devices!r}")
        if len(set(self.verified)) != len(self.verified) or not set(self.verified) <= set(self.devices):
            raise ValueError(f"Graphics.verified must be a subset of devices for {self.api!r}")


@dataclass(frozen=True)
class RenderCapabilities:
    lens_models: FrozenSet[str] = field(default=frozenset({"none"}), kw_only=True)
    #: Per-camera RGB controls, shared across environments.
    camera_optics: FrozenSet[Literal["exposure", "focus"]] = field(default=frozenset(), kw_only=True)
    #: Adapter consumes RenderInputs.render_cameras and render_sample for non-native equidistant lenses.
    cubemap_faces: bool = field(default=False, kw_only=True)
    #: Simulator-free hook (camera, variant) -> effective camera and lens metadata.
    lens_profile: Optional[str] = field(default=None, kw_only=True)
    #: Renderers this backend offers, addressed as "<backend>.<renderer>" in CameraSpec.outputs
    #: (the first is the default), e.g. ("raster", "nyx", "batch") for Genesis.
    renderers: Tuple[str, ...] = ("default",)
    outputs: FrozenSet[str] = frozenset({"rgb", "depth"})
    batched: bool = True
    #: Build this variant on a visual-only copy, even with same-backend physics.
    render_only: bool = field(default=False, kw_only=True)
    lighting: LightingCapabilities = LightingCapabilities()
    #: The core produces the advertised normal output from this variant's metric optical depth.
    depth_normals: bool = False
    deformable_surfaces: bool = False
    #: Per-representation surface passes, if narrower than the variant's output set.
    deformable_outputs: Mapping[str, FrozenSet[str]] = field(default_factory=dict, kw_only=True)
    #: False when surface updates must come from the renderer's own physics world.
    split_deformable_surfaces: bool = field(default=True, kw_only=True)
    #: Restrict split mirrors without narrowing fused surface rendering.
    split_deformable_kinds: Optional[FrozenSet[str]] = field(default=None, kw_only=True)
    #: Routes that texture canonical ClothGrid vertices using the authored visual material.
    cloth_material_routes: FrozenSet[Literal["fused", "split"]] = field(default=frozenset(), kw_only=True)
    particle_surfaces: bool = False
    #: Can draw debug primitives into a separate pass that never reaches "rgb".
    debug_draw_separate_pass: bool = False
    #: Where the renderer returns its native image arrays; unrelated to drawing hardware.
    output_devices: Tuple[str, ...] = ("cuda",)
    #: Drawing paths in default preference order. Omitted variants inherit these paths.
    graphics: Tuple[Graphics, ...] = ()
    #: Optional per-variant capability tables. Omitted variants inherit the backend table.
    variants: Mapping[str, RenderCapabilities] = field(default_factory=dict)
    #: Variant → optional import required for conformance probes. Discovery always
    #: advertises the renderer; an explicit request still has to work or fail loudly.
    optional_renderer_dependencies: Mapping[str, str] = field(default_factory=dict, kw_only=True)
    #: Exact channels and passes this variant can draw.
    material_channels: FrozenSet[MaterialChannel] = BASE_COLOR_CHANNELS
    #: Empty disables ordinary splats; None draws them in all declared outputs.
    splat_outputs: Optional[FrozenSet[str]] = frozenset()
    #: Legacy specular/shininess/reflectance shading instead of PBR factors.
    classic_material: bool = False
    #: Legacy reflectance and base-color-scaled scalar emission are distinct.
    classic_reflectance: bool = True
    #: Keep reduced metallic/roughness factors for a draw-time classic approximation.
    classic_pbr_factors: bool = False
    base_color_emission: bool = False
    #: Native texture samples are already treated as linear (no sRGB decode).
    linear_baked_base_color: bool = False
    #: Apply channel fallbacks to imported and partially patched materials too.
    resolve_authored_materials: bool = False
    #: Formats whose native shader graph is consumed intact even when resolving
    #: portable authored materials. Explicit material replacements still convert.
    preserve_native_material_formats: FrozenSet[str] = frozenset()
    #: Renderer preserves a binary texture mask (not merely alpha blending).
    material_alpha_test: bool = False
    #: Segmentation levels the renderer can supply, natively or from finer native IDs.
    seg_levels: FrozenSet[SegmentationLevel] = frozenset()
    #: Can attach a static render-only mesh with a dedicated core segmentation ID.
    backdrop_mesh: bool = False
    #: Splat files accepted for backdrops; ordinary scene splats retain their own contract.
    backdrop_splats: FrozenSet[str] = frozenset()
    #: Whether a splat backdrop and segmentation can be rendered by one variant.
    splat_segmentation: bool = False
    #: Can render a rigid-only ID pass in a scene with ordinary splats on another variant.
    rigid_segmentation_with_splats: bool = field(default=True, kw_only=True)

    def draws_deformable(self, representation: str, output: str, *, split: bool = False) -> bool:
        return (self.deformable_surfaces and (not split or self.split_deformable_surfaces)
                and (not split or self.split_deformable_kinds is None or representation in self.split_deformable_kinds)
                and output in (self.deformable_outputs.get(representation, frozenset())
                               if self.deformable_outputs else self.outputs))

    def draws_splats(self, output: str) -> bool:
        return output in (self.outputs if self.splat_outputs is None else self.splat_outputs)

    def for_variant(self, variant: str) -> RenderCapabilities:
        """A variant without a dedicated capability table inherits this one."""
        return self.variants.get(variant, self)

    def __post_init__(self):
        if self.splat_outputs is not None:
            splats = frozenset(self.splat_outputs)
            if not splats.issubset(self.outputs):
                raise ValueError("splat_outputs must be a subset of outputs")
            object.__setattr__(self, "splat_outputs", splats)
        if len({g.api for g in self.graphics}) != len(self.graphics):
            raise ValueError("A renderer may declare a graphics API only once")
        optics = frozenset(self.camera_optics)
        if unknown := optics - {"exposure", "focus"}:
            raise ValueError(f"Unknown camera optics: {sorted(unknown)}")
        object.__setattr__(self, "camera_optics", optics)
        channels = frozenset(self.material_channels)
        if unknown := channels - MATERIAL_CHANNELS:
            raise ValueError(f"Unknown material channels: {sorted(unknown)}")
        object.__setattr__(self, "material_channels", channels)

    @property
    def pbr(self) -> Literal["none", "base_color", "scalar", "full"]:
        """Summary for display; capability checks use individual material channels."""
        channels = self.material_channels
        return ("full" if channels == MATERIAL_CHANNELS else "scalar" if channels & {"metallic", "roughness"}
                else "base_color" if channels else "none")
