"""Compact-device contact reduction for a mounted planar pad."""

import torch
import warp as wp
from unienv_sim_mujoco._checkpoint_sensor import SolvedSensor
from unienv_sim_mujoco._tactile import tactile_key
from ._upstream import contact_force_fn, vec5


@wp.kernel
def _pressure(cone: int, frame: wp.array[wp.mat33], friction: wp.array[vec5],
              dim: wp.array[int], address: wp.array2d[int], world: wp.array[int],
              adhesion: wp.array[float], geom: wp.array[wp.vec2i],
              efc_force: wp.array2d[float], njmax: int, count: wp.array[int],
              body: wp.array[int], pos: wp.array[wp.vec3], pose: wp.array3d[float],
              bid: int, frame_id: int, offset: wp.vec3, local_q: wp.quat,
              nx: int, ny: int, sx: float, sy: float, depth: float, out: wp.array3d[float]):
    i = wp.tid()
    if i >= count[0]:
        return
    g = geom[i]
    if g[0] < 0 or g[1] < 0 or address[i, 0] < 0:
        return
    a = body[g[0]] == bid
    b = body[g[1]] == bid
    if a == b:
        return
    row = world[i]
    q = wp.quat(pose[row, frame_id, 4], pose[row, frame_id, 5], pose[row, frame_id, 6], pose[row, frame_id, 3])
    origin = wp.vec3(pose[row, frame_id, 0], pose[row, frame_id, 1], pose[row, frame_id, 2]) + wp.quat_rotate(q, offset)
    q = q * local_q
    point = wp.quat_rotate_inv(q, pos[i] - origin)
    ix = int(wp.floor((point[0] / sx + 0.5) * float(nx)))
    iy = int(wp.floor((point[1] / sy + 0.5) * float(ny)))
    if wp.abs(point[2]) > depth / 2.0 or ix < 0 or ix >= nx or iy < 0 or iy >= ny:
        return
    f = contact_force_fn(cone, frame, friction, dim, address, adhesion, efc_force, njmax, count, row, i, True)
    compression = wp.quat_rotate_inv(q, wp.vec3(f[0], f[1], f[2]))[2] * (1.0 if a else -1.0)
    wp.atomic_add(out, row, iy, ix, wp.max(compression, 0.0) * float(nx * ny) / (sx * sy))


def tactile(world, entity, link, pose, size, shape, depth):
    bid = world._ordinary[entity].body_id(world._host, link)
    m, d = world._model, world._data
    w, x, y, z = pose.quat
    ny, nx = shape
    c = d.contact
    args = [m.opt.cone, c.frame, c.friction, c.dim, c.efc_address, c.worldid, c.adhesion, c.geom,
            d.efc.force, d.njmax, d.nacon, m.geom_bodyid, c.pos, world._wp_sensor_frames, bid, world._sensor_frame_ids[(entity, link)],
            wp.vec3(*pose.position), wp.quat(x, y, z, w), nx, ny, *size, depth]

    def read():
        out = torch.zeros((world.batch_size, ny, nx), dtype=torch.float32, device=world.device)
        if d.naconmax and m.ngeom:
            with wp.ScopedStream(wp.stream_from_torch(torch.cuda.current_stream(world.device))):
                wp.launch(_pressure, dim=d.naconmax, inputs=[*args, wp.from_torch(out)], device=str(world.device))
        return torch.where(torch.isnan(world._contact[:, :1, :1]), torch.nan, out)

    return SolvedSensor(world, tactile_key(entity, link, pose, size, shape, depth), shape, read, dtype=torch.float32)
