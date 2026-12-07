"""Device-resident Warp collision-mesh rays, with one reusable BVH per rigid mesh.

Rays are transformed into the geometry frame; moving rigid bodies only change
poses, never their BVHs. Infinite planes are intersected analytically.
"""

from types import SimpleNamespace

import numpy as np
import warp as wp

from ..assets._kinematics import matrix
from ..assets.exporters._mesh import collision_mesh
from ..assets.ir import Plane


@wp.func
def _quat(a: wp.array3d(dtype=wp.float32), i: int, j: int):
    return wp.quat(a[i, j, 4], a[i, j, 5], a[i, j, 6], a[i, j, 3])


@wp.kernel
def _cast(sensor: wp.array2d(dtype=wp.float32), directions: wp.array(dtype=wp.vec3),
          poses: wp.array3d(dtype=wp.float32), scale: wp.array2d(dtype=wp.vec3),
          ids: wp.array(dtype=wp.uint64), layout: wp.array(dtype=wp.int32),
          plane: wp.array(dtype=wp.vec2), offsets: wp.array(dtype=wp.transform),
          far: float, out: wp.array2d(dtype=wp.float32)):
    env, ray = wp.tid()
    origin = wp.vec3(sensor[env, 0], sensor[env, 1], sensor[env, 2])
    q = wp.quat(sensor[env, 4], sensor[env, 5], sensor[env, 6], sensor[env, 3])
    direction = wp.quat_rotate(q, directions[ray])
    best = far
    found = bool(False)  # noqa: UP018 - Warp requires a typed mutable loop variable
    for j in range(ids.shape[0]):
        link = layout[j]
        pos = wp.vec3(poses[env, link, 0], poses[env, link, 1], poses[env, link, 2])
        quat = _quat(poses, env, link)
        inv_scale = wp.cw_div(wp.vec3(1.0), scale[env, link])
        # Distance parameter remains in metres even for nonuniform scale.
        point = wp.cw_mul(wp.quat_rotate_inv(quat, origin - pos), inv_scale)
        along = wp.cw_mul(wp.quat_rotate_inv(quat, direction), inv_scale)
        if ids[j] != wp.uint64(0):
            norm = wp.length(along)
            hit = wp.mesh_query_ray(ids[j], point, along / norm, best * norm)
            if hit.result and hit.t / norm <= best:
                best = hit.t / norm
                found = True
        else:
            frame = offsets[j]
            local = wp.quat_rotate_inv(wp.transform_get_rotation(frame), point - wp.transform_get_translation(frame))
            axis = wp.quat_rotate_inv(wp.transform_get_rotation(frame), along)
            if wp.abs(axis[2]) > 1.0e-8:
                dist = -local[2] / axis[2]
                if dist >= 0.0 and dist <= best:
                    p = local + dist * axis
                    bounds = plane[j]
                    if (bounds[0] <= 0.0 or wp.abs(p[0]) <= bounds[0]) and (bounds[1] <= 0.0 or wp.abs(p[1]) <= bounds[1]):
                        best = dist
                        found = True
    out[env, ray] = best if found else wp.inf


class RayScene:
    def __init__(self, world, mount, directions, far):
        import trimesh

        self.world, self.far = world, far
        device = world.device
        self._jax = getattr(device, "platform", None) in {"cpu", "gpu", "cuda"}
        if self._jax:
            self._device = "cpu" if device.platform == "cpu" else f"cuda:{device.id}"
        else:
            self._device = str(device or "cpu")
        self._groups, self._meshes = [], []
        ids, layout, planes, offsets, scales = [], [], [], [], []
        values = world.sampled_scene().values
        link_index = 0
        for obj in (*world.scene.robots, *world.scene.objects):
            ir = world.physics_assets[obj.name].ir
            if not ir:
                continue
            memo = SimpleNamespace(ir=ir, memo={}, fail=lambda code, text, **_: ValueError(f"{code}: {text}"))
            link_scale = np.ones((world.batch_size, 3), np.float32)
            if "scale" in values[obj.name]:
                link_scale[:] = np.stack([np.broadcast_to(x, (3,)) for x in values[obj.name]["scale"]])
            if np.any(~np.isfinite(link_scale)) or np.any(link_scale <= 0):
                raise ValueError(f"Range geometry scale must be finite and positive ({obj.name!r})")
            links = []
            for i, link in enumerate(ir.links):
                if (obj.name, link.name) == mount or not link.collisions:
                    continue
                links.append(i)
                scales.append(link_scale)
                meshes = []
                for geom in link.collisions:
                    shape = geom.geometry
                    if isinstance(shape, Plane):
                        p, (w, x, y, z) = geom.origin.position, geom.origin.quat
                        ids.append(0)
                        layout.append(link_index)
                        planes.append(np.asarray(shape.size) / 2)
                        offsets.append((*p, x, y, z, w))
                    else:
                        mesh = collision_mesh(memo, shape)
                        if geom.mesh_approximation == "convex_decomposition":
                            raise ValueError(f"Derived range cannot reproduce convex decomposition of {obj.name}/{geom.name}")
                        if geom.mesh_approximation == "convex_hull":
                            mesh = mesh.convex_hull
                        meshes.append(mesh.apply_transform(matrix(geom.origin)))
                if meshes:
                    mesh = trimesh.util.concatenate(meshes)
                    result = wp.Mesh(points=wp.array(mesh.vertices, dtype=wp.vec3, device=self._device),
                                     indices=wp.array(mesh.faces.ravel(), dtype=wp.int32, device=self._device))
                    self._meshes.append(result)
                    ids.append(result.id)
                    layout.append(link_index)
                    planes.append((0, 0))
                    offsets.append((0, 0, 0, 0, 0, 0, 1))
                link_index += 1
            if links:
                self._groups.append((obj.name, tuple(links)))
        self._args = (wp.array(np.stack(scales, axis=1) if scales else np.empty((world.batch_size, 0, 3), np.float32),
                               dtype=wp.vec3, device=self._device),
                      wp.array(ids, dtype=wp.uint64, device=self._device),
                      wp.array(layout, dtype=wp.int32, device=self._device),
                      wp.array(planes, dtype=wp.vec2, device=self._device),
                      wp.array(offsets, dtype=wp.transform, device=self._device))
        self._dirs = wp.array(directions, dtype=wp.vec3, device=self._device)

    def cast(self, sensor):
        w, xp = self.world, self.world.backend
        dtype = xp.float32
        if not self._groups:
            return xp.full((w.batch_size, len(self._dirs)), np.inf, dtype=dtype, device=w.device)
        snapshot = w.state()
        poses = xp.concat([w.body_poses(entity, snapshot)[:, ids] for entity, ids in self._groups], axis=1)
        if self._device == "cpu":
            to_warp = lambda x: wp.array(xp.to_numpy(x), dtype=wp.float32, device="cpu")
            out = wp.empty((w.batch_size, len(self._dirs)), dtype=wp.float32, device=self._device)
            wp.launch(_cast, out.shape, inputs=[to_warp(sensor), self._dirs, to_warp(poses), *self._args, self.far, out],
                      device=self._device)
            return out.numpy()
        if self._jax:
            import jax

            values = [wp.from_dlpack(xp.asarray(x, dtype=dtype, device=w.device)) for x in (sensor, poses)]
            out = wp.empty((w.batch_size, len(self._dirs)), dtype=wp.float32, device=self._device)
            wp.launch(_cast, out.shape, inputs=[values[0], self._dirs, values[1], *self._args, self.far, out],
                      device=self._device)
            return jax.dlpack.from_dlpack(out, device=w.device)

        import torch

        sensor = xp.asarray(sensor, dtype=dtype, device=w.device).contiguous()
        poses = xp.asarray(poses, dtype=dtype, device=w.device).contiguous()
        out = torch.empty((w.batch_size, len(self._dirs)), dtype=torch.float32, device=w.device)
        with wp.ScopedStream(wp.stream_from_torch(torch.cuda.current_stream(w.device))):
            wp.launch(_cast, out.shape, inputs=[wp.from_torch(sensor), self._dirs, wp.from_torch(poses), *self._args,
                                               self.far, wp.from_torch(out)], device=self._device)
        return out
