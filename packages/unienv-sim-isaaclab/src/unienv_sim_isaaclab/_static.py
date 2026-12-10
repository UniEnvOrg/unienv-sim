"""OvPhysX collision-only scenery; no rigid-body view or writable dynamics."""
from dataclasses import dataclass

import numpy as np
import torch

from unienv_sim.assets.ir import Mesh, TriangleMesh
from unienv_sim.scene import ObjectSpec, Pose
from unienv_sim.state import fields as f
from unienv_sim.world.index import EntityIndex

from ._refusals import refuse


def unsupported(entity, reason):
    refuse('ovphysx', 'physics.isaac.static_triangle.unsupported', f'entity/{entity}',
           f'ovphysx: collision-only scenery {entity!r}: {reason}')


def requested(ir):
    return any(geom.mesh_approximation == 'mesh' and isinstance(geom.geometry, (Mesh, TriangleMesh))
               for link in ir.links for geom in link.collisions)


def validate(entity, spec, poses, handle, *, batch_size, in_slot, overrides, attached):
    """Select only a portable, one-link triangle shell with immutable placement."""
    ir = handle.ir
    if (not isinstance(spec, ObjectSpec) or not spec.fixed or len(ir.links) != 1
            or ir.joints or ir.actuators or ir.tendons or ir.loop_closures or ir.couplings
            or ir.deformable_rest is not None or handle.composition is not None):
        unsupported(entity, 'requires a fixed, single-link, unarticulated ObjectSpec with no dynamic elements')
    if batch_size != 1:
        unsupported(entity, 'requires num_envs=1 until native static clone collision isolation is verified')
    link, = ir.links
    if len(link.collisions) != 1 or not requested(ir):
        unsupported(entity, 'requires exactly one explicitly requested triangle collider')
    if ((link.inertial is not None and link.inertial.source != 'computed') or link.fixed_massless
            or link.gravity_compensation or spec.disable_gravity):
        unsupported(entity, 'cannot drop source-authored mass, inertia or gravity settings')
    if in_slot or attached or overrides or any(getattr(spec, prop) is not None for prop in ('mass', 'friction', 'restitution')):
        unsupported(entity, 'does not support slots, deformable attachments, or sampled body/material overrides')
    try:
        authored = np.asarray((*spec.pose.position, *spec.pose.quat), dtype=float) if isinstance(spec.pose, Pose) else None
    except (TypeError, ValueError):
        authored = None
    if (authored is None or authored.shape != (7,) or not np.isfinite(authored).all()
            or np.linalg.norm(authored[3:]) == 0 or not np.isfinite(poses).all() or not np.all(poses == poses[:1])):
        unsupported(entity, 'requires a finite literal pose; rebuild to change placement')


@dataclass(frozen=True)
class StaticEntry:
    cfg: object  # Clone declaration only, never instantiate a Lab asset view.
    ir: object
    poses: object
    root: str
    collider: str


class StaticBinding:
    fixed = True
    native = None
    joints = {}
    scene_base = None
    welded_static = False

    def __init__(self, world, entry):
        self.world, self.ir, self.entry = world, entry.ir, entry
        self.pose = world._array(entry.poses).clone()
        self.pose[:, 3:] /= torch.linalg.vector_norm(self.pose[:, 3:], dim=-1, keepdim=True)
        self.index = EntityIndex((), (entry.ir.root,), (), (-1,))

    def read(self, rows):
        return {f.ROOT_POSE: self.pose[rows], f.ROOT_TWIST: self.world._zeros(len(rows), 6)}

    def check_echo(self, entity, rows, patch):
        """Accept reset/snapshot echoes; never teleport a static collider."""
        if set(patch) - {f.ROOT_POSE, f.ROOT_TWIST}:
            unsupported(entity, 'has no writable dynamic state')
        if f.ROOT_TWIST in patch and bool(patch[f.ROOT_TWIST].any()):
            unsupported(entity, 'cannot set a nonzero twist')
        if f.ROOT_POSE in patch:
            got, want = patch[f.ROOT_POSE], self.pose[rows]
            q = got[:, 3:]
            ref = want[:, 3:]
            q = torch.where((q * ref).sum(dim=-1, keepdim=True) < 0., -q, q)
            # Translation comes back unchanged. The state validator normalizes
            # quaternion echoes, so allow its last-bit floating-point rounding.
            if (not torch.equal(got[:, :3], want[:, :3])
                    or not torch.allclose(q, ref, atol=2 * torch.finfo(q.dtype).eps, rtol=0.)):
                unsupported(entity, 'cannot change pose after build; rebuild with the intended pose')

    def assert_collision_only(self, entity):
        """Check every clone before exposing this as portable scenery state."""
        from ovphysx.types import ObjectType
        from pxr import Usd, UsdGeom, UsdPhysics

        world = self.world
        stage = world.native.stage
        native = world.native.physics_manager.get_physx_instance()
        cache = UsdGeom.XformCache()
        origins = world._origins.detach().cpu().numpy()
        pose = self.pose.detach().cpu().numpy()
        for i in range(world.batch_size):
            root_path = world.numbered_path(self.entry.root, i)
            mesh_path = world.numbered_path(self.entry.collider, i)
            root, mesh = stage.GetPrimAtPath(root_path), stage.GetPrimAtPath(mesh_path)
            # CollisionAPI stays on the mesh. No hidden dynamic ancestor or
            # descended rigid view can own the collision in this route.
            rigid = lambda prim: prim.HasAPI(UsdPhysics.RigidBodyAPI) or prim.HasAPI(UsdPhysics.ArticulationRootAPI)
            if (not root or not mesh or not mesh.IsA(UsdGeom.Mesh) or not mesh.HasAPI(UsdPhysics.CollisionAPI)
                    or not UsdPhysics.CollisionAPI(mesh).GetCollisionEnabledAttr().Get()
                    or UsdPhysics.MeshCollisionAPI(mesh).GetApproximationAttr().Get() != 'none'
                    or any(rigid(prim) for prim in Usd.PrimRange(root))
                    or any(rigid(prim) for path in root.GetPath().GetPrefixes()[:-1]
                           if (prim := stage.GetPrimAtPath(path)))
                    or native.get_object_type(root_path) != ObjectType.INVALID
                    or native.get_object_type(mesh_path) != ObjectType.INVALID):
                unsupported(entity, f'clone {i} did not build as collision-only triangle geometry')
            transform = cache.GetLocalToWorldTransform(root)
            xyz, quat = transform.ExtractTranslation(), transform.ExtractRotationQuat()
            wxyz = np.asarray((quat.GetReal(), *quat.GetImaginary()))
            if (not np.allclose(xyz, origins[i] + pose[i, :3], atol=1e-6, rtol=1e-7)
                    or abs(float(wxyz @ pose[i, 3:])) < 1. - 1e-6):
                unsupported(entity, f'clone {i} has an unexpected authored root transform')
