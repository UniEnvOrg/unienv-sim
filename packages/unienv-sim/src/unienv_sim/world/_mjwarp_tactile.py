"""Project MJWarp's last solved point forces into link-mounted taxel grids."""
import torch
import warp as wp


@wp.struct
class _Pad:
    owners: wp.array[int]
    owner: int
    body: int
    frame: wp.array2d[float]
    offset: wp.vec3
    local_q: wp.quat
    nx: int
    ny: int
    sx: float
    sy: float
    depth: float
    start: int


@wp.func
def _bin(p: _Pad, g: wp.vec2i, row: int, point_w: wp.vec3, f: wp.spatial_vector,
         xpos: wp.array2d[wp.vec3], xquat: wp.array2d[wp.quat], origins: wp.array2d[float], out: wp.array2d[float]):
    a = p.owners[g[0]] == p.owner
    b = p.owners[g[1]] == p.owner
    if a == b:
        return
    if p.body > 0:
        origin = xpos[row, p.body]
        r = xquat[row, p.body]
        q = wp.quat(r[1], r[2], r[3], r[0])
    else:
        t = p.frame
        origin = wp.vec3(t[row, 0], t[row, 1], t[row, 2])
        q = wp.quat(t[row, 4], t[row, 5], t[row, 6], t[row, 3])
        # Newton's world-body planes use their own pose in each clone.
        if origins.shape[0] > 0:
            origin += wp.vec3(origins[row, 0], origins[row, 1], origins[row, 2])
    origin += wp.quat_rotate(q, p.offset)
    q = q * p.local_q
    point = wp.quat_rotate_inv(q, point_w - origin)
    ix = int(wp.floor((point[0] / p.sx + 0.5) * float(p.nx)))
    iy = int(wp.floor((point[1] / p.sy + 0.5) * float(p.ny)))
    if wp.abs(point[2]) > p.depth / 2.0 or ix < 0 or ix >= p.nx or iy < 0 or iy >= p.ny:
        return
    # MJWarp gives the world-frame force on the second geom. Compression
    # is the force on the mounted link projected onto the pad's negative Z.
    compression = wp.quat_rotate_inv(q, wp.vec3(f[0], f[1], f[2]))[2] * (1.0 if a else -1.0)
    pressure = wp.max(compression, 0.0) * float(p.nx * p.ny) / (p.sx * p.sy)
    wp.atomic_add(out, row, p.start + iy * p.nx + ix, pressure)


@wp.kernel
def _pressure(address: wp.array2d[int], world: wp.array[int], geom: wp.array[wp.vec2i],
              force: wp.array[wp.spatial_vector], count: wp.array[int], pos: wp.array[wp.vec3],
              pads: wp.array[_Pad], xpos: wp.array2d[wp.vec3], xquat: wp.array2d[wp.quat],
              origins: wp.array2d[float], out: wp.array2d[float]):
    j, i = wp.tid()
    if i >= count[0]:
        return
    g = geom[i]
    if g[0] < 0 or g[1] < 0 or address[i, 0] < 0:
        return
    _bin(pads[j], g, world[i], pos[i], force[i], xpos, xquat, origins, out)


class PressureBatch:
    """One recorded launch per solved step. Adapters mask and copy out individual views."""

    def __init__(self, data, force, *, decode=None, origins=None):
        self.data, self.force, self.decode = data, force, decode
        self.origins = None if origins is None else wp.from_torch(origins)
        self.pending = False
        self.pads = []  # retain the Warp arrays referenced by device-side structs
        self.width = 0
        self.graph = None

    def add(self, owners, owner, pose, size, shape, depth, *, body=0, frame=None):
        p = _Pad()
        p.owners, p.owner = owners, owner
        p.body = body
        if frame is not None:
            p.frame = wp.from_torch(frame)
        w, x, y, z = pose.quat
        p.offset, p.local_q = wp.vec3(*pose.position), wp.quat(x, y, z, w)
        p.ny, p.nx = shape
        p.sx, p.sy = size
        p.depth, p.start = depth, self.width
        index = len(self.pads)
        self.pads.append(p)
        self.width += shape[0] * shape[1]
        self.graph = None  # late binding: rebuild all views on the next read
        self.pending = True

        def read(rows=None):
            self.flush()
            pad = self.views[index]
            return pad if rows is None else pad[rows]

        return read

    def flush(self):
        if not self.pending:
            return
        device = self.data.qpos.device
        stream = wp.stream_from_torch(torch.cuda.current_stream(device.ordinal))
        if self.graph is None:
            with wp.ScopedStream(stream):
                self._record(device)
        if self.graph is not None:
            wp.capture_launch(self.graph, stream=stream)
        self.pending = False

    def _record(self, device):
        d = self.data
        self.raw = torch.zeros((d.qpos.shape[0], self.width), dtype=torch.float32, device=device.ordinal)
        self.views = [self.raw[:, p.start:p.start + p.nx * p.ny].view(-1, p.ny, p.nx) for p in self.pads]
        if not d.naconmax:
            return
        c = d.contact
        self.table = wp.array(self.pads, dtype=_Pad, device=device)
        out = wp.from_torch(self.raw)
        # Record once on a non-default stream. Replay on the caller's stream,
        # with the same stable solver arrays as the simulation step graph.
        with wp.ScopedStream(wp.Stream(device)), wp.ScopedCapture(force_module_load=False) as capture:
            if self.decode is not None:
                self.decode()
            out.zero_()
            wp.launch(_pressure, dim=(len(self.pads), d.naconmax), device=device,
                      inputs=[c.efc_address, c.worldid, c.geom, self.force, d.nacon, c.pos, self.table,
                              d.xpos, d.xquat, self.origins, out])
        self.graph = capture.graph
