"""Measure native explicit contact pairs and their collision geometry against sealed MJCF."""

import numpy as np

from ._probe_configurations import ProbeUnavailable
from ._soft_equality_probe import SourceChanged, _native_spec, _pin, _verify_leaf
from .overrides import AssetOverrides

PAIR_CHECK = 'collision_geometry.native_explicit_pairs'
GEOM_CHECK = 'collision_geometry.native_mjcf_geometry'
_GEOM_FIELDS = ('type', 'size', 'pos', 'quat', 'contype', 'conaffinity', 'condim', 'priority', 'friction',
                'solref', 'solimp', 'margin', 'gap', 'adhesion', 'surfacevel', 'fluid')
_PAIR_FIELDS = ('dim', 'margin', 'gap', 'friction', 'solref', 'solreffriction', 'solimp', 'adhesion')
_LOCAL_POSE_ROUNDOFF = 1e-10


def _rows(model, owned):
    return [(i, int(a), int(b)) for i, (a, b) in enumerate(zip(model.pair_geom1, model.pair_geom2))
            if a in owned or b in owned]


def _pairs(model, rows, identity):
    # Sort full records, not a dict keyed by endpoint: duplicate pairs and all
    # their independent overrides must survive the comparison.
    return sorted((tuple(sorted((identity(a), identity(b)))),
                   tuple(tuple(np.asarray(getattr(model, 'pair_' + key)[i]).ravel().tolist())
                         for key in _PAIR_FIELDS))
                  for i, a, b in rows)


def _mesh_array(model, mesh, field):
    start = getattr(model, f'mesh_{field}adr')[mesh]
    count = getattr(model, f'mesh_{field}num')[mesh]
    return getattr(model, 'mesh_' + field)[start:start + count]


def _geometry_differences(mj, ref, loaded, a, b):
    if loaded.geom_plugin[b] >= 0:
        yield 'plugin'
    for field in _GEOM_FIELDS:
        expected = getattr(ref, 'geom_' + field)[a]
        actual = getattr(loaded, 'geom_' + field)[b]
        if field == 'quat' and np.dot(expected, actual) < 0:
            actual = -actual  # opposite quaternion sign denotes the same local orientation
        equal = (np.allclose(expected, actual, rtol=0., atol=_LOCAL_POSE_ROUNDOFF)
                 if field in {'pos', 'quat'} else np.array_equal(expected, actual))
        if not equal:
            yield field
    if ref.geom_type[a] == loaded.geom_type[b] == mj.mjtGeom.mjGEOM_MESH:
        x, y = int(ref.geom_dataid[a]), int(loaded.geom_dataid[b])
        for field in ('vert', 'face'):
            if not np.array_equal(_mesh_array(ref, x, field), _mesh_array(loaded, y, field)):
                yield 'mesh_' + field
        for field in ('pos', 'quat', 'scale'):
            attr = 'mesh_' + field
            if not np.array_equal(getattr(ref, attr)[x], getattr(loaded, attr)[y]):
                yield attr


def _measure(mj, canonical, loaded, *, prefix, world, owned):
    def reference_id(i):
        body = int(canonical.geom_bodyid[i])
        owner, name = canonical.body(body).name, canonical.geom(i).name
        if not owner or not name:
            raise ProbeUnavailable('sealed explicit-pair oracle requires named collision geoms and owners')
        return (prefix + owner if body else world), prefix + name

    def loaded_id(i):
        return loaded.body(int(loaded.geom_bodyid[i])).name, loaded.geom(i).name

    want_rows = _rows(canonical, range(canonical.ngeom))
    got_rows = _rows(loaded, owned)

    def colliders(model, owned, pairs, identity):
        explicit = {i for _, a, b in pairs for i in (a, b)}
        return {identity(i): i for i in owned if i in explicit or model.geom_contype[i] or model.geom_conaffinity[i]}

    want = colliders(canonical, range(canonical.ngeom), want_rows, reference_id)
    got = colliders(loaded, owned, got_rows, loaded_id)
    supported = {int(getattr(mj.mjtGeom, 'mjGEOM_' + kind))
                 for kind in ('PLANE', 'SPHERE', 'CAPSULE', 'ELLIPSOID', 'CYLINDER', 'BOX', 'MESH')}
    if any(int(canonical.geom_type[i]) not in supported or canonical.geom_plugin[i] >= 0 for i in want.values()):
        raise ProbeUnavailable('sealed explicit-pair oracle does not cover all authored geom types')
    unexpected = sorted(got.keys() - want.keys())
    missing = sorted(want.keys() - got.keys())
    changed = [{'geom': key, 'fields': fields} for key in sorted(want.keys() & got.keys())
               if (fields := list(_geometry_differences(mj, canonical, loaded, want[key], got[key])))]
    return (_pairs(canonical, want_rows, reference_id), _pairs(loaded, got_rows, loaded_id),
            len(want), {'missing': missing, 'unexpected': unexpected, 'changed': changed})


def _graft_reference(mj, asset, handle):
    """Independent native contact screen, certified against each pinned MJCF leaf."""
    recipe, route = asset.composition, handle.composition
    if (not recipe.strict or not route or not route.strict or route.replaying or route.realization != 'verbatim'
            or handle.supplied or handle.body_map or handle.joint_map or asset._alias_manifest
            or asset.has_alternatives or asset.overrides != AssetOverrides()
            or recipe.parts.keys() != route.parts.keys()):
        raise ProbeUnavailable('explicit pairs require a strict unmodified verbatim graft')
    for name, leaf in recipe.parts.items():
        selected = route.parts[name]
        if (leaf.composition or leaf.ir.root != 'world' or leaf.overrides != AssetOverrides()
                or leaf._alias_manifest or leaf.has_alternatives or not leaf.manifest or not leaf.manifest.hashes
                or selected._asset is not leaf or not selected.native or not selected.provenance
                or selected.provenance.target != 'mjcf' or selected.provenance.resolved_path != leaf._canonical_path):
            raise ProbeUnavailable('explicit pairs require sealed world-rooted canonical MJCF leaves')

    inputs, checks = [], []
    _pin(asset, handle, (), inputs, checks)
    spec = _native_spec(mj, asset)
    # The canonical graft materializes each part's parent pruning and mount
    # exclusions. Reapplying implicit parent pruning across mounts is not equivalent.
    spec.option.disableflags |= int(mj.mjtDisableBit.mjDSBL_FILTERPARENT)
    existing = {frozenset((e.bodyname1, e.bodyname2)) for e in spec.excludes}
    for a, b in asset.ir.collision_filter.exclude_pairs:
        if frozenset((a, b)) not in existing:
            spec.add_exclude(bodyname1=a, bodyname2=b)
    reference = spec.compile()

    # Compare each independent compile to its exact namespaced subset. A
    # cross-part pair belongs to both subsets but neither leaf, so cannot pass.
    for name, leaf in recipe.parts.items():
        prefix = '' if name == recipe.root else next(m.prefix for m in recipe.mounts if m.child == name)
        owners = {body for body, (slot, local) in route.names.items() if slot == name and body == prefix + local}
        owned = {i for i, body in enumerate(reference.geom_bodyid) if reference.body(int(body)).name in owners}
        want, got, _, diff = _measure(mj, _native_spec(mj, leaf).compile(), reference,
                                      prefix=prefix, world=prefix + 'world', owned=owned)
        if want != got or any(diff.values()):
            raise ProbeUnavailable(f'canonical graft changed native collision rows of {name!r}')
    for verify in checks:
        verify()
    return reference, dict(mode='sealed_mjcf_graft', inputs=inputs)


def _filters(mj, model, name):
    def pair(signature):
        a, b = signature >> 16, signature & 0xffff
        return sorted((name(model.body(a).name), name(model.body(b).name)))

    excluded = sorted(pair(int(sig)) for sig in model.exclude_signature)
    return dict(excluded=excluded, filterparent=not bool(model.opt.disableflags & mj.mjtDisableBit.mjDSBL_FILTERPARENT))


def observe(audit, asset, adapter, handle, entity):
    """True only when both native comparisons completed successfully."""
    if audit.backend != 'mujoco' or not handle.native:
        return False

    import mujoco as mj

    try:
        if asset.composition is not None:
            reference, proof = _graft_reference(mj, asset, handle)
        else:
            path, choice = asset._canonical_path, handle.provenance
            if (choice is None or not choice.native or choice.target != 'mjcf'
                    or choice.resolved_path.resolve() != path.resolve()
                    or asset.manifest is None or not asset.manifest.hashes or asset.overrides != AssetOverrides()):
                return False
            files = _verify_leaf(asset, path)
            reference = mj.MjModel.from_xml_path(str(path))
            _verify_leaf(asset, path)
            proof = dict(mode='sealed_mjcf_compiled_readback', source_sha256=files[path.name])
        loaded, part = adapter.native_binding(entity).model, adapter._parts[entity]
        # Include wrapper geoms and cross-entity pairs, even with zero masks.
        owned = set(map(int, part.gids))
        owned.update(i for i in range(loaded.ngeom) if loaded.geom(i).name.startswith(part.prefix))
        want, got, count, diff = _measure(mj, reference, loaded, prefix=part.prefix,
                                         world=part.wrapper if part.root_name else 'world', owned=owned)
        if asset.composition is not None:
            filters, actual = _filters(mj, reference, part.body_name), _filters(mj, loaded, str)
            if filters != actual:
                diff['filters'] = dict(expected=filters, actual=actual)
        if not want:
            raise ProbeUnavailable('no compiled explicit pairs in the sealed MJCF')
    except SourceChanged as exc:
        audit.item(PAIR_CHECK, asset.name, 'failed', detail=str(exc))
        return False
    except ProbeUnavailable as exc:
        audit.item(PAIR_CHECK, asset.name, 'unavailable', detail=str(exc))
        return False

    audit.evidence['native_collision_reference'] = dict(
        **proof, pair_rows=len(want), distinct_pair_endpoints=len({pair for pair, _ in want}),
        loaded_pair_rows=len(got), collider_count=count,
        pair_fields=list(_PAIR_FIELDS),
        local_pose_atol=_LOCAL_POSE_ROUNDOFF)
    audit.item(PAIR_CHECK, asset.name, 'passed' if want == got else 'failed',
               detail='compiled explicit geom-pair multiset including all pair parameters', expected=want, actual=got)
    matches = not any(diff.values())
    audit.item(GEOM_CHECK, asset.name, 'passed' if matches else 'failed',
               detail='compiled collider ownership, geometry, mesh arrays, masks and geom contact parameters', actual=diff)
    if matches and want == got and asset.composition is not None:
        audit.graft_contacts = reference
    return matches and want == got
