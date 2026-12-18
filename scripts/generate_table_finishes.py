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
    'brushed_stainless': ('steel', .64, (193, 196, 198), .28, 907),
    'linoleum': ('rubber', .55, (55, 61, 63), .67, 801),
    'granite': ('ceramic_tile', .60, (47, 46, 44), .22, 181),
    'quartz': ('ceramic_tile', 1.35, (228, 225, 216), .25, 919),
}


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
    if name == 'brushed_stainless':
        strokes = noise(12, .28) + .38 * noise(55, .48)
        variation += 10 * strokes + 3 * clouds
        metal, relief = .94, .052 * strokes
    elif name == 'powder_coat':
        relief += .066 * noise(.67)
    elif name == 'granite':
        grains = noise(2.7) + .72 * flecks + .32 * fine
        variation += 8 * grains + 62 * (grains > 2.2) + 65 * (fine > 2.32)
    elif name == 'quartz':
        u = x + y + .049 * noise(29) + .012 * noise(6) + .003 * flecks
        veins = np.sin(2 * np.pi * u)
        variation -= 21 * np.exp(-np.abs(veins) * 17) + 4 * clouds + 24 * (fine > 2.44)
    elif name == 'linoleum':
        variation += 4 * flecks + 4 * noise(4) + 30 * (fine > 2.04)
    elif name == 'melamine':
        variation -= 19 * (fine > 2.16)

    def slope(axis):
        return np.roll(relief, 1, axis) - np.roll(relief, -1, axis)

    normal = np.stack((slope(1), -slope(0), np.ones_like(x)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    rough = roughness + .018 * fine + .028 * clouds + .09 * wear - .001 * variation
    yield 'color', color + variation[..., None]
    yield 'normal', (normal + 1) * 127.5
    yield 'orm', np.stack((1 - .035 * wear, rough, np.full_like(x, metal)), axis=-1) * 255


def main():
    pixels = 512
    for name, (proxy, tile, color, rough, seed) in FINISHES.items():
        root = Path('library/material') / name
        root.mkdir(exist_ok=True)
        for key, data in maps(name, pixels, color, rough, seed):
            image = Image.fromarray(np.clip(np.rint(data), 0, 255).astype(np.uint8))
            image.save(root / f'{key}.jpg', quality=93, subsampling=0, optimize=True)
        (root / 'package.toml').write_text(f'''id = "material/{name}"
version = "0.1.0"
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
text = "Procedural {name.replace('_', ' ')} by UniEnv. Original diffuse, OpenGL normal and ORM maps dedicated to the public domain under CC0 1.0. Physical class is an approximation."
author = "UniEnv"
generator = "scripts/generate_table_finishes.py"
parameters = {{finish = "{name}", seed = {seed}, pixels = {pixels}, color = {list(color)}, roughness = {rough}}}

[metadata]
name = "{name.replace('_', ' ').title()}"
physical_class = "{proxy}"
tile_size_m = {tile}

[metadata.maps]
base_color = "color.jpg"
normal = "normal.jpg"
orm = "orm.jpg"
''')


if __name__ == '__main__':
    main()
