"""Version-sensitive Isaac Lab APIs and native audit observations."""

def audit_newton_contacts(world):
    """Read the completed step via Lab's public, sensor-populated contact buffer."""
    import numpy as np

    if not world.native_element('loaded_parity_contacts'):
        return None
    backend = world.native.backend_manager.backend
    outputs = backend.contact_observables  # final solve, including SensorContact's own requests
    if outputs is None or outputs.contact_f is None:
        return None
    buffer = outputs.contacts
    if buffer is None or buffer is not backend.contacts:
        return None
    count = int(buffer.rigid_contact_count.numpy()[0])
    if not 0 <= count <= min(buffer.rigid_contact_max, 16_384):
        return None
    if count == 0:
        return {'engine': 'newton', 'reported_pairs': 0, 'active_contacts': 0, 'strongest_contacts': []}
    force = outputs.contact_f[:count].numpy()[:, :3]
    if not np.isfinite(force).all():
        return None
    magnitudes = np.linalg.norm(force, axis=-1)
    active = np.flatnonzero(magnitudes > 1e-4)
    shapes = (buffer.rigid_contact_shape0[:count].numpy(), buffer.rigid_contact_shape1[:count].numpy())
    return {'engine': 'newton', 'reported_pairs': count, 'active_contacts': len(active),
            'strongest_contacts': [{'shape_ids': [int(ids[i]) for ids in shapes], 'force_n': float(magnitudes[i])}
                                   for i in sorted(active, key=lambda i: magnitudes[i], reverse=True)[:4]]}


def vertex_attachment(stage, path, sim_mesh, link, indices, positions):
    """Author explicit (not proximity-selected) vertex-to-link constraints.

    The OmniPhysics schema has no stable Python class in the supported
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
    """Isaac Lab's experimental-public authored-task coupling preset."""
    from isaaclab_newton.physics.coupling import CouplerEntryCfg, CouplerProxyCfg, CouplerProxyMappingCfg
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


def rtx_smooth_polygon_mesh(mesh, *, consumer):
    """Native RTX refinement override: interpolate without subdividing."""
    from pxr import Sdf, UsdGeom

    from unienv_sim.errors import unsupported

    from ._parity import RENDER_RULES

    prim = mesh.GetPrim()
    if not (mesh.CreateSubdivisionSchemeAttr().Set(UsdGeom.Tokens.catmullClark)
            and prim.CreateAttribute("refinementEnableOverride", Sdf.ValueTypeNames.Bool).Set(True)
            and prim.CreateAttribute("refinementLevel", Sdf.ValueTypeNames.Int).Set(0)):
        raise unsupported(RENDER_RULES, "output.isaac.deformable_rtx_smooth_unavailable", str(prim.GetPath()),
                          f"{consumer} could not set per-mesh zero refinement; select deformable_shading='flat'",
                          consumer=consumer, role="render")


def partition_light(prim, row):
    """Match the plain RTX camera partition token, not geometry's primvar."""
    from pxr import Sdf

    attr = prim.CreateAttribute("omni:scenePartition", Sdf.ValueTypeNames.Token)
    if not attr or not attr.Set(f"env_{row}"):
        raise RuntimeError(f"Could not set RTX scene partition on {prim.GetPath()}")


# Newton 1.6.1 SolverMuJoCo custom shape attributes. RAW is the mode generated
# by the public MujocoCollisionCfg fragment for an explicitly authored solref.
SOLREF = "mujoco.solref"
SOLREF_MODE = "mujoco.solref_mode"
SOLREF_RAW = 1


def newton_solref(view, model):
    """Native per-shape contact references in this asset's batched shape order."""
    import warp as wp

    from ._refusals import refuse

    try:
        solref = wp.to_torch(view.get_attribute(SOLREF, model)[:, 0])
        mode = wp.to_torch(view.get_attribute(SOLREF_MODE, model)[:, 0])
        if solref.shape != (*mode.shape, 2):
            raise ValueError("unexpected shape for MuJoCo contact parameters")
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        refuse("isaaclab-newton", "physics.isaac.restitution.unsupported", "geom/restitution",
               f"isaaclab-newton: runtime restitution needs batched Newton MuJoCo shape attributes: {exc}")
    return solref, mode


def write_newton_solref(view, model, solref, mode):
    import warp as wp

    view.set_attribute(SOLREF, model, wp.from_torch(solref[:, None].contiguous(), dtype=wp.vec2))
    view.set_attribute(SOLREF_MODE, model, wp.from_torch(mode[:, None].contiguous(), dtype=wp.int32))
