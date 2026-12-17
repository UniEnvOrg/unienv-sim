"""Build only the ZED 2i shell from the dimensions cited in package.toml.

Run with Python + bpy and trimesh. Units here are mm. As for the ZED 2,
X runs forward from the rear face, Z=0 passes through both optical centres.
"""
# SPDX-License-Identifier: Apache-2.0

from math import pi

import bpy
from mathutils import Matrix

from build_fr3_mounts import cut, drill, lathe
from build_wrist_camera_geometry import rounded_x, save

PACKAGE = 'cameras/zed_2i'


def build():
    # The shoulder tapers behind the lens panel. The body is 30.3 high
    # overall, the lens axes 15 above the base. Keep the underside flat.
    case = rounded_x('case', 0, 36.5, 175.3, 30.3, 12, scale_back=172.7 / 175.3)
    for v in case.data.vertices:
        v.co.z += 0.15 if v.co.x else 15.15 * 172.7 / 175.3 - 15
    for y, dia, depth in [(-18, 2.5, 10), (0, 5.1, 7), (18, 2.5, 10)]:
        drill(case, (21.8, y), dia, -16, -15 + depth)
    # Four rear M3 pilot bores, centred 15.1 above the base.
    for y in (-76.7, 76.7):
        for z in (-6.9, 7.1):
            bore = lathe([(-1, 1.25), (6, 1.25)], 32, (-z, y))
            bore.data.transform(Matrix.Rotation(pi / 2, 4, 'Y'))
            cut(case, bore)
    save(case, PACKAGE, 'case.obj')
    save(rounded_x('face', 36.5, 37.0, 172.5, 27.8, 12), PACKAGE, 'face.obj')
    socket = rounded_x('connector', -6, 0, 29, 10, 4.9)
    cut(socket, rounded_x('port', -7, -1, 10, 4.5, 1.5))
    socket.data.transform(Matrix.Translation((0, 0, -4.5)))
    save(socket, PACKAGE, 'connector.obj')


if __name__ == '__main__':
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build()
