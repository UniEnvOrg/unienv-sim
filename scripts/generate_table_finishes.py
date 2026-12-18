"""Regenerate UniEnv's original, seamless CC0-1.0 tabletop maps.

Run without arguments at the repository root (NumPy 2.3.5, Pillow 11.3.0),
then stage the packages to refresh their locks. No photo inputs.
"""
from pathlib import Path

import numpy as np
from PIL import Image

# physical proxy, repeat (m), diffuse sRGB, roughness, random seed
FINISHES = {
    'white_laminate': ('laminate', .48, (234, 230, 219), .39, 153),
    'melamine': ('laminate', .4, (226, 228, 227), .52, 265),
    'powder_coat': ('steel', .32, (231, 233, 237), .41, 340),
    'brushed_stainless': ('steel', .22, (191, 194, 196), .38, 907),
    'linoleum': ('rubber', .55, (42, 42, 42), .57, 801),
    'granite': ('ceramic_tile', .41, (33, 32, 31), .16, 181),
    'woven_linen': ('fabric', .256, (237, 235, 229), .81, 412),
    'wood_end_grain': ('hardwood', .24, (215, 183, 142), .43, 815),
    'quartz': ('ceramic_tile', 1.35, (228, 225, 216), .16, 919),
}


# A polished surface can have veins or grains without relief. Maintain a
# neutral tangent-space normal on stone and light stippling on laminate.
_RELIEF = {'quartz': 0., 'granite': 0., 'white_laminate': .25}


def maps(name, pixels, color, roughness, seed):
    rng = np.random.default_rng(seed)
    y, x = np.indices((pixels, pixels)) / pixels
    frequencies = np.fft.fftfreq(pixels)

    def noise(width, height=None):
        # Periodic, anisotropic Gaussian low pass, in pixels.
        spectrum = np.fft.fft2(rng.normal(size=x.shape))
        window = (width * frequencies) ** 2 + ((height or width) * frequencies[:, None]) ** 2
        result = np.fft.ifft2(spectrum * np.exp(-2 * np.pi**2 * window)).real
        return result / result.std()

    fine, flecks, clouds = noise(.25), noise(1.1), noise(14)
    wear = np.zeros_like(x)
    for _ in range(38):
        dx, dy = (v - rng.random() + .5 for v in (x, y))
        dx, dy = dx % 1 - .5, dy % 1 - .5
        a = rng.normal() * .48
        u, v = dx * np.cos(a) + dy * np.sin(a), dy * np.cos(a) - dx * np.sin(a)
        wear += np.exp(-(u / rng.uniform(.003, .05)) ** 2 - (v * pixels) ** 2)
    relief = .024 * fine + .012 * flecks
    variation = 1.3 * fine + clouds - 8 * wear
    metal = 0
    gloss_detail = .018 * fine + .028 * clouds + .09 * wear
    if name == 'brushed_stainless':
        # 0.215 mm per texel. Brushing predominantly affects the specular lobe.
        strokes = noise(47, .14) + .38 * noise(105, .21)
        variation = 2.7 * strokes + .7 * fine - 3 * wear
        metal, relief = .96, .027 * strokes
        gloss_detail = .062 * strokes + .01 * fine + .055 * wear
    elif name == 'powder_coat':
        relief += .066 * noise(.67)
    elif name == 'granite':
        grains = .86 * flecks + .45 * fine
        variation = 1.6 * grains + 31 * (grains > 2.48) + 17 * (fine > 2.8)
        gloss_detail *= .45
    elif name == 'woven_linen':
        # A coarse 2 mm plain weave: alternating warp and weft at each crossing.
        # Yarn widths wobble slightly; spun fibres carry variation along the thread.
        u = x * 128 + .055 * noise(10, 36)
        v = y * 128 + .055 * noise(36, 10)
        warp, weft = np.cos(np.pi * u), np.cos(np.pi * v)
        over = warp * weft > 0
        crest = np.where(over, warp, weft)**2
        strands = np.where(over, noise(.6, 21), noise(21, .6))
        relief = .34 * crest + .11 * np.abs(warp * weft) + .032 * fine
        variation = (18 * (crest - .5) + 22 * (np.abs(warp * weft) - .5) + 9 * strands
                     + 6 * fine + 5 * clouds + 9 * noise(3) - 11 * over)
        gloss_detail = -.077 * crest + .026 * strands + .025 * clouds + .026
    elif name == 'wood_end_grain':
        # Radial growth rings with small periodic distortions and medullary rays.
        dx, dy = np.sin(np.pi * x), np.sin(np.pi * y)
        radius = np.hypot(dx, dy)
        phase = 28 * radius + .31 * clouds + .22 * noise(41) + .036 * flecks
        rings = np.exp(-12 * np.sin(np.pi * phase)**2)
        rays = np.cos(164 * np.arctan2(dy, dx))**16
        variation += 7 * fine + 4 * clouds - 28 * rings + 12 * rays
        relief += .028 * rings
    elif name == 'quartz':
        u = x + y + .049 * noise(29) + .012 * noise(6) + .003 * flecks
        veins = np.sin(2 * np.pi * u)
        gloss_detail *= .45
        variation -= 21 * np.exp(-np.abs(veins) * 17) + 4 * clouds + 24 * (fine > 2.44)
    elif name == 'linoleum':
        variation = .72 * fine + .47 * flecks + .5 * clouds - 2 * wear
        relief *= .45
    elif name == 'melamine':
        variation -= 19 * (fine > 2.16)

    relief *= _RELIEF.get(name, 1.)

    def slope(axis):
        return np.roll(relief, 1, axis) - np.roll(relief, -1, axis)

    normal = np.stack((slope(1), -slope(0), np.ones_like(x)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    rough = roughness + gloss_detail - .001 * variation
    yield 'color', color + variation[..., None]
    yield 'normal', (normal + 1) * 127.5
    yield 'orm', np.stack((1 - .035 * wear, rough, np.full_like(x, metal)), axis=-1) * 255


def write_finish(name, proxy, tile, color, rough, seed, pixels, channels, *, generator,
                 title=None, note='Physical class is an approximation.', normal_quality=93,
                 version='0.1.0', surface=''):
    """Write the common CC0 material recipe and three native-resolution RGB maps."""
    root = Path('library/material') / name
    root.mkdir(exist_ok=True)
    for key, data in channels:
        image = Image.fromarray(np.clip(np.rint(data), 0, 255).astype(np.uint8))
        quality = normal_quality if key == 'normal' else 93
        image.save(root / f'{key}.jpg', quality=quality, subsampling=0, optimize=True)
    (root / 'package.toml').write_text(f'''id = "material/{name}"
version = "{version}"
kind = "material"

[sources]
"*" = "color.jpg"

[files]
"color.jpg" = "repo:color.jpg"
"normal.jpg" = "repo:normal.jpg"
"orm.jpg" = "repo:orm.jpg"

[licenses]
"**" = "CC0-1.0"

[attribution]
text = "Procedural {name.replace('_', ' ')} by UniEnv. Original diffuse, OpenGL normal and ORM maps dedicated to the public domain under CC0 1.0. {note}"
author = "UniEnv"
generator = "scripts/{generator}"
parameters = {{finish = "{name}", seed = {seed}, pixels = {pixels}, color = {list(color)}, roughness = {rough}{surface}}}

[metadata]
name = "{title or name.replace('_', ' ').title()}"
physical_class = "{proxy}"
tile_size_m = {tile}

[metadata.maps]
base_color = "color.jpg"
normal = "normal.jpg"
orm = "orm.jpg"
''')


def main():
    for name, (proxy, tile, color, rough, seed) in FINISHES.items():
        pixels = 1024 if name == 'brushed_stainless' else 512
        version = '0.1.1' if name in _RELIEF else '0.1.0'
        surface = f', relief_scale = {_RELIEF[name]}' if name in _RELIEF else ''
        write_finish(name, proxy, tile, color, rough, seed, pixels,
                     maps(name, pixels, color, rough, seed), generator='generate_table_finishes.py',
                     version=version, surface=surface)


if __name__ == '__main__':
    main()
