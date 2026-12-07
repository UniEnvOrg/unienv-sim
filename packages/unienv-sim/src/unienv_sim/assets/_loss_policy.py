"""Asset parity rules. Descriptions and diagnostic severity do not grant eligibility."""
from ..scene.parity import ParityRule, ParityRules

APPEARANCE = frozenset({
    "alpha_mode", "emissive_exposure", "material", "mdl_material", "mesh_colors", "texture", "texture_alpha_unused",
    "texture_emissive_layer", "texture_coordinates", "texture_orm_packing", "texture_resolution", "texture_transform",
    "usd_display_color", "usd_material_subsets", "usd_mesh_attributes", "usd_shader", "usd_texture", "visual_proxy",
    "background", "camera", "camera_intrinsics", "camera_clipping", "dome", "dome.layout", "dome.visibility",
    "light", "lighting_alternatives", "skin", "splat", "gltf_scenes",
})
PHYSICS_ONLY = frozenset({
    "actuator", "actuator_control_scale", "actuator_dynamics", "actuator_force_range", "actuator_gains",
    "actuator_limits", "actuator_transmission", "actuator_velocity_limit", "angular_drive_gain", "collision", "collision_filter",
    "collision_geometry", "contact_parameter", "contact_parameters", "derived_collision", "derived_inertia",
    "equality", "explicit_contact_pair", "inactive_equality", "inertia", "inertia_inferred", "joint_armature", "joint_damping",
    "joint_dynamics", "joint_effort_limit", "joint_equality", "joint_friction", "joint_passive_force",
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
EXACT = frozenset({"root_link", "body", "joint_pivot", "joint_pivot_helper", "texture_alpha_unused", "texture_orm_packing",
                   "render_joint_projection", "render_frame_projection", "planar_dof_decomposition"})
MAPPED = frozenset({"restitution", "angular_drive_gain"})
BAKED = frozenset({"texture_emissive_layer"})
# Defined substitutes only. Actual omissions are not approximations. These
# approximations may be selected only with consent, not by diagnostic severity.
PHYSICAL_APPROXIMATIONS = frozenset({
    "actuator_force_range", "actuator_limits", "articulation_membership", "collision_geometry", "inertia",
    "infinite_plane", "planar_dynamics_decomposition", "joint_effort_limit", "joint_limits", "joint_type", "joint_velocity_limit", "mesh_collision",
    "object_mass", "tendon_actuator", "usd_collision_approximation", "usd_joint", "usd_joint_limits",
    "usd_primitive_transform", "usd_subdivision", "unbounded_drive_transport",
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
        if feature in APPEARANCE | AUTHORING | PHYSICAL_APPROXIMATIONS:
            return "approximated"
    if action == "dropped" and feature in APPEARANCE:
        return "dropped"
    return "refused"


# Optional producers can refine a known code with an explicit rung, but cannot
# turn an unknown feature into a fallback or bypass the opt-in policy.
_ASSET_RULES = []
for _feature in sorted(APPEARANCE | PHYSICS_ONLY | STRUCTURE):
    feat = f"asset.{_feature}"
    for action in ("approximated", "dropped"):
        rung = category(_feature, action)
        _ASSET_RULES.append(ParityRule(f"{feat}.{action}", feat, rung, action,
                                       requires_opt_in=rung == "approximated" and _feature in PHYSICAL_APPROXIMATIONS))
    if _feature in MAPPED:
        _ASSET_RULES.append(ParityRule(f"{feat}.mapped", feat, "mapped", "mapped"))
    if _feature in EXACT:
        _ASSET_RULES.append(ParityRule(f"{feat}.exact", feat, "exact", "exact"))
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
    "MJCF_MULTI_JOINT_BODY": ("exact", "preserve canonical joint coordinates"),
    "URDF_EXTENSION_IGNORED": ("refused", "ignore unsupported URDF extension"),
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
                                requires_opt_in=code in {"INERTIA_REPAIRED", "JOINT_LIMIT_INVERTED", "MJCF_COLLISION_MESH_REPAIRED"})
                    for code, (rung, action) in DIAGNOSTIC_RULES.items())
_ASSET_RULES.extend((
    ParityRule("asset.source_unavailable", "asset.source_unavailable", "refused", "reject", refusal_code="unavailable"),
    ParityRule("asset.canonical_mismatch", "asset.canonical_mismatch", "refused", "reject", refusal_code="inconsistent"),
))
ASSET_RULES = ParityRules("asset", _ASSET_RULES)


_TRANSPORT = {}


def register_transport_rules(backend, role, target, resolver):
    """Backend-owned proof of what this adapter restores from IR after export.

    The pure resolver receives the IR and returns a predicate over its transport
    losses. Registration is in the lightweight spec, not the simulator module.
    No rule can make a missing feature in the portable import exact by this path.
    """
    _TRANSPORT[backend, role, target] = resolver


def transport_rules(backend, role, target, ir):
    resolver = _TRANSPORT.get((backend, role, target))
    return resolver(ir) if resolver else None


_NATIVE_SOURCE = {}


def register_native_asset_rules(backend, role, source_format, features):
    """Declare import-only omissions the verbatim adapter preserves in the model."""
    features = frozenset(features)
    if unknown := features - (PHYSICS_ONLY | APPEARANCE | STRUCTURE):
        raise ValueError(f"Unknown native asset features: {sorted(unknown)}")
    _NATIVE_SOURCE[backend, role, source_format] = features


def native_asset_features(backend, role, source_format):
    return _NATIVE_SOURCE.get((backend, role, source_format), frozenset())
