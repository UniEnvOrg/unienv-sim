"""Shared, backend-independent fixture geometry and dense-reward inputs."""
from itertools import product
from pathlib import Path

import numpy as np
from unienv_interface.backends import NumpyComputeBackend
from unienv_sim import Asset, ObjectSpec, Pose
from unienv_sim.assets import (
    AssetIR,
    Box,
    Capsule,
    CollisionGeom,
    Cylinder,
    Ellipsoid,
    Link,
    Mesh,
    Sphere,
    TriangleMesh,
    VisualGeom,
)
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import link_pose_map, rotate

from ..embodiments import _frames
from ..state import Leaf
from . import Task
from .predicates import dist
from .tabletop import _eef


def fixture(world, name, pose, pieces, finish, *, visual=None):
    """Add a fixed single-link fixture with optional separate visual geometry."""
    collisions = tuple(CollisionGeom(key, shape, local) for key, shape, local in pieces)
    visuals = (tuple(VisualGeom(key, shape, local, finish) for key, shape, local in pieces) if visual is None
               else (VisualGeom(name, visual, material=finish),))
    asset = Asset(AssetIR(name, 'base', (Link('base', visuals=visuals, collisions=collisions),)))
    world.scene.add_object(ObjectSpec(name, asset, pose=pose, fixed=True))


def _vertices(shape, ir):
    if isinstance(shape, TriangleMesh):
        return np.asarray(shape.vertices)
    # The tasks only use collision geometry; no textures or native adapter
    # handles enter the placement calculations.
    import trimesh

    path = Path(shape.path)
    if not path.is_absolute() and ir.provenance is not None:
        path = Path(ir.provenance.source_path).parent / path
    points = np.asarray(trimesh.load_scene(path, process=False).to_geometry().vertices)
    if path.suffix.lower() in {'.gltf', '.glb'}:
        points = points[:, (0, 2, 1)] * (1, -1, 1)
    ref = shape.reference
    q = np.asarray(ref.quat) * (1, -1, -1, -1)
    return rotate(q, points - ref.position, NumpyComputeBackend) * shape.scale


def bounds(asset, quat=(1., 0., 0., 0.)):
    """Bounds in the rotated prop frame, without loading a simulator model."""
    ir = asset.ir
    if ir.movable_joints:
        raise ValueError(f'{ir.name!r} must be a rigid task prop')
    low, high = [], []
    poses = link_pose_map(ir, root=Pose(quat=quat))
    for link in ir.links:
        parent = poses[link.name]
        for geom in link.collisions:
            shape = geom.geometry
            q, gq = np.asarray(parent.quat), np.asarray(geom.origin.quat)
            axes = rotate(q, rotate(gq, np.eye(3), NumpyComputeBackend), NumpyComputeBackend).T
            center = parent.position + rotate(q, np.asarray(geom.origin.position), NumpyComputeBackend)
            if isinstance(shape, (Mesh, TriangleMesh)):
                points = _vertices(shape, ir) @ axes.T + center
                low.append(points.min(axis=0))
                high.append(points.max(axis=0))
                continue
            if isinstance(shape, Box):
                half = np.abs(axes) @ (np.asarray(shape.size) / 2)
            elif isinstance(shape, (Sphere, Ellipsoid)):
                radii = shape.radius if isinstance(shape, Sphere) else shape.radii
                half = np.linalg.norm(axes * radii, axis=-1)
            elif isinstance(shape, (Cylinder, Capsule)):
                radial = 1. if isinstance(shape, Capsule) else np.linalg.norm(axes[:, :2], axis=-1)
                half = radial * shape.radius + abs(axes[:, 2]) * shape.length / 2
            else:
                raise ValueError(f'{ir.name!r} needs bounded collision geometry')
            low.append(center - half)
            high.append(center + half)
    if not low:
        raise ValueError(f'{ir.name!r} needs collision geometry')
    return np.min(low, axis=0), np.max(high, axis=0)


def corners(low, high):
    return tuple(product(*zip(low, high)))


class ToolTask(Task):
    """Read a named TCP only when the legacy dense reward needs it."""

    def __init__(self, world, name, *, reward_type, robot, side, **episode):
        super().__init__(world, name, **episode)
        if reward_type not in ('sparse', 'dense'):
            raise ValueError("reward_type must be 'sparse' or 'dense'")
        self._dense = reward_type == 'dense'
        if self._dense:
            if robot is None:
                raise ValueError('Dense tool reward needs an embodiment handle')
            side = _eef(world, robot, 'right' if side is None and 'right' in robot.embodiment.frames else side)
            self._robot = robot.entity
            self._tcp = _frames(robot.embodiment.asset)[robot.embodiment.frames[side]]
        elif side is not None:
            raise ValueError('side is used only with dense tool reward')

    def leaves(self):
        return {'tcp_body': Leaf(self._robot, f.BODY_POSE, (self._tcp.link,))} if self._dense else {}

    def _reach(self, state, target):
        xp = self.backend
        body = state['tcp_body'][:, 0]
        offset = xp.asarray(self._tcp.origin.position, dtype=body.dtype, device=self.device)
        return dist(xp, body[:, :3] + rotate(body[:, 3:], offset, xp), target)
