"""Build the original Gen3 adapter visual in mm (cip-render Python, bpy 5.3).

Only the external envelope and mounting patterns are modelled. The steps,
edge breaks and blind bore depths are simplified, not manufacturing details.
Run from the repository: python tools/scripts/build_gen3_a50_adapter.py
"""
# SPDX-License-Identifier: Apache-2.0

from itertools import product

import bpy
from build_fr3_mounts import ROOT, circle, drill, lathe, obj_text, triangulated


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    # Native flange at z=0; the register is part of the 30 mm stack.
    plate = lathe([(0, 35), (.5, 35.5), (3, 35.5), (3, 37), (3.5, 37.5),
                   (24.5, 37.5), (25, 37), (25, 31.5), (29.5, 31.5), (30, 31)])
    for xy in product((-27, 27), (-16, 16)):
        drill(plate, xy, 5.5, -1, 8)
    drill(plate, (-30.5, 0), 4, -1, 5)
    # FR3 +45° pin becomes native −X; cardinal M6 bolts become diagonal.
    for xy in circle(25, [45, 135, 225, 315]):
        drill(plate, xy, 5, 21.5, 31)
    drill(plate, (-25, 0), 6, 22, 31)
    drill(plate, (0, 0), 31.5, 23.5, 31, 96)
    (ROOT / 'kinova_gen3_a50_adapter' / 'detail.obj').write_text(obj_text(triangulated(plate)))


if __name__ == '__main__':
    main()
