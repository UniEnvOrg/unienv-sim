"""Original procedural stain textures (CC0) and independent render-cell topology.

Run ``python -m unienv_sim.scene.stains DIRECTORY`` to export sample PNGs.
Texture arrays start at the low-Y edge, just like the recorded mask.
"""
from functools import lru_cache

import numpy as np

from .spec import STAIN_CELL_SIZE, Pose, StainSpec


def _noise(rng, shape, ny, nx):
    """Bilinearly interpolated value noise."""
    v = rng.uniform(-1, 1, (ny + 1, nx + 1))
    y, x = [np.linspace(0, n, k, endpoint=False) for n, k in zip((ny, nx), shape)]
    i, j = y.astype(int), x.astype(int)
    a = v[:, j] + (x - j) * np.diff(v, axis=1)[:, j]
    return a[i] + (y - i)[:, None] * np.diff(a, axis=0)[i]


@lru_cache(maxsize=12)
def _coverage_texture(spec: StainSpec):
    """RGBA8 (linear RGB); 12 pixels per logical cell, at most 960 × 960."""
    rng = np.random.default_rng(spec.seed)
    shape = tuple(n * 12 for n in spec.shape)
    y, x = np.ogrid[:shape[0], :shape[1]]
    y, x = (y + .5) * (2 / shape[0]) - 1, (x + .5) * (2 / shape[1]) - 1
    coarse = _noise(rng, shape, 6, 7)
    fine = _noise(rng, shape, 38, 44)
    grain = rng.normal(size=shape)
    if spec.kind == "coffee_ring":
        # Separate outer meniscus, dried tide mark, and lighter pooled centre.
        r = np.hypot(x, y) + .030 * coarse + .008 * fine + .002 * grain
        radius = .77 + .009 * np.sin(np.arctan2(y, x) * 5)
        width = .041 + .025 * coarse
        rim = np.exp(-((r - radius) / width)**2)
        tide = np.exp(-((r - radius + .087) / .012)**2)
        a = .22 + .11 * coarse + .04 * fine + .67 * rim + .13 * tide
        a *= np.clip((radius + width - r) * 120, 0, 1)
        color = (.111, .034, .006)
    elif spec.kind == "sauce_smear":
        v = y - .12 * np.sin(3.5 * x) + .05 * coarse
        # A pooled head, dark meniscus and a ragged tail where the sauce ran out.
        # Taper and break individual drag marks along the stroke. A common
        # curved centreline keeps the streaks together, but not parallel.
        streak = .65 * _noise(rng, shape, 14, 6) + .28 * _noise(rng, shape, 61, 4)
        for _ in range(23):
            cy, width = rng.uniform(-.5, .5), rng.uniform(.005, .043)
            end = rng.uniform(.37, 1.1)
            delta = v - cy * (1 - .41*x) + rng.uniform(-.085, .085) * x
            strand = np.exp(-(delta / width)**2)
            streak += strand * rng.uniform(-1.45, 1.45) * np.clip((end - x) * 8, 0, 1)
        r = np.hypot(x * 1.19, v * (1.82 + .44 * x)) + .10 * coarse + .022 * fine
        tail = np.clip(.29 + .9 * x + .16 * coarse, 0, 1)
        r -= (.014 + .103 * tail) * streak
        edge = np.exp(-((r - .93) / .065)**2)
        a = .99 + .19 * edge - tail * (.63 - .37 * streak) + .045 * fine
        a *= np.clip((1 - r) * 40, 0, 1)
        color = np.array([.32, .061, .026]) * (1 - .52 * edge[..., None])
    else:
        r = np.hypot(x, y * 1.2) + .26 * coarse + .044 * fine
        # A thin, nearly colourless layer. Leave the base texture visible
        # and reserve most of the contrast for a low-roughness reflection.
        a = .061 + .006 * coarse + .025 * np.exp(-((r - .716) / .022)**2)
        a *= np.clip((.74 - r) * 75, 0, 1)
        # Black source-over is multiplicative absorption, not a grey tint:
        # dst' = (1 - alpha) * dst. Only the glossy lobe adds light.
        color = (0., 0., 0.)
    # Satellite droplets and capillary fringes. Keep a clean border at UV seams.
    for _ in range(19):
        cx, cy = rng.uniform(-.91, .91, 2)
        rad = rng.uniform(.008, .057 if spec.kind != "sauce_smear" else .035)
        drop = np.clip((rad - np.hypot(x - cx, y - cy)) * 240, 0, 1)
        a = np.maximum(a, drop * rng.uniform(.52, 1.) * (.084 if spec.kind == 'water_spill' else 1))
    a *= np.clip((.99 - np.maximum(abs(x), abs(y))) * 20, 0, 1)
    rgb = (np.asarray(color) * spec.tint) * (1 + .24 * fine + .22 * coarse + .09 * grain)[..., None]
    pixels = np.rint(np.clip(np.dstack((rgb, a * spec.strength)), 0, 1) * 255).astype(np.uint8)
    pixels.flags.writeable = False
    return pixels


def texture(spec: StainSpec):
    """Render opacity is independent of the original logical ink threshold."""
    pixels = _coverage_texture(spec)
    if spec.kind == "water_spill":
        pixels = pixels.copy()
        pixels[..., 3] = np.rint(.83 * pixels[..., 3])
        pixels.flags.writeable = False
    return pixels


def water_maps(spec: StainSpec):
    """Tangent-space water normals and roughness, low-Y first, linear UNORM8."""
    from PIL import Image, ImageFilter

    alpha = _coverage_texture(spec)[..., 3]
    inside = alpha > min(6, 6 * spec.strength)
    # A rounded meniscus over a few millimetres, including satellite drops.
    blurred = Image.fromarray(inside.astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(4))
    dy, dx = np.gradient(np.asarray(blurred, dtype=np.float32) / 255)
    dx *= -.85
    dy *= -.85
    # Superimpose shallow waves (wavelengths in mm) on the otherwise flat pool.
    rng = np.random.default_rng(spec.seed)
    h, w = alpha.shape
    y, x = np.ogrid[:h, :w]
    pixel_mm = 1000 * STAIN_CELL_SIZE / 12
    for period in (61, 39, 24, 16):
        angle, phase = rng.uniform(0, 2 * np.pi, 2)
        u, v = np.cos(angle), np.sin(angle)
        slope = .0055 * np.sin((u * x + v * y) * (2 * np.pi * pixel_mm / period) + phase)
        dx += u * slope
        dy += v * slope
    normal = np.dstack((dx, dy, np.ones_like(dx)))
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    rough = .08 + .04 * _noise(rng, (h, w), max(1, h // 36), max(1, w // 36))
    return np.rint((1 + normal) * 127.5).astype(np.uint8), np.rint(255 * rough).astype(np.uint8)


def _alpha_field(spec):
    h, w = spec.shape
    alpha = _coverage_texture(spec)[..., 3].reshape(h * 2, 6, w * 2, 6)
    return alpha.mean(axis=(1, 3)) - min(6, 6 * spec.strength)


def footprint(spec):
    """A logical cell counts iff at least one of its visual quads has ink."""
    h, w = spec.shape
    return (_alpha_field(spec) > 0).reshape(h, 2, w, 2).any(axis=(1, 3))


class StainGrid:
    """Two triangles per visual sub-cell, with no shared vertices between cells."""
    def __init__(self, spec):
        self.spec = spec
        outline = _alpha_field(spec)
        active = outline > 0
        self.footprint = active.reshape(spec.shape[0], 2, spec.shape[1], 2).any(axis=(1, 3))
        self.weights = np.maximum(self._smooth(self.footprint), 1.e-8)
        h, w = active.shape
        self.active = active
        xy = np.argwhere(active)[:, ::-1]
        xy = (xy[:, None, :] + [[0, 0], [1, 0], [1, 1], [0, 1]]).reshape(-1, 2)
        self.corners = xy[:, 1], xy[:, 0]
        self.rim = np.zeros(len(xy), dtype=bool)
        self.basis = 0
        if spec.kind == "water_spill":
            # Fit the original meniscus once in grid space. Pin those corners
            # so that a wipe meeting the rim cannot move them twice.
            xy = xy.astype(np.float32)
            self.rim = self._slide(xy, outline)
            self.basis = self.rim.reshape(-1, 4).any(axis=1).argmin()
        self.uv = (xy / (w, h)).astype(np.float32)
        self.vertices = np.zeros((len(xy), 3), dtype=np.float32)
        self.vertices[:, :2] = (xy - np.array([w, h]) / 2) * (STAIN_CELL_SIZE / 2)
        indices = np.arange(0, len(xy), 4, dtype=np.int32)
        self.faces = (indices[:, None] + [0, 1, 2, 0, 2, 3]).reshape(-1, 3)
        rng = np.random.default_rng(spec.seed)
        # 2.5 mm samples: 12.5 mm correlated pad pressure plus fine streaks
        # elongated along stain X. Keep the threshold strictly inside (0, 1).
        pressure = _noise(rng, (h, w), max(1, round(h / 5)), max(1, round(w / 5)))
        streaks = _noise(rng, (h, w), h, max(1, round(w / 8)))
        self.threshold = (.5 + .38 * np.tanh(2.5 * pressure) + .08 * streaks).astype(np.float32)

    @staticmethod
    def _smooth(mask):
        # Bilinear at sub-cell centres = 2x replication and separable [1,2,1].
        # Four passes give the noisy midline room to drift about 3–4 mm.
        v = np.repeat(np.repeat(mask, 2, axis=0), 2, axis=1).astype(np.float32)
        for _ in range(4):
            p = np.pad(v, 1, mode="edge")
            t = p[:-2] + 2 * p[1:-1] + p[2:]
            v = (t[:, :-2] + 2 * t[:, 1:-1] + t[:, 2:]) / 16
        return v

    def _field(self, mask):
        # Only ink-bearing neighbours influence the transition. Wiping all
        # stain_cells must leave no halo, even if every exterior byte is 255.
        v = self._smooth(mask * self.footprint) / (255 * self.weights)
        return v - self.threshold

    def removed(self, mask):
        return self._field(mask)[self.active] < 0

    def collapse(self, vertices, mask):
        field = self._field(mask)
        cells = vertices.reshape(-1, 4, 3)
        removed = field[self.active] < 0
        if removed.any() and not removed.all():
            self._slide(vertices, field)
        cells[removed] = cells[removed, :1]

    def _slide(self, vertices, field):
        basis = vertices.reshape(-1, 4, vertices.shape[1])[self.basis]
        # Project edge corners toward the zero crossing of the interpolated
        # field. Adjacent quads receive exactly the same offset at shared
        # corners; the basis also works after GL mesh inertia alignment.
        p = np.pad(field, 1, mode="edge")
        a, b, c, d = p[:-1, :-1], p[:-1, 1:], p[1:, :-1], p[1:, 1:]
        edge = (np.minimum.reduce([a, b, c, d]) < 0) & (np.maximum.reduce([a, b, c, d]) >= 0)
        gx, gy = .5 * (b + d - a - c), .5 * (c + d - a - b)
        slope = np.maximum(gx**2 + gy**2, 1.e-8)
        amount = -.25 * (a + b + c + d) / slope
        limit = .46 / np.sqrt(slope)
        u, v = basis[1] - basis[0], basis[3] - basis[0]
        selected = edge[self.corners] & ~self.rim
        y, x = (axis[selected] for axis in self.corners)
        step = np.clip(amount[y, x], -limit[y, x], limit[y, x])
        vertices[selected] += step[:, None] * (gx[y, x, None] * u + gy[y, x, None] * v)
        return selected


if __name__ == "__main__":
    from pathlib import Path
    import sys
    from PIL import Image

    for kind in ("coffee_ring", "sauce_smear", "water_spill"):
        s = StainSpec(kind, Pose(), kind, (.24, .24), 0, (1., 1., 1.))
        Image.fromarray(texture(s)[::-1]).save(Path(sys.argv[1]) / f"{kind}.png")
