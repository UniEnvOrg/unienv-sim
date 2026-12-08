from dataclasses import replace

import pytest

from unienv_sim import Asset, Pose
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Joint, Link
from unienv_sim_assets.bump import required_bump


@pytest.mark.parametrize(("change", "rung"), [("same", "none"), ("fk", "major"), ("split", "minor"),
                                             ("mass_4", "revision"), ("mass_6", "minor"), ("zero", "minor")])
def test_required_bump_version_table(change, rung):
    link = Link("tip", Inertial(1., inertia=(.1, .1, .1, 0., 0., 0.)),
                collisions=(CollisionGeom("collider", Box((.2, .1, .1))),))
    edge = Joint("joint", "revolute", "base", link.name)
    original = AssetIR("asset", "base", (Link("base"), link), (edge,))
    if change == "fk":
        edge = replace(edge, origin=Pose((0., 0., .2)))
    elif change == "split":
        link = replace(link, collisions=tuple(CollisionGeom(name, Box((.1, .1, .1)), origin=Pose((x, 0., 0.)))
                                              for name, x in (("left", -.05), ("right", .05))))
    elif change.startswith("mass_"):
        link = replace(link, inertial=replace(link.inertial, mass=1.04 if change == "mass_4" else 1.06))
    elif change == "zero":
        edge = replace(edge, damping=1e-10)
    new = replace(original, links=(original.links[0], link), joints=(edge,))
    report = required_bump(Asset(original), Asset(new))
    assert report.required == rung
    if rung != "none":
        assert any(row.source_key == "*" and row.required == rung for row in report.findings)
