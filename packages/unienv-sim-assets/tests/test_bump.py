from dataclasses import replace

import pytest

from unienv_sim import Asset, Pose
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Joint, Link
from unienv_sim.assets.ir import TriangleMesh
from unienv_sim_assets.bump import release_bump, required_bump
from unienv_sim_assets.ref import Version


@pytest.mark.parametrize(("change", "rung"), [("same", "none"), ("fk", "major"), ("split", "minor"),
                                             ("mass_4", "revision"), ("mass_6", "minor"), ("zero", "minor"),
                                             ("split_with_gap", "major"), ("mesh_approximation", "major")])
def test_required_bump_version_table(change, rung):
    link = Link("tip", Inertial(1., inertia=(.1, .1, .1, 0., 0., 0.)),
                collisions=(CollisionGeom("collider", Box((.2, .1, .1))),))
    if change == "split_with_gap":
        link = replace(link, collisions=(CollisionGeom("collider", Box((.06, .021, .021))),))
    elif change == "mesh_approximation":
        # Extruded U: its convex hull has over twice the mesh's volume.
        outline = ((0, 0), (.24, 0), (.24, .24), (.20, .24), (.20, .04), (.04, .04), (.04, .24), (0, .24))
        cap = ((0, 1, 4), (0, 4, 5), (0, 5, 6), (0, 6, 7), (1, 2, 3), (1, 3, 4))
        sides = tuple(face for i in range(8) for j in ((i + 1) % 8,) for face in ((i, j, j + 8), (i, j + 8, i + 8)))
        mesh = TriangleMesh(tuple((x, y, z) for z in (0., .24) for x, y in outline),
                            tuple((c, b, a) for a, b, c in cap) + tuple((a + 8, b + 8, c + 8) for a, b, c in cap) + sides)
        link = replace(link, collisions=(CollisionGeom("collider", mesh, mesh_approximation="convex_hull"),))
    edge = Joint("joint", "revolute", "base", link.name)
    original = AssetIR("asset", "base", (Link("base"), link), (edge,))
    if change == "fk":
        edge = replace(edge, origin=Pose((0., 0., .2)))
    elif change == "split":
        link = replace(link, collisions=tuple(CollisionGeom(name, Box((.1, .1, .1)), origin=Pose((x, 0., 0.)))
                                              for name, x in (("left", -.05), ("right", .05))))
    elif change == "split_with_gap":
        link = replace(link, collisions=tuple(CollisionGeom(name, Box((.029, .021, .021)), origin=Pose((x, 0., 0.)))
                                              for name, x in (("left", -.0155), ("right", .0155))))
    elif change == "mesh_approximation":
        link = replace(link, collisions=(replace(link.collisions[0], mesh_approximation="mesh"),))
    elif change.startswith("mass_"):
        link = replace(link, inertial=replace(link.inertial, mass=1.04 if change == "mass_4" else 1.06))
    elif change == "zero":
        edge = replace(edge, damping=1e-10)
    new = replace(original, links=(original.links[0], link), joints=(edge,))
    report = required_bump(Asset(original), Asset(new))
    assert report.required == rung
    if rung != "none":
        assert any(row.source_key == "*" and row.required == rung for row in report.findings)
    if change == "split_with_gap":
        assert any("Hausdorff" in row.detail and "union unverified" in row.detail for row in report.findings)
    elif change == "mesh_approximation":
        assert any("relative volume change 0.555556" in row.detail for row in report.findings)


@pytest.mark.parametrize("finding,pre1", [("major", "minor"), ("minor", "revision"),
                                          ("revision", "revision"), ("none", "none")])
def test_release_bump_before_validation(finding, pre1):
    assert release_bump(finding, Version.parse("0.3.4")) == pre1
    assert release_bump(finding, Version.parse("1.3.4")) == finding


def _canonical_pair(tmp_path, monkeypatch, change):
    from types import SimpleNamespace

    from unienv_sim.assets.composition import Composition, PartInterface
    from unienv_sim.plugins.capabilities import RenderCapabilities
    from unienv_sim.assets.ir import Frame, VisualGeom
    from unienv_sim.scene.alternatives import Alternative, Alternatives
    from unienv_sim_assets import bump

    # Two variants plus the default render consumer exercise report replay.
    monkeypatch.setattr(bump, "_PHYSICS_BACKENDS", {"mujoco": "unienv-sim-mujoco"})
    render = SimpleNamespace(asset_targets=(), native_asset_features=frozenset(),
                             capabilities=RenderCapabilities(renderers=("gl", "filament")))

    def fixture(mass):
        width = .3 if change == "visual" and mass == 2. else .2
        visual = VisualGeom("visual", Box((width, .1, .1)))
        link = Link("base", Inertial(mass, inertia=(.1, .1, .1, 0., 0., 0.)), visuals=(visual,))
        asset = Asset(AssetIR("example", "base", (link,), ()))
        if change == "composition":
            asset._interface = PartInterface("base", {"mount": Frame("mount", "base")})
            asset = Asset.compose(Composition("part", {"part": asset}, ()), name="assembly")
        else:
            # Distinct native bytes should still give a revision finding per renderer.
            path = tmp_path / f"{mass}.xml"
            path.write_text(f'<mujoco><worldbody><body><geom size=".1" mass="{mass}"/></body></worldbody></mujoco>')
            asset._supplied = True
            asset._canonical_path = path
            asset._sources = {"*": Alternatives(Alternative(1, path)) if change == "ranked" else path}
            if change == "mapped":
                asset._body_map = {"*": {"base": "base"}}
        asset._backends = {"mujoco": SimpleNamespace(physics=object(), render=render)}
        return asset

    return fixture(1.), fixture(2.)


def test_inertial_only_comparison_preserves_render_findings_without_exports(tmp_path, monkeypatch):
    from unienv_sim_assets import bump

    pair = _canonical_pair(tmp_path, monkeypatch, "mass")
    with monkeypatch.context() as slow:
        slow.setattr(bump, "_same_except_inertials", lambda *args: False)
        expected = required_bump(*pair)
    monkeypatch.setattr(bump, "_effective", lambda *args: pytest.fail("prepared a canonical consumer"))
    changes = bump._changes
    calls = []

    def count(*args, physics):
        calls.append(physics)
        return changes(*args, physics=physics)

    monkeypatch.setattr(bump, "_changes", count)
    actual = required_bump(*pair)
    assert actual == expected
    assert actual.required == "minor"
    assert calls == [True, False]
    assert [row.consumer for row in actual.findings if row.consumer] == [
        "mujoco:render", "mujoco.filament", "mujoco.gl"]


@pytest.mark.parametrize("change", ["visual", "ranked", "composition", "mapped"])
def test_noncanonical_or_changed_views_still_compare_render_consumers(tmp_path, monkeypatch, change):
    from unienv_sim_assets import bump

    pair = _canonical_pair(tmp_path, monkeypatch, change)
    roles = []

    def effective(asset, handle, canonical):
        roles.append(handle.role)
        return canonical

    monkeypatch.setattr(bump, "_effective", effective)
    required_bump(*pair)
    assert roles.count("render") == 6


def test_matching_inline_meshes_skip_expansion_not_inertial_changes(monkeypatch):
    from unienv_sim.assets.ir import VisualGeom
    from unienv_sim_assets import bump

    def fixture(mass):
        mesh = TriangleMesh(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.)), ((0, 1, 2),),
                            texcoords=(((0., 0.), (1., 0.), (0., 1.)),))
        link = Link("base", Inertial(mass, inertia=(.1, .1, .1, 0., 0., 0.)),
                    collisions=(CollisionGeom("shape", mesh),), visuals=(VisualGeom("paint", mesh),))
        return Asset(AssetIR("example", "base", (link,), ()))

    pair = fixture(1.), fixture(2.)
    with monkeypatch.context() as slow:
        slow.setattr(bump, "_hash_views", lambda a, b: ((a, b), 0))
        expected = required_bump(*pair)
    original = AssetIR.content_hash

    def checked(ir):
        link = ir.links[0]
        assert not any(g.geometry.vertices for g in (*link.visuals, *link.collisions))
        return original(ir)

    monkeypatch.setattr(AssetIR, "content_hash", checked)
    monkeypatch.setattr(bump, "_shapes", lambda *a, **kw: pytest.fail("measured identical triangles"))
    report = required_bump(*pair)
    assert report.identical_meshes_skipped == 2
    assert report.required == expected.required == "minor"
    assert report.findings == expected.findings
    assert pair[0].ir.links[0].visuals[0].geometry.vertices


def test_inline_payload_skip_requires_identical_typed_streams():
    from unienv_sim.assets.ir import VisualGeom
    from unienv_sim_assets import bump

    def fixture(z=0., u=0., origin=None):
        mesh = TriangleMesh(((0., 0., z), (1., 0., 0.), (0., 1., 0.)), ((0, 1, 2),),
                            texcoords=(((u, 0.), (1., 0.), (0., 1.)),))
        link = Link("base", visuals=(VisualGeom("paint", mesh, origin=origin or Pose()),))
        return Asset(AssetIR("example", "base", (link,), ()))

    for asset, rung in ((fixture(z=-0.), "none"), (fixture(z=0), "revision"), (fixture(u=.1), "revision"),
                        (fixture(origin=Pose((0., 0., 1.))), "minor")):
        report = required_bump(fixture(), asset)
        assert report.identical_meshes_skipped == 0
        assert report.required == rung
    assert not bump._same_stream(((1, 2),), ((1,), (2,)))
    assert not bump._same_stream((float("nan"),), (float("nan"),))
