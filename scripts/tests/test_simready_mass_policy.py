from dataclasses import replace

import numpy as np
import pytest

pytest.importorskip("pxr.Usd")
trimesh = pytest.importorskip("trimesh")
pytest.importorskip("scipy")
from library.objects.simready import mass_policy as m


def package(kg=8.0, name="kitchenware_kettle_a01", volume=0.001):
    body = m.Link(kg, volume, moments=(1.0, 1.0, 1.0))
    return m.Package(
        name,
        (0.2, 0.2, 0.2),
        kg,
        (body,),
        ("steel",),
        "authored",
        source="NVIDIA USD",
        material="steel",
    )


@pytest.mark.parametrize("kg,flags", [(0.35, set()), (2.5, set()), (0.349, {"W-"}), (2.501, {"W+"})])
def test_strict_weights_and_anchored_prefix(kg, flags):
    assert m.check(package(kg)) == flags
    assert m.prior_for("kitchenware_kettlebell_a01") is None


def test_electric_kettle_includes_power_base():
    p = package(9.594, "appliance_kettle_electric_a01")
    assert m.check(p) == {"W+"}
    assert m.correct(replace(p, material="plastic")).kg == 0.9
    assert m.correct(replace(p, dimensions=(0.3, 0.3, 0.3))).kg == 1.8
    assert m.correct(package(1.2, p.name)) is None


def test_densities_scale_and_volume():
    p = package(10000, "other_a01", 1.0)
    assert not m.check(p)
    assert m.check(replace(p, bindings=("glass",))) == {"D+"}
    assert not m.check(replace(package(3000, "other_a01", 1.0), bindings=("glass",)))
    assert not m.check(package(30, "other_a01", 1.0))
    assert not m.check(replace(p, dimensions=(1, 1, 5)))
    huge = replace(p, dimensions=(1, 1, 5.1), basis="Estimate for X: 40% of the bounding volume")
    assert m.check(huge) == {"S", "V"}
    assert m.check(replace(huge, kind="fixture")) == {"V"}
    assert m.correct(huge) is None
    with pytest.raises(ValueError, match="S"):
        m.gate(huge)
    with pytest.warns(UserWarning, match="D-"):
        m.gate(package(29, "other_a01", 1.0))


def test_board_and_name_policy():
    p = replace(package(18, "box_corrugated_white_a01", 0.1), dimensions=(1, 1, 1))
    assert not m.check(p)  # upper bound is 3 kg/m², not 3 kg
    assert m.correct(replace(p, kg=19)).kg == pytest.approx(0.63 * 6)
    assert m.areal_mass("crate_a01", 1, "paper")[0] == 0.63
    assert m.areal_mass("box_corrugated_folded_a01", 1, "tape")[0] == 0.63 * 1.35
    assert m.areal_mass("objects/simready/cookware_pan_a01", 1, "plastic")[0] == 0.42 * 10


def test_only_eligible_packages_and_no_solid_fill():
    p = package()
    with pytest.raises(ValueError, match=r"W\+"):
        m.gate(p)
    assert m.correct(package(1)) is None
    assert m.correct(replace(p, dimensions=(1, 1, 6))) is None
    assert m.correct(package(1, "unknown_a01", 1e-6)) is None
    assert m.correct(package(1, volume=1.0)) is None
    result = m.correct(p)
    assert result.kg == pytest.approx(0.42 * 0.24 * 10)
    assert result.links[0].moments == pytest.approx([result.kg / p.kg] * 3)
    assert "8.0 kg (NVIDIA USD)" in result.basis
    assert "[0.35, 2.5]" in result.basis
    assert m.correct(replace(p, dimensions=(1, 1, 1))).kg == 2.5
    with pytest.raises(ValueError, match="contents"):
        m.correct(replace(p, name=p.name + "_full"))


def test_modeled_shell_and_contents_are_counted_once():
    surface = trimesh.creation.annulus(r_min=0.09, r_max=0.1, height=0.2)
    p = replace(package(), shell=surface, density=1000, contents_kg=0.1)
    assert m.correct(p).kg == pytest.approx(surface.volume * 1000 + 0.1)
    surface.update_faces(np.arange(len(surface.faces) - 1))
    assert m.correct(p).kg == pytest.approx(0.42 * 0.24 * 10 + 0.1)


def test_bad_link_split_reintegrates_shell_and_honours_floor():
    hull = trimesh.creation.box(extents=(0.1, 0.1, 0.1))
    a = m.Link(0.5, 0.001, weight=1.0, hulls=hull, center=(0.0, 0.0, 0.0))
    b = replace(a, volume=1e-8, weight=0.00001, hulls=trimesh.creation.box(extents=(0.002,) * 3))
    p = replace(package(1), links=(a, b))
    assert m.check(p) == {"B+"}
    with pytest.raises(ValueError, match=r"B\+"):
        m.gate(p)
    result = m.correct(p)
    assert result.links[1].kg == 0.002
    assert "B+ exempt" in result.basis
    for kg in (0.002, float(np.float32(0.002))):
        assert "B+" not in m.check(replace(p, links=(a, replace(b, kg=kg))))
    for kg in (0.001999, 0.002001):
        assert "B+" in m.check(replace(p, links=(a, replace(b, kg=kg))))
    assert sum(x.kg for x in result.links) == pytest.approx(result.kg)
    assert all(min(x.moments) > 0 for x in result.links)
    assert "shell inertia" in result.basis


def test_film_only_surrounding_explicit_contents():
    p = replace(
        package(name="food_packaged_bread_loaf_a01"),
        material="plastic",
        container_part="wrapper",
        contents_kg=0.498,
    )
    assert m.correct(p).kg == pytest.approx(0.498 + 0.42 * 0.24 * 0.03)
    assert m.areal_mass("grocery_pepper_greeninbag_a01", 1, "plastic", container_part="bag")[0] == 0.42 * 0.03
    assert m.areal_mass("bag_a01", 1, "plastic")[0] == 0.42 * 2.7


def test_reviewed_bundle_uses_blank_count_not_stack_envelope():
    name = "box_cardboard_folded_brown_a06"
    p = package(92.0378, name, 0.5)
    estimate = 136 * 1.17333 * 0.63 + 0.11
    assert not m.check(p)
    assert m.correct(p) is None
    assert m.check(replace(p, kg=0.69 * estimate)) == {"W-"}
    assert m.check(replace(p, kg=1.31 * estimate)) == {"W+"}
    b = replace(p.links[0], hulls=trimesh.creation.box(), center=(0.0, 0.0, 0.0))
    result = m.correct(replace(p, kg=200.0, links=(b,)))
    assert result.kg == pytest.approx(estimate)
    assert result.links[0].moments == pytest.approx([estimate / 6] * 3)


def test_preserve_split_except_for_degenerate_equal_pairs():
    a = m.Link(0.6, 0.001, weight=1.0)
    b = m.Link(0.4, 0.0001, weight=0.25)
    masses, changed = m._split((a, b), 2.0)
    assert not changed and tuple(masses) == pytest.approx((1.2, 0.8))
    masses, changed = m._split((a, replace(b, kg=a.kg)), 2.0)
    assert changed and tuple(masses) == pytest.approx((1.6, 0.4))


def test_floor_preserves_total_and_scales_each_inertia():
    p = package()
    a = p.links[0]
    links = tuple(replace(a, kg=x, moments=(x, x, x), volume=1e-4) for x in (1.5, 1, 0.003, 0.004))
    result = m.correct(replace(p, kg=sum(b.kg for b in links), links=links))
    assert sum(b.kg for b in result.links) == pytest.approx(result.kg)
    assert [b.kg for b in result.links[1:]] == pytest.approx([result.kg / 2.507, 0.002, 0.002])
    for link in result.links:
        assert link.moments == pytest.approx((link.kg,) * 3)
    with pytest.raises(ValueError, match="2 g floor"):
        m._split(links, 0.007)


def test_reviewed_bad_split_without_prior():
    hull = trimesh.creation.box(extents=(0.02, 0.02, 0.027))
    a = m.Link(0.25, hull.volume, weight=0.06, hulls=hull, center=(0.0, 0.0, 0.0))
    p = replace(
        package(0.3, "utensils_scissors_a01"),
        links=(a, replace(a, kg=0.05, weight=0.05)),
    )
    solid = m.correct(p)
    assert solid.kg == pytest.approx(0.11) and "solid" in solid.basis
    assert [b.kg for b in solid.links] == pytest.approx([0.06, 0.05])
    assert m.correct(replace(p, name="utensils_scissors_b01")) is None
    assert m.correct(replace(p, name="safety_mobileshutoff_a01")) is None
    with pytest.raises(ValueError, match="scissors range"):
        m.correct(replace(p, links=(a, replace(a, weight=0.3))))
    with pytest.warns(UserWarning, match=r"D\+"):
        split = m.correct(replace(p, name="handtool_air_ratchet_c01"))
    assert split.kg == p.kg and "split only" in split.basis
    assert split.links[0].kg == pytest.approx(0.3 * 0.06 / 0.11)


@pytest.mark.parametrize("kg,flags", [(0.799, {"W-"}), (0.8, set()), (3.0, set()), (3.001, {"W+"})])
def test_pop_up_toaster_fixture_prior(kg, flags):
    p = replace(package(kg, "fixtures/simready/appliance_toaster_b01", volume=0.007), kind="fixture")
    assert m.check(p) == flags
    assert m.prior_for("appliance_toasteroven_a01") is None
    with pytest.raises(ValueError, match="W\\+"):
        m.gate(replace(p, kg=33.3438))


@pytest.mark.parametrize(
    "source,expected",
    [
        (None, 10),
        (-5, 10),
        (0, 10),
        (np.nan, 10),
        (np.inf, 10),
        (4.9999, 10),
        (5, 5),
        (12, 12),
        (20, 20),
        (20.0001, 10),
    ],
)
def test_source_or_estimate(source, expected):
    assert m.source_or_estimate(source, 10) == expected


@pytest.mark.parametrize("estimate", [0, -1, np.inf, np.nan])
def test_invalid_estimate(estimate):
    with pytest.raises(ValueError):
        m.source_or_estimate(1, estimate)


@pytest.mark.parametrize(
    "name",
    [
        "tape_safety_white_8m10cm_b04",
        "warehouse_conveyorbelt_a26",
        "modular_warehouse_h450cm_center_a01",
        "extrusion_tslot_aluminum_b06",
        "extrusion_tslot_aluminum_b08",
        "extrusion_tslot_aluminum_b09",
        "pipe_plastic_black_b06",
        "pipe_plastic_gray_b06",
        "pipe_plastic_gray_b08",
    ],
)
def test_long_parts_exempt_only_from_scale(name):
    p = replace(package(0.01, "objects/simready/" + name, 1), dimensions=(1, 1, 7))
    assert m.check(p) == {"D-"}


@pytest.mark.parametrize(
    "name",
    [
        "taper_a01",
        "warehouse_conveyorbeltcase_a01",
        "pipe_plastic_gray_b09",
        "extrusion_tslot_aluminum_b06_extra",
        "equipment_hosereel_wall_a01",
    ],
)
def test_unreviewed_long_objects_still_blocked(name):
    assert "S" in m.check(replace(package(name=name), dimensions=(1, 1, 7)))


def test_reviewed_parts_reintegrate_instead_of_scaling_authored_inertia():
    from scipy.spatial.transform import Rotation

    # Equal unit cubes but unequal mass. The old moments and COM are deliberately wrong.
    a = trimesh.creation.box().apply_translation((-1., 0., 0.))
    b = trimesh.creation.box().apply_translation((1., 0., 0.))
    old = m.Link(12., 2., moments=(10., 10., 10.), center=(3., 2., 1.),
                 pieces=(("hull_01", b), ("hull_00", a)))
    review = m.ReviewedMass((("left", 1, 1000.), ("right", 1, 3000.)), "Test")
    p = m.Package("example", (3., 1., 1.), old.kg, (old,), ("steel",), "authored")
    with pytest.warns(UserWarning, match="D-"):
        body, = m._reviewed_override(p, review, None).links
    assert body.kg == 4
    np.testing.assert_allclose(body.center, (.5, 0., 0.))
    axes = Rotation.from_quat(np.roll(body.axes, -1)).as_matrix()
    np.testing.assert_allclose(axes @ np.diag(body.moments) @ axes.T, np.diag([2/3, 11/3, 11/3]), atol=1e-6)
    with pytest.raises(ValueError, match="Collision pieces"):
        m._reviewed_override(p, replace(review, parts=review.parts[:1]), None)


@pytest.mark.parametrize("name,review", m.REVIEWED_MASSES.items())
def test_reviewed_targets_and_bindings(name, review):
    import tomllib
    from pathlib import Path
    from pxr import Sdf, Usd

    root = Path(m.__file__).parent / name
    physics = tomllib.loads((root / "package.toml").read_text())["attribution"]["physics"]
    assert physics["mass_kg"] == review.kg
    assert review.reason in physics["mass_basis"]
    layer = Sdf.Layer.OpenAsAnonymous(str(root / "asset.usda"))
    collision = Usd.Stage.Open(str(root / "collision.usda"))
    # The review allocates mass across the original hulls. A later refit
    # keeps that mass but records its own decomposition in the recipe.
    generated = physics.get("generated", {})
    refit_tools = ("UniEnv collider_fit", "UniEnv base support review")
    expected = (generated["pieces"] if generated.get("tool") in refit_tools
                else sum(n for _, n, _ in review.parts))
    assert len(collision.GetDefaultPrim().GetChildren()) == expected
    masses = []
    layer.Traverse("/", lambda path: masses.append(path) if path.name == "physics:mass" else None)
    path, = masses
    assert layer.GetAttributeAtPath(path).default == pytest.approx(review.kg)
    if review.binding_density is not None:
        group = layer.GetPrimAtPath(path.GetPrimPath()).nameChildren["CollisionPieces"]
        for hull in group.nameChildren:
            material, = hull.relationships["material:binding:physics"].targetPathList.GetAppliedItems()
            assert layer.GetPrimAtPath(material).attributes["physics:density"].default == 7850


def test_sealed_retail_and_published_gross_weight():
    with pytest.raises(ValueError, match="contents"):
        m.correct(package(name="cleaning_abrasivepowder_a01"))
    assert m.source_or_estimate(1, 2, measured=0.25) == 0.25
    with pytest.raises(ValueError, match="published weight"):
        m.source_or_estimate(1, 2, measured=0)
