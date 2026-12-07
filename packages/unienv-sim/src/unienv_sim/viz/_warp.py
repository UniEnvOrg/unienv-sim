"""Optional tiled Warp rasterization for CPU and CUDA overlays."""

import numpy as np
import warp as wp

from ..state.arrays import to_numpy

_TILE = 16


@wp.kernel
def _raster(rgb: wp.array4d(dtype=wp.uint8), scene: wp.array3d(dtype=wp.float32),
            output: wp.array4d(dtype=wp.uint8), triangles: wp.array2d(dtype=wp.vec3),
            colors: wp.array(dtype=wp.vec4), offsets: wp.array(dtype=wp.int32), indices: wp.array(dtype=wp.int32),
            active_tiles: wp.array(dtype=wp.int32), tile_rows: int, tile_cols: int, tile_size: int,
            height: int, width: int):
    active, dy, dx = wp.tid()
    tile = active_tiles[active]
    env = tile // (tile_rows * tile_cols)
    y = (tile // tile_cols % tile_rows) * tile_size + dy
    x = (tile % tile_cols) * tile_size + dx
    if y >= height or x >= width:
        return
    nearest = wp.vec4(scene[env, y, x])
    winners = wp.vec4i(-1)
    for i in range(offsets[tile], offsets[tile + 1]):
        row = indices[i]
        a = triangles[row, 0]
        ab = triangles[row, 1] - a
        ac = triangles[row, 2] - a
        det = ab[0] * ac[1] - ab[1] * ac[0]
        if det != 0.0:
            for k in range(4):
                px = float(x) + float(k % 2) * 0.5 - 0.25 - a[0]
                py = float(y) + float(k // 2) * 0.5 - 0.25 - a[1]
                u = (px * ac[1] - py * ac[0]) / det
                v = (ab[0] * py - ab[1] * px) / det
                if u >= 0.0 and v >= 0.0 and u + v <= 1.0:
                    z = 1.0 / (a[2] + u * ab[2] + v * ac[2])
                    if z < nearest[k]:
                        nearest[k] = z
                        winners[k] = row
    if wp.max(winners) >= 0:
        for channel in range(3):
            base = float(rgb[env, y, x, channel])
            total = float(0)
            for k in range(4):
                winner = winners[k]
                if winner >= 0:
                    color = colors[winner]
                    total += wp.floor(base * (1.0 - color[3]) + color[channel] * (255.0 * color[3]) + 0.5)
                else:
                    total += base
            output[env, y, x, channel] = wp.uint8(wp.floor(total * 0.25 + 0.5))


def _upload(array, device):
    if getattr(array, "__dlpack_device__", lambda: (1, 0))()[0] == 2:
        return wp.from_dlpack(array).to(device)
    return wp.array(to_numpy(array), device=device)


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
    counts = np.bincount(tile, minlength=len(offsets) - 1)
    np.cumsum(counts, out=offsets[1:])
    active = np.flatnonzero(counts).astype(np.int32)
    rgb = _upload(rgb, device)
    out = wp.empty(rgb.shape, dtype=wp.uint8, device=device)
    wp.copy(out, rgb)
    wp.launch(_raster, (len(active), _TILE, _TILE), inputs=[rgb, _upload(scene, device), out,
              wp.array(triangles, dtype=wp.vec3, device=device),
              wp.array(colors, dtype=wp.vec4, device=device), wp.array(offsets, device=device),
              wp.array(indices, device=device), wp.array(active, device=device), rows, cols, _TILE, h, w], device=device)
    return out
