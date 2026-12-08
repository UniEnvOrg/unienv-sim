"""Version-sensitive Isaac Lab / Isaac Sim APIs and native audit observations."""

def audit_newton_contacts(world):
    """Read the completed step via Lab's public, sensor-populated contact buffer."""
    import numpy as np

    if not world.native_element('loaded_parity_contacts'):
        return None
    buffer = world.native.physics_manager.get_contacts()
    if buffer is None or buffer.force is None:
        return None
    count = int(buffer.rigid_contact_count.numpy()[0])
    if not 0 <= count <= min(buffer.rigid_contact_max, 16_384):
        return None
    if count == 0:
        return {'engine': 'newton', 'reported_pairs': 0, 'active_contacts': 0, 'strongest_contacts': []}
    force = buffer.force[:count].numpy()[:, :3]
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


def replicate_kit_rigid(stage, env_template, count):
    """Use the public Isaac Sim 6.2 cloner's physics environment IDs."""
    from unienv_sim.errors import unsupported

    from ._parity import PHYSICS_RULES

    try:
        from omni.kit.app import get_app

        manager = get_app().get_extension_manager()
        if not manager.is_extension_enabled("isaacsim.core.cloner"):
            manager.set_extension_enabled_immediate("isaacsim.core.cloner", True)
        from isaacsim.core.cloner import Cloner

        paths = [env_template.format(row) for row in range(count)]
        cloner = Cloner(stage=stage)
        cloner.replicate_physics(paths[0], paths, paths[0].rsplit("/", 1)[0],
                                  env_template.partition("{}")[0], enable_env_ids=True)
    except (ImportError, AttributeError, RuntimeError, TypeError) as exc:
        message = ("Batched rigid Kit worlds need Isaac Sim's isaacsim.core.cloner with native environment IDs; "
                   "install the supported Isaac Sim runtime or use num_envs=1")
        raise unsupported(PHYSICS_RULES, "physics.isaac.clone_replication.unsupported", "scene/clones", message,
                          consumer="isaaclab:physics", role="physics") from exc
    return cloner


def unregister_kit_rigid(cloner, source):
    # The public clone operation can unregister without cloning a new prim.
    cloner.clone(source, [source], replicate_physics=False, unregister_physics_replication=True)


def rtx_smooth_polygon_mesh(mesh, *, consumer="isaaclab.rtx"):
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


def capture_kit_rgb(sim):
    """Accumulate two native RTX subframes without advancing the timeline."""
    import omni.usd
    from isaaclab_physx.renderers.isaac_rtx_renderer_utils import (
        ensure_isaac_rtx_render_update,
    )

    # An on-demand frame can follow skipped physics ticks, a camera teleport,
    # or a masked edit. Do not seed it with another portable observation.
    omni.usd.get_context().reset_renderer_accumulation()
    for _ in range(2):
        sim.render()  # Start a new Lab render generation, not a physics step.
        ensure_isaac_rtx_render_update(force=True)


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
