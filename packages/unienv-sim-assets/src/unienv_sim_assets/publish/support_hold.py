"""G7 gravity hold: measure the package collider, not just reported contacts."""
import argparse
from contextlib import contextmanager
from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy.spatial.transform import Rotation

from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.assets._kinematics import matrix
from unienv_sim.assets._resources import replace_ir
from unienv_sim.assets.exporters._mesh import MeshMemo, geometry
from unienv_sim.assets.ir import AssetIR, Box, Capsule, CollisionGeom, ContactParams, Cylinder, Ellipsoid, Link, Sphere
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import link_pose_map

from .support import HALF_WIDTH, MAX_DEPTH, THICKNESS

DT = .005
STEPS = 4000
LATE = 3000


def _clouds(ir):
    """Link-local vertices and analytic primitives. Never use a visual fallback."""
    out = SimpleNamespace(ir=ir, meshes=MeshMemo(), loss=lambda *args: None,
                          fail=lambda code, message, **kw: ValueError(f"{code}: {message}"))
    clouds = {}
    for link in ir.links:
        pieces = []
        for geom in link.collisions:
            pose = matrix(geom.origin)
            shape = geom.geometry
            if isinstance(shape, (Capsule, Cylinder, Ellipsoid, Sphere)):
                pieces.append((shape, pose))
            else:
                for mesh in geometry(out, shape):
                    pieces.append((np.asarray(mesh.vertices) @ pose[:3, :3].T + pose[:3, 3], None))
        if pieces:
            clouds[link.name] = pieces
    if not clouds:
        raise ValueError('No collision geometry for support hold')
    return clouds


def _lowest(clouds, poses, axis=2, sign=1):
    """Minimum projection on a signed world axis for one link-pose sample."""
    low = np.inf
    for name, pieces in clouds.items():
        row = sign * poses[name][axis]
        for shape, origin in pieces:
            if origin is None:
                z = np.min(shape @ row[:3]) + row[3]
            else:
                a, b, c, z = row @ origin
                if isinstance(shape, Ellipsoid):
                    z -= np.linalg.norm(shape.radii * np.array([a, b, c]))
                elif isinstance(shape, Cylinder):
                    z -= shape.radius * np.hypot(a, b) + shape.length * abs(c) / 2
                else:
                    z -= shape.radius
                    if isinstance(shape, Capsule):
                        z -= shape.length * abs(c) / 2
            low = min(low, z)
    return float(low)


def _sample(clouds, names, poses):
    transforms = np.broadcast_to(np.eye(4), (len(names), 4, 4)).copy()
    transforms[:, :3, :3] = Rotation.from_quat(poses[:, [4, 5, 6, 3]]).as_matrix()
    transforms[:, :3, 3] = poses[:, :3]
    frames = dict(zip(names, transforms, strict=True))
    return _lowest(clouds, frames), frames


def _overlaps(clouds, frames, half_extents, thickness):
    # Conservative per-piece bounds. A handle can stay supported even when
    # the blade has gone through: that is a depth failure, not a full loss.
    for name, pieces in clouds.items():
        for piece in pieces:
            cloud = {name: [piece]}
            if (_lowest(cloud, frames) <= .005 and _lowest(cloud, frames, sign=-1) <= thickness
                    and all(_lowest(cloud, frames, axis, sign) <= half_extents[axis]
                            for axis in (0, 1) for sign in (-1, 1))):
                return True
    return False


def _metrics(clouds, names, root, samples, *, articulated,
             half_extents=(HALF_WIDTH, HALF_WIDTH), thickness=THICKNESS):
    start = samples[0, names.index(root), :3]
    depth = motion = tip = 0.
    for poses in samples:
        z, frames = _sample(clouds, names, poses)
        position = frames[root][:3, 3]
        depth = max(depth, -z)
        motion = max(motion, np.linalg.norm(position - start))
        tip = max(tip, np.arccos(np.clip(frames[root][2, 2], -1., 1.)))
    lost = not _overlaps(clouds, frames, half_extents, thickness)
    return dict(depth_m=float(depth), lost=bool(lost), late_motion_m=float(motion), tip_deg=float(np.degrees(tip)),
                articulated=articulated, passed=bool(not lost and depth <= MAX_DEPTH),
                motion_warning=bool(motion > .0005), tip_warning=bool(tip > np.radians(10)))


def _placement(clouds, frames):
    """Place the default-pose collider bounds, not the asset datum, on the slab."""
    lo = np.array([_lowest(clouds, frames, axis) for axis in (0, 1)])
    hi = -np.array([_lowest(clouds, frames, axis, -1) for axis in (0, 1)])
    offset = np.r_[-(lo + hi) / 2, -_lowest(clouds, frames)]
    half_extents = np.maximum(HALF_WIDTH, (hi - lo) / 2 + .5)
    return offset, half_extents


def _slab(size):
    geom = CollisionGeom('top', Box(size),
                         origin=Pose((0., 0., -THICKNESS / 2)), contact=ContactParams(.38, 0.))
    return Asset(AssetIR('slab', 'slab', (Link('slab', collisions=(geom,)),)))


@contextmanager
def _poses(world, names, *, native_links, remote):
    if not native_links or f.BODY_POSE in world.state()['item']:
        yield lambda: host(world.body_poses('item'))[0]
        return
    # A floating articulation may be rooted at a different body by PhysX.
    # In that case FK from the reported root would mask penetrations.
    if remote:
        yield None
        return
    from ovphysx.types import TensorType
    import warp as wp

    view = world.native_assets['item'].root_view
    order = [view.body_names.index(f'L{i}_{name}') for i, name in enumerate(names)]
    physics = world.native.physics_manager.get_physx_instance()
    links = physics.create_tensor_binding(prim_paths=view.prim_paths, tensor_type=TensorType.ARTICULATION_LINK_POSE)
    try:
        buf = wp.zeros(links.shape, dtype=wp.float32, device=world.device)

        def read():
            links.read(buf)
            return buf.numpy()[0, order][:, [0, 1, 2, 6, 3, 4, 5]]

        yield read
    finally:
        links.destroy()


def _prepare(asset):
    ir = asset.intrinsic_ir
    base = ir.standalone_scene_base
    if base is not None and base.origin != Pose():
        # The slab, not an empty standalone USD wrapper, places this free actor.
        ir = replace_ir(ir, joints=tuple(replace(j, origin=Pose()) if j is base else j for j in ir.joints))
        asset = Asset(ir)
    return asset, _clouds(ir), {k: matrix(v) for k, v in link_pose_map(ir).items()}


def legacy_fits(asset):
    """The old 6 m square had to cover the collider at the original datum."""
    _, clouds, frames = _prepare(asset)
    offset, _ = _placement(clouds, frames)
    return bool(np.linalg.norm(offset[:2]) <= 1. and all(
        _lowest(clouds, frames, axis, sign) >= -HALF_WIDTH
        for axis in (0, 1) for sign in (-1, 1)))


def measure(asset, backend, *, device=None, physics_host=None):
    asset, clouds, frames = _prepare(asset)
    offset, half_extents = _placement(clouds, frames)
    size = [*(2 * half_extents).tolist(), THICKNESS]
    slab = _slab(tuple(size))
    placement = dict(offset_m=offset.tolist(), slab_size_m=size)
    scene = SceneSpec(DT, objects=[ObjectSpec('slab', slab, fixed=True),
                                  ObjectSpec('item', asset, pose=Pose(tuple(offset)))])
    world = make_world(scene, physics=backend, device=device, physics_host=physics_host,
                       render=False, num_envs=1, seed=0, options={'timestep': DT})
    try:
        initialize(world, seed=0)
        effective = world.asset_ir('item')
        names = [link.name for link in effective.links]
        articulated = bool(effective.movable_joints)
        clouds = _clouds(effective)
        with _poses(world, names, native_links=articulated and backend == 'ovphysx',
                    remote=physics_host is not None) as read:
            if read is None:
                return dict(**placement, articulated=True, inconclusive='Remote OvPhysX did not expose native body poses')
            # Use the actual default configuration, including native articulation root selection.
            _, frames = _sample(clouds, names, read())
            correction, _ = _placement(clouds, frames)
            if np.max(np.abs(correction)) > 1e-6:
                pose = host(world.state()['item'][f.ROOT_POSE]).copy()
                pose[:, :3] += correction
                placement['offset_m'] = (offset + correction).tolist()
                world.write_state({'item': {f.ROOT_POSE: pose}})
        # A persistent native link binding may cache children across a root write.
        with _poses(world, names, native_links=articulated and backend == 'ovphysx',
                    remote=physics_host is not None) as read:
            if read is None:
                raise ValueError('Lost access to native link poses')
            _, frames = _sample(clouds, names, read())
            residual, _ = _placement(clouds, frames)
            if np.max(np.abs(residual)) > 1e-6:
                raise ValueError('Could not center the lowest collider bounds on the slab')
            samples = np.empty((STEPS - LATE + 1, len(names), 7))
            for step in range(1, STEPS + 1):
                if not np.isclose(world.step(), DT, rtol=0., atol=1e-9):
                    raise ValueError('Wrong support hold timestep')
                if step >= LATE:
                    samples[step - LATE] = read()
            if not np.isfinite(samples).all():
                raise ValueError('Nonfinite support hold pose')
            return placement | _metrics(clouds, names, effective.root, samples, articulated=articulated,
                                        half_extents=half_extents)
    finally:
        world.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('tree', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('backend', choices=('mujoco', 'ovphysx'))
    parser.add_argument('--device')
    parser.add_argument('--host-env')
    parser.add_argument('--host-python')
    args = parser.parse_args()
    physics_host = None
    if args.host_env or args.host_python:
        from unienv_sim.remote import HostConfig
        physics_host = HostConfig(env=args.host_env, interpreter=args.host_python)
    result = measure(Asset.load(args.tree), args.backend, device=args.device, physics_host=physics_host)
    args.output.write_text(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
