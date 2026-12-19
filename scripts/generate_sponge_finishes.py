# SPDX-License-Identifier: Apache-2.0
"""Regenerate sponge materials at the repository root; then stage to refresh locks.

Pass the directory containing Sponge003.zip from
https://ambientcg.com/get?file=Sponge003_2K-JPG.zip (CC0). The hash covers
only the three referenced maps, not mutable archive metadata. The polyurethane and
nonwoven maps are original CC0-1.0. NumPy 2.3.5, Pillow 11.3.0, SciPy 1.18.1.
"""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree


SIZE = 2048
CELLULOSE_SHA256 = '9d438e64de49ba208c1e87dacffd0ba9c072b7d2e46e7e847f408046998777c8'


def cellulose(folder):
    with ZipFile(folder / 'Sponge003.zip') as archive:
        data = [archive.read(f'Sponge003_2K-JPG_{suffix}.jpg') for suffix in
                ('AmbientOcclusion', 'Roughness', 'NormalGL')]
    if sha256(b''.join(data)).hexdigest() != CELLULOSE_SHA256:
        raise ValueError('Expected the original ambientCG map bytes')
    ao, roughness, normal = (Image.open(BytesIO(blob)) for blob in data)
    ao = np.asarray(ao.convert('L'))
    # Preserve colour in the pores, even when tinting with a dark pigment.
    return 152 + .40 * ao, np.asarray(normal), ao, 1.045 * np.asarray(roughness.convert('L'))


def relief(height, slope):
    dx, dy = (np.roll(height, 1, axis) - np.roll(height, -1, axis) for axis in (1, 0))
    vec = np.stack((dx, -dy, np.full_like(dx, slope)), -1)
    return 127.5 * (1 + vec / np.linalg.norm(vec, axis=-1, keepdims=True))


def polyurethane():
    # One jittered seed per 0.625 mm square; use the distance between the
    # closest and next-closest fronts to form soft open-cell walls.
    rng = np.random.default_rng(105)
    pitch = SIZE // 256
    sites = np.indices((256, 256)).reshape(2, -1).T + rng.uniform(.03, .97, (256**2, 2))
    tree = cKDTree(sites * pitch, boxsize=SIZE)
    depths = rng.uniform(.32, 1., len(sites))
    height = np.zeros((SIZE, SIZE), dtype='f')
    for block in range(0, SIZE, 128):
        coords = np.indices((128, SIZE)).reshape(2, -1).T + [block, 0]
        dist, idx = tree.query(coords, k=2)
        ridge = np.exp(-.25 * (dist[:, 1] - dist[:, 0])**2)
        height[block:block+128] = (1 - depths[idx[:, 0]] * (1 - ridge)).reshape(128, SIZE)
    height = gaussian_filter(height, .45, mode='wrap')
    grain = rng.normal(0, .061, height.shape).astype('f')
    height = np.clip(height + grain, 0, 1)
    return 160 + 95 * height, relief(height, 1.25), 104 + 151 * height, 214 - 36 * height


def nonwoven():
    # Draw short curved fibres in random orientations in a periodic domain.
    # Occlusion follows local fibre density; tangent normals follow their ridges.
    rng = np.random.default_rng(714)
    image = Image.new('L', (SIZE, SIZE), 34)
    draw = ImageDraw.Draw(image)
    t = np.linspace(-1., 1., 15)[:, None]
    for _ in range(37000):
        center = rng.uniform(0, SIZE, 2)
        theta = rng.uniform(0., 2 * np.pi)
        along = np.array([np.cos(theta), np.sin(theta)])
        pts = (center + t * rng.uniform(25, 115) * along
               + (1 - t**2) * rng.uniform(-45, 45) * along[::-1] * [-1, 1])
        width, level = int(rng.integers(1, 5)), int(rng.integers(94, 255))
        for i in range(int(pts[:, 0].min() // SIZE), int(pts[:, 0].max() // SIZE) + 1):
            for j in range(int(pts[:, 1].min() // SIZE), int(pts[:, 1].max() // SIZE) + 1):
                draw.line((pts - [i * SIZE, j * SIZE]).ravel().tolist(), fill=level, width=width)

    def blur(a, sigma):
        return gaussian_filter(a, sigma, mode='wrap')

    grain = rng.normal(0, 13., (SIZE, SIZE)).astype('f')
    height = blur(np.asarray(image, dtype='f'), .65) + grain
    normal = relief(height, 126)
    return 88 + .68 * height, normal, 67 + .57 * height + .42 * blur(height, 6), 238 - .21 * height


def write(name, maps, attribution, physical_class):
    base = Path('library/material') / name
    base.mkdir(exist_ok=True)
    color, normal, ao, roughness = maps
    orm = np.stack((ao, roughness, np.zeros_like(ao)), axis=-1)
    for channel, pixels in [('color', color), ('normal', normal), ('orm', orm)]:
        image = Image.fromarray(np.rint(pixels).clip(0, 255).astype('uint8')).convert('RGB')
        image.save(base / f'{channel}.jpg', quality=94, subsampling=0)
    (base / 'package.toml').write_text(f'''id = "material/{name}"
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
author = "UniEnv"
generator = "scripts/generate_sponge_finishes.py"
{attribution}

[metadata]
name = "{name.replace('_', ' ').title()}"
physical_class = "{physical_class}"
tile_size_m = 0.16

[metadata.maps]
base_color = "color.jpg"
normal = "normal.jpg"
orm = "orm.jpg"
''')


if __name__ == '__main__':
    write('sponge_cellulose', cellulose(Path(sys.argv[1])), f'''source = "https://ambientcg.com/a/Sponge003"
text = "Sponge003 by ambientCG (CC0 1.0). UniEnv CC0 derivative: neutral sRGB pore albedo 152 + 0.40 × AO, OpenGL normal, packed ORM with zero metallic, roughness × 1.045, estimated metric scale. Contact class is a proxy."
modified = ["color.jpg", "normal.jpg", "orm.jpg"]
parameters = {{scan = "Sponge003", maps_sha256 = "{CELLULOSE_SHA256}"}}''', 'rubber')
    write('sponge_polyurethane', polyurethane(), '''text = "Original procedural cellular foam by UniEnv (CC0-1.0). Contact class is a proxy."
parameters = {seed = 105, cell_pitch_mm = 0.625}''', 'rubber')
    write('scour_nonwoven', nonwoven(), '''text = "Original procedural nonwoven fibre texture by UniEnv (CC0-1.0). Contact class is a proxy."
parameters = {seed = 714, fibers = 37000}''', 'fabric')
