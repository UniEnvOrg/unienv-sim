"""Project MJWarp's last solved point forces into a link-mounted taxel grid."""
import warp as wp


@wp.kernel
def _pressure(address: wp.array2d[int], world: wp.array[int], geom: wp.array[wp.vec2i],
              force: wp.array[wp.spatial_vector], count: wp.array[int],
              body: wp.array[int], pos: wp.array[wp.vec3],
              bid: int, frame_id: int, offset: wp.vec3, local_q: wp.quat,
              nx: int, ny: int, sx: float, sy: float, depth: float, pose: wp.array3d[float], out: wp.array3d[float]):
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
    # MJWarp gives the world-frame force on the second geom. Compression
    # is the force on the mounted link projected onto the pad's negative Z.
    f = force[i]
    compression = wp.quat_rotate_inv(q, wp.vec3(f[0], f[1], f[2]))[2] * (1.0 if a else -1.0)
    wp.atomic_add(out, row, iy, ix, wp.max(compression, 0.0) * float(nx * ny) / (sx * sy))


def bind_pressure(d, force, owners, owner, frame_id, pose, size, shape, depth):
    """Bind the solver views and taxel layout once, not on each observation."""
    c = d.contact
    w, x, y, z = pose.quat
    ny, nx = shape
    args = (c.efc_address, c.worldid, c.geom, force, d.nacon, owners, c.pos, owner, frame_id,
            wp.vec3(*pose.position), wp.quat(x, y, z, w), nx, ny, *size, depth)

    def project(frames, out):
        """Bin into a zeroed (env, y, x) output. Frames are last-solve xyz + wxyz."""
        if d.naconmax and owners.size:
            wp.launch(_pressure, dim=d.naconmax, device=d.qpos.device, inputs=[*args, frames, wp.from_torch(out)])

    return project
