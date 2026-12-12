"""Canonical meshes and nodal state through Isaac Lab's deformable asset API."""
import math

import numpy as np

from unienv_sim.errors import UnsupportedError
from unienv_sim.state import fields as f
from unienv_sim.world.build_report import DEFORMABLE_RULES

from ._binding import xyzw


def refuse(backend, spec, feature, detail):
    message = f"{backend}: {spec.name!r} ({spec.representation}) {detail}"
    item = DEFORMABLE_RULES.decide(f"deformable.{feature}.unsupported", f"deformable/{spec.name}",
                                   consumer=f"{backend}:physics", role="physics", detail=message)
    raise UnsupportedError(message, items=(item,))


def material_parameters(backend, spec):
    """Lower SI parameters, then apply validated native (possibly fitted) values."""
    m = spec.material
    cloth = spec.representation == "cloth"
    thickness = m.thickness if m.thickness is not None else .002
    young = m.youngs_modulus if m.youngs_modulus is not None else 2.e4
    nu = m.poisson_ratio if m.poisson_ratio is not None else .3
    stretch = m.stretch_stiffness if m.stretch_stiffness is not None else young * thickness
    shear = m.shear_stiffness if m.shear_stiffness is not None else stretch / (2 * (1 + nu))
    bend = m.bend_stiffness if m.bend_stiffness is not None else 0.
    if backend in {"isaaclab", "ovphysx"}:
        if cloth:
            # PhysX currently ignores surfaceStretch/ShearStiffness. Use
            # integrated isotropic membrane constants E*t and G*t instead.
            young = stretch / thickness
            if m.shear_stiffness is not None:
                if shear == 0. or stretch == 0.:
                    refuse(backend, spec, "material", "cannot express independently zero stretch or shear")
                inferred = stretch / (2 * shear) - 1
                if m.poisson_ratio is not None and not math.isclose(nu, inferred, rel_tol=1.e-6):
                    refuse(backend, spec, "material", "requires an isotropic stretch/shear/Poisson combination")
                nu = inferred
        params = dict(density=m.density, youngs_modulus=young, poissons_ratio=nu,
                      elasticity_damping=m.damping)
        if spec.friction is not None:
            params["dynamic_friction"] = spec.friction
        if cloth:
            params.update(surface_thickness=thickness, surface_bend_stiffness=bend / thickness**3)
        keys = params.keys() | {"dynamic_friction"} | ({"bend_damping"} if cloth else set())
    elif spec.representation == "rod":
        params = dict(density=m.density, thickness=2 * (m.radius if m.radius is not None else .005),
                      stretch_stiffness=young, bend_stiffness=young,
                      shear_stiffness=young / (2 * (1 + nu)), twist_stiffness=young / (2 * (1 + nu)))
        keys = params.keys()
    else:
        params = dict(density=m.density * thickness if cloth else m.density,
                      particle_radius=m.radius if m.radius is not None else .004)
        if cloth:
            if m.contact_thickness is not None:
                params["particle_radius"] = .5 * m.contact_thickness
                if "particle_radius" in m.overrides.get(backend, {}):
                    refuse(backend, spec, "material", "cannot combine contact_thickness with a particle_radius override")
            # Independent membrane and area terms are not identical to a
            # stretch/shear constitutive law. Report this approximation.
            params.update(tri_ke=shear, tri_ka=stretch, tri_kd=m.damping, edge_ke=bend, edge_kd=0.)
        else:
            params.update(k_mu=young / (2 * (1 + nu)),
                          k_lambda=young * nu / ((1 + nu) * (1 - 2 * nu)), k_damp=m.damping)
        keys = params.keys()
    overrides = m.overrides.get(backend, {})
    if unknown := overrides.keys() - keys:
        refuse(backend, spec, "material", f"has unsupported native material overrides: {sorted(unknown)}")
    params.update(overrides)
    for key, value in params.items():
        if (not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value)
                or (not 0 <= value < .5 if key == "poissons_ratio" else value < 0)
                or (key in {"density", "youngs_modulus", "particle_radius", "surface_thickness", "thickness"} and value <= 0)):
            refuse(backend, spec, "material", f"cannot use {key}={value!r} in the native material")
    return params


def newton_contact_settings(deformables):
    first = deformables[0]
    friction = first.friction
    if any(d.friction != friction for d in deformables):
        refuse("isaaclab-newton", first, "material", "requires a shared friction coefficient (VBD contact is scene-wide)")
    # SolverVBD's legacy self-contact "radius" is the full interaction
    # distance, unlike the particle radius for rigid contact. Preserve the
    # old mapping unless the author opts into a full contact thickness.
    radii = {(material_parameters("isaaclab-newton", d)["particle_radius"], d.material.contact_thickness)
             for d in deformables if d.representation != "rod"}
    if not radii:  # Cable capsules use the VBD rigid-body contact path.
        return friction, None
    self_contact = any(d.self_collision for d in deformables)
    if self_contact and (not all(d.self_collision for d in deformables) or len(radii) != 1):
        refuse("isaaclab-newton", first, "self_collision", "requires uniform self-contact flags and radii in a VBD scene")
    radius, thickness = next(iter(radii))
    return friction, (thickness or radius) if self_contact else None


def newton_config(scene, options, proxy_bodies):
    from isaaclab_newton.physics import NewtonCfg, NewtonShapeCfg, NewtonSoftContactCfg, VBDSolverCfg

    from ._native_options import configure
    from ._upstream import newton_proxy_config

    deformables = scene.deformables
    cable = any(d.representation == "rod" for d in deformables)
    mixed = bool(scene.robots or scene.objects or scene.slots)
    friction, distance = newton_contact_settings(deformables)
    settings = {} if distance is None else dict(particle_enable_self_contact=True,
                                                particle_self_contact_radius=distance,
                                                particle_self_contact_margin=2 * distance)
    vbd = VBDSolverCfg(iterations=10, rigid_body_particle_contact_buffer_size=1024, **settings)
    solver = vbd
    if mixed:
        if len({d.coupling for d in deformables}) > 1:
            refuse("isaaclab-newton", deformables[0], "rigid_coupling", "needs one shared proxy feedback mode")
        rigid = configure(uses_kit=False, options=options).solver_cfg
        try:
            solver = newton_proxy_config(rigid, vbd, cable=cable, one_way=deformables[0].coupling == "one_way",
                                         proxy_bodies=proxy_bodies)
        except (ImportError, AttributeError, TypeError) as exc:
            refuse("isaaclab-newton", deformables[0], "rigid_coupling",
                   f"requires the experimental-public isaaclab_contrib CouplerProxyCfg shipped in Isaac Lab 3.0.x: {exc}")
    elif options.get("solver"):
        refuse("isaaclab-newton", deformables[0], "rigid_coupling", "has no rigid entry for MJWarp solver overrides")
    cfg = NewtonCfg(solver_cfg=solver, num_substeps=4 if cable else 2,
                    soft_contact_cfg=NewtonSoftContactCfg(soft_contact_ke=8.e3, soft_contact_kd=1.e-2,
                                                         soft_contact_mu=1. if friction is None else friction))
    if cable:
        cfg.default_shape_cfg = NewtonShapeCfg(ke=2.5e3, kd=100., mu=1. if friction is None else friction)
    return cfg


def physx_contact_radius(spec):
    """Keep the native automatic offsets unless a radius or self-contact was requested."""
    if spec.material.contact_thickness is not None:
        return .5 * spec.material.contact_thickness
    radius = spec.material.radius
    return .002 if radius is None and spec.self_collision else radius


def author(world, spec, index):
    if spec.representation == "rod":
        from ._cable import author_cable

        return author_cable(world, spec, index)
    from isaaclab.assets import DeformableObjectCfg
    from isaaclab.sim import PreviewSurfaceCfg
    from isaaclab.sim.schemas import apply_surface_deformable_properties, apply_volume_deformable_properties
    from isaaclab.sim.utils import bind_physics_material, bind_visual_material
    from isaaclab.utils.string import string_to_callable
    from pxr import UsdGeom, UsdShade, Vt

    from ._usd import set_pose
    from ._visual_mirror import ENV0, REGEX

    rest = world.rest_geometry(spec.name)
    cloth = spec.representation == "cloth"
    stage = world.native.stage
    suffix = f"/Deformable{index}"
    path = ENV0 + suffix
    root = UsdGeom.Xform.Define(stage, path)
    set_pose(root.GetPrim(), world._build_sample.values[spec.name]["pose"][0])
    points = Vt.Vec3fArray.FromNumpy(rest.vertices.astype(np.float32))
    surface = UsdGeom.Mesh.Define(stage, path + "/surface")
    surface.CreatePointsAttr(points)
    surface.CreateFaceVertexCountsAttr([3] * len(rest.faces))
    surface.CreateFaceVertexIndicesAttr(rest.faces.ravel().tolist())
    surface.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    surface.CreateDoubleSidedAttr(cloth)
    if not cloth:
        # The public volume helper recognizes an existing TetMesh instead
        # of tetrahedralizing the surface. Keep ALL canonical vertex rows.
        tet = UsdGeom.TetMesh.Define(stage, path + "/sim_mesh")
        tet.CreatePointsAttr(points)
        tet.CreateTetVertexIndicesAttr(Vt.Vec4iArray.FromNumpy(rest.elements.astype(np.int32)))
        tet.CreateSurfaceFaceVertexIndicesAttr(Vt.Vec3iArray.FromNumpy(rest.faces.astype(np.int32)))
    params = material_parameters(world.backend_name, spec)
    fragments = []
    radius = None
    if not world.uses_newton:
        from isaaclab_physx.sim.schemas import PhysxDeformableBodyCfg
        from isaaclab_physx.sim.spawners.materials import (PhysxDeformableBodyMaterialCfg,
                                                          PhysxSurfaceDeformableBodyMaterialCfg)

        cls = PhysxSurfaceDeformableBodyMaterialCfg if cloth else PhysxDeformableBodyMaterialCfg
        radius = physx_contact_radius(spec)
        filter_distance = None if radius is None else 2 * radius
        fragments.append(PhysxDeformableBodyCfg(self_collision=spec.self_collision,
                                                self_collision_filter_distance=filter_distance))
    else:
        from isaaclab_newton.sim.spawners.materials import (NewtonDeformableBodyMaterialCfg,
                                                           NewtonSurfaceDeformableBodyMaterialCfg)

        cls = NewtonSurfaceDeformableBodyMaterialCfg if cloth else NewtonDeformableBodyMaterialCfg
    apply = apply_surface_deformable_properties if cloth else apply_volume_deformable_properties
    if world.uses_ovphysx:
        from ._ovphysx import author_deformable_schema

        if not author_deformable_schema(stage, path, cloth):
            refuse(world.backend_name, spec, "topology", "could not author the canonical OvPhysX deformable hierarchy")
    if not apply(path, fragments, create_if_missing=not world.uses_ovphysx, stage=stage):
        refuse(world.backend_name, spec, "topology", "could not author its canonical simulation mesh")
    if not world.uses_newton and radius is not None:
        from isaaclab.sim.schemas import apply_collision_properties
        from isaaclab_physx.sim.schemas import PhysxCollisionCfg

        if not apply_collision_properties(path + "/sim_mesh", [PhysxCollisionCfg(
                rest_offset=radius, contact_offset=2 * radius)], stage=stage):
            refuse(world.backend_name, spec, "material", "could not set native contact offsets")
    mat = cls(**params)
    material_path = path + "/physicsMaterial"
    (string_to_callable(mat.func) if isinstance(mat.func, str) else mat.func)(material_path, mat)
    bind_physics_material(path, material_path, stage=stage)
    if not UsdShade.MaterialBindingAPI(root.GetPrim()).ComputeBoundMaterial(materialPurpose="physics")[0]:
        refuse(world.backend_name, spec, "material", "could not bind its native physics material")
    if world.uses_kit:
        # The native skin is updated by PhysX integration, not immediately on
        # indexed state writes. RTX instead draws the canonical state mirror.
        surface.MakeInvisible()
    elif world._cameras and world._cameras.configs:
        visual = PreviewSurfaceCfg(diffuse_color=spec.color[:3], opacity=spec.color[3])
        visual_path = path + "/visualMaterial"
        visual.func(visual_path, visual)
        bind_visual_material(str(surface.GetPath()), visual_path, stage=stage)
        world._cameras.label_visual(spec.name, surface.GetPrim(), "surface", "surface")
        if ("ovrtx" in world._cameras.passes
                and world.render_options.get("deformable_shading", "smooth") == "smooth"):
            from ._upstream import rtx_smooth_polygon_mesh

            rtx_smooth_polygon_mesh(surface, consumer=f"{world.backend_name}.ovrtx")

    return DeformableObjectCfg(prim_path=REGEX + suffix, spawn=None)


def author_attachments(world, spec, cfg):
    from pxr import Gf, UsdGeom

    from ._upstream import vertex_attachment

    stage = world.native.stage
    cache = UsdGeom.XformCache()
    rest = world.rest_geometry(spec.name)
    for row in range(world.batch_size):
        path = world.numbered_path(cfg.prim_path, row)
        mesh = stage.GetPrimAtPath(path + "/sim_mesh")
        mesh_to_world = cache.GetLocalToWorldTransform(mesh)
        for i, attach in enumerate(spec.attachments):
            link_path = world.numbered_path(world.sensor_paths(attach.entity)[attach.link], row)
            link = stage.GetPrimAtPath(link_path)
            mesh_to_link = mesh_to_world * cache.GetLocalToWorldTransform(link).GetInverse()
            points = np.array([mesh_to_link.Transform(Gf.Vec3d(*rest.vertices[j]))
                               for j in attach.vertex_ids], dtype=np.float32)
            if not vertex_attachment(stage, f"{path}/Attachment{i}", mesh.GetPath(), link.GetPath(),
                                     attach.vertex_ids, points):
                refuse(world.backend_name, spec, "attachment", "needs the registered OmniPhysicsVtxXformAttachment schema")


def author_render_mesh(world, spec, index, rest=None):
    from isaaclab.sim.spawners.materials import PreviewSurfaceCfg
    from isaaclab.sim.utils import bind_visual_material
    from pxr import UsdGeom, Vt

    from unienv_sim.assets import initial_deformable_state
    from unienv_sim.world.build_report import OUTPUT_RULES

    from ._visual_mirror import ENV0

    stage = world.native.stage
    suffix = f"/DeformableVisual{index}"
    if spec.representation not in {"cloth", "volume"}:
        reason = f"RTX canonical mesh rendering needs a cloth or volume, not {spec.representation!r}"
        item = OUTPUT_RULES.decide("output.deformables.unsupported", f"deformable/{spec.name}",
                                   consumer="isaaclab.rtx", role="render", detail=reason)
        raise UnsupportedError(reason, items=(item,))
    rest = world.rest_geometry(spec.name) if rest is None else rest
    pose = world._build_sample.values[spec.name]["pose"][:1]
    points = initial_deformable_state(spec, rest, pose)[f.VERTEX_POS][0]
    mesh = UsdGeom.Mesh.Define(stage, ENV0 + suffix)
    mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(points.astype(np.float32)))
    mesh.CreateFaceVertexCountsAttr([3] * len(rest.faces))
    mesh.CreateFaceVertexIndicesAttr(rest.faces.ravel().tolist())
    # Native subdivision at refinement zero interpolates live shading normals
    # without subdividing the boundary. Do not set it on the simulation mesh.
    smooth = world.render_options.get("deformable_shading", "smooth") == "smooth"
    if smooth:
        from ._upstream import rtx_smooth_polygon_mesh

        rtx_smooth_polygon_mesh(mesh)
    else:
        mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    mesh.CreateDoubleSidedAttr(spec.representation == "cloth")
    path = str(mesh.GetPath())
    visual = PreviewSurfaceCfg(diffuse_color=spec.color[:3], opacity=spec.color[3])
    visual.func(path + "/visualMaterial", visual)
    bind_visual_material(path, path + "/visualMaterial", stage=stage)
    world._cameras.label_visual(spec.name, mesh.GetPrim(), "surface", "surface")
    return suffix


def write_render_meshes(world, state, rows):
    from pxr import UsdGeom, Vt

    from ._visual_mirror import ENV

    for name, suffix in world._soft_visuals.items():
        points = world._array(state[name][f.VERTEX_POS]).detach().cpu().numpy()
        for row, vertices in zip(rows.tolist(), points, strict=True):
            mesh = UsdGeom.Mesh.Get(world.native.stage, ENV.format(row) + suffix)
            mesh.GetPointsAttr().Set(Vt.Vec3fArray.FromNumpy(vertices))


class NodalBinding:
    def __init__(self, world, spec, native):
        from unienv_sim.assets import initial_deformable_state

        self.world, self.native = world, native
        rest = world.rest_geometry(spec.name)
        # Verify the runtime did not remesh, drop or reorder IDs. The authored
        # prototype is cloned before the core puts each row in its sampled pose.
        poses = world._build_sample.values[spec.name]["pose"][:1].repeat(world.batch_size, axis=0)
        expected = initial_deformable_state(spec, rest, poses)[f.VERTEX_POS]
        actual = native.data.nodal_pos_w.torch
        target = world._array(expected) + world._origins[:, None, :]
        if actual.shape != target.shape:
            refuse(world.backend_name, spec, "topology", f"native nodal shape {tuple(actual.shape)} differs from canonical {tuple(target.shape)}")
        if not world.uses_newton:
            from ._upstream import physx_rest_mesh

            try:
                if world.uses_ovphysx:
                    from ._ovphysx import rest_mesh

                    points, simulation, collision, count = rest_mesh(native, spec.representation)
                else:
                    points, simulation, collision, count = physx_rest_mesh(native)
            except Exception as exc:
                refuse(world.backend_name, spec, "topology", f"cannot inspect the native rest mesh: {exc}")

            def connectivity(elements):
                elements = np.sort(elements, axis=-1)
                return elements[np.lexsort(elements.T[::-1])]

            def centered(points):
                return points - points[:, :1]

            canonical = connectivity(rest.elements)
            if (count != len(rest.vertices) or simulation.shape != collision.shape
                    or any(not np.array_equal(connectivity(row), canonical) for row in (*simulation, *collision))
                    or not (np.allclose(centered(points), centered(expected), rtol=0, atol=2.e-5)
                            or np.allclose(centered(points), centered(rest.vertices[None]), rtol=0, atol=2.e-5))):
                refuse(world.backend_name, spec, "topology", "PhysX simulation or collision mesh differs from the canonical mesh")
        elif not (actual - target).abs().le(2.e-5).all():
            refuse(world.backend_name, spec, "topology", "Newton runtime nodal IDs differ from the canonical mesh")

        self.pins = []
        if world.uses_newton and spec.attachments:
            from isaaclab.utils.math import quat_apply_inverse

            init = initial_deformable_state(spec, rest, world._build_sample.values[spec.name]["pose"])
            points = world._array(init[f.VERTEX_POS])
            for pin in spec.attachments:
                ids = world._ids_tensor(tuple(pin.vertex_ids))
                mount = world._mount_pose(pin.entity, pin.link, world._rows(None))
                local = quat_apply_inverse(xyzw(mount[:, None, 3:]).expand(-1, len(ids), -1),
                                           points[:, ids] - mount[:, None, :3])
                self.pins.append((pin.entity, pin.link, ids, local))

    def update_pins(self, rows):
        if not self.pins or not len(rows):
            return
        from isaaclab.utils.math import quat_apply

        targets = self.native.data.nodal_kinematic_target.torch[rows].clone()
        for entity, link, ids, offsets in self.pins:
            mount = self.world._mount_pose(entity, link, rows)
            positions = quat_apply(xyzw(mount[:, None, 3:]).expand(-1, len(ids), -1), offsets[rows])
            targets[:, ids, :3] = mount[:, None, :3] + positions + self.world._origins[rows, None]
            targets[:, ids, 3] = 0.
        self.native.write_nodal_kinematic_target_to_sim_index(targets, env_ids=rows)
        self.native.write_data_to_sim()

    def read(self, rows):
        return {f.VERTEX_POS: self.native.data.nodal_pos_w.torch[rows] - self.world._origins[rows, None, :],
                f.VERTEX_VEL: self.native.data.nodal_vel_w.torch[rows]}

    def write(self, rows, patch):
        if f.VERTEX_POS in patch:
            self.native.write_nodal_pos_to_sim_index(patch[f.VERTEX_POS] + self.world._origins[rows, None, :], env_ids=rows)
        if f.VERTEX_VEL in patch:
            self.native.write_nodal_velocity_to_sim_index(patch[f.VERTEX_VEL], env_ids=rows)
