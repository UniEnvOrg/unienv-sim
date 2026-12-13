from dataclasses import replace
from math import pi, sqrt

import pytest
from unienv_sim import Pose
from unienv_sim.assets.ir import (
    AssetIR,
    Inertial,
    Joint,
    JointLimits,
    Link,
    SourceLocation,
)

from library.objects.simready import joint_policy as p


def fixture(name="handle", kind="revolute", mass=2.0, **kwargs):
    body = Inertial(mass, inertia=(1e-6, 2e-6, 3e-6, 0, 0, 0))
    links = (Link("base"), Link("part", body))
    j = Joint(
        name,
        kind,
        "base",
        "part",
        source=SourceLocation(element_path="/Joint"),
        **kwargs,
    )
    return AssetIR("test", "base", links, (j,))


def test_subtree_axis_projection_and_offset():
    # Hinge passes through x=1 along Z. COM offsets -1 and +2 along X.
    # A quarter turn about Y puts the tip's local X inertia along Z.
    ir = fixture(pivot=(1.0, 0.0, 0.0), axis=(0.0, 0.0, 3.0))
    tip = Link("tip", Inertial(3.0, inertia=(1.0, 2.0, 3.0, 0.0, 0.0, 0.0)))
    q = sqrt(0.5)
    weld = Joint(
        "weld", "fixed", "part", "tip", Pose((3.0, 0.0, 7.0), (q, 0.0, q, 0.0))
    )
    ir = replace(ir, links=ir.links + (tip,), joints=ir.joints + (weld,))
    plan = p.compute(ir, "kettle")
    assert set(plan) == {"handle"}
    d = plan["handle"]
    assert d.mass == 5.0
    assert d.inertia == pytest.approx(3e-6 + 2 + 1 + 3 * 4)
    assert d.lever == pytest.approx(0.8)
    assert d.gravity_effort == pytest.approx(4 * 9.81)
    assert d.damping == pytest.approx(1.4 * sqrt(d.inertia * d.gravity_effort))
    assert d.friction == pytest.approx(0.2 * d.gravity_effort)
    assert d.stiffness == 0


@pytest.mark.parametrize(
    "package,name,kind",
    [
        ("decor_wallclock", "hoursArrow", "held"),
        ("decor_clock", "hourhand", "held"),
        ("scale", "arrow", "return"),
        ("kettle", "knob", "held"),
        ("scale", "dial", "held"),
        ("gastank", "leftswith", "return"),
        ("gastank", "rigthswith", "return"),
        ("kettle", "handle", "free"),
        ("tool", "blade", "free"),
        ("pump", "lever", "free"),
        ("kettle", "switch", "return"),
        ("soap", "push", "return"),
    ],
)
def test_classification_uses_child_or_joint(package, name, kind):
    joint = fixture(name).joints[0]
    assert p.classify(package, joint) == kind
    assert p.classify(package, replace(joint, name="joint", child=name)) == kind
    assert p.classify(package, joint, retained=True) == "return"


def test_floor_and_continuous_return():
    ir = fixture("switch", "continuous", mass=1e-6, default_position=-0.2)
    d = p.compute(ir, "kettle")["switch"]
    assert d.lever == 0.005
    assert d.inertia == pytest.approx(3e-6)
    assert (d.damping, d.friction) == (1e-5, 1e-4)
    assert d.stiffness == pytest.approx(d.gravity_effort / 0.02)
    assert d.springref == -0.2
    assert d.hold_ok(0.05, 0.05) and not d.hold_ok(0.051, 0)
    assert d.drive_ok(ir.joints[0], 0, 0.05, 1, 1)
    assert not d.drive_ok(ir.joints[0], 0, 0.051, 0, 0)


def test_slide_and_source_spring():
    ir = fixture("button", "prismatic", default_position=0.003)
    d = p.compute(ir, "control")["button"]
    assert d.gravity_effort == pytest.approx(2 * 9.81)
    assert d.damping == pytest.approx(1.4 * 2 * 2 * pi * 5)
    assert d.friction == pytest.approx(0.05 * d.gravity_effort)
    assert d.stiffness == pytest.approx(d.gravity_effort / 0.001)
    assert d.springref == 0.003
    assert d.hold_ok(0.002, 0.002) and not d.hold_ok(0.002001, 0)
    ir = fixture("original", "prismatic", mass=1e-6, stiffness=8.0, springref=0.009)
    d = p.compute(ir, "control", ["original"])["original"]
    assert d.kind == "return" and d.retained
    assert (d.damping, d.friction, d.stiffness, d.springref) == (
        0.001,
        0.001,
        8.0,
        0.009,
    )
    with pytest.raises(ValueError, match="Unknown retained"):
        p.compute(ir, "control", ["absent"])


@pytest.mark.parametrize("linear", [True, False])
def test_drive_longer_range_and_thresholds(linear):
    ir = fixture(
        "knob", "prismatic" if linear else "revolute", limits=JointLimits(-0.01, 0.005)
    )
    j = ir.joints[0]
    d = p.compute(ir, "test")["knob"]
    assert d.friction == pytest.approx(1.5 * d.gravity_effort)
    assert d.stiffness == 0.0
    effort, travel = d.trial(j)
    assert effort == pytest.approx(-3 * d.gravity_effort)
    assert travel == pytest.approx(0.003)
    assert d.trial(replace(j, limits=None)) == (
        3 * d.gravity_effort,
        0.005 if linear else 0.1,
    )
    assert d.drive_ok(j, travel, 5.0, 0.0, d.parameters.stop_drift)
    assert not d.drive_ok(j, travel, 0.0, d.parameters.stop_speed, 0.0)
    assert not d.drive_ok(j, travel - 0.00001, 0.0, 0.0, 0.0)
    assert not d.drive_ok(j, travel, 0.0, 0.0, d.parameters.stop_drift + 0.00001)
    assert d.hold_ok(2.0, 0.0) and not d.hold_ok(0.0, 0.06)


@pytest.mark.parametrize("kind", ["continuous", "prismatic"])
def test_only_held_joints_request_dry_friction_hold(kind):
    Sdf = pytest.importorskip("pxr.Sdf")
    layer = Sdf.Layer.CreateAnonymous(".usda")
    prim = Sdf.CreatePrimInLayer(layer, "/Joint")
    prim.customData = {"unienvSimPassiveDamping": True}
    for name in ["handle", "knob", "knob", "handle", "switch"]:
        ir = fixture(name, kind)
        p.author(layer, ir, p.compute(ir, "test"))
        expected = {"unienvSimPassiveDamping": True}
        if name == "knob":
            expected["unienvSimFrictionHold"] = True
        assert dict(prim.customData) == expected


@pytest.mark.parametrize("retained", [True, False])
def test_usd_drive_units_and_preserved_spring(retained):
    Sdf = pytest.importorskip("pxr.Sdf")
    ir = fixture("trigger", stiffness=1.0 if retained else 0.0, default_position=0.2)
    plan = p.compute(ir, "tool", ["trigger"] if retained else [])
    layer = Sdf.Layer.CreateAnonymous(".usda")
    prim = Sdf.CreatePrimInLayer(layer, "/Joint")
    with pytest.raises(ValueError, match="Expected"):
        p.author(layer, ir, plan)
    tag = "unienvSimPassiveSpring" if retained else "unienvSimPassiveDamping"
    prim.customData = {tag: True}
    p.author(layer, ir, plan)
    attrs = prim.attributes
    d = plan["trigger"]
    assert attrs["drive:angular:physics:damping"].default == pytest.approx(
        d.damping * pi / 180
    )
    for key in ("static", "dynamic"):
        assert attrs[
            f"physxJointAxis:angular:{key}FrictionEffort"
        ].default == pytest.approx(d.friction)
    assert prim.customData[tag]
    if retained:
        assert "mjc:stiffness" not in attrs and "mjc:springref" not in attrs
    else:
        assert attrs["mjc:stiffness"].default == pytest.approx(d.stiffness)
        assert attrs["mjc:springref"].default == pytest.approx(0.2)


@pytest.mark.parametrize(
    "package,name",
    [
        ("fixtures/simready/appliance_toaster_b01", "joint_lift_01_joint_00"),
        ("fixtures/molmospaces/toaster_1", "Toaster_1_joint"),
        ("fixtures/molmospaces/toaster_2", "Toaster_2_joint"),
    ],
)
def test_toaster_lift_uses_return_rule_only_on_reviewed_fixture(package, name):
    ir = fixture(name, "prismatic", mass=0.062, default_position=-0.002)
    d = p.compute(ir, package)[name]
    assert d.kind == "return" and not d.retained
    assert d.stiffness == pytest.approx(0.062 * 9.81 / p.LINEAR.sag)
    assert d.springref == -0.002
    assert p.compute(ir, package + "_other")[name].kind == "free"
    assert p.classify(package, replace(ir.joints[0], name="other_lift")) == "free"


def test_adjustable_wrench_retains_only_the_knurl_damping():
    package = "objects/simready/handtool_wrench_adjustable_a01"
    name = "joint_knurl_01_joint_00"
    ir = fixture(name, "continuous", mass=0.015746, damping=0.00025)
    d = p.compute(ir, package)[name]
    assert d.kind == "held" and d.stiffness == 0
    assert d.damping == ir.joints[0].damping
    assert d.friction == pytest.approx(1.5 * d.gravity_effort)
    assert d.trial(ir.joints[0]) == pytest.approx((3 * d.gravity_effort, 0.1))
    other = p.compute(ir, package + "_other")[name]
    assert other.kind == "free" and other.damping != d.damping
    jaw = "joint_jaw_01_joint_00"
    slide = fixture(jaw, "prismatic", mass=0.037143, damping=0.15)
    assert p.compute(slide, package)[jaw] == p.compute(slide, "other")[jaw]


def test_cube_holds_all_26_cubies_but_keeps_formula_damping():
    package = "objects/simready/toys_rubikscube_a01"
    for i in range(1, 27):
        name = f"joint_cube_{i:02}_joint_00"
        ir = fixture(name, "continuous", mass=0.0074, damping=0.00025)
        held = p.compute(ir, package)[name]
        free = p.compute(ir, package + "_other")[name]
        assert held.kind == "held" and free.kind == "free"
        assert held.damping == free.damping != ir.joints[0].damping
        assert held.friction == pytest.approx(1.5 * held.gravity_effort)
        assert held.stiffness == 0
    assert p.classify(package, fixture("joint_cube_27_joint_00").joints[0]) == "free"


def clock_pair():
    sdf = pytest.importorskip("pxr.Sdf")
    layer = sdf.Layer.CreateAnonymous()
    package = "objects/simready/decor_wallclock_vintage_a01"
    first, second, _ = p.CONTACT_EXCLUSIONS[package][0]
    links = []
    for name in (first, second):
        path = f"/Root/{name}"
        sdf.CreatePrimInLayer(layer, path)
        links.append(Link(name, source=SourceLocation(element_path=path)))
    base = Link("base")
    joints = tuple(
        Joint(name, "continuous", base.name, name) for name in (first, second)
    )
    return layer, AssetIR("clock", base.name, (*links, base), joints), package


def test_add_missing_hand_exclusion():
    layer, ir, package = clock_pair()
    assert p.author_contact_exclusions(layer, ir, package)
    first, second, _ = ir.links
    prim = layer.GetPrimAtPath(first.source.element_path)
    assert "PhysicsFilteredPairsAPI" in prim.GetInfo("apiSchemas").GetAppliedItems()
    rel = prim.relationships["physics:filteredPairs"]
    assert list(map(str, rel.targetPathList.GetAppliedItems())) == [
        second.source.element_path
    ]
    before = layer.ExportToString()
    assert not p.author_contact_exclusions(layer, ir, package)
    assert layer.ExportToString() == before


def test_existing_reverse_exclusion_leaves_override_unchanged():
    layer, ir, package = clock_pair()
    first, second, _ = ir.links
    filt = replace(ir.collision_filter, exclude_pairs=((second.name, first.name),))
    before = layer.ExportToString()
    assert not p.author_contact_exclusions(
        layer, replace(ir, collision_filter=filt), package
    )
    assert layer.ExportToString() == before


def test_contact_exclusion_rejects_unknown_link():
    layer, ir, package = clock_pair()
    with pytest.raises(ValueError, match="Unknown contact exclusion link"):
        p.author_contact_exclusions(layer, replace(ir, links=ir.links[:1]), package)
