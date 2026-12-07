"""Pin the distinct floor contracts for drift and component probes."""

import pytest

from unienv_sim.assets import Box, Plane
from unienv_sim.conformance.scenes import contact_scene, drift_box_drop_scene


def test_drift_uses_a_portable_plane_not_the_component_floor():
    pytest.importorskip("mujoco")  # the fixture files are read by the MJCF importer
    drift_floor = drift_box_drop_scene().objects[0]
    component_floor = contact_scene().objects[0]
    drift_geom, = drift_floor.asset.ir.links[0].collisions
    component_geom, = component_floor.asset.ir.links[0].collisions
    assert drift_floor.fixed and component_floor.fixed
    assert drift_geom.geometry == Plane((10., 10.))
    assert drift_geom.origin.position == (0., 0., 0.)
    assert drift_geom.contact.friction == 1.
    assert not drift_geom.contact.backends
    assert component_geom.geometry == Box((10., 10., .1))
    assert component_geom.origin.position == (0., 0., -.05)
