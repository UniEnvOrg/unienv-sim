"""V1 interior paint chips (sRGB); PBR pigments are linear reflectances."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Paint:
    name: str
    srgb: tuple[int, int, int]

    @property
    def linear(self):
        return tuple(((c + .055) / 1.055) ** 2.4 if c > .04045 else c / 12.92
                     for c in (channel / 255 for channel in self.srgb))

    @property
    def lrv(self):
        r, g, b = self.linear
        return 100 * (.2126 * r + .7152 * g + .0722 * b)


PAINTS = (
    Paint('porcelain', (237, 236, 232)), Paint('chalk', (237, 234, 226)),
    Paint('milk', (239, 233, 220)), Paint('ivory', (236, 229, 212)),
    Paint('rice', (233, 232, 221)), Paint('frost', (227, 232, 232)),
    Paint('cotton', (233, 230, 223)), Paint('linen', (226, 220, 206)),
    Paint('oyster', (221, 219, 212)), Paint('parchment', (228, 218, 203)),
    Paint('sand', (219, 208, 189)), Paint('flax', (216, 207, 193)),
    Paint('putty', (209, 203, 193)), Paint('limestone', (202, 199, 189)),
    Paint('stone', (191, 187, 179)), Paint('ash', (192, 193, 191)),
    Paint('mist', (201, 211, 216)), Paint('harbour', (167, 185, 199)),
    Paint('sea_glass', (186, 203, 200)), Paint('eucalyptus', (174, 189, 177)),
    Paint('willow', (202, 210, 194)), Paint('pewter', (179, 183, 186)),
    Paint('clay', (211, 179, 164)), Paint('rose_plaster', (223, 202, 193)),
)

# Published CC0 wall packages, including the panel and tile options. V1
# uses natural beadboard or a paintable recessed panel matching the trim.
_ROOT = 'hf://UniEnvOrg/unienv-sim-assets/material/'
_KITCHEN_WOOD = _ROOT + 'kitchen_wood@0.1.0#sha256:ae4569312d606ab3b9c3b16771f05f6887773127ff6ccd7a29c6fe431ea1c49c'
# Kitchen wood has a vertical grain; the oak planks run along texture U.
VERTICAL_GRAIN = frozenset({_KITCHEN_WOOD})
FINISHES = {
    'paint': (
        _ROOT + 'paint_knockdown@0.1.0#sha256:ad02fc63ec1168ae7fa8153a094d215ff02b58301a2d6b9b996b440c020dab24',
        _ROOT + 'paint_orange_peel@0.1.0#sha256:94c99f1e3739dac493f794996112d1a1f0de5842f59de7f65f9cacb0903d22a8',
        _ROOT + 'paint_smooth_roller@0.1.0#sha256:affc4275026941bd22581839e24723167ab1fbf4969275e47ef15cefab759426',
    ),
    'wallpaper': (
        _ROOT + 'wallpaper_damask@0.1.0#sha256:855925baadd261b6028b32bd7cce47377b968411447b0dfc1d10cf1dca393967',
        _ROOT + 'wallpaper_geometric@0.1.0#sha256:6a578f18ea0e3f7738d08e0b481e276e27796bbb00244f4e45832ce6f1d5ffb8',
        _ROOT + 'wallpaper_grasscloth@0.1.0#sha256:d25a0ad335dd9025550f84c369722209f35a8d0801f30ecfe112d189a660ee85',
        _ROOT + 'wallpaper_stripe@0.1.0#sha256:5bd706bc8a215a301781692a446307d7dd2cc2a93c1aee3297d15a15ab8c1405',
        _ROOT + 'wallpaper_linen@0.1.0#sha256:c4583f0d00a586493d3702b35c025c1ba797142936e982703fa4e008550d1e72',
    ),
    'wainscot': (
        _ROOT + 'wainscot_beadboard@0.1.0#sha256:28560a91240c41070ddf85584147416a901976f381191389ad9a8f7cd87e066e',
        _ROOT + 'wainscot_panel@0.1.0#sha256:de63f158a5cc1e5c42163dc6bf1a8ec2c8c1b88e1b71b6454e77329cc9df017d',
    ),
    'tile': (
        _ROOT + 'tile_square@0.1.0#sha256:c8fac30fd1a513a76c9f28a15fc505edcd441efa30c94bf73c5ddfed200a82ad',
        _ROOT + 'tile_subway@0.1.0#sha256:b47d7ff40d5ee0b7dd646553cccc50d077c9a599c8bbbda88f795823455b35db',
        _ROOT + 'tile_zellige@0.1.0#sha256:46f4a41f72ff43774b5a63de875c9741bb7bdc7e5df4e8b32d92a6fa7fdde6bb',
    ),
    'wood_trim': (
        _ROOT + 'oak_wood_planks@0.1.0#sha256:ad40950c446f6e107a50f4ee5ccfc5d4102e1c0b23bd022e50a0770692bbe19a',
        _KITCHEN_WOOD,
    ),
}
