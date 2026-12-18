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
        color = np.array([.25, .033, .018]) * (1 - .52 * edge[..., None])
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
        # At strengths 1.6 (wood) and .7 (nonporous), the layer absorbs
        # ~22% and ~10%, respectively. Never retune the coverage threshold.
        pixels[..., 3] = np.rint(2.25 * pixels[..., 3])
        pixels.flags.writeable = False
    return pixels


# A 24px strip at the high-V end of the atlas: one translucent tapered
# brush mark shared by the dynamic streaks, with gutters for bilinear taps.
_STRIP = 24


def atlas(spec):
    rgba = texture(spec)
    strip = np.zeros((_STRIP, rgba.shape[1], 4), dtype=np.uint8)
    strip[..., :3] = rgba[rgba.shape[0] // 2, rgba.shape[1] // 2, :3]
    y, x = np.ogrid[:_STRIP, :rgba.shape[1]]
    opacity = {"coffee_ring": .29, "sauce_smear": .45, "water_spill": .06}[spec.kind]
    fade = np.clip(1 - x / (rgba.shape[1] - 1), 0, 1) * np.clip(1 - ((y - 11.5) / 9)**2, 0, 1)
    strip[..., 3] = np.rint(255 * opacity * spec.strength * (1. if spec.kind == "water_spill" else fade))
    return np.concatenate((rgba, strip))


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
        slope = .00245 * np.sin((u * x + v * y) * (2 * np.pi * pixel_mm / period) + phase)
        dx += u * slope
        dy += v * slope
    # Centre flat water on a UNORM8 code rather than its half-step;
    # otherwise tiny slopes flip the reflected ray by a whole degree.
    normal = np.dstack((dx + 1 / 255, dy + 1 / 255, np.ones_like(dx)))
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    rough = .04 + .02 * _noise(rng, (h, w), max(1, h // 36), max(1, w // 36))
    # The thin residue film has no raised meniscus.
    normal = np.concatenate((normal, np.broadcast_to(np.array([0, 0, 1], dtype=np.float32), (_STRIP, w, 3))))
    rough = np.pad(rough, ((0, _STRIP), (0, 0)), mode="edge")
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
        # Extra quads start degenerate; their UVs never change. Keep a small
        # fixed pool, not a second mesh or a copy of every possible streak.
        self.body_size = len(xy)
        count = 4 * (h + w) if spec.kind == "water_spill" else max(h, w)
        height = 6 * h
        self.uv[:, 1] *= height / (height + _STRIP)
        brush = np.array([[.05, 4], [.95, 4], [.95, 19], [.05, 19]], dtype=np.float32)
        brush[:, 1] = (height + brush[:, 1]) / (height + _STRIP)
        self.uv = np.concatenate((self.uv, np.tile(brush, (count, 1))))
        self.vertices = np.pad(self.vertices, ((0, 4 * count), (0, 0)))
        indices = np.arange(0, len(self.vertices), 4, dtype=np.int32)
        self.faces = (indices[:, None] + [0, 1, 2, 0, 2, 3]).reshape(-1, 3)
        rng = np.random.default_rng(spec.seed)
        # 2.5 mm samples: ~30 mm correlated pad pressure plus fine streaks
        # elongated along stain X. Keep the threshold strictly inside (0, 1).
        pressure = _noise(rng, (h, w), max(1, round(h / 12)), max(1, round(w / 12)))
        streaks = _noise(rng, (h, w), h, max(1, round(w / 8)))
        # Two oblique ripples keep a short boundary from falling entirely
        # inside a single low-gradient patch of the coarse noise.
        y, x = np.ogrid[:h, :w]
        a, b = rng.uniform(0, 2 * np.pi, 2)
        pressure = (.45 * pressure + .66 * np.sin((y + x) * (2 * np.pi / 26) + a)
                    + .26 * np.sin((.45 * x - y) * (2 * np.pi / 14) + b))
        self.threshold = (.5 + .40 * np.tanh(2.1 * pressure) + .05 * streaks).astype(np.float32)
        if spec.kind != "water_spill":
            self.fibres = rng.random((h, w, 4))

    @staticmethod
    def _smooth(mask):
        # Three separable 7-tap boxes give ~8.7 mm sigma. The pressure
        # threshold moves a straight visual edge by about 10 mm either way.
        v = np.repeat(np.repeat(mask, 2, axis=0), 2, axis=1).astype(np.float32)
        for _ in range(3):
            p = np.pad(v, 3, mode="edge")
            for axis in (0, 1):
                p = np.lib.stride_tricks.sliding_window_view(p, 7, axis=axis).mean(axis=-1)
            v = p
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
        body, marks = vertices[:self.body_size], vertices[self.body_size:]
        marks[:] = marks[:1]
        cells = body.reshape(-1, 4, 3)
        removed = field[self.active] < 0
        if removed.any() and not removed.all():
            basis = cells[self.basis]
            axes = basis[[1, 3]] - basis[0]
            moved = self._slide(body, field)
            self._residue(marks.reshape(-1, 4, 3), cells, axes, field, moved)
        cells[removed] = cells[removed, :1]

    def _residue(self, marks, cells, axes, field, moved):
        cleared = (field < 0) & self.active
        intact = self.active & ~cleared
        water = self.spec.kind == "water_spill"
        p = np.pad(intact if water else cleared, 1)
        edge = p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
        if water:
            # Reuse the first row of cleared quads as a less absorbent damp
            # margin. The rest of the water disappears without drag marks.
            # Fit only its outer contour, leaving the shared wet edge pinned.
            f = np.pad(np.where(self.active, field, -1.), 1, constant_values=-1.)
            outer = np.maximum.reduce([field, f[:-2, 1:-1], f[2:, 1:-1], f[1:-1, :-2], f[1:-1, 2:]])
            self._slide(cells.reshape(-1, 3), outer, pinned=moved)
            fringe = cells[(edge & cleared)[self.active]][:len(marks)]
            marks[:len(fringe)] = fringe
            return
        # Replay has no wipe velocity. Estimate drag direction from the
        # smoothed ink gradient, independent of the noisy edge threshold.
        anchors = edge & intact & (self.fibres[..., 0] < .23)
        y, x = np.nonzero(anchors)
        if not len(x):
            return
        y, x = y[:len(marks)], x[:len(marks)]
        gy, gx = np.gradient(field + self.threshold)
        direction = -np.stack((gx[y, x], gy[y, x]), axis=1)
        direction += (self.fibres[y, x, 3:4] - .5) * .28 * direction[:, ::-1] * [-1, 1]
        direction /= np.maximum(np.linalg.norm(direction, axis=1, keepdims=True), 1.e-7)
        # Stop at the first unpainted or still-intact sample. One unit here
        # is a visual subcell (2.5 mm), including in GL's inertia frame.
        steps = np.arange(1, 11)
        offsets = np.rint(direction[:, None, :] * steps[None, :, None]).astype(int)
        q = np.pad(cleared, 10)
        free = q[10 + y[:, None] + offsets[..., 1], 10 + x[:, None] + offsets[..., 0]]
        run = np.cumprod(free, axis=1).sum(axis=1)
        length = np.minimum(run, 3 + 7 * self.fibres[y, x, 1])
        width = (.23 + .56 * self.fibres[y, x, 2])[:, None]
        start = cells[anchors[self.active]][:len(marks)].mean(axis=1)
        side = (direction[:, ::-1] * [-1, 1]) @ axes * width
        along = direction @ axes
        tip = start + length[:, None] * along
        start += .52 * along
        strokes = np.stack((start - side, tip - .25 * side, tip + .25 * side, start + side), axis=1)
        strokes = strokes[run >= 2]
        marks[:len(strokes)] = strokes

    def _slide(self, vertices, field, *, pinned=False):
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
        selected = edge[self.corners] & ~self.rim & np.logical_not(pinned)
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
