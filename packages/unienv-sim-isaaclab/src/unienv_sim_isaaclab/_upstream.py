"""Isaac Sim USD schemas not wrapped by Isaac Lab asset configs."""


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


def refresh_vbd_joints(manager):
    """Project VBD's maximal-coordinate solve back into Lab's joint state API."""
    from newton import eval_ik

    model, state = manager.get_model(), manager.get_state_0()
    eval_ik(model, state, state.joint_q, state.joint_qd)


def physx_rest_mesh(native):
    """Public PhysX tensor view: cached rest data, not the warm-up step's positions."""
    view = native.root_view
    return (view.get_rest_nodal_positions().numpy(), view.get_simulation_element_indices().numpy(),
            view.get_collision_element_indices().numpy(), native.max_collision_vertices_per_body)
