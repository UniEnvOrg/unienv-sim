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


def _shape(node, meshes):
    from unienv_sim.assets._loaded_model import geometry
    from unienv_sim.assets.importers._common import rotation
    from unienv_sim.state.kinematics import compose_pose

    fields = node.findall('./Geometry/*')
    if len(fields) != 1:
        raise ValueError('Expected one geometry per PxShape')
    geom, = fields
    pose = _pose(node, 'LocalPose')
    size, vertices = (), None
    if geom.tag in ('PxConvexMeshGeometry', 'PxTriangleMeshGeometry'):
        kind = 'convex_mesh' if geom.tag == 'PxConvexMeshGeometry' else 'mesh'
        reference = 'ConvexMesh' if kind == 'convex_mesh' else 'TriangleMesh'
        vertices = meshes[geom.findtext(reference)]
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


def read_shapes(path, owners):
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
            meshes[identifier] = _values(node, 'points', None).reshape(-1, 3)
    geoms, filters, seen = {link: [] for link in owners.values()}, [], set()
    for actor in root.iter():
        if actor.tag not in _ACTORS or actor.findtext('Name') not in owners:
            continue
        owner = actor.findtext('Name')
        if owner in seen:
            raise ValueError(f'Duplicate RepX physics owner {owner}')
        seen.add(owner)
        link = owners[owner]
        for node in actor.findall('./Shapes/PxShape'):
            if 'eSIMULATION_SHAPE' not in node.findtext('Flags', '').replace('|', ' ').split():
                continue
            shape = _shape(node, meshes)
            name = node.findtext('Name')
            words = _values(node, 'SimulationFilterData', 4, int).tolist()
            shape['filter_words'] = words
            geoms[link].append(shape)
            filters.append({'link': link, 'shape': name, 'words': words})
    return {'geoms': geoms, 'observed_owners': sorted(seen), 'filter_words': filters,
            'collision_source': 'PhysX RepX', 'repx_version': root.get('version')}


# UPSTREAM(asset_parity.cooked_collision_pair_table)
def snapshot_disposable_kit_world(world, entity):
    """Terminal observation for an isolated audit only. Never resume this world."""
    from omni.physx import get_physx_interface

    if not world.uses_kit or world.batch_size != 1 or tuple(world.scene.entity_names()) != (entity,):
        raise ValueError('RepX capture requires a disposable, single-entity Kit physics world')
    if world._rigids[entity].welded_static:
        return {'unavailable': {'collision_geometry': 'fixed welded assembly has no per-link solver ownership'},
                'unavailable_cause': {'collision_geometry': 'native_welded_ownership'}}
    owners = {world.numbered_path(pattern, 0): link for link, pattern in world.sensor_paths(entity).items()}
    with TemporaryDirectory(prefix='unienv-repx-') as directory:
        path = Path(directory) / 'snapshot.repx'
        if not get_physx_interface().save_scene_to_repx(str(path)):
            raise RuntimeError('PhysX failed to save the disposable scene to RepX')
        return read_shapes(path, owners)
