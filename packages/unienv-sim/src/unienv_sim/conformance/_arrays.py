"""Convert backend arrays at the test assertion boundary, never in simulation."""

import numpy as np

from unienv_sim.viz.api import _numpy as host_array


def assert_allclose(a, b, **kwargs):
    np.testing.assert_allclose(host_array(a), host_array(b), **kwargs)


def assert_array_equal(a, b, **kwargs):
    np.testing.assert_array_equal(host_array(a), host_array(b), **kwargs)
