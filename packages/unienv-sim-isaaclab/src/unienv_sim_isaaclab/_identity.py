"""Collision identities shared by Newton contact readback and the CPU sidecar."""
from dataclasses import dataclass
import re
import warnings

from unienv_sim.state.layout import slot_entity, split_asset_key


Identity = tuple[str, str, str]


@dataclass(frozen=True)
class GeomIdentity:
    # Absolute template shape indices (world zero and global). Visual-only
    # shapes and sites omitted by SolverMuJoCo have no collision identity.
    shape_identity: dict[int, Identity]
    geom_identity: tuple[Identity, ...]
    names: tuple[Identity, ...]
    unresolved: tuple[Identity, ...]


def mjwarp_solver(world, *, required=True):
    from ._speed import _verified_runtime

    if not _verified_runtime():
        if not required:
            return None
        raise RuntimeError('Newton geom identity requires the verified Lab 3.0 / Newton 1.6.1 / MJWarp 3.12 runtime')
    from newton.solvers import SolverMuJoCo

    solver = getattr(world.native.physics_manager, '_solver', None)
    if not isinstance(solver, SolverMuJoCo) or solver.use_mujoco_cpu:
        if not required:
            return None
        raise RuntimeError('Newton geom identity requires SolverMuJoCo with MJWarp')
    return solver


def _entity(world, key):
    if key not in world._slot_sources:
        return key
    slot, choice = split_asset_key(key)
    return slot_entity(slot, choice) if slot in world.split_slots else slot


def _resolve(stage, path, exact, collisions):
    # Newton adds a suffix for each convex decomposition piece. Prefer the
    # actual prim: a source name can itself end in e.g. "_convex_0".
    prim = stage.GetPrimAtPath(path)
    if not prim:
        path = re.sub(r'_convex_\d+$', '', path)
        prim = stage.GetPrimAtPath(path)
    if path in exact:
        return exact[path]
    if not prim:
        return None
    source = prim.GetCustomDataByKey('unienvSimWeldSource')
    if source:
        if source in exact:
            return exact[source]
        prim = stage.GetPrimAtPath(source)
        if not prim:
            return None
    owner = prim.GetCustomDataByKey('unienvSimStaticOwner')
    link = stage.GetPrimAtPath(owner) if owner else prim.GetParent()
    if not link:
        return None
    key = (link.GetDisplayName(), prim.GetDisplayName())
    if key in collisions and (owner or (re.match(r'L\d+_', link.GetName()) and re.match(r'C\d+_', prim.GetName()))):
        return key
    if owner:
        # The static copy internally references its original plane. Native USD
        # need not have display names, so recover that exact source path.
        for spec in prim.GetPrimStack():
            for ref in spec.referenceList.GetAppliedItems():
                if not ref.assetPath and str(ref.primPath) in exact:
                    return exact[str(ref.primPath)]
    return None


def _build(world, labels, template_shapes):
    from ._visual_mirror import ENV0

    entities = {}
    for i, (key, entry) in enumerate(world._entries.items()):
        exact = {str(path): pair for path, pair in world._collider_paths[key]}
        collisions = {(link.name, geom.name) for link in entry.ir.links for geom in link.collisions}
        entities[f'Entity{i}'] = _entity(world, key), exact, collisions
    shapes, unresolved = {}, []
    for index in dict.fromkeys(map(int, template_shapes)):
        if index < 0 or index >= len(labels):
            raise RuntimeError(f'Invalid Newton template shape index {index}')
        label = labels[index]
        root = label.removeprefix(ENV0 + '/').partition('/')[0]
        entity, exact, collisions = entities.get(root, ('?', {}, set()))
        pair = _resolve(world.native.stage, label, exact, collisions) if label.startswith('/') else None
        if pair is None:
            identity = (entity, '?', label)
            unresolved.append(identity)
        else:
            identity = (entity, *pair)
        shapes[index] = identity
    if unresolved:
        warnings.warn(f'Newton: {len(unresolved)} unresolved collision shape(s); first: {unresolved[0]}',
                      RuntimeWarning, stacklevel=3)
    geoms = tuple(shapes[int(i)] for i in template_shapes)
    return GeomIdentity(shapes, geoms, tuple(sorted(set(geoms))), tuple(unresolved))


def geom_identity(world) -> GeomIdentity:
    """Resolve once per native build. MJWarp contact geom IDs index the template, not the batch."""
    if world._geom_identity is None:
        solver = mjwarp_solver(world)
        model = world.native.physics_manager.get_model()
        world._geom_identity = _build(world, model.shape_label, solver.mjc_geom_to_newton_shape.numpy()[0])
    return world._geom_identity
