"""Small, project-authored conformance assets. No third-party meshes or fixture stubs."""

from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from unienv_sim import Asset, ObjectSpec, Pose, RobotSpec, SceneSpec


@lru_cache
def asset(name):
    source = Asset.load(Path(__file__).with_name("fixtures") / name)
    if name not in {"arm.xml", "ball.xml", "drift-floor.xml", "finger.xml", "floor.xml", "free_base.xml", "loop.xml", "sensor-wall.xml"}:
        return source
    # These fixtures exercise portable joint, contact and state contracts, not
    # a MuJoCo-specific contact solver profile. The MJCF reader deliberately
    # preserves even implicit native defaults; keep the canonical scalar
    # friction but do not put those backend-only opinions into the fixture.
    links = tuple(replace(link, collisions=tuple(replace(geom, contact=replace(geom.contact, backends={}))
                                                for geom in link.collisions)) for link in source.ir.links)
    if name == "floor.xml":
        from unienv_sim.assets import Box

        # The component probe needs the support face at z=0, not an infinite
        # plane. Model that same surface without a backend geometry conversion.
        link, = links
        geom, = link.collisions
        links = (replace(link, collisions=(replace(geom, geometry=Box((*geom.geometry.size, .1)),
                                                    origin=Pose((0., 0., -.05))),)),)
    return Asset(replace(source.ir, links=links))


def arm_scene():
    return SceneSpec(.02, robots=[RobotSpec("arm", asset("arm.xml"), base_pose=Pose((0, 0, .5)))])


def _box_drop(floor):
    return SceneSpec(.02, objects=[ObjectSpec("floor", asset(floor), fixed=True),
                                   ObjectSpec("box", asset("box.urdf"), pose=Pose((0, 0, .13)))])


def contact_scene():
    return _box_drop("floor.xml")


def drift_box_drop_scene():
    # Drift geometry is part of the baseline contract: version the scene and remeasure if it changes.
    return _box_drop("drift-floor.xml")


def grey_card(path):
    path.write_text('''<robot name="grey"><link name="card">
      <visual><geometry><box size="0.45 0.45 0.02"/></geometry>
        <material name="grey"><color rgba="0.5 0.5 0.5 1"/></material></visual>
      <collision><geometry><box size="0.45 0.45 0.02"/></geometry></collision>
    </link></robot>''')
    return ObjectSpec("card", str(path), fixed=True)


def initialize(world, *, seed=None):
    world.reload(seed=seed)
    world.reload_stage2()
    world.after_reload()
    return world


def host(value):
    """Materialize observations on the host for NumPy assertions and reports."""
    import numpy as np
    from unienv_interface.backends import get_backend_from_tensor

    if hasattr(value, "__dlpack__") and not isinstance(value, np.ndarray):
        return get_backend_from_tensor(value).to_numpy(value)
    return np.asarray(value)


def assert_close(actual, desired, *args, **kwargs):
    import numpy as np

    np.testing.assert_allclose(host(actual), host(desired), *args, **kwargs)


def assert_equal(actual, desired, *args, **kwargs):
    import numpy as np

    np.testing.assert_array_equal(host(actual), host(desired), *args, **kwargs)
