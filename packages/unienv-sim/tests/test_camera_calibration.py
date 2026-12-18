"""Handwritten vendor files and local camera part, no Hub access."""
import json

import numpy as np
import pytest
from PIL import Image
from unienv_sim import CameraSpec, Distortion, Intrinsics, Pose
from unienv_sim.assets import AssetIR, Frame, Link
from unienv_sim.cameras import read_calibration


@pytest.mark.parametrize('filename,body,sensor', [
    ('opencv.yml', '''%YAML:1.0
---
image_width: 8
image_height: 6
camera_matrix: !!opencv-matrix
   rows: 3
   cols: 3
   dt: d
   data: [4., 0., 3.5, 0., 3., 2.5, 0., 0., 1.]
distortion_coefficients: !!opencv-matrix
   rows: 4
   cols: 1
   dt: d
   data: [0.05, -0.01, 0, 0]
''', None),
    ('opencv.json', '''{"image_size": [8, 6], "model": "fisheye",
        "camera_matrix": [[4,0,3.5],[0,3,2.5],[0,0,1]],
        "distortion_coefficients": [0.05, -0.01, 0, 0]}''', None),
    ('kalibr.yaml', '''cam1:
  camera_model: pinhole
  distortion_model: equidistant
  distortion_coeffs: [0.05, -0.01, 0, 0]
  intrinsics: [4, 3, 3.5, 2.5]
  resolution: [8, 6]
''', 'cam1'),
    ('ros.yaml', '''width: 8
height: 6
distortion_model: equidistant
K: [4, 0, 3.5, 0, 3, 2.5, 0, 0, 1]
D: [0.05, -0.01, 0, 0]
''', None),
])
def test_calibration_import(tmp_path, filename, body, sensor):
    if filename.endswith(('yml', 'yaml')):
        pytest.importorskip('yaml')
    path = tmp_path / filename
    path.write_text(body)
    calibration = read_calibration(path, sensor=sensor, source='nominal')
    assert calibration.source == 'nominal'
    assert calibration.camera('test') == CameraSpec('test', (8, 6), Intrinsics(4, 3, 3.5, 2.5),
                                                    distortion=Distortion('equidistant', (.05, -.01, 0., 0.)))


@pytest.mark.parametrize('model', ['brown_conrady', 'plumb_bob', 'radtan', 'rational_polynomial'])
def test_non_fisheye_import(tmp_path, model):
    path = tmp_path / 'unsupported.json'
    path.write_text(json.dumps({'distortion_model': model}))
    with pytest.raises(NotImplementedError, match='not implemented'):
        read_calibration(path)


def test_camera_part(tmp_path):
    ir = AssetIR('cam', 'housing', (Link('housing'),))
    (tmp_path / 'model.json').write_text(json.dumps(ir.to_dict()))
    optical = {'link': 'housing', 'pose': [0, .03, 0, 1, 0, 0, 0]}
    interface = {'role': 'camera', 'frames': {'optical': optical}}
    (tmp_path / 'manifest.json').write_text(json.dumps({'sources': {'*': 'model.json'}, 'interface': interface}))
    lens = {'model': 'equidistant', 'coefficients': [0., 0., 0., 0.], 'max_angle': 95., 'mask': 'mask.png'}
    mode = {'name': 'raw', 'resolution': [8, 6], 'fps': 30, 'fx_fy_cx_cy': [4, 3, 3.5, 2.5],
            'distortion': lens, 'source': 'synthetic'}
    stream = {'frame': 'optical', 'default_mode': 'raw', 'modes': [mode]}
    camera = {'optical_axes': 'right_down_forward', 'sensors': {'left': stream}}
    mask = np.eye(6, 8, dtype=bool)
    Image.fromarray(mask).save(tmp_path / 'mask.png')

    def load(**kwargs):
        (tmp_path / 'package.json').write_text(json.dumps({'metadata': {'camera': camera}}))
        return CameraSpec.from_sensor(tmp_path, 'left', entity='rig', **kwargs)

    spec = load()
    assert spec.name == 'rig_left' and spec.mount == ('rig', 'housing')
    assert spec.pose == Pose((0., .03, 0.)) and spec.intrinsics == Intrinsics(4, 3, 3.5, 2.5)
    assert spec.distortion == Distortion('equidistant', (0.,) * 4, 95., mask)
    prefixed = Frame('cam_optical', 'cam_housing', Pose((1., 0., 0.)))
    spec = load(mode='raw', name='eye', frame=prefixed, pose=Pose(), outputs={'range': None})
    assert spec.mount == ('rig', 'cam_housing') and spec.pose == Pose() and spec.name == 'eye'
    assert load(mount=None).mount is None
    with pytest.raises(ValueError, match='Unknown mode'):
        load(mode='bad')
    lens['coefficients'][0] = -1.
    with pytest.raises(ValueError, match='monotonic'):
        load()
    lens['mask'] = '../mask.png'
    with pytest.raises(ValueError, match='package-relative'):
        load()
