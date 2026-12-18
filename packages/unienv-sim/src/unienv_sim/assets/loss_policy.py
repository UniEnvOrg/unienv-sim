"""Asset parity rules. Descriptions and diagnostic severity do not grant eligibility."""
from ..scene.parity import ParityRule, ParityRules

# Persisted LossEntry categories changed; do not load old classifications.
LOSS_POLICY_VERSION = 7

APPEARANCE = frozenset({
    "alpha_mode", "emissive_exposure", "material", "mdl_material", "mesh_colors", "texture", "texture_alpha_unused",
    "omniglass_absorption", "omniglass_thin_walled", "omniglass_transmission", "omniglass_inputs",
    "omniglass_preview_fallback", "glass_approximated_as_alpha",
    "omnipbr_emission_strength", "omnipbr_inputs", "omnipbr_preview_fallback",
    "texture_emissive_layer", "texture_coordinates", "texture_orm_packing", "texture_resolution", "texture_transform",
    "visual_mesh_quality", "texture_quality", "usd_display_color", "usd_material_subsets", "usd_mesh_attributes", "usd_shader", "usd_texture",
    "usd_nonsimple_visual_quad", "usd_texture_transform", "usd_zero_area_visual_face", "visual_proxy",
    "background", "camera", "camera_intrinsics", "camera_clipping", "dome", "dome.layout", "dome.visibility",
    "light", "lighting_alternatives", "skin", "splat", "gltf_scenes",
})
PHYSICS_ONLY = frozenset({
    "actuator", "actuator_control_scale", "actuator_dynamics", "actuator_force_range", "actuator_gains", "actuator_gravity_compensation",
    "actuator_limits", "actuator_transmission", "actuator_velocity_limit", "angular_drive_gain", "collision", "collision_filter",
    "collision_mesh_quality", "collision_geometry", "collision_welded_island", "contact_parameter", "contact_parameters", "derived_collision", "derived_inertia",
    "equality", "equality_solver_parameters", "explicit_contact_pair", "gravity_compensation", "inactive_equality", "inertia", "inertia_inferred", "joint_armature", "joint_damping",
    "joint_dynamics", "joint_effort_limit", "joint_equality", "joint_friction", "joint_passive_force", "joint_spring",
    "joint_velocity_limit", "keyframe", "loop_closure", "mesh_collision", "mocap", "object_mass", "physics_option",
    "restitution", "sensor", "spatial_tendon", "tendon", "tendon_actuator", "tendon_equality", "tendon_passive_force",
    "usd_collision_approximation", "usd_collision_group", "usd_drive", "usd_filtered_pair", "usd_inertia",
})
STRUCTURE = frozenset({
    "body", "joint", "joint_coupling", "joint_default", "joint_layout", "joint_limits", "joint_pivot", "joint_type",
    "composite", "custom_data", "deformable", "deformable_rest", "flex", "frame", "geometry", "gltf_animations",
    "gltf_extensions", "gltf_primitive", "gltf_skin_morph", "height_field", "infinite_plane", "inline_mesh", "plugins",
    "root_link", "joint_pivot_helper", "render_joint_projection", "render_frame_projection", "planar_dof_decomposition",
    "planar_dynamics_decomposition", "unbounded_drive_transport", "scale", "supplied_source", "usd_animation", "usd_disabled_joint", "usd_geometry", "usd_joint",
    "usd_joint_limits", "usd_joint_loop", "usd_mesh", "usd_mesh_face", "usd_primitive_transform", "usd_spherical_limits",
    "usd_subdivision", "articulation_membership",
})
AUTHORING = frozenset({"derived_collision", "derived_inertia", "inertia_inferred"})
PORTABLE_APPROXIMATIONS = frozenset({"usd_animation"})
EXACT = frozenset({"root_link", "body", "joint_pivot", "joint_pivot_helper", "texture_alpha_unused", "texture_orm_packing", "usd_zero_area_visual_face",
                   "render_joint_projection", "render_frame_projection", "planar_dof_decomposition"})
MAPPED = frozenset({"restitution", "angular_drive_gain"})
BAKED = frozenset({"texture_emissive_layer"})
# Substitutes that preserve the kinematic tree, constraint set and drives.
# Source omissions allowed for direct use must be enumerated independently.
PHYSICAL_APPROXIMATIONS = frozenset({
    "actuator_force_range", "actuator_limits", "articulation_membership", "collision_mesh_quality", "collision_geometry", "collision_welded_island", "inertia",
    "infinite_plane", "planar_dynamics_decomposition", "joint_effort_limit", "joint_limits", "joint_velocity_limit", "mesh_collision",
    "object_mass", "tendon_actuator", "usd_collision_approximation", "usd_joint_limits",
    "usd_primitive_transform", "usd_subdivision", "unbounded_drive_transport",
})

# Loss of a tuning parameter can run with changed physics, unlike loss of an
# actual joint, equality, tendon, actuator, body, or collision exclusion.
# Keep this list explicit: a new non-appearance omission is refused by default.
APPROXIMATED_OMISSIONS = frozenset({
    "actuator_control_scale", "actuator_force_range", "actuator_gains", "actuator_limits", "actuator_velocity_limit",
    "contact_parameter", "contact_parameters", "equality_solver_parameters", "derived_inertia", "inertia", "joint_armature", "joint_damping",
    "joint_default", "joint_dynamics", "joint_effort_limit", "joint_friction", "joint_passive_force",
    "joint_velocity_limit", "keyframe", "mesh_collision", "restitution",
})


def category(feature, action):
    """Default for legacy producers; unregistered features stay conservative."""
    if action == "approximated":
        if feature in EXACT:
            return "exact"
        if feature in MAPPED:
            return "mapped"
        if feature in BAKED:
            return "baked"
        if feature in APPEARANCE | AUTHORING | PHYSICAL_APPROXIMATIONS | PORTABLE_APPROXIMATIONS:
            return "approximated"
    if action == "dropped":
        if feature in APPEARANCE:
            return "dropped"
        if feature in APPROXIMATED_OMISSIONS:
            return "approximated"
    return "refused"


# Rules track the exporter's action independently of the parity category.
# For example, omitting a speed cap approximates the dynamics of the asset.
_ASSET_RULES = []
for _feature in sorted(APPEARANCE | PHYSICS_ONLY | STRUCTURE):
    feat = f"asset.{_feature}"
    for action in ("approximated", "dropped"):
        rung = category(_feature, action)
        _ASSET_RULES.append(ParityRule(f"{feat}.{action}", feat, rung, action))
    if _feature in MAPPED or _feature == "mesh_collision":
        _ASSET_RULES.append(ParityRule(f"{feat}.mapped", feat, "mapped", "mapped"))
    if _feature in EXACT:
        action = "supply canonical pose from scene state" if _feature.startswith("render_") else "exact"
        _ASSET_RULES.append(ParityRule(f"{feat}.exact", feat, "exact", action))
    _ASSET_RULES.append(ParityRule(f"{feat}.unsupported", feat, "refused", "reject unsupported feature"))
    _ASSET_RULES.append(ParityRule(f"{feat}.restored", feat, "exact", "restore from canonical IR"))
    _ASSET_RULES.append(ParityRule(f"{feat}.native_source", feat, "native", "retain feature in native source"))

# Successful-parser diagnostics that add information not already represented by
# a LossEntry. Malformed-input and missing-dependency errors are captured as
# source failures rather than accepted by consulting their severity.
DIAGNOSTIC_RULES = {
    "URDF_PACKAGE_URI_NORMALIZED": ("exact", "normalize package URI"),
    "URDF_XML_RECOVERED": ("exact", "normalize XML syntax"),
    "URDF_GEOM_RENAMED": ("exact", "canonicalize geometry names"),
    "URDF_UNUSED_AXIS_IGNORED": ("exact", "ignore axis on fixed joint"),
    "URDF_MASSLESS_INERTIAL": ("exact", "canonicalize explicit massless inertial"),
    "MJCF_FREE_BASE": ("exact", "store free base as entity root"),
    "USD_FREE_BASE": ("exact", "store free body as entity root"),
    "USD_FREE_BASE_REBASED": ("exact", "preserve stage frame on the entity root"),
    "MJCF_MULTI_JOINT_BODY": ("exact", "preserve canonical joint coordinates"),
    "URDF_EXTENSION_IGNORED": ("approximated", "ignore unsupported URDF extension"),
    "INERTIA_REPAIRED": ("approximated", "recompute inertial from collision volumes"),
    "MJCF_COLLISION_MESH_REPAIRED": ("approximated", "repair collision mesh for the solver"),
    "GLTF_RIGID_MESH": ("approximated", "derive default canonical collision and inertia"),
    "USD_INERTIA_COMPUTED": ("approximated", "derive default canonical inertia"),
    "JOINT_LIMIT_INVERTED": ("approximated", "swap inverted URDF joint limits"),
    "OVERRIDE_INVALID_PATTERN": ("refused", "reject malformed selector"),
    "OVERRIDE_INVALID_SCALE": ("refused", "reject unsupported scale"),
    "OVERRIDE_DEFORMABLE_UNSCALED": ("refused", "reject unsupported rest geometry scaling"),
    "OVERRIDE_INERTIAL_INCOMPLETE": ("refused", "reject incomplete inertial"),
    "OVERRIDE_ACTUATOR_KIND_INVALID": ("refused", "reject invalid actuator kind"),
    "OVERRIDE_ACTUATOR_KIND_REQUIRED": ("refused", "reject incomplete actuator"),
}
_ASSET_RULES.extend(ParityRule(f"asset.diagnostic.{code.lower()}", f"asset.{code.lower()}", rung, action,
                                requires_opt_in=code == "INERTIA_REPAIRED")
                    for code, (rung, action) in DIAGNOSTIC_RULES.items())
_ASSET_RULES.extend((
    ParityRule("asset.root_attachment.exact", "asset.root_attachment", "exact", "use a free object root"),
    ParityRule("asset.source_unavailable", "asset.source_unavailable", "refused", "reject", refusal_code="unavailable"),
    ParityRule("asset.canonical_mismatch", "asset.canonical_mismatch", "refused", "reject", refusal_code="inconsistent"),
    *(ParityRule(f"asset.composition.{path}", "asset.composition", "exact", f"use {path} composition")
      for path in ("supplied", "verbatim", "generated")),
    ParityRule("asset.physics_option.scene_owned", "asset.physics_option", "approximated",
               "use the scene's native option instead of the authored asset value"),
    ParityRule("asset.joint_velocity_limit.runtime_binding", "asset.joint_velocity_limit", "mapped",
               "carry canonical speed cap to adapter binding"),
    ParityRule("asset.equality_solver_parameters.transport", "asset.equality_solver_parameters", "mapped",
               "pass canonical tuning to the adapter for native verification"),
    ParityRule("asset.equality_solver_parameters.clamped", "asset.equality_solver_parameters", "approximated",
               "use the effective native equality tuning"),
    ParityRule("asset.composition.inexact_graft", "asset.composition", "refused", "reject inexact portable graft",
               refusal_code="asset.composition.inexact_graft"),
    ParityRule("asset.native_variant_difference", "asset.native_variant_difference", "approximated",
               "retain native variant value", requires_opt_in=True),
    ParityRule("asset.collision_variant", "asset.collision_geometry", "approximated", "use authored backend colliders",
               requires_opt_in=True),
))
ASSET_RULES = ParityRules("asset", _ASSET_RULES)


_TRANSPORT = {}


def register_transport_rules(backend, role, target, resolver):
    """Backend-owned proof of what this adapter restores from IR after export.

    The pure resolver receives the IR and returns a function over its transport
    losses: True restores exactly; (rule_id, detail) selects a registered mapping. Registration is in the lightweight spec, not the simulator module.
    No rule can make a missing feature in the portable import exact by this path.
    """
    _TRANSPORT[backend, role, target] = resolver


def transport_rules(backend, role, target, ir):
    resolver = _TRANSPORT.get((backend, role, target))
    return resolver(ir) if resolver else None


# These adapters consume a canonical file directly instead of re-exporting it.
# A portable reader's omissions are not losses of that native build.
_VERBATIM = set()


def register_verbatim_asset(backend, role, source_format):
    _VERBATIM.add((backend, role, source_format))


def verbatim_asset(backend, role, source_format):
    return (backend, role, source_format) in _VERBATIM


_VERBATIM_COMPOSITION = {}


def register_verbatim_composition(backend: str, role: str, source_format: str, *, allow_converted=False) -> None:
    """Declare that this adapter can natively attach parts of the source format."""
    _VERBATIM_COMPOSITION[backend, role, source_format] = allow_converted


def verbatim_composition(backend, role, source_format):
    return (backend, role, source_format) in _VERBATIM_COMPOSITION


def attaches_converted_parts(backend, role, source_format):
    """Whether a native composition can also reference converted individual parts."""
    return _VERBATIM_COMPOSITION.get((backend, role, source_format), False)
