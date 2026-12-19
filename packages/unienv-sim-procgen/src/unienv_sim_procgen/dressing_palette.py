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

# Public material packages. Until patterned papers are available, the
# feature paper uses a tonal stripe repeat on the fine plaster relief.
_ROOT = 'hf://UniEnvOrg/unienv-sim-assets/material/'
_PLASTER = _ROOT + 'white_plaster_02@0.1.0#sha256:2840bf79b6ec9cdd0aa32255193b65fe7f041104b5a0a5ad68a1f41eb2ad1196'
FINISHES = {
    'paint': (_PLASTER,),
    'wallpaper': (_PLASTER,),
    'wainscot': (
        _ROOT + 'oak_wood_planks@0.1.0#sha256:ad40950c446f6e107a50f4ee5ccfc5d4102e1c0b23bd022e50a0770692bbe19a',
        _ROOT + 'kitchen_wood@0.1.0#sha256:ae4569312d606ab3b9c3b16771f05f6887773127ff6ccd7a29c6fe431ea1c49c',
    ),
    'tile': (_ROOT + 'interior_tiles@0.1.0#sha256:0f205b4d83e33d413e28f81b47a2e581f0ed8a2ffa72c4e6321bdba4b80633da',),
}
