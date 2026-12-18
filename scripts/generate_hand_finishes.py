"""Regenerate UniEnv's CC0 hand finishes and towel fabrics (no external inputs).

Run at repository root with NumPy 2.3.5, Pillow 11.3.0. Then stage the
material packages to bind the new files to their package locks. All lengths
inside the texture generator are millimetres; the manifest uses metres.
"""
import numpy as np
from PIL import ImageFile

from generate_table_finishes import write_finish

# Title, physical class, repeat (mm), pixels, diffuse sRGB, roughness, metal, seed.
FINISHES = {
    'black_rubber': ('Matte Black Rubber', 'rubber', 32, 512, (37, 38, 40), .83, 0, 143),
    'black_anodised_aluminium': ('Black Anodised Aluminium', 'aluminium', 32, 512, (52, 54, 57), .31, .79, 239),
    'silver_bead_blasted_aluminium': (
        'Silver Bead-Blasted Anodised Aluminium', 'aluminium', 32, 512, (197, 201, 205), .48, .84, 611),
    'brushed_aluminium': ('Brushed Aluminium', 'aluminium', 64, 1024, (210, 212, 214), .35, .95, 321),
    'white_abs': ('White ABS', 'abs', 32, 512, (232, 232, 228), .51, 0, 218),
    'grey_abs': ('Mid-Grey ABS', 'abs', 32, 512, (132, 135, 139), .54, 0, 184),
    'carbon_fibre_twill': ('Gloss Carbon Fibre 2×2 Twill', 'laminate', 40, 1024, (48, 50, 53), .21, .07, 732),
    'white_terry': ('White Terry Loop Pile', 'fabric', 64, 1024, (233, 232, 226), .9, 0, 352),
    'grey_terry': ('Grey Terry Loop Pile', 'fabric', 64, 1024, (151, 153, 156), .9, 0, 214),
    'sage_waffle_weave': ('Sage Waffle Weave', 'fabric', 72, 1024, (148, 162, 144), .85, 0, 651),
}

TERRY_NOTE = '1.2–1.8 mm loop crowns, with subtle cavity shading baked for classic renderers.'
NOTES = {
    'white_terry': TERRY_NOTE,
    'grey_terry': TERRY_NOTE,
    'carbon_fibre_twill': '2.5 mm tows under gloss resin. Physical class laminate is a proxy, not measured CFRP.',
    'brushed_aluminium': 'Grain follows +U. Directional normal and roughness variation approximate brushing.',
    'sage_waffle_weave': '6 mm waffle cells, with subtle cavity shading baked for classic renderers.',
}


def _pile(rng, pixels, tile):
    """Overlap jittered loops of cotton yarn, wrapping their footprints at tile edges."""
    step = tile / pixels
    height = np.zeros((pixels, pixels))
    # About one 1.2–1.8 mm loop per square millimetre. Stagger the pile.
    rows, cols = 60, 72
    offsets = np.arange(-32, 33)
    grid = offsets * step
    for row in range(rows):
        # Rasterise a row of randomly tilted, elliptical crowns together.
        def sample(low, high):
            return rng.uniform(low, high, (cols, 1, 1))

        x = (np.arange(cols)[:, None, None] + sample(.1, .9)) * pixels / cols
        y = (row + sample(.1, .9)) * pixels / rows
        dx = grid[None, None, :] - (x % 1) * step
        dy = grid[None, :, None] - (y % 1) * step
        angle = sample(-1.1, 1.1) + (-1)**row * .48
        u = dx * np.cos(angle) - dy * np.sin(angle)
        v = dx * np.sin(angle) + dy * np.cos(angle)
        radius = np.hypot(u / sample(.32, .48), v / sample(.60, .90))
        yarn = np.exp(-((radius - 1) / .48)**2) * sample(.20, .37)
        iy = (y.astype(int) + offsets[:, None]) % pixels
        ix = (x.astype(int) + offsets) % pixels
        np.maximum.at(height, (iy, ix), yarn)
    # Loose fibres round the sharp overlaps and soften the shading of each crown.
    freq = np.fft.fftfreq(pixels, d=step)
    kernel = np.exp(-2 * (np.pi * .085)**2 * (freq**2 + freq[:, None]**2))
    return np.fft.ifft2(np.fft.fft2(height) * kernel).real


def maps(name, tile, pixels, color, roughness, metal, seed):
    rng = np.random.default_rng(seed)
    y, x = np.indices((pixels, pixels)) * (tile / pixels)
    freq = np.fft.fftfreq(pixels, d=tile / pixels)

    def noise(width, height=None):
        # Periodic Gaussian noise; control correlation lengths in mm, not texels.
        window = (width * freq)**2 + ((height or width) * freq[:, None])**2
        field = np.fft.ifft2(np.fft.fft2(rng.standard_normal(x.shape)) * np.exp(-2 * np.pi**2 * window)).real
        return (field - field.mean()) / field.std()

    fine, speckle, clouds = noise(.023), noise(.083), noise(.84)
    ao = np.ones_like(x)
    recess = None
    if name == 'black_rubber':
        pores = np.maximum(0, speckle - 1.55)
        relief = .006 * fine + .009 * speckle - .023 * pores
        variation = 2.8 * fine + 2.4 * speckle - 9 * pores + 1.3 * clouds
        gloss = .031 * fine - .021 * speckle
    elif name.endswith('_abs'):
        relief = .002 * fine + .004 * speckle
        variation = 1.6 * fine + 1.1 * speckle
        gloss = .023 * fine + .022 * speckle
    elif name == 'brushed_aluminium':
        strokes = noise(4.5, .036) + .44 * noise(11, .018) + .3 * noise(1.3, .12)
        relief = .004 * strokes + .001 * fine
        variation = 6.2 * strokes + fine
        gloss = .053 * strokes + .011 * fine
    elif name.endswith('_aluminium'):
        blast = name == 'silver_bead_blasted_aluminium'
        grain = .81 * fine + .55 * speckle
        relief = (.006 if blast else .002) * grain
        variation = (4.6 if blast else 2.2) * grain + .65 * clouds
        gloss = (.05 if blast else .022) * grain + .009 * clouds
    elif name == 'carbon_fibre_twill':
        # Each tow goes over two, under two, shifted one crossing per row.
        u, v = x / 2.5, y / 2.5
        warp = (np.floor(u) - np.floor(v)) % 4 < 2
        across = np.where(warp, u, v)
        along = np.where(warp, v - np.floor(u) + 1, u - np.floor(v))
        crown = np.sin(np.pi * (across % 1))**.36 * np.cos(.5 * np.pi * (along % 2 - 1))**2
        strands = np.where(warp, noise(.025, 2.8), noise(2.8, .025))
        relief = .044 * crown + .0015 * strands
        variation = 23 * (crown - .42) + np.where(warp, -10, 10) + 4.8 * strands
        gloss = .016 * strands + .012 * (1 - crown)
    elif name.endswith('_terry'):
        pile = _pile(rng, pixels, tile)
        recess = np.clip(1 - pile / .28, 0, 1)
        relief = .5 * pile + .003 * speckle
        gloss = .014 * speckle + .025 * (recess - .5)
        ao = 1 - .13 * recess
    elif name == 'sage_waffle_weave':
        u = x + .055 * noise(.5, 1.6)
        v = y + .055 * noise(1.6, .5)

        # A smooth transition from raised rib to recessed cell floor.
        def hollow(coord):
            distance = np.abs((coord + 3) % 6 - 3)
            t = np.clip((distance - .16) / 1.45, 0, 1)
            return t**2 * (3 - 2 * t)

        recess = hollow(u) * hollow(v)
        warp, weft = np.cos(np.pi * u / .5), np.cos(np.pi * v / .5)
        crest = np.where(warp * weft > 0, warp, weft)**2
        relief = -.86 * recess + .033 * crest + .004 * speckle
        gloss = -.034 * crest + .033 * recess + .014 * speckle
        ao = 1 - .19 * recess
    else:
        raise ValueError(name)

    # Central differences in metric space. Image rows go down, OpenGL +V goes up.
    def slope(axis):
        return (np.roll(relief, 1, axis) - np.roll(relief, -1, axis)) * pixels / (2 * tile)

    normal = np.stack((slope(1), -slope(0), np.ones_like(x)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    if recess is not None:
        # Uniform dye with only broad tonal variation. Bake 10% linear-light
        # cavity shading for GL, which cannot sample the separate AO channel.
        tone = 1 + .018 * np.tanh(.75 * noise(4) + .32 * noise(1.7))
        linear = ((np.asarray(color) / 255 + .055) / 1.055)**2.4
        dye = linear * (tone * (1 - .1 * recess))[..., None]
        yield 'color', (1.055 * dye**(1 / 2.4) - .055) * 255
    else:
        yield 'color', color + variation[..., None]
    yield 'normal', (normal + 1) * 127.5
    yield 'orm', np.stack((ao, roughness + gloss, np.full_like(x, metal)), axis=-1) * 255


def main():
    # Pillow's optimized JPEG writer needs a whole compressed image in one
    # buffer. High-frequency, full-chroma fabric normals exceed 1 byte/pixel.
    ImageFile.MAXBLOCK = max(ImageFile.MAXBLOCK, 4 * 1024**2)
    for name, (title, proxy, tile, pixels, color, rough, metal, seed) in FINISHES.items():
        channels = maps(name, tile, pixels, color, rough, metal, seed)
        write_finish(name, proxy, tile / 1000, color, rough, seed, pixels, channels,
                     generator='generate_hand_finishes.py', title=title, normal_quality=98,
                     note=NOTES.get(name, 'Physical class is an approximation.'))


if __name__ == '__main__':
    main()
