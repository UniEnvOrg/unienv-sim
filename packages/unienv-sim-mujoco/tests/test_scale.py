"""Shared native scaler, including MJCF details not represented in exported IR."""

import numpy as np
import pytest

from unienv_sim import Asset, Fixed, ObjectSlot, ObjectSpec, Pose, SceneSpec, Uniform, make_world
from unienv_sim.assets import (ActuatorOverride, AssetIR, AssetOverrides, Box, CollisionGeom, Frame, Inertial,
                               JointOverride, Link, LinkOverride, VisualGeom)
from unienv_sim.conformance.scenes import initialize
from unienv_sim.conformance.helpers import mechanism


def test_native_spec_scale_preserves_density_of_authored_and_inferred_inertia():
    mj = pytest.importorskip("mujoco")
    from unienv_sim_mujoco.scaling import scale_spec

    xml = '''<mujoco>
    <asset><mesh name="tet" scale="1 2 3" refpos=".1 .2 .3" vertex="0 0 0  1 0 0  0 1 0  0 0 1"/></asset>
    <worldbody>
      <frame name="f" pos=".4 .5 .6">
       <body name="parent" pos=".2 0 0">
        <joint name="slide" type="slide" axis="1 0 0" pos=".1 0 0" ref=".07" range="-.2 .3"/>
        <geom name="box" type="box" size=".1 .2 .3" density="500" margin=".003" gap=".001"/>
        <site name="marker" type="capsule" size=".02" fromto="0 0 0 0 0 .4"/>
        <body name="child" pos=".3 0 0">
          <joint name="hinge" pos="0 .2 0" range="-30 30"/>
          <inertial pos=".03 0 0" mass="2" fullinertia=".12 .13 .14 .002 .004 0"/>
          <geom name="tet" type="mesh" mesh="tet"/>
        </body>
      </body>
     </frame>
    </worldbody>
    <contact><pair geom1="box" geom2="tet" margin=".004" gap=".001"/></contact>
    <tendon><fixed name="fixed"><joint joint="slide" coef="2"/><joint joint="hinge" coef="3"/></fixed></tendon>
    <equality><joint joint1="slide" joint2="hinge" polycoef=".1 .2 .3 0 0"/></equality>
    <actuator><position name="drive" joint="slide" kp="10" ctrlrange="-.2 .3"/></actuator>
    </mujoco>'''
    spec = mj.MjSpec.from_string(xml)
    base = spec.compile()
    scale_spec(spec, 2., "example")
    scaled = spec.compile()
    for field in ("body_pos", "body_ipos", "jnt_pos", "geom_pos", "geom_size", "site_pos", "site_size",
                  "geom_margin", "geom_gap", "pair_margin", "pair_gap", "mesh_vert", "actuator_ctrlrange"):
        np.testing.assert_allclose(getattr(scaled, field), getattr(base, field) * 2., atol=1e-7, err_msg=field)
    for field in ("body_mass", "body_inertia", "tendon_length0"):
        factor = {"body_inertia": 32., "body_mass": 8., "tendon_length0": 1.}[field]
        np.testing.assert_allclose(getattr(scaled, field), getattr(base, field) * factor, atol=1e-7, err_msg=field)
    np.testing.assert_allclose(scaled.jnt_range[0], base.jnt_range[0] * 2)
    np.testing.assert_allclose(scaled.jnt_range[1], base.jnt_range[1])
    np.testing.assert_allclose(scaled.eq_data[0, :5], base.eq_data[0, :5] * 2.)
    assert [w.coef for w in spec.tendons[0].path] == pytest.approx([1., 3.])


@pytest.mark.parametrize("mass", [None, .1, Fixed(.1), Uniform(.1, .2)])
def test_programmatic_collision_inertia_and_object_mass_override(mass):
    pytest.importorskip("mujoco")
    dims = np.array([.2, .3, .4])
    link = Link("base", collisions=(CollisionGeom("solid", Box(tuple(dims))),))
    asset = Asset(AssetIR("block", "base", (link,)))
    scene = SceneSpec(.02, objects=[ObjectSpec("block", asset, mass=mass, scale=2.)])
    world = make_world(scene, physics="mujoco", num_envs=2, seed=51)
    try:
        initialize(world)
        handle = world.physics_assets["block"]
        assert handle.ir.links[0].inertial.mass == pytest.approx(24.)
        assert any(e.feature == "derived_inertia" and e.action == "approximated" for e in handle.input_loss.entries)
        assert any(item.rule_id == "asset.derived_inertia.approximated" for item in handle.provenance.selection.fallbacks)
        assert asset.ir.links[0].inertial is None  # Derivation does not mutate the authored asset.
        expected = world.sampled_scene().values["block"]["mass"] if mass is not None else np.full(2, 24. * 8.)
        body, = world.index["block"].native_body_ids
        for row, target in enumerate(expected):
            model = world.native_model(row)
            assert model.body_mass[body] == pytest.approx(target)
            per_axis = (np.sum((2. * dims)**2) - (2. * dims)**2) / 12.
            np.testing.assert_allclose(np.sort(model.body_inertia[body]), target * np.sort(per_axis))
    finally:
        world.close()


@pytest.mark.parametrize("override_on", ["asset", "object"])
def test_programmatic_complete_link_override_preserves_authored_inertial(override_on):
    pytest.importorskip("mujoco")
    link = Link("base", collisions=(CollisionGeom("solid", Box((.2, .3, .4)), Pose((.125, .25, -.125))),))
    patch = AssetOverrides(links={"base": LinkOverride(mass=.2, inertia=(.001, .002, .002, 0., 0., 0.))})
    asset = Asset(AssetIR("block", "base", (link,)), overrides=patch if override_on == "asset" else None)
    scene = SceneSpec(.02, objects=[ObjectSpec("block", asset, overrides=patch if override_on == "object" else None)])
    world = make_world(scene, physics="mujoco")
    try:
        initialize(world)
        handle = world.physics_assets["block"]
        assert not any(e.feature == "derived_inertia" for e in handle.input_loss.entries)
        body, = world.index["block"].native_body_ids
        model = world.native_model(0)
        assert model.body_mass[body] == pytest.approx(.2)
        np.testing.assert_array_equal(model.body_ipos[body], (0., 0., 0.))
        np.testing.assert_allclose(np.sort(model.body_inertia[body]), (.001, .002, .002))
    finally:
        world.close()


def _block():
    box = Box((.12, .15, .2))
    return Asset(AssetIR("block", "link", (Link("link", Inertial(2., inertia=(.3, .35, .4, 0, 0, 0)),
                       (VisualGeom("visual", box),), (CollisionGeom("collision", box),)),),
                       frames=(Frame("probe", "link", Pose((.1, .2, .3))),)))


@pytest.mark.parametrize("physics", ["mujoco", "mjwarp"])
@pytest.mark.parametrize("scale, message", [(Uniform(.8, 1.2), "per-environment distributions"),
                                           ((1., 2., 1.), "anisotropic"), (0., "positive finite"),
                                           ((1., 1.), "scalar or Vec3"), (float("inf"), "positive finite")])
def test_unrepresentable_object_scales_are_rejected_at_composition(physics, scale, message):
    block = ObjectSpec("variant", _block(), scale=scale)
    scene = SceneSpec(.02, slots=[ObjectSlot("target", [block])])
    with pytest.raises(ValueError, match=fr"{physics}.*target/variant.*{message}"):
        make_world(scene, physics=physics, num_envs=2).freeze_scene()


def test_fixed_scale_and_full_reload_keep_asset_and_placement_separate():
    pytest.importorskip("mujoco")
    block = ObjectSpec("block", _block(), scale=Fixed(2.), mass=3., pose=Pose((.02, .03, .8)))
    w = make_world(SceneSpec(.02, objects=[block]), physics="mujoco", num_envs=2)
    try:
        initialize(w)
        ir = w.asset_ir("block")
        np.testing.assert_allclose(ir.frames[0].origin.position, [.2, .4, .6])
        assert ir.links[0].inertial.mass == pytest.approx(16.)
        assert block.asset.ir.frames[0].origin.position == (.1, .2, .3)
        model = w.native_model(0)
        bid = w.index["block"].native_body_ids[0]
        assert model.body_mass[bid] == pytest.approx(3.)
        np.testing.assert_allclose(model.body_inertia[bid], np.array([.3, .35, .4]) * 6.)
        np.testing.assert_allclose(w.state()["block"]["root_pose"][:, :3], [[.02, .03, .8]] * 2, atol=1e-6)
        w.reset(mask=[False, True])
        block.scale = 3.
        with pytest.raises(RuntimeError, match="Scene is frozen"):
            w.scene.replace(block, owner="scale-test")
        initialize(w)
        np.testing.assert_allclose(w.asset_ir("block").frames[0].origin.position, [.2, .4, .6])
        w2 = initialize(make_world(SceneSpec(.02, objects=[block]), physics="mujoco", num_envs=2))
        try:
            np.testing.assert_allclose(w2.asset_ir("block").frames[0].origin.position, [.3, .6, .9])
        finally:
            w2.close()
    finally:
        w.close()


def test_scale_applies_to_sampled_asset_units_on_masked_reset():
    pytest.importorskip("mujoco")
    patch = AssetOverrides(
        links={"carriage": LinkOverride(mass=Uniform(1., 2.), com=Uniform((.01, 0., 0.), (.09, 0., 0.)),
                      inertia=Uniform((.03, .03, .03, 0., 0., 0.), (.09, .09, .09, 0., 0., 0.)))},
        joints={"slide": JointOverride(default_position=Uniform(.1, .3))},
        actuators={"slide": ActuatorOverride(ctrl_range=Uniform((-1., .8), (-.5, 1.2)))},
    )
    obj = ObjectSpec("block", mechanism(kind="position", kp=10., ctrl_range=(-1., 1.)),
                     scale=2., fixed=True, overrides=patch)
    world = make_world(SceneSpec(.02, objects=[obj]), physics="mujoco", num_envs=2, seed=42)
    try:
        initialize(world)

        def check():
            sample = world.sampled_scene().values["block"]["overrides"]
            bid = world.index["block"].native_body_ids[1]
            for row in range(2):
                model = world.native_model(row)
                link = sample["links"]["carriage"]
                assert model.body_mass[bid] == pytest.approx(link["mass"][row] * 8.)
                np.testing.assert_allclose(model.body_ipos[bid], link["com"][row] * 2.)
                np.testing.assert_allclose(model.body_inertia[bid], np.sort(link["inertia"][row, :3]) * 32.)
                np.testing.assert_allclose(model.actuator_ctrlrange[0], sample["actuators"]["slide"]["ctrl_range"][row] * 2.)
            q = world.state()["block"]["joint_pos"][:, 0]
            np.testing.assert_allclose(q, sample["joints"]["slide"]["default_position"] * 2.)
            return q.copy()

        before = check()
        world.reset(mask=[False, True])
        after = check()
        assert after[0] == before[0]
        assert after[1] != before[1]
    finally:
        world.close()
