"""Lightweight proof of USD transport restores and Isaac adapter rule IDs."""

from unienv_sim.assets.ir import SCALAR_JOINT_TYPES
from unienv_sim.scene.parity import ParityRule, ParityRules


PHYSICS_RULES = ParityRules("physics", (
    ParityRule("physics.isaac.zero_dof_articulation.unsupported", "body.zero_dof_articulation", "refused",
               "OvPhysX cannot pin an empty articulation joint buffer"),
    ParityRule("physics.isaac.dynamic_weld.unsupported", "body.dynamic_weld", "refused",
               "require a single link for dynamic rigid objects without articulation"),
    ParityRule("physics.isaac.triangle_mesh.unsupported", "collision.triangle_mesh", "refused",
               "require an unarticulated fixed body for a triangle mesh collider"),
    ParityRule("physics.isaac.uniform_scale", "asset.uniform_scale", "exact", "bake scaled SI values into cached USD"),
    ParityRule("physics.isaac.armature", "joint.armature", "mapped", "set native DOF armature"),
    ParityRule("physics.isaac.friction", "joint.friction", "mapped", "set native absolute DOF friction"),
    ParityRule("physics.isaac.damping", "joint.damping", "mapped", "set native passive viscous damping"),
    ParityRule("physics.isaac.drive_damping", "joint.damping", "exact", "sum with uncapped zero-velocity position drive damping"),
    ParityRule("physics.isaac.speed", "joint.velocity_limit", "mapped", "set native physical velocity cap"),
    ParityRule("physics.isaac.speed.device_substep_clamp", "joint.velocity_limit", "approximated", "device_substep_clamp"),
    ParityRule("physics.isaac.kp", "actuator.kp", "mapped", "apply per-row explicit portable servo"),
    ParityRule("physics.isaac.kd", "actuator.kd", "mapped", "apply per-row explicit portable servo"),
    ParityRule("physics.isaac.clone_replication.unsupported", "collision.clone_isolation", "refused", "require native environment IDs or a single clone"),
    ParityRule("physics.isaac.clone_groups.pairs", "collision.clone_isolation", "mapped", "compile native asset-local group exclusions to pair filters"),
    ParityRule("physics.isaac.clone_groups.unsupported", "collision.clone_isolation", "refused", "preserve native collision policies"),
    ParityRule("physics.isaac.articulation_membership.unsupported", "joint.articulation_membership", "refused",
               "an excluded native scalar joint is not a bindable articulation DOF"),
    ParityRule("physics.isaac.joint_dynamics.unsupported", "joint.dynamics", "refused", "reject joint dynamics"),
    ParityRule("physics.isaac.coupling.unsupported", "joint.coupling", "refused", "reject joint coupling"),
    ParityRule("physics.isaac.tendon.drive", "asset.tendon_actuator", "native", "preserve native fixed-tendon force distribution"),
    ParityRule("physics.isaac.tendon.soft_limit", "joint.tendon.limits", "approximated", "set PhysX penalty-spring limits"),
    ParityRule("physics.isaac.tendon.rest_interval", "joint.tendon.rest_interval", "approximated", "use a dead-band penalty spring"),
    ParityRule("physics.isaac.tendon.unsupported", "joint.tendon", "refused", "reject tendon"),
    ParityRule("physics.isaac.override_target.unsupported", "override.field", "refused", "reject sampled field on target"),
    ParityRule("physics.isaac.restitution.solref", "geom.restitution", "approximated", "map restitution to elastic contact damping"),
    ParityRule("physics.isaac.sdf.mapped", "collision.sdf", "approximated", "sample the pinned convex solid with a native GPU SDF"),
    ParityRule("physics.isaac.sdf.unsupported", "collision.sdf", "refused", "require the pinned canonical Kit SDF solid"),
    ParityRule("physics.isaac.restitution.unsupported", "geom.restitution", "refused", "reject unsupported restitution"),
    ParityRule("physics.isaac.floating.ball_chain", "joint.internal_floating", "approximated", "use three parent-frame slides plus a quaternion ball joint"),
    ParityRule("physics.isaac.ovphysx_range_deformable", "sensor.range.mesh_deformation", "refused", "track rigid transforms only"),
    ParityRule("physics.isaac.ovphysx_access", "physics.ovphysx.runtime", "refused", "require a compatible Kit-less OvPhysX runtime"),
    ParityRule("physics.isaac.ovphysx_material_binding", "geom.runtime_material", "refused", "require a native view matching the authored shape array"),
    ParityRule("physics.isaac.ovphysx_material_host", "geom.runtime_material", "approximated",
               "allow explicit synchronous CPU material reads and writes", requires_opt_in=True),
    ParityRule("physics.isaac.ovphysx_material_host.refused", "geom.runtime_material", "refused",
               "require explicit CPU material access opt-in"),
    ParityRule("physics.isaac.equality_tuning.native", "joint.equality_tuning", "native", "author MuJoCo equality API parameters for Newton"),
    ParityRule("physics.isaac.equality_tuning.omitted", "joint.equality_tuning", "approximated", "use native PhysX constraint tuning"),
    ParityRule("physics.isaac.joint_spring.native", "joint.spring", "native", "use Newton's MuJoCo passive DoF parameters"),
    ParityRule("physics.isaac.joint_spring.drive", "joint.spring", "mapped", "set an unactuated PhysX DoF's fixed force drive"),
    ParityRule("physics.isaac.joint_spring.unsupported", "joint.spring", "refused", "reject spring sharing a commanded drive"),
    ParityRule("physics.isaac.gravity_compensation.unsupported", "body.gravity_compensation", "refused",
               "PhysX disables gravity per body but cannot scale it"),
    ParityRule("physics.isaac.speed.unsupported", "joint.velocity_limit", "refused", "reject unsupported physical velocity cap"),
))
RENDER_RULES = ParityRules("output", (
    ParityRule("output.isaac.dome_latlong_orientation", "lighting.dome.orientation", "baked",
               "reindex the source lat-long texels for RTX's native sky and image-based lighting"),
    ParityRule("output.isaac.rtx_rgb_denoising", "render.rtx.rgb_denoising", "mapped",
               "use native DLAA with two subframes and clear history between captures"),
    ParityRule("output.isaac.rtx_rgb_denoising_small", "render.rtx.rgb_denoising", "dropped",
               "RTX disables DLAA below a 64 by 64 render target"),
    ParityRule("output.isaac.rtx_light_partition", "lighting.rtx.per_clone.no_sampled_dome", "exact",
               "isolate clone-local analytic lights with native RTX scene partitions"),
    ParityRule("output.isaac.rtx_light_partition_with_dome", "lighting.rtx.per_clone.sampled_dome", "refused",
               "reject partitioned analytic lights with a light-sampled dome in a batched world"),
    ParityRule("output.isaac.rtx_dome_diffuse", "lighting.rtx.dome.diffuse", "dropped",
               "use dome only for sky, reflection and refraction in RTX strategy 3", requires_opt_in=True),
    ParityRule("output.isaac.rtx_opacity_mask", "material.alpha_mode", "mapped", "author Preview Surface opacity threshold"),
    ParityRule("output.isaac.rtx_opacity_texture", "material.opacity_texture", "mapped", "sample Preview Surface opacity for alpha testing"),
    ParityRule("output.isaac.rtx_normal_texture", "material.normal_texture", "approximated", "evaluate tangent-space Preview Surface normal mapping"),
    ParityRule("output.isaac.deformable_warp_material", "deformable.color", "dropped", "retain native Warp fallback shading on triangles"),
    ParityRule("output.isaac.deformable_warp_cable_color", "deformable.color", "mapped", "author displayColor on native capsule labels"),
    ParityRule("output.isaac.deformable_warp_opacity", "deformable.opacity", "dropped", "render Warp surfaces as opaque"),
    ParityRule("output.isaac.deformable_warp", "deformable.surface", "mapped", "draw native VBD meshes and capsules in Warp"),
    ParityRule("output.isaac.deformable_warp_smooth", "deformable.shading", "refused", "Warp soft hits expose only face normals; capsules use native analytic normals"),
    ParityRule("output.isaac.deformable_rtx_smooth_unavailable", "deformable.shading", "refused", "require the RTX per-prim refinement override"),
    ParityRule("output.isaac.deformable_rtx_smooth", "deformable.shading", "mapped", "use native RTX smooth normals at zero subdivision refinement"),
    ParityRule("output.isaac.deformable_ovrtx_flat", "deformable.shading", "refused",
               "split OVRTX cloth uses area-weighted vertex normals"),
    ParityRule("output.isaac.cloth_material", "deformable.visual_material", "mapped", "USD Preview Surface with metric rest UVs"),
    ParityRule("output.isaac.deformable_ovrtx_color", "deformable.color", "mapped", "bind the authored RGB colour as a USD Preview Surface"),
    ParityRule("output.isaac.deformable_ovrtx", "deformable.surface", "approximated",
               "draw updated USD meshes with incomplete coverage on curved surfaces"),
    ParityRule("output.isaac.deformable_ovrtx_rod", "deformable.surface", "mapped", "draw native capsules"),
    ParityRule("output.isaac.ovrtx_shared_lighting", "lighting.ovrtx.per_clone", "refused",
               "reject clone-local emitters or changing distant lights because OVRTX does not isolate them"),
    ParityRule("output.isaac.ovrtx_rgb_device", "render.ovrtx.rgb_rtx3080", "refused",
               "reject RGB on the measured multi-GPU configuration that returns black frames"),
    ParityRule("output.isaac.deformable_mirror", "deformable.surface", "exact", "draw canonical boundary from nodal state"),
    ParityRule("output.isaac.splat.dc", "splat.rgb", "approximated", "composite degree-zero Gaussian color"),
))


def physics_transport(ir, *, newton):
    """Only fields actually reconstructed after USD references are composed."""
    scalar = {j.name for j in ir.movable_joints if j.type in SCALAR_JOINT_TYPES}
    actuators = {a.name for a in ir.actuators if a.joint in scalar}
    effort_caps = {a.joint for a in ir.actuators if a.joint in scalar}
    unbounded = {j.name for j in ir.movable_joints if j.limits and j.limits.velocity == float("inf")}
    d6 = {j.name: j.type for j in ir.movable_joints if j.type in {"planar", "floating"}}

    def restored(loss):
        feature, item = loss.feature, loss.item
        if feature == "equality_solver_parameters":
            return newton
        if feature in {"joint_coupling", "tendon"}:
            return True  # The backend's preflight validates representable forms.
        if feature in {"actuator", "actuator_transmission", "actuator_limits"}:
            return item in actuators
        if feature in {"joint_armature", "joint_friction", "joint_damping"}:
            return item in scalar
        if feature == "joint_effort_limit":
            return item in effort_caps
        if feature == "joint_velocity_limit":
            return item in scalar and (not newton or item in unbounded)
        return newton and ((feature == "joint_type" and d6.get(item) == "planar")
                           or (feature == "articulation_membership" and d6.get(item) == "floating"))

    return restored
