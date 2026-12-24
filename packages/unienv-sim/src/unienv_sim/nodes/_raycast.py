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
from ..state import fields as f
from ..state.layout import slot_asset_key, slot_entity


@wp.func
def _quat(a: wp.array3d(dtype=wp.float32), i: int, j: int):
    return wp.quat(a[i, j, 4], a[i, j, 5], a[i, j, 6], a[i, j, 3])


@wp.kernel
def _cast(sensor: wp.array2d(dtype=wp.float32), directions: wp.array(dtype=wp.vec3),
          poses: wp.array3d(dtype=wp.float32), scale: wp.array2d(dtype=wp.vec3),
          ids: wp.array(dtype=wp.uint64), layout: wp.array(dtype=wp.vec4i),
          plane: wp.array(dtype=wp.vec2), offsets: wp.array(dtype=wp.transform),
          choices: wp.array2d(dtype=wp.int32), far: float, out: wp.array2d(dtype=wp.float32),
          origins: wp.array(dtype=wp.vec3), links: wp.array2d(dtype=wp.int32), normals: wp.array2d(dtype=wp.vec3)):
    env, ray = wp.tid()
    origin = wp.vec3(sensor[env, 0], sensor[env, 1], sensor[env, 2])
    q = wp.quat(sensor[env, 4], sensor[env, 5], sensor[env, 6], sensor[env, 3])
    if origins:
        origin += wp.quat_rotate(q, origins[ray])
    direction = wp.quat_rotate(q, directions[ray])
    best = far
    nearest = int(-1)  # noqa: RUF046, UP018 - Warp requires a typed mutable loop variable
    normal = wp.vec3(0.0)
    for j in range(ids.shape[0]):
        link, slot, choice = layout[j][0], layout[j][1], layout[j][2]
        if slot >= 0:  # noqa: SIM102 - guard a null choices array in Warp
            if choices[env, slot] != choice:
                continue
        pos = wp.vec3(poses[env, link, 0], poses[env, link, 1], poses[env, link, 2])
        quat = _quat(poses, env, link)
        inv_scale = wp.cw_div(wp.vec3(1.0), scale[env, layout[j][3]])
        # Distance parameter remains in metres even for nonuniform scale.
        point = wp.cw_mul(wp.quat_rotate_inv(quat, origin - pos), inv_scale)
        along = wp.cw_mul(wp.quat_rotate_inv(quat, direction), inv_scale)
        if ids[j] != wp.uint64(0):
            norm = wp.length(along)
            hit = wp.mesh_query_ray(ids[j], point, along / norm, best * norm)
            if hit.result and hit.t / norm <= best:
                best = hit.t / norm
                nearest = link
                if normals:
                    # Inverse transpose of the link-to-world linear transform.
                    normal = wp.normalize(wp.quat_rotate(quat, wp.cw_mul(inv_scale, hit.normal)))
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
                        nearest = link
                        if normals:
                            n = wp.quat_rotate(wp.transform_get_rotation(frame), wp.vec3(0.0, 0.0, 1.0))
                            normal = wp.normalize(wp.quat_rotate(quat, wp.cw_mul(inv_scale, n)))
    out[env, ray] = best if nearest >= 0 else wp.inf
    if links:
        links[env, ray] = nearest
        normals[env, ray] = normal


def _entities(world):
    values = world.sampled_scene().values
    for obj in (*world.scene.robots, *world.scene.objects):
        yield obj.name, obj.name, values[obj.name], -1, -1
    for index, slot in enumerate(world.scene.slots):
        sample = values[slot.name]
        for i, obj in enumerate(slot.choices):
            if world.slot_modes[slot.name] == "reload" and i != sample["choice"][0]:
                continue
            entity = slot_entity(slot.name, obj.name) if slot.name in world.split_slots else slot.name
            yield entity, slot_asset_key(slot.name, obj.name), sample["choices"][obj.name], index, i


class RayScene:
    def __init__(self, world, mount, directions, far, *, origins=None, bodies=None):
        import trimesh

        self.world, self.far = world, far
        # Scene reads defensively copy all choices; bind names once per reload.
        self._slots = tuple(slot.name for slot in world.scene.slots)
        device = world.device
        self._jax = getattr(device, "platform", None) in {"cpu", "gpu", "cuda"}
        if self._jax:
            self._device = "cpu" if device.platform == "cpu" else f"cuda:{device.id}"
        else:
            self._device = str(device or "cpu")
        self._starts, self._meshes = {}, []
        ids, layout, planes, offsets, scales = [], [], [], [], []
        link_count = 0
        for entity, key, values, slot, choice in _entities(world):
            # Explicit single-body candidates supply a pose per physical choice,
            # even when a slot has just one portable pose stream.
            if bodies is not None and key not in bodies:
                continue
            ir = world.physics_assets[key].ir
            if not ir:
                continue
            memo = SimpleNamespace(ir=ir, memo={}, fail=lambda code, text, **_: ValueError(f"{code}: {text}"))
            link_scale = np.ones((world.batch_size, 3), np.float32)
            if "scale" in values:
                link_scale[:] = np.stack([np.broadcast_to(x, (3,)) for x in values["scale"]])
            if np.any(~np.isfinite(link_scale)) or np.any(link_scale <= 0):
                raise ValueError(f"Range geometry scale must be finite and positive ({key!r})")
            scale_index = len(scales)
            scales.append(link_scale)
            for i, link in enumerate(ir.links):
                if (entity, link.name) == mount or not link.collisions:
                    continue
                if entity not in self._starts:
                    self._starts[entity] = link_count
                    link_count += len(ir.links)
                link_id = self._starts[entity] + i if bodies is None else bodies[key]
                entry = (link_id, slot, choice, scale_index)
                meshes = []
                for geom in link.collisions:
                    shape = geom.geometry
                    if isinstance(shape, Plane):
                        p, (w, x, y, z) = geom.origin.position, geom.origin.quat
                        ids.append(0)
                        layout.append(entry)
                        planes.append(np.asarray(shape.size) / 2)
                        offsets.append((*p, x, y, z, w))
                    else:
                        mesh = collision_mesh(memo, shape)
                        if geom.mesh_approximation == "convex_decomposition":
                            raise ValueError(f"Derived range cannot reproduce convex decomposition of {key}/{geom.name}")
                        if geom.mesh_approximation == "convex_hull":
                            mesh = mesh.convex_hull
                        meshes.append(mesh.apply_transform(matrix(geom.origin)))
                if meshes:
                    mesh = trimesh.util.concatenate(meshes)
                    result = wp.Mesh(points=wp.array(mesh.vertices, dtype=wp.vec3, device=self._device),
                                     indices=wp.array(mesh.faces.ravel(), dtype=wp.int32, device=self._device))
                    self._meshes.append(result)
                    ids.append(result.id)
                    layout.append(entry)
                    planes.append((0, 0))
                    offsets.append((0, 0, 0, 0, 0, 0, 1))
        self._args = (wp.array(np.stack(scales, axis=1) if scales else np.empty((world.batch_size, 0, 3), np.float32),
                               dtype=wp.vec3, device=self._device),
                      wp.array(ids, dtype=wp.uint64, device=self._device),
                      wp.array(layout, dtype=wp.vec4i, device=self._device),
                      wp.array(planes, dtype=wp.vec2, device=self._device),
                      wp.array(offsets, dtype=wp.transform, device=self._device))
        self._dirs = wp.array(directions, dtype=wp.vec3, device=self._device)

        self._origins = None if origins is None else wp.array(origins, dtype=wp.vec3, device=self._device)

    def cast_hits(self, sensor, poses, choices, distances, links, normals):
        """Use caller-owned Warp buffers. Return pose indices (-1 on miss) and world normals."""
        wp.launch(_cast, distances.shape, inputs=[sensor, self._dirs, poses, *self._args, choices, self.far,
                                                 distances, self._origins, links, normals], device=self._device)

    def cast(self, sensor):
        w, xp = self.world, self.world.backend
        dtype = xp.float32
        if not self._starts:
            return xp.full((w.batch_size, len(self._dirs)), np.inf, dtype=dtype, device=w.device)
        snapshot = w.state()
        # A shared-layout slot has one pose stream for all its meshes. Mask by
        # choice before intersection (including -1), never by parking distance.
        poses = xp.concat([w.body_poses(entity, snapshot) for entity in self._starts], axis=1)
        choices = None
        if self._slots:
            active = xp.stack([snapshot[name][f.SLOT_CHOICE] for name in self._slots], axis=1)
            active = xp.asarray(active, dtype=xp.int32, device=w.device)
            if self._device == "cpu":
                choices = wp.array(xp.to_numpy(active), dtype=wp.int32, device="cpu")
            elif self._jax:
                choices = wp.from_dlpack(active)
            else:
                choices = wp.from_torch(active)
        if self._device == "cpu":
            to_warp = lambda x: wp.array(xp.to_numpy(x), dtype=wp.float32, device="cpu")
            out = wp.empty((w.batch_size, len(self._dirs)), dtype=wp.float32, device=self._device)
            wp.launch(_cast, out.shape, inputs=[to_warp(sensor), self._dirs, to_warp(poses), *self._args, choices, self.far, out, None, None, None],
                      device=self._device)
            return out.numpy()
        if self._jax:
            import jax

            values = [wp.from_dlpack(xp.asarray(x, dtype=dtype, device=w.device)) for x in (sensor, poses)]
            out = wp.empty((w.batch_size, len(self._dirs)), dtype=wp.float32, device=self._device)
            wp.launch(_cast, out.shape, inputs=[values[0], self._dirs, values[1], *self._args, choices, self.far, out, None, None, None],
                      device=self._device)
            return jax.dlpack.from_dlpack(out, device=w.device)

        import torch

        sensor = xp.asarray(sensor, dtype=dtype, device=w.device).contiguous()
        poses = xp.asarray(poses, dtype=dtype, device=w.device).contiguous()
        out = torch.empty((w.batch_size, len(self._dirs)), dtype=torch.float32, device=w.device)
        with wp.ScopedStream(wp.stream_from_torch(torch.cuda.current_stream(w.device))):
            wp.launch(_cast, out.shape, inputs=[wp.from_torch(sensor), self._dirs, wp.from_torch(poses), *self._args,
                                               choices, self.far, wp.from_torch(out), None, None, None], device=self._device)
        return out
