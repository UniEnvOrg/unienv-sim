"""Parity policy for portable asset conversion (not diagnostic code spelling)."""

# Unknown plugin features are conservatively refused for ranked consumers.
APPEARANCE = frozenset({
    'alpha_mode', 'emissive_exposure', 'material', 'mdl_material', 'mesh_colors', 'texture', 'texture_alpha_unused',
    'texture_emissive_layer', 'texture_coordinates', 'texture_orm_packing', 'texture_resolution', 'texture_transform',
    'usd_display_color', 'usd_material_subsets', 'usd_mesh_attributes', 'usd_shader', 'usd_texture', 'visual_proxy',
    'background', 'camera', 'camera_intrinsics', 'camera_clipping', 'dome', 'dome.layout', 'dome.visibility',
    'light', 'lighting_alternatives',
})
PHYSICS_ONLY = frozenset({
    'actuator', 'actuator_control_scale', 'actuator_force_range', 'actuator_gains', 'actuator_limits',
    'actuator_transmission', 'actuator_velocity_limit', 'collision', 'collision_filter', 'collision_geometry',
    'contact_parameter', 'contact_parameters', 'derived_collision', 'derived_inertia', 'inertia', 'joint_armature',
    'joint_damping', 'joint_dynamics', 'joint_effort_limit', 'joint_friction', 'joint_velocity_limit',
    'mesh_collision', 'object_mass', 'physics_option', 'restitution', 'tendon_actuator', 'tendon_passive_force',
    'usd_collision_approximation', 'usd_collision_group', 'usd_drive', 'usd_filtered_pair', 'usd_inertia',
})
# A transformation of representation, not an omission of the feature. When
# the same feature is omitted in another target, its action is still dropped.
EXACT = frozenset({'body', 'joint_pivot', 'texture_alpha_unused'})
MAPPED = frozenset({'restitution', 'texture_orm_packing'})
BAKED = frozenset({'texture_emissive_layer'})
# Approximations requiring an explicit request or choice because physics could
# change. Derived loose meshes define the canonical collision/inertia, rather
# than degrading it during conversion, and are reported without rejecting it.
AUTHORING = frozenset({'derived_collision', 'derived_inertia'})
APPROXIMATIONS = frozenset({
    'derived_collision', 'derived_inertia', 'inertia', 'infinite_plane', 'joint', 'joint_layout',
    'joint_limits', 'joint_type', 'joint_effort_limit', 'joint_velocity_limit', 'mesh_collision', 'object_mass', 'root_link',
    'tendon_actuator', 'usd_collision_approximation', 'usd_joint', 'usd_joint_limits', 'usd_primitive_transform',
    'usd_subdivision', 'articulation_membership', 'geometry',
})


def category(feature, action):
    if feature in EXACT and action != 'dropped':
        return 'exact'
    if action == 'approximated':
        if feature in MAPPED:
            return 'mapped'
        if feature in APPEARANCE | APPROXIMATIONS:
            if feature in BAKED:
                return 'baked'
            return 'approximated'
    if feature in APPEARANCE and action == 'dropped':
        return 'dropped'
    return 'refused'
