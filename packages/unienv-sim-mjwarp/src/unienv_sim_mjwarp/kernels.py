"""Small fixed-shape kernels included in the simulation CUDA graphs."""

import warp as wp
from ._upstream import contact_force_fn, vec5


@wp.kernel
def contact_sum(cone: int, frame: wp.array[wp.mat33], friction: wp.array[vec5],
                dim: wp.array[int], address: wp.array2d[int], world: wp.array[int],
                adhesion: wp.array[float], geom: wp.array[wp.vec2i],
                efc_force: wp.array2d[float], count: wp.array[int],
                body: wp.array[int], out: wp.array2d[wp.vec3], taxel_forces: wp.array[wp.spatial_vector]):
    i = wp.tid()
    if i >= count[0]:
        return
    g = geom[i]
    if (g[0] < 0 and g[1] < 0) or address[i, 0] < 0:
        return
    row = world[i]
    f = contact_force_fn(cone, frame, friction, dim, address, adhesion, efc_force,
                         count, row, i, True)
    if taxel_forces:
        taxel_forces[i] = f
    force = wp.vec3(f[0], f[1], f[2])
    if g[0] >= 0:
        wp.atomic_sub(out, row, body[g[0]], force)
    if g[1] >= 0:
        wp.atomic_add(out, row, body[g[1]], force)


@wp.kernel
def park(active: wp.array[bool], qadr: wp.array[int], vadr: wp.array[int],
         pose: wp.array2d[float], qpos: wp.array2d[float], qvel: wp.array2d[float],
         warm: wp.array2d[float]):
    row, i = wp.tid()
    if not active[row]:
        if i < qadr.shape[0]:
            qpos[row, qadr[i]] = pose[row, i]
        if i < vadr.shape[0]:
            qvel[row, vadr[i]] = 0.0
            warm[row, vadr[i]] = 0.0


@wp.kernel
def gather_poses(xpos: wp.array2d[wp.vec3], xquat: wp.array2d[wp.quat],
                 out: wp.array3d[float]):
    row, body = wp.tid()
    p = xpos[row, body]
    q = xquat[row, body]  # MJWarp's native convention is wxyz
    for i in range(3):
        out[row, body, i] = p[i]
    for i in range(4):
        out[row, body, i + 3] = q[i]


@wp.kernel
def gather_sensor_frames(body: wp.array[int], xpos: wp.array2d[wp.vec3], xquat: wp.array2d[wp.quat],
                         out: wp.array3d[float]):
    env, sensor = wp.tid()
    p = xpos[env, body[sensor]]
    q = xquat[env, body[sensor]]
    for i in range(3):
        out[env, sensor, i] = p[i]
    for i in range(4):
        out[env, sensor, i + 3] = q[i]


@wp.func
def _srgb(raw: wp.uint32):
    x = wp.float32(raw & wp.uint32(255)) / 255.0
    encoded = 12.92 * x if x <= 0.0031308 else 1.055 * wp.pow(x, 1.0/2.4) - 0.055
    return wp.uint8(wp.round(wp.clamp(encoded, 0., 1.) * 255.0))


@wp.kernel
def pack_camera(rgb: wp.array2d[wp.uint32], depth: wp.array2d[float], seg: wp.array2d[wp.vec2i],
                rows: wp.array[wp.int32], labels: wp.array2d[wp.int32], ngeom: int, flex_type: int,
                width: int, far: float,
                rgb_at: int, depth_at: int, seg_at: int,
                out_rgb: wp.array3d[wp.vec3ub], out_depth: wp.array3d[float], out_seg: wp.array3d[int]):
    i, y, x = wp.tid()
    row = i
    if rows.shape[0] > 0:
        row = rows[i]
    pixel = y*width+x
    z = depth[row, depth_at+pixel]
    if out_depth.shape[0] > 0:
        out_depth[i, y, x] = z if z > 0.0 else far
    if out_rgb.shape[0] > 0:
        rgba = rgb[row, rgb_at+pixel]
        out_rgb[i, y, x] = wp.vec3ub(_srgb(rgba >> wp.uint32(16)), _srgb(rgba >> wp.uint32(8)), _srgb(rgba))
    if out_seg.shape[0] > 0:
        obj = seg[row, seg_at+pixel]
        label = int(0)
        if obj[0] >= 0:
            gid = obj[0] + ngeom if obj[1] == flex_type else obj[0]
            label = labels[row % labels.shape[0], gid]
        out_seg[i, y, x] = label


@wp.kernel
def advance_clock(clock: wp.array[wp.int64]):
    clock[0] = clock[0] + wp.int64(1)


@wp.kernel
def switch_targets(boundary: bool, clock: wp.array[wp.int64], alias: bool, present: bool,
                   target: wp.array2d[float], switch: wp.array2d[wp.int64], idx: wp.array[wp.int64],
                   active: wp.array[bool], cache: wp.array2d[float], aid: wp.array[wp.int64],
                   scale: wp.array[float], ctrl: wp.array2d[float]):
    row, i = wp.tid()
    if alias and not active[row]:
        return
    # The second launch publishes k == ticks only after the last solve.
    if boundary and (clock[0] != clock[1] or switch[row, i] != clock[1]):
        return
    if clock[0] >= switch[row, i]:
        value = target[row, i]
        cache[row, idx[i]] = value
        if present:
            ctrl[row, aid[i]] = wp.where(active[row], value * scale[i], 0.0)


@wp.kernel
def ramp_targets(boundary: bool, clock: wp.array[wp.int64], alias: bool, present: bool,
                 command: wp.array2d[float], switch: wp.array2d[wp.int64], idx: wp.array[wp.int64],
                 active: wp.array[bool], cache: wp.array2d[float], aid: wp.array[wp.int64],
                 scale: wp.array[float], ctrl: wp.array2d[float], start: wp.array2d[float],
                 target: wp.array2d[float], step: wp.array2d[wp.int64], length: wp.array2d[wp.int64]):
    row, i = wp.tid()
    if alias and not active[row]:
        return
    col = idx[i]
    if boundary and clock[0] != clock[1]:
        return
    if clock[0] == switch[row, col]:
        # A delayed command can preempt a ramp from the previous interval.
        start[row, col] = cache[row, col]
        target[row, col] = command[row, col]
        step[row, col] = wp.int64(0)
        length[row, col] = clock[1]
    if boundary or step[row, col] >= length[row, col]:
        return
    j = step[row, col] + wp.int64(1)
    step[row, col] = j
    value = target[row, col]
    if j < length[row, col]:
        p = start[row, col]
        value = p + (value - p) * (float(j) / float(length[row, col]))
    cache[row, col] = value
    if present:
        ctrl[row, aid[i]] = wp.where(active[row], value * scale[i], 0.0)
