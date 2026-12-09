"""Deserialize PhysX's public RepX scene snapshot, not an authored USD recook."""
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import numpy as np

_MAX_REPX_BYTES = 64 * 1024**2
_ACTORS = {'PxRigidStatic', 'PxRigidDynamic', 'PxArticulationLink'}


def _values(node, tag, width, convert=float):
    text = node.findtext(tag)
    if text is None:
        raise ValueError(f'{node.tag} has no {tag}')
    values = [convert(token) for token in text.split()]
    if (width is not None and len(values) != width) or not values or not np.isfinite(values).all():
        raise ValueError(f'Invalid RepX {node.tag}/{tag}')
    return np.asarray(values)


def _pose(node, tag):
    # RepX serializes PxTransform as quaternion xyzw followed by translation.
    pose = _values(node, tag, 7)[[4, 5, 6, 3, 0, 1, 2]]
    norm = np.linalg.norm(pose[3:])
    if norm < 1e-12:
        raise ValueError(f"Zero quaternion in {node.tag}/{tag}")
    pose[3:] /= norm  # RepX serializes finite-precision quaternions.
    return pose


def _shape(node, meshes, *, sdf=False):
    from unienv_sim.assets._loaded_model import geometry
    from unienv_sim.assets.importers.primitives import rotation
    from unienv_sim.state.kinematics import compose_pose

    fields = node.findall('./Geometry/*')
    pose = _pose(node, 'LocalPose')
    if not fields:
        if sdf:
            raise ValueError('RepX did not identify an active SDF triangle mesh')
        # Kit serializes the native shape and filter words but omits the
        # geometry for some extension geometries (e.g. the ANYmal cylinders).
        out = geometry('repx_unserialized', pose[:3], pose[3:])
        out['observation_limit'] = 'asset_parity.repx_extension_geometry'
        return out
    if len(fields) != 1:
        raise ValueError('Expected at most one geometry per PxShape')
    geom, = fields
    size, vertices = (), None
    if geom.tag in ('PxConvexMeshGeometry', 'PxTriangleMeshGeometry'):
        kind = 'convex_mesh' if geom.tag == 'PxConvexMeshGeometry' else 'mesh'
        reference = 'ConvexMesh' if kind == 'convex_mesh' else 'TriangleMesh'
        identifier = geom.findtext(reference)
        if kind == 'mesh' and sdf and identifier in meshes and meshes[identifier] is None:
            # RepX omits SDF triangle bytes. The caller must already have a
            # live SDF witness for this active shape identity, never a proxy.
            return geometry('repx_unserialized', pose[:3], pose[3:])
        vertices = meshes[identifier]
        if vertices is None:
            raise ValueError(f'RepX did not serialize mesh {identifier}')
        scale = _values(geom, 'Scale/Scale', 3)
        axis = rotation(_values(geom, 'Scale/Rotation', 4)[[3, 0, 1, 2]])
        vertices = (vertices @ axis.T * scale) @ axis  # PxMeshScale is R^T diag(s) R.
    elif geom.tag == 'PxBoxGeometry':
        kind, size = 'box', _values(geom, 'HalfExtents', 3)
    elif geom.tag == 'PxSphereGeometry':
        kind, size = 'sphere', _values(geom, 'Radius', 1)
    elif geom.tag == 'PxCapsuleGeometry':
        kind = 'capsule'
        size = np.r_[_values(geom, 'Radius', 1), _values(geom, 'HalfHeight', 1)]
        pose = compose_pose(pose, np.array([0., 0., 0., 2**-.5, 0., 2**-.5, 0.]))  # Z axis -> PhysX X.
    elif geom.tag == 'PxPlaneGeometry':
        kind = 'plane'
        pose = compose_pose(pose, np.array([0., 0., 0., 2**-.5, 0., 2**-.5, 0.]))
    else:
        kind = geom.tag  # Unknown geometry stays unmeasured by the comparator.
    return geometry(kind, pose[:3], pose[3:], size=size, vertices=vertices)


def read_shapes(path, owners, *, static_links=None, sdf_shapes=()):
    """Read named simulation shapes; ownership is known before exporting RepX."""
    if path.stat().st_size > _MAX_REPX_BYTES:
        raise ValueError('RepX snapshot exceeds audit budget')
    root = ET.parse(path).getroot()
    if root.tag != 'PhysXCollection':
        raise ValueError('Not a PhysX RepX scene')
    # Resolve only meshes that a simulation shape references; PhysX may
    # serialize internal or unused primitives alongside the actual colliders.
    used = {value.text for tag in ('ConvexMesh', 'TriangleMesh') for value in root.iter(tag)}
    meshes = {}
    for node in root:
        if node.tag not in ('PxConvexMesh', 'PxBVH33TriangleMesh', 'PxBVH34TriangleMesh', 'PxTriangleMesh'):
            continue
        identifier = node.findtext('Id')
        if identifier in used:
            if identifier in meshes:
                raise ValueError(f'Duplicate RepX mesh id {identifier}')
            meshes[identifier] = (None if node.tag != 'PxConvexMesh' and node.findtext('points') is None
                                  else _values(node, 'points', None).reshape(-1, 3))
    from unienv_sim.state.kinematics import compose_pose, relative_pose

    static_links = static_links or {}
    geoms, filters, seen = {link: [] for link in owners.values()}, [], set()
    for actor in root.iter():
        owner = actor.findtext('Name') if actor.tag in _ACTORS else None
        if owner is None:
            continue
        static_pose = None
        if owner in owners:
            link = owners[owner]
        elif actor.tag == 'PxRigidStatic' and (parent := owner.rpartition('/')[0]) in static_links:
            # When a collider has no rigid-body API, PhysX gives the native
            # actor the collider's own path. Transform its measured pose into
            # the canonical link frame; do not substitute the authored shape.
            link, frame = static_links[parent]
            static_pose = relative_pose(frame, _pose(actor, 'GlobalPose'))
        else:
            continue
        if owner in seen:
            raise ValueError(f'Duplicate RepX physics owner {owner}')
        seen.add(owner)
        for node in actor.findall('./Shapes/PxShape'):
            if 'eSIMULATION_SHAPE' not in node.findtext('Flags', '').replace('|', ' ').split():
                continue
            name = node.findtext('Name')
            shape = _shape(node, meshes, sdf=name in sdf_shapes)
            if static_pose is not None:
                pose = compose_pose(static_pose, np.r_[shape['position'], shape['quaternion']])
                shape['position'], shape['quaternion'] = pose[:3].tolist(), pose[3:].tolist()
            words = _values(node, 'SimulationFilterData', 4, int).tolist()
            shape['filter_words'] = words
            shape['shape_path'] = name
            geoms[link].append(shape)
            filters.append({'link': link, 'shape': name, 'words': words})
    return {'geoms': geoms, 'observed_owners': sorted(seen), 'filter_words': filters,
            'collision_source': 'PhysX RepX', 'repx_version': root.get('version')}


def _stage_excluded_pairs(stage, owners, ir, *, collider_paths=()):
    """Exact collider opt-outs declared on the live stage, not the solver's pairs."""
    from collections import defaultdict

    from pxr import Sdf, Usd, UsdPhysics
    from unienv_sim.assets.exporters.primitives import usd_identifier

    links = {link.name: link for link in ir.links}
    owners = {Sdf.Path(path): link for path, link in owners.items()}
    colliders, by_path, covered = {}, defaultdict(set), set()
    exact, exact_keys = {}, set()
    for path, key in collider_paths:
        if path in exact or key in exact_keys:
            raise ValueError(f'duplicate selected USD collider path or identity {path}: {key}')
        exact[path] = key
        exact_keys.add(key)
    for path, link in owners.items():
        prim = stage.GetPrimAtPath(path)
        if not prim:
            raise ValueError(f'no live USD owner at {path}')
        expected = {g.name for g in links[link].collisions}
        generated = {f'C{i}_{usd_identifier(g.name)}': g.name for i, g in enumerate(links[link].collisions)}
        for p in Usd.PrimRange(prim):
            api = UsdPhysics.CollisionAPI(p)
            if not api or not api.GetCollisionEnabledAttr().Get():
                continue
            source = p.GetPath()
            # A collider belongs only to its nearest mapped ancestor.
            parent = source
            while parent not in owners:
                parent = parent.GetParentPath()
            if parent != path:
                continue
            if (key := exact.get(source)) is not None:
                if key[0] != link or key[1] not in expected:
                    raise ValueError(f'no canonical identity for selected USD collider {source}: {key}')
            else:
                # Generated prim names identify the export slot. Display
                # names are the last resort when no source path was recorded.
                name = generated.get(p.GetName()) or p.GetDisplayName() or p.GetName()
                key = (link, name)
                if name not in expected or key in exact_keys:
                    raise ValueError(f'unmapped live USD collider {source}')
            if key in covered:
                raise ValueError(f'unmapped or duplicate live USD collider {source}')
            colliders[source] = key
            covered.add(key)
            while source and source != Sdf.Path.absoluteRootPath:
                by_path[source].add(key)
                source = source.GetParentPath()
    if covered != {(link.name, g.name) for link in ir.links for g in link.collisions}:
        raise ValueError('live USD collider ownership is not complete')
    # Keep both declarations and comparisons bounded. Never truncate a pair
    # set and compare the truncated observations as if they were complete.
    if len(colliders) > 512:
        raise ValueError('live USD collider pair observation exceeds audit budget')

    pairs = set()

    def add(left, right):
        pairs.update(tuple(sorted((a, b))) for a in left for b in right if a[0] != b[0])

    groups = {}
    for prim in stage.Traverse():
        path = prim.GetPath()
        if path in by_path and prim.HasAPI(UsdPhysics.FilteredPairsAPI):
            for target in UsdPhysics.FilteredPairsAPI(prim).GetFilteredPairsRel().GetForwardedTargets():
                if target not in by_path and not stage.GetPrimAtPath(target):
                    raise ValueError(f'unresolved live filtered-pair target {target}')
                add(by_path[path], by_path.get(target, ()))
        if prim.IsA(UsdPhysics.CollisionGroup):
            group = UsdPhysics.CollisionGroup(prim)
            query = group.GetCollidersCollectionAPI().ComputeMembershipQuery()
            members = {key for path, key in colliders.items() if query.IsPathIncluded(path)}
            if members and (group.GetInvertFilteredGroupsAttr().Get() or group.GetMergeGroupNameAttr().Get()):
                raise ValueError(f'unsupported live USD collision group at {path}')
            groups[path] = (members, group.GetFilteredGroupsRel().GetForwardedTargets())
    for members, targets in groups.values():
        for target in targets:
            if members and target not in groups:
                raise ValueError(f'unresolved live filtered group {target}')
            add(members, groups.get(target, ((), ()))[0])
    return sorted(pairs)


def _bind_canonical_slots(observed, ir, collider_paths):
    from unienv_sim.assets.exporters.primitives import usd_identifier

    exact = {str(path): key for path, key in collider_paths}
    exact_keys = set(exact.values())
    filters = {item['shape']: item for item in observed['filter_words'] if item['shape']}
    for link in ir.links:
        slots = {geom.name: i for i, geom in enumerate(link.collisions)}
        generated = {f'C{i}_{usd_identifier(name)}': name for name, i in slots.items()}
        for shape in observed['geoms'].get(link.name, ()):
            path = shape['shape_path']
            if (key := exact.get(path)) is not None:
                owner, name = key
                if owner != link.name or name not in slots:
                    raise ValueError(f'RepX shape does not match its selected USD collider at {path}')
            else:
                # Generated prim names encode the slot; for a welded shape
                # that name was read from the real source prim before RepX.
                original = shape.get('original_name')
                name = generated.get(original or (path or '').rsplit('/', 1)[-1])
                if name is None or (original is None and (link.name, name) in exact_keys):
                    continue  # A checked path cannot be replaced by a guessed basename.
            slot = shape['canonical_slot'] = slots[name]
            if path in filters:
                filters[path]['canonical_slot'] = slot


# UPSTREAM(asset_parity.cooked_collision_pair_table)
def snapshot_disposable_kit_world(world, entity):
    """Terminal observation for an isolated audit only. Never resume this world."""
    from omni.physx import get_physx_interface

    if not world.uses_kit or world.batch_size != 1 or tuple(world.scene.entity_names()) != (entity,):
        raise ValueError('RepX capture requires a disposable, single-entity Kit physics world')
    bind = world._rigids[entity]
    stage = world.native.stage
    owners = {world.numbered_path(pattern, 0): link for link, pattern in world.sensor_paths(entity).items()}
    # Capture non-destructive stage declarations before the terminal call.
    # Moving colliders into one welded native actor makes internal pair
    # declarations inapplicable; no exact runtime pair claims are made there.
    declared = {}
    if not bind.welded_static:
        try:
            declared['stage_excluded_pairs'] = _stage_excluded_pairs(
                stage, owners, bind.ir, collider_paths=world._collider_paths[entity])
        except (ValueError, RuntimeError) as exc:
            declared['stage_pair_readback_unavailable'] = str(exc)
    welded, static_links = {}, {}
    if bind.scene_base:
        # Native env_0 may have a nonzero placement. Use the instantiated USD
        # link frame to express each native static actor locally.
        from pxr import UsdGeom
        from unienv_sim.assets._kinematics import quaternion

        cache = UsdGeom.XformCache()
        for path, link in owners.items():
            if link not in bind.anchored:
                continue
            frame = cache.GetLocalToWorldTransform(stage.GetPrimAtPath(path))
            static_links[path] = (link, np.r_[np.asarray(frame.ExtractTranslation()),
                                             quaternion(np.asarray(frame.ExtractRotationMatrix()).T)])
    if bind.welded_static:
        from pxr import Usd, UsdGeom, UsdPhysics
        from unienv_sim.assets._kinematics import quaternion

        actor_path, = owners
        actor = stage.GetPrimAtPath(actor_path)
        cache = UsdGeom.XformCache()
        actor_world = cache.GetLocalToWorldTransform(actor)
        # Welded native entry aliases the same physical root for every link.
        # Recover the generated canonical link tags from USD before capture.
        scope = stage.GetPrimAtPath(actor_path.split('/Asset/', 1)[0])
        labels = {p.GetPath(): p.GetDisplayName() for p in Usd.PrimRange(scope)
                  if p.GetCustomDataByKey('unienvSimLink')}
        for p in Usd.PrimRange(actor):
            if not p.HasAPI(UsdPhysics.CollisionAPI):
                continue
            original_path = p.GetCustomDataByKey('unienvSimWeldSource')
            if not original_path:
                continue
            source = stage.GetPrimAtPath(original_path)
            link = source.GetParent()
            while link and link.GetPath() not in labels:
                link = link.GetParent()
            label = labels.get(link.GetPath()) if link else None
            if label not in bind.index.body_names:
                continue
            local = actor_world * cache.GetLocalToWorldTransform(link).GetInverse()
            rot = np.asarray(local.ExtractRotationMatrix()).T
            if not np.allclose(rot.T @ rot, np.eye(3), atol=1e-5) or np.linalg.det(rot) <= 0.:
                continue
            q = quaternion(rot)
            welded[str(p.GetPath())] = (label, np.r_[np.asarray(local.ExtractTranslation()), q], source.GetName())
    sdf_witness = {}
    if overlays := world._sdf_paths.get(entity):
        from ._sdf import observe

        sdf_witness = observe(stage, overlays)
    with TemporaryDirectory(prefix='unienv-repx-') as directory:
        path = Path(directory) / 'snapshot.repx'
        if not get_physx_interface().save_scene_to_repx(str(path)):
            raise RuntimeError('PhysX failed to save the disposable scene to RepX')
        observed = read_shapes(path, owners, static_links=static_links, sdf_shapes=sdf_witness)
    from unienv_sim.state.kinematics import compose_pose

    for link in bind.ir.links:
        observed['geoms'].setdefault(link.name, [])
    if welded:
        physical = observed['geoms'][bind.ir.root]
        observed['geoms'][bind.ir.root] = unmapped = []
        for shape in physical:
            transfer = welded.get(shape['shape_path'])
            if transfer is None:
                unmapped.append(shape)
                continue
            label, relative, original_name = transfer
            pose = compose_pose(relative, np.r_[shape['position'], shape['quaternion']])
            shape['position'], shape['quaternion'] = pose[:3].tolist(), pose[3:].tolist()
            shape['original_name'] = original_name
            observed['geoms'][label].append(shape)
        for item in observed['filter_words']:
            if (transfer := welded.get(item['shape'])) is not None:
                item['link'], _, item['original_name'] = transfer

    _bind_canonical_slots(observed, bind.ir, world._collider_paths[entity])
    if sdf_witness:
        from unienv_sim.assets.importers.primitives import rotation

        # Require both the live SDF view and the terminal active simulation
        # shape under its canonical owner. A USD triangle mesh alone is not
        # evidence that the GPU field was loaded.
        matched = set()
        for link, shapes in observed['geoms'].items():
            for shape in shapes:
                path = shape['shape_path']
                if path not in sdf_witness:
                    continue
                (owner, geom), _, pose = overlays[path]
                if (owner != link or path in matched or shape['type'] not in ('mesh', 'repx_unserialized')
                        or not np.allclose(shape['position'], pose.position, atol=1e-5, rtol=0)
                        or not np.allclose(rotation(shape['quaternion']), rotation(pose.quat), atol=1e-5, rtol=0)):
                    raise ValueError(f'Kit SDF: terminal shape does not match its active collider at {path}')
                matched.add(path)
                shape['sdf_witness'] = sdf_witness[path]
                shape['sdf_collider'] = [link, geom]
        if matched != sdf_witness.keys():
            raise ValueError('Kit SDF: terminal RepX did not observe every active SDF simulation shape')
    return dict(observed, **declared)
