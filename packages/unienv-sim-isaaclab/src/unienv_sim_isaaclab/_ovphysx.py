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
    if find_spec("ovphysx") is None:
        raise _unsupported("ovphysx_access", "runtime", "ovphysx requires unienv-sim-isaaclab[ovphysx] from https://pypi.nvidia.com")
    try:
        import physx_usd_schemas
        from ovphysx import newton_schema_root
        from ovrtx import usd_plugin_paths
        from ovstage import population
        from pxr import Plug

        # Lab's launcher configures the renderer runtime, but OvPhysX may
        # populate OVStage first and freeze its independent schema registry.
        renderer_schemas = [path for path in usd_plugin_paths()
                            if Path(path).is_dir() and Path(path).name != "usd_particle_field"]
        population.register_usd_schemas([*renderer_schemas, str(newton_schema_root()),
                                         *map(str, physx_usd_schemas.schema_paths())])
        registry = Plug.Registry()
        registered = {plugin.name.casefold() for plugin in registry.GetAllPlugins()}
        paths = [path for path in renderer_schemas if Path(path).name.casefold() not in registered]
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

    physx = world.native.backend_manager.get_physx_instance()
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


_SHARED = "/World/UniEnvPhysicsMaterials"


def _material_key(material):
    """Static, scalar, physics-only material from our USD exporter, not a shading graph."""
    if material.GetAllChildren() or material.GetAuthoredRelationships():
        return None
    attrs = []
    for attr in material.GetAuthoredAttributes():
        value = attr.Get()
        if attr.HasAuthoredConnections() or attr.GetNumTimeSamples() or not isinstance(value, (bool, int, float, str)):
            return None
        attrs.append((attr.GetName(), attr.GetTypeName(), attr.IsCustom(), attr.GetVariability(), value))
    return tuple(material.GetPrimTypeInfo().GetAppliedAPISchemas()), tuple(sorted(attrs))


def share_physics_materials(stage, env):
    """Hoist exported leaf materials out of the hierarchy replicated by PhysX.

    A cloned material consumes a slot in the 64K table even if identical.
    Tensor edits instead fork the selected shapes, not their USD material.
    Keep the shapes themselves (including paths and names) intact.
    """
    from pxr import Usd, UsdPhysics, UsdShade

    root = stage.GetPrimAtPath(env)
    if not root or stage.GetPrimAtPath(_SHARED):
        return
    materials = [p for p in Usd.PrimRange(root) if p.GetName() == "PhysicsMaterial" and p.HasAPI(UsdPhysics.MaterialAPI)]
    shared = {}
    for material in materials:
        shape = material.GetParent()
        binding = shape.GetRelationship("material:binding:physics")
        if (not shape.GetParent().GetCustomDataByKey("unienvSimLink") or not shape.HasAPI(UsdPhysics.CollisionAPI)
                or not binding or binding.GetTargets() != [material.GetPath()]):
            continue
        key = _material_key(material)
        if key is None:
            continue
        if key not in shared:
            target = UsdShade.Material.Define(stage, f"{_SHARED}/M{len(shared)}").GetPrim()
            schemas, attrs = key
            for schema in schemas:
                target.AddAppliedSchema(schema)
            for name, dtype, custom, variability, value in attrs:
                target.CreateAttribute(name, dtype, custom, variability).Set(value)
            shared[key] = target.GetPath()
        binding.SetTargets([shared[key]])
        material.SetActive(False)


def check_material_capacity(exc, stage, env, batch_size):
    from ovphysx.api import TaskError
    from pxr import Usd, UsdPhysics

    if not isinstance(exc, TaskError) or "limit of 64K materials reached" not in str(exc):
        return

    def count(path):
        root = stage.GetPrimAtPath(path)
        return sum(p.HasAPI(UsdPhysics.MaterialAPI) for p in Usd.PrimRange(root)) if root else 0

    raise _unsupported("ovphysx_material_capacity", "scene",
                       f"ovphysx: PhysX reached its 64K material limit building {batch_size} environments "
                       f"({count(env)} authored physics materials per environment and {count(_SHARED)} pooled). "
                       "Reduce the batch size, colliders or distinct materials.") from exc
