"""Exercise the visual partitions without fetching either robot."""
from io import BytesIO
from pathlib import Path
import runpy
import struct
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image


apply_finishes = runpy.run_path(str(Path(__file__).parents[1] / '_arm_finishes.py'))['apply_finishes']


def stl(*triangles):
    data = bytearray(80) + struct.pack('<I', len(triangles))
    for triangle in triangles:
        data += bytes(12) + np.asarray(triangle, '<f4').tobytes() + bytes(2)
    return bytes(data)


def test_xarm_keeps_original_collider_and_face_records():
    doc = ET.fromstring('''<mujoco><asset/><worldbody>
      <body><geom mesh="link1"/><body><geom mesh="link6"/></body></body>
    </worldbody></mujoco>''')
    collar = [(0, .040, 0), (.003, .040, 0), (0, .041, .002)]
    housing = [(.003, .040, 0), (0, .020, 0), (0, .041, .002)]  # crosses the seam
    out = {}
    apply_finishes(doc, {'assets/link1.stl': stl(housing, collar)}, out, r1=False)
    assert out == {'visual/link1_collar.stl': stl(collar), 'visual/link1_white.stl': stl(housing)}
    original, *regions = doc.findall('worldbody/body/geom')
    assert original.attrib == {'mesh': 'link1', 'group': '3', 'name': '__mj_geom_0'}
    assert doc.find('worldbody/body/body/geom').get('name') == '__mj_geom_1'
    for region in regions:
        assert region.get('group') == '2'
        assert region.get('mass') == region.get('conaffinity') == region.get('contype') == '0'


def test_r1_uv_patch_preserves_winding_and_float32_positions():
    doc = ET.fromstring('''<mujoco><asset><material name="cap"/><material name="band"/></asset>
      <worldbody><body><geom mesh="left_shoulder_roll_link" group="2"/>
      <geom mesh="left_shoulder_roll_link" group="3"/></body></worldbody></mujoco>''')
    cap = [(.013482987, 0, .003), (.012, .014, 0), (.012, 0, .021)]
    housing = [(0, 0, 0), (0, .010, .04), (0, .01, .028)]
    out = {}
    apply_finishes(doc, {'meshes/left_shoulder_roll_link.STL': stl(cap, housing)}, out, r1=True)
    assert out['visual/left_shoulder_roll_link_silver.stl'] == stl(housing)
    lines = out['visual/left_shoulder_roll_link_cap.obj'].decode().splitlines()
    points = np.array([row.split()[1:] for row in lines if row.startswith('v ')], '<f4')
    indices = [int(item.split('/')[0]) - 1 for item in lines[-1].split()[1:]]
    assert points[indices].tobytes() == np.array(cap, '<f4').tobytes()
    assert doc.find('worldbody/body/geom').attrib == {
        'mesh': 'left_shoulder_roll_link', 'group': '3', 'name': '__mj_geom_1'}
    for name in ('cap', 'band'):
        with Image.open(BytesIO(out[f'visual/{name}.png'])) as image:
            assert image.mode == 'RGB'
            assert image.getextrema()[0][0] < image.getextrema()[0][1] == 255
