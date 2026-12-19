"""Regenerate the CC0 wall maps from local, SHA-checked Poly Haven scans.

Run at repository root: python scripts/generate_wall_finishes.py SCANS [finish ...]
See each package's DERIVATION.md for URLs and scale. Only derived JPEGs are
written. Re-stage to refresh locks. NumPy 2.3.5, SciPy 1.18.1, Pillow 11.3.0.
"""
import argparse
import hashlib
from pathlib import Path
import tomllib

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates


ROOT = Path('library/material')


def read_scan(folder, params, channel, damask):
    path = folder / f"{params['scan']}_{channel}_2k.jpg"
    if hashlib.sha256(path.read_bytes()).hexdigest() != params[channel]:
        raise ValueError(f'Mismatched scan: {path.name}')
    with Image.open(path) as image:
        if damask:  # 253 by 384 mm: three by two repeats make a near-square.
            image = image.resize((2048, 3072), Image.Resampling.LANCZOS)
            image = Image.fromarray(np.tile(np.asarray(image), (2, 3, 1)))
            image = image.resize((2048, 2048), Image.Resampling.LANCZOS)
        return np.array(image, dtype=np.float32)


def blur(image, radius):
    return gaussian_filter(image, radius, mode='wrap')


def centered(image):
    return image - image.mean()


def dye(rgb, variation):
    return np.array(rgb, dtype=np.float32) + variation[..., None]


def smooth(x):
    t = np.clip(x, 0, 1)
    return t*t*(3 - 2*t)


def horizon(height):
    """Cosine-weighted sky visibility for a periodic height field in texels."""
    blocked = np.zeros_like(height)
    for y, x in ((0, 1), (1, 0), (1, 1), (1, -1)):
        for sign in (-1, 1):
            slope = np.zeros_like(height)
            for r in (1, 2, 4, 8, 16, 32):
                offset = (sign*y*r, sign*x*r)
                step = np.roll(height, offset, axis=(0, 1)) - height
                np.maximum(slope, step / (r * (x*x + y*y)**.5), out=slope)
            blocked += slope**2 / (1 + slope**2)
    return 1 - blocked/8


def relief(normal, height, strength=1.):
    # Images grow down, OpenGL tangent Y points up. Add slopes, not RGB.
    x, y, z = np.moveaxis(normal - 127.5, 2, 0)
    scale = strength / np.maximum(z, 32)
    dx = (np.roll(height, 1, 1) - np.roll(height, -1, 1)) * .5
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * .5
    vector = np.stack((centered(x)*scale + dx, centered(y)*scale + dy, np.ones_like(z)), axis=2)
    return 127.5 * (1 + vector / np.linalg.norm(vector, axis=2, keepdims=True))


def wallpaper(name, value, orm):
    # Keep thread relief, even for the printed colourways. Ignore the source
    # metallic channel (shiny jacquard threads) on a dielectric sheet.
    detail = centered(value)
    orm[..., 2] = 0
    if name == 'wallpaper_linen':
        return dye((221, 211, 193), .75*detail)
    if name == 'wallpaper_grasscloth':
        slubs = blur(detail, (4.5, 28))
        return dye((191, 170, 136), .4*blur(detail, 3.6) + 3.2*slubs)
    if name == 'wallpaper_damask':
        return dye((205, 191, 169), .95*detail)
    if name == 'wallpaper_geometric':
        # The woven quatrefoil motif is in the thread sheen, not its dye.
        print_mask = smooth((blur(orm[..., 1], 1.7) - 166) / 42)
        return dye((161, 179, 181), .8*detail) + print_mask[..., None] * (52, 38, 29)
    if name == 'wallpaper_stripe':
        x = (np.arange(value.shape[1], dtype=np.float32) + .5) / value.shape[1]
        u = abs((3*x + .0015*blur(detail, 2.5)) % 1 - .5)
        ink = .58*smooth((.18-u)/.004) + smooth((.009-abs(u-.224))/.004)
        return dye((229, 224, 207), .65*detail) - ink[..., None] * (46, 30, 26)
    raise ValueError(name)


def ceramic(name, pitch_mm, value, normal, orm):
    # Columns, rows, grout width (mm), glaze, body variation, edge irregularity.
    nx, ny, gap, glaze, variation, warp = {
        'tile_subway': (4, 8, 2., (226, 225, 217), .32, .25),
        'tile_square': (8, 8, 2.5, (175, 194, 182), .64, .4),
        'tile_zellige': (8, 8, 2., (96, 130, 130), 1.28, 1.6),
    }[name]
    y, x = (np.indices(value.shape, dtype=np.float32) + .5) * pitch_mm
    w, h = pitch_mm*value.shape[1]/nx, pitch_mm*value.shape[0]/ny
    # Warp the grid with periodic detail from the scan, including its bevels.
    offsets = blur(orm[..., 0], 3) - blur(orm[..., 0], 26)
    y += warp * np.clip(offsets*.055, -1, 1)
    x += warp * np.clip(offsets.T*.055, -1, 1)
    if name == 'tile_subway':
        x += (y//h % 2) * w/2
    u, v = x % w / w, y % h / h
    # Original joints are at x +/- y = k/3 in normalized image space.
    # Sample inside them, crop the shorter axis and rotate the normal basis.
    i = x//w % nx + .04 + .92*u
    j = y//h % ny + .5 + .92*(v-.5)*h/w
    # Stable choices per tile, including the two halves of a boundary tile.
    rng = np.random.default_rng(173)
    row, col = (y//h % ny).astype(int), (x//w % nx).astype(int)

    def between(lo, hi):
        return rng.uniform(lo, hi, (ny, nx)).astype(np.float32)[row, col]

    if name == 'tile_zellige':
        # Choose independently from 18 ceramic faces; stay clear of old seams
        # even after applying a small random translation within each face.
        angle = rng.integers(4, size=(ny, nx))
        cos = np.array([1, 0, -1, 0], np.float32)[angle][row, col]
        sin = np.array([0, 1, 0, -1], np.float32)[angle][row, col]
        i = np.floor(between(0, 6)) + between(.43, .57) + .76*(cos*(u-.5) - sin*(v-.5))
        j = np.floor(between(0, 3)) + between(.43, .57) + .76*(sin*(u-.5) + cos*(v-.5))
    coords = np.stack((i+j, i-j)) * (len(value)/6) - .5

    def sample(a):
        return map_coordinates(a, coords, order=1, mode='grid-wrap')

    grain = centered(sample(value))
    r, g = (sample(normal[..., c]) - 127.5 for c in (0, 1))
    if name == 'tile_zellige':
        r, g = cos*r - sin*g, sin*r + cos*g
    normal = np.stack((127.5+(r-g)/2**.5, 127.5+(r+g)/2**.5, sample(normal[..., 2])), axis=2)
    edge = np.minimum(w*np.minimum(u, 1-u), h*np.minimum(v, 1-v)) - gap/2
    face = smooth(.5 + edge/.65)
    profile = smooth((edge+.45)/2.6)
    height = profile * (1.15 + warp*.035*blur(grain, 10)) / pitch_mm
    tone = gloss = 0
    if name == 'tile_subway':
        height += between(.5, .9) * smooth(edge/8) / pitch_mm
        tone, gloss = between(-6, 6), between(-10, 10)
    elif name == 'tile_zellige':
        height += between(.4, 1.1) * smooth(edge/13) / pitch_mm
        tone, gloss = between(-11.5, 11.5), between(-14, 14)
    color = dye(glaze, variation*grain + tone)
    grout = dye((163, 158, 147), np.clip(grain, -20, 20))
    color = grout + face[..., None] * (color-grout)
    ao = sample(orm[..., 0]) * horizon(height)
    rough = (1-face)*202 + face*(69 + gloss + centered(sample(orm[..., 1]))*1.45)
    return color, relief(normal, height, 1 + warp), np.stack((ao, rough, np.zeros_like(ao)), axis=2)


def maps(name, width, color, normal, orm):
    pitch = width * 1000 / len(color)  # mm per texel
    value = color.mean(axis=2)
    detail = value - blur(value, 12)
    if name.startswith('wallpaper_'):
        color = wallpaper(name, value, orm)
        if name == 'wallpaper_grasscloth':
            # Suppress the tight, regular burlap weave before minification.
            normal = blur(normal, (3.6, 3.6, 0))
            orm = blur(orm, (3.6, 3.6, 0))
        if name in {'wallpaper_damask', 'wallpaper_grasscloth'}:
            normal = relief(normal, np.zeros_like(value))
    elif name.startswith('tile_'):
        return ceramic(name, pitch, value, normal, orm)
    elif name == 'wainscot_panel':
        color = dye((243, 243, 243), .37*detail + .1*centered(value))
    elif name == 'wainscot_beadboard':
        # A rounded bead between two narrow quirks, repeated every 76.25 mm.
        x = (np.arange(len(value), dtype=np.float32) + .5) * pitch
        period = width * 1000 / 24
        d = abs((x + period/2) % period - period/2)
        height = (1.55*np.exp(-(d/2.4)**2) - 2.8*np.exp(-((d-4)/1.5)**2)) / pitch
        height = height[None, :]
        normal = relief(normal, height)
        orm[..., 0] *= horizon(height)
        orm[..., 2] = 0
        color = .58*color + .42*dye((229, 219, 195), .23*detail)
    else:
        if name == 'paint_orange_peel':
            height = np.tanh(blur(detail, 1.45)/6) * .15/pitch
        elif name == 'paint_knockdown':
            height = smooth((blur(detail, 3.8)+1.6)/3.5) * .48/pitch
        elif name == 'paint_smooth_roller':
            return dye((245, 245, 245), .5*centered(value)), normal, orm
        else:
            raise ValueError(name)
        normal = relief(normal, height, .68)
        orm[..., 0] = (204 + .2*orm[..., 0]) * horizon(height)
        orm[..., 1] = 182 + .68*centered(orm[..., 1])
        orm[..., 2] = 0
        color = dye((245, 245, 245), .18*detail)
    return color, normal, orm


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scans', type=Path)
    parser.add_argument('finishes', nargs='*')
    args = parser.parse_args()
    packages = {}
    for path in sorted(ROOT.glob('*/package.toml')):
        spec = tomllib.loads(path.read_text())
        if spec['attribution'].get('generator') == 'scripts/generate_wall_finishes.py':
            packages[path.parent.name] = spec
    if not packages:
        parser.error('Run at the repository root')
    for name in args.finishes:
        if name not in packages:
            parser.error(f'Unknown wall finish: {name}')
    for name in args.finishes or packages:
        spec = packages[name]
        params = spec['attribution']['parameters']
        images = [read_scan(args.scans, params, ch, name == 'wallpaper_damask') for ch in ('diff', 'nor_gl', 'arm')]
        meta = spec['metadata']
        result = maps(name, meta['tile_size_m'], *images)
        for channel, image in zip(('base_color', 'normal', 'orm'), result, strict=True):
            target = meta['maps'][channel]
            if target in spec['attribution']['modified']:
                out = Image.fromarray(np.clip(image.round(), 0, 255).astype(np.uint8))
                out.save(ROOT / name / target, quality=94, subsampling=0)
        print(name)


if __name__ == '__main__':
    main()
