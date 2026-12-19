"""Generate the seamless stoneware_speckle finish (CC0-1.0 maps, Apache-2.0 script).

Run with NumPy, SciPy and Pillow. Pixel scale 0.176 mm. Vary the iron
inclusion sizes and firing, with a small pooled-glaze relief over each.
"""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter


def generate(out: Path):
    rng = np.random.default_rng(846)
    n = 1024

    def save(name, data):
        Image.fromarray(np.rint(data.clip(0, 255)).astype('uint8')).save(out / (name + '.png'))

    def blur(data, sigma):
        return gaussian_filter(data, sigma, mode='wrap')

    def noise(scale):
        data = blur(rng.standard_normal((n, n)), scale)
        return data / data.std()

    spots = np.zeros((n, n))
    for sigma, count in ((.53, 4900), (1.1, 1100), (1.65, 380)):
        seeds = np.zeros_like(spots)
        seeds[tuple(rng.integers(n, size=(2, count)))] = rng.uniform(.16, 1.3, count)
        spots += blur(seeds, sigma) * (2 * np.pi * sigma**2)
    speckle = (spots * (1.25 + .18 * noise(.6))).clip(0, 1)
    tone = 237 + 2.1 * noise(16) + 1.3 * noise(2)
    save('color', tone[..., None] + [4, 1, -7] - speckle[..., None] * [143, 175, 192])
    rough = 45 + 3 * noise(11) + 1.5 * noise(.9) + 15 * speckle
    save('orm', np.stack((255 - 3 * speckle, rough, np.zeros_like(rough)), axis=-1))
    height = .032 * noise(4) + .007 * noise(.8) - .095 * blur(spots, 1)
    y, x = ((np.roll(height, -1, i) - np.roll(height, 1, i)) / 2 for i in (0, 1))
    normal = np.stack((-x, y, np.ones_like(x)), axis=-1)  # OpenGL: +v is up
    save('normal', 127.5 * (1 + normal / np.linalg.norm(normal, axis=-1, keepdims=True)))


if __name__ == '__main__':
    generate(Path(__file__).resolve().parents[1] / 'library/material/stoneware_speckle')
