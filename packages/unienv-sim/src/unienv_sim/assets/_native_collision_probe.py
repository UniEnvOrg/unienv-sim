"""Measure native explicit contact pairs and their collision geometry against sealed MJCF."""

import numpy as np

from ._probe_configurations import ProbeUnavailable
from ._soft_equality_probe import SourceChanged, _verify_leaf
from .overrides import AssetOverrides

PAIR_CHECK = 'collision_geometry.native_explicit_pairs'
GEOM_CHECK = 'collision_geometry.native_mjcf_geometry'
_GEOM_FIELDS = ('type', 'size', 'pos', 'quat', 'contype', 'conaffinity', 'condim', 'priority', 'friction',
                'solmix', 'solref', 'solimp', 'margin', 'gap', 'adhesion', 'surfacevel', 'fluid')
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
                         for key in _PAIR_FIELDS if hasattr(model, 'pair_' + key)))
                  for i, a, b in rows)


def _mesh_array(model, mesh, field):
    start = getattr(model, f'mesh_{field}adr')[mesh]
    count = getattr(model, f'mesh_{field}num')[mesh]
    return getattr(model, 'mesh_' + field)[start:start + count]


def _geometry_differences(mj, ref, loaded, a, b):
    if loaded.geom_plugin[b] >= 0:
        yield 'plugin'
    for field in _GEOM_FIELDS:
        if not hasattr(ref, 'geom_' + field):  # older MuJoCo versions lack adhesion/surface velocity
            continue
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


def _measure(mj, canonical, loaded, part):
    def reference_id(i):
        body = int(canonical.geom_bodyid[i])
        owner, name = canonical.body(body).name, canonical.geom(i).name
        if not owner or not name:
            raise ProbeUnavailable('sealed explicit-pair oracle requires named collision geoms and owners')
        if not body:
            owner = part.wrapper if part.root_name else 'world'
        else:
            owner = part.prefix + owner
        return owner, part.prefix + name

    def loaded_id(i):
        return loaded.body(int(loaded.geom_bodyid[i])).name, loaded.geom(i).name

    # Use native ownership plus the entity's actual namespaced records. This
    # includes wrapper geoms and detects extra/cross-entity pairs, even when
    # neither endpoint participates in the regular collision masks.
    reference_ids = set(range(canonical.ngeom))
    obs = set(map(int, part.gids)) | {i for i in range(loaded.ngeom)
                                     if loaded.geom(i).name.startswith(part.prefix)}
    want_rows, got_rows = _rows(canonical, reference_ids), _rows(loaded, obs)

    def colliders(model, owned, pairs, identity):
        explicit = {i for _, a, b in pairs for i in (a, b)}
        return {identity(i): i for i in owned if i in explicit or model.geom_contype[i] or model.geom_conaffinity[i]}

    want = colliders(canonical, reference_ids, want_rows, reference_id)
    got = colliders(loaded, obs, got_rows, loaded_id)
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


def observe(audit, asset, adapter, handle, entity):
    """True only when both native comparisons completed successfully."""
    path, choice = asset._canonical_path, handle.provenance
    if (audit.backend != 'mujoco' or asset.composition is not None or not handle.native or choice is None
            or not choice.native or choice.target != 'mjcf' or choice.resolved_path.resolve() != path.resolve()
            or asset.manifest is None or not asset.manifest.hashes or asset.overrides != AssetOverrides()):
        return False

    import mujoco as mj

    try:
        files = _verify_leaf(asset, path)
        reference = mj.MjModel.from_xml_path(str(path))
        _verify_leaf(asset, path)
        binding = adapter.native_binding(entity)
        want, got, count, diff = _measure(mj, reference, binding.model, adapter._parts[entity])
        if not want:
            raise ProbeUnavailable('no compiled explicit pairs in the sealed MJCF')
    except SourceChanged as exc:
        audit.item(PAIR_CHECK, asset.name, 'failed', detail=str(exc))
        return False
    except ProbeUnavailable as exc:
        audit.item(PAIR_CHECK, asset.name, 'unavailable', detail=str(exc))
        return False

    audit.evidence['native_collision_reference'] = dict(
        mode='sealed_mjcf_compiled_readback', source_sha256=files[path.name],
        pair_rows=len(want), distinct_pair_endpoints=len({pair for pair, _ in want}),
        loaded_pair_rows=len(got), collider_count=count,
        pair_fields=[key for key in _PAIR_FIELDS if hasattr(reference, 'pair_' + key)],
        local_pose_atol=_LOCAL_POSE_ROUNDOFF)
    audit.item(PAIR_CHECK, asset.name, 'passed' if want == got else 'failed',
               detail='compiled explicit geom-pair multiset including all pair parameters', expected=want, actual=got)
    matches = not any(diff.values())
    audit.item(GEOM_CHECK, asset.name, 'passed' if matches else 'failed',
               detail='compiled collider ownership, geometry, mesh arrays, masks and geom contact parameters', actual=diff)
    return matches and want == got
