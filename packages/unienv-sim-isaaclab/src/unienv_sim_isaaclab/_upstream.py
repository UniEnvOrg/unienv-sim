"""Version-sensitive Isaac Lab / Isaac Sim APIs and native audit observations."""

def vertex_attachment(stage, path, sim_mesh, link, indices, positions):
    """Author explicit (not proximity-selected) vertex-to-link constraints.

    The Kit OmniPhysics schema has no stable Python class in the supported
    distribution. Check the registered typed schema and its properties before
    authoring; never substitute an auto attachment which may select other IDs.
    """
    from pxr import Tf, Usd, Vt

    schema = "OmniPhysicsVtxXformAttachment"
    registry = Usd.SchemaRegistry()
    if registry.GetTypeFromSchemaTypeName(schema) == Tf.Type.Unknown:
        return False
    prim = stage.DefinePrim(path, schema)
    ids = prim.GetAttribute("omniphysics:vtxIndicesSrc0")
    offsets = prim.GetAttribute("omniphysics:localPositionsSrc1")
    src0, src1 = [prim.GetRelationship(f"omniphysics:src{i}") for i in (0, 1)]
    return bool(ids and offsets and src0 and src1
                and ids.Set(list(indices))
                and offsets.Set(Vt.Vec3fArray.FromNumpy(positions))
                and src0.SetTargets([sim_mesh]) and src1.SetTargets([link]))


def newton_proxy_config(rigid, vbd, *, cable, one_way, proxy_bodies):
    """Isaac Lab 3.0's experimental-public authored-task coupling preset."""
    from isaaclab_contrib.coupling import CouplerEntryCfg, CouplerProxyCfg, CouplerProxyMappingCfg
    from isaaclab_newton.physics import NewtonCollisionPipelineCfg

    entities = r"/World/envs/env_[^/]+/Entity[0-9]+"
    proxies = [CouplerProxyMappingCfg(source="rigid", destination="soft", bodies=proxy_bodies,
        mode="lagged", proxy_relaxation=0. if one_way else .15, collide_interval=1,
        collision_pipeline=NewtonCollisionPipelineCfg(enable_rigid_soft_full_surface_contact=not cable),
    )] if proxy_bodies else []
    return CouplerProxyCfg(entries=[
        CouplerEntryCfg(name="rigid", solver_cfg=rigid, bodies=[entities]),
        CouplerEntryCfg(name="soft", solver_cfg=vbd, all_particles=not cable, include_static_shapes=True,
                        bodies=[r"/World/envs/env_[^/]+/Deformable[0-9]+"] if cable else []),
    ], proxies=proxies, iterations=1)


def physx_rest_mesh(native):
    """Public PhysX tensor view: cached rest data, not the warm-up step's positions."""
    view = native.root_view
    return (view.get_rest_nodal_positions().numpy(), view.get_simulation_element_indices().numpy(),
            view.get_collision_element_indices().numpy(), native.max_collision_vertices_per_body)


def cable_damping(stage, path, damping):
    """Newton USD schemas 0.8.0 fields not forwarded by Lab's CableMaterialCfg."""
    from pxr import Sdf

    material = stage.GetPrimAtPath(path)
    schema = "NewtonCurvesDeformableMaterialAPI"
    if not material or (not material.HasAPI(schema) and not material.ApplyAPI(schema)):
        return False
    for mode in ("Stretch", "Shear", "Bend", "Twist"):
        attr = material.GetAttribute(f"newton:curves{mode}Damping")
        if not attr or attr.GetTypeName() != Sdf.ValueTypeNames.Float or not attr.Set(float(damping)):
            return False
    return True


def cable_attachment(stage, path, curve, target, indices, offsets):
    """Newton's documented PhysicsAttachment point-to-xform USD convention."""
    from pxr import Sdf, Vt

    prim = stage.DefinePrim(path, "PhysicsAttachment")
    return bool(prim and prim.GetTypeName() == "PhysicsAttachment"
        and stage.GetPrimAtPath(curve) and stage.GetPrimAtPath(target)
        and prim.CreateRelationship("physics:src0").SetTargets([curve])
        and prim.CreateRelationship("physics:src1").SetTargets([target])
        and prim.CreateAttribute("physics:type0", Sdf.ValueTypeNames.Token).Set("point")
        and prim.CreateAttribute("physics:type1", Sdf.ValueTypeNames.Token).Set("xform")
        and prim.CreateAttribute("physics:indices0", Sdf.ValueTypeNames.IntArray).Set(list(indices))
        and prim.CreateAttribute("physics:coords1", Sdf.ValueTypeNames.Vector3fArray).Set(Vt.Vec3fArray.FromNumpy(offsets))
        and prim.CreateAttribute("physics:attachmentEnabled", Sdf.ValueTypeNames.Bool).Set(True))
