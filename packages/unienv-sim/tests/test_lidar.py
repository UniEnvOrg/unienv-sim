import numpy as np
import pytest
from unienv_sim.nodes import lidar_directions


def test_lidar_full_circle():
    scan = lidar_directions().reshape(16, 900, 3)
    np.testing.assert_allclose(np.linalg.norm(scan, axis=2), 1, atol=1e-15)
    np.testing.assert_allclose(scan[:, 0, 2], np.sin(np.deg2rad(np.linspace(-15, 15, 16))))
    assert not np.allclose(scan[:, -1], scan[:, 0])
    cardinal = lidar_directions([0, 360], [-3, 3], channels=1, resolution=90)
    np.testing.assert_allclose(cardinal, [[1, 0, 0], [0, 1, 0], [-1, 0, 0], [0, -1, 0]], atol=1e-15)


def test_lidar_partial_sector():
    scan = lidar_directions([0, 90], elevations=[30, -90, 0], resolution=90)
    a = np.sqrt(.75)
    np.testing.assert_allclose(scan, [[a, 0, .5], [0, a, .5], [0, 0, -1], [0, 0, -1],
                                      [1, 0, 0], [0, 1, 0]], atol=1e-15)
    assert lidar_directions([0, .3], resolution=.1, channels=1).shape == (4, 3)
    assert lidar_directions([0, .39], resolution=.1, channels=1).shape == (4, 3)


@pytest.mark.parametrize('options', [
    {'horizontal': (0, 0)}, {'horizontal': (0, 361)}, {'resolution': 0}, {'resolution': np.nan},
    {'channels': 0}, {'channels': 1.5}, {'channels': True}, {'vertical': (-95, 0)},
    {'elevations': []}, {'elevations': [91]}, {'elevations': [np.nan]}, {'elevations': [[1]]},
    {'elevations': [0], 'channels': 16}, {'elevations': [0], 'vertical': [-15, 15]},
])
def test_invalid_lidar_pattern(options):
    with pytest.raises(ValueError):
        lidar_directions(**options)
