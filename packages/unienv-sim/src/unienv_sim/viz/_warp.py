"""Warp CUDA rasterization; import and initialize only for a CUDA overlay."""

import numpy as np
import warp as wp

from .api import _numpy

_TILE = 16


@wp.kernel
def _raster(rgb: wp.array4d(dtype=wp.uint8), scene: wp.array3d(dtype=wp.float32),
            output: wp.array4d(dtype=wp.uint8), triangles: wp.array2d(dtype=wp.vec3),
            colors: wp.array(dtype=wp.vec4), offsets: wp.array(dtype=wp.int32),
            indices: wp.array(dtype=wp.int32), tile_rows: int, tile_cols: int, tile_size: int):
    env, y, x = wp.tid()
    tile = (env * tile_rows + y // tile_size) * tile_cols + x // tile_size
    nearest = scene[env, y, x]
    winner = int(-1)
    for i in range(offsets[tile], offsets[tile + 1]):
        row = indices[i]
        a = triangles[row, 0]
        ab = triangles[row, 1] - a
        ac = triangles[row, 2] - a
        det = ab[0] * ac[1] - ab[1] * ac[0]
        if det != 0.0:
            px = float(x) - a[0]
            py = float(y) - a[1]
            u = (px * ac[1] - py * ac[0]) / det
            v = (ab[0] * py - ab[1] * px) / det
            if u >= 0.0 and v >= 0.0 and u + v <= 1.0:
                z = 1.0 / (a[2] + u * ab[2] + v * ac[2])
                if z < nearest:
                    nearest = z
                    winner = row
    for channel in range(3):
        base = rgb[env, y, x, channel]
        if winner >= 0:
            color = colors[winner]
            base = wp.uint8(wp.floor(float(base) * (1.0 - color[3]) + color[channel] * (255.0 * color[3]) + 0.5))
        output[env, y, x, channel] = base


def _upload(array, device):
    if getattr(array, "__dlpack_device__", lambda: (1, 0))()[0] == 2:
        return wp.from_dlpack(array).to(device)
    return wp.array(_numpy(array), device=device)


def rasterize(rgb, scene, projected, device):
    n, h, w, _ = rgb.shape
    cols, rows = (w + _TILE - 1) // _TILE, (h + _TILE - 1) // _TILE
    triangles, colors, bounds, envs = projected
    x0, y0, x1, y1 = (bounds // _TILE).T
    widths = x1 - x0 + 1
    counts = widths * (y1 - y0 + 1)
    ids = np.repeat(np.arange(len(bounds), dtype=np.int32), counts)
    starts = np.cumsum(counts, dtype=np.int64) - counts
    lane = np.arange(len(ids)) - starts[ids]
    tile = ((envs[ids] * rows + y0[ids] + lane // widths[ids]) * cols + x0[ids] + lane % widths[ids])
    indices = ids[np.argsort(tile, kind="stable")]
    offsets = np.empty(n * rows * cols + 1, dtype=np.int32)
    offsets[0] = 0
    np.cumsum(np.bincount(tile, minlength=len(offsets) - 1), out=offsets[1:])
    out = wp.empty(rgb.shape, dtype=wp.uint8, device=device)
    wp.launch(_raster, (n, h, w), inputs=[_upload(rgb, device), _upload(scene, device), out,
              wp.array(triangles, dtype=wp.vec3, device=device),
              wp.array(colors, dtype=wp.vec4, device=device),
              wp.array(offsets, device=device), wp.array(indices, device=device), rows, cols, _TILE], device=device)
    return out
