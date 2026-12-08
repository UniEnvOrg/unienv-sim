"""OvPhysX wheel setup and public USD schema registration."""
from functools import cache
from importlib.util import find_spec
from pathlib import Path

from unienv_sim.errors import unsupported

from ._parity import PHYSICS_RULES


def _unsupported(rule, subject, message):
    return unsupported(PHYSICS_RULES, f"physics.isaac.{rule}", subject, message,
                       consumer="ovphysx:physics", role="physics")


@cache
def prepare_schemas():
    from isaaclab.utils.version import has_kit

    if has_kit():
        raise _unsupported("ovphysx_access", "runtime", "ovphysx requires a Kit-less process; use a separate host or choose isaaclab")
    if find_spec("ovphysx") is None:
        raise _unsupported("ovphysx_access", "runtime", "ovphysx requires unienv-sim-isaaclab[ovphysx] from https://pypi.nvidia.com")
    try:
        from ovphysx import codeless_schema_paths, newton_schema_root
        from ovrtx import usd_plugin_paths
        from ovstage import population
        from pxr import Plug

        # Lab's launcher configures the renderer runtime, but OvPhysX may
        # populate OVStage first and freeze its independent schema registry.
        renderer_schemas = [path for path in usd_plugin_paths()
                            if Path(path).is_dir() and Path(path).name != "usd_particle_field"]
        population.register_usd_schemas([*renderer_schemas, str(newton_schema_root())])
        registry = Plug.Registry()
        registered = {plugin.name.casefold() for plugin in registry.GetAllPlugins()}
        paths = [str(path) for path in codeless_schema_paths() if path.parent.name.casefold() not in registered]
        paths.extend(path for path in renderer_schemas if Path(path).name.casefold() not in registered)
        if paths:
            registry.RegisterPlugins(paths)
    except (ImportError, OSError, RuntimeError) as exc:
        raise _unsupported("ovphysx_access", "runtime", f"Could not load OvPhysX schemas: {exc}") from exc


def rest_mesh(native, representation):
    """Build-only readback through Lab's public OvPhysxView."""
    view = native.root_view
    prefix = "surface_deformable" if representation == "cloth" else "deformable"
    rest = "surface_deformable_rest_position" if representation == "cloth" else "deformable_rest_nodal_position"
    points = view.get_attribute(rest).numpy()
    simulation = view.get_attribute(f"{prefix}_sim_element_indices").numpy()
    collision = (simulation if representation == "cloth"
                 else view.get_attribute("deformable_collision_element_indices").numpy())
    return points, simulation, collision, int(collision.max()) + 1


_SHAPE_MATERIAL = "rigid_body_shape_friction_and_restitution"


def material_views(world, entity, bind, paths):
    """Bind each colliding link at compile time; preserve per-link shape padding."""
    from isaaclab_ov.sim.views import OvPhysxView
    from pxr import Usd, UsdPhysics

    physx = world.native.physics_manager.get_physx_instance()
    stage = world.native.stage
    result = {}
    for col, link in zip(bind.index.native_body_ids, bind.index.body_names, strict=True):
        path = paths[link]
        prim = stage.GetPrimAtPath(world.numbered_path(path, 0))
        count = sum(p.HasAPI(UsdPhysics.CollisionAPI) for p in Usd.PrimRange(prim)
                    if not p.HasAttribute("physics:collisionEnabled") or p.GetAttribute("physics:collisionEnabled").Get())
        if not count:
            continue
        view = OvPhysxView(physx, device=world.device, prim_paths=[world.numbered_path(path, row)
                                                                for row in range(world.batch_size)])
        binding = view.try_binding_for(_SHAPE_MATERIAL)
        if binding is None or binding.shape[0] != world.batch_size or binding.shape[1] != count:
            raise _unsupported("ovphysx_material_binding", f"entity/{entity}/{link}",
                               f"ovphysx: cannot bind the authored collision shapes on {entity}/{link}")
        result[col] = view, count
    return result


def author_deformable_schema(stage, root, cloth):
    """Apply the wheel's public schemas to pre-authored meshes (no remeshing)."""
    from ovphysx.utils import codeless, deformable
    from pxr import UsdGeom

    surface = root + "/surface"
    simulation = root + "/sim_mesh"
    if cloth:
        mesh = UsdGeom.Mesh.Define(stage, simulation)
        original = UsdGeom.Mesh.Get(stage, surface)
        mesh.CreatePointsAttr(original.GetPointsAttr().Get())
        mesh.CreateFaceVertexCountsAttr(original.GetFaceVertexCountsAttr().Get())
        mesh.CreateFaceVertexIndicesAttr(original.GetFaceVertexIndicesAttr().Get())
        return deformable.create_auto_surface_deformable_hierarchy(stage, root, simulation, surface, False, True)
    if not deformable.create_auto_volume_deformable_hierarchy(stage, root, simulation, simulation,
                                                              surface, False, False, True):
        return False
    # The helper also requests automatic cooking from the render surface.
    # Remove that opinion: this adapter supplies the simulation and collider
    # tets itself and checks their native readback before exposing state.
    body = stage.GetPrimAtPath(root)
    body.RemoveAppliedSchema("PhysxAutoDeformableBodyAPI")
    body.RemoveProperty("physxDeformableBody:cookingSourceMesh")
    mesh = UsdGeom.TetMesh.Get(stage, simulation)
    codeless.set_attr(mesh.GetPrim(), "omniphysics:restShapePoints", mesh.GetPointsAttr().Get())
    codeless.set_attr(mesh.GetPrim(), "omniphysics:restTetVtxIndices", mesh.GetTetVertexIndicesAttr().Get())
    mesh.GetPrim().CreateAttribute("deformablePose:default:omniphysics:points",
                                   mesh.GetPointsAttr().GetTypeName()).Set(mesh.GetPointsAttr().Get())
    return True
