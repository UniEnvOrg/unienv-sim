"""Runtime override probes: native parameter effects, masked resampling and retention."""

import numpy as np
import pytest

from unienv_sim import Asset, ObjectSlot, ObjectSpec, PhysicsSpec, Pose, RobotSpec, SceneSpec, Uniform
from unienv_sim.assets import (Actuator, ActuatorOverride, AssetIR, AssetOverrides, Box, CollisionGeom,
                               GeomOverride, Inertial, Joint, JointLimits, JointOverride, Link, LinkOverride)
from unienv_sim.plugins import resolve_component

from .scenes import host, initialize


def mechanism(**actuator):
    box = Box((.1, .12, .13))
    return Asset(AssetIR("slide", "base", (Link("base"), Link("carriage",
        Inertial(1, inertia=(.006, .005, .004, 0, 0, 0)), collisions=(CollisionGeom("box", box),))),
        (Joint("slide", "prismatic", "base", "carriage", axis=(1, 0, 0), limits=JointLimits(-4., 4.)),),
        actuators=(Actuator("drive", "slide", **(actuator or {"kind": "effort"})),)))


def test_sampled_mass_changes_acceleration_and_only_selected_rows(create_world, sim_backend, physics):
    if "link.mass" not in physics.capabilities.per_env_overrides:
        pytest.skip("link.mass override not declared")
    # A constant force is diagnostic for mass; free-fall acceleration is not.
    source = mechanism().with_overrides(AssetOverrides(links={"carriage": LinkOverride(mass=Uniform(1., 4.))}))
    scene = SceneSpec(.02, physics=PhysicsSpec(gravity=(0., 0., 0.)), robots=[RobotSpec("slide", source)])
    world = create_world(scene, num_envs=3, seed=39)
    try:
        initialize(world)
        props = resolve_component(sim_backend, "BodyProperties")(world, "mass_probe")

        def drawn():
            return world.sampled_scene().values["slide"]["overrides"]["links"]["carriage"]["mass"]

        mass = drawn()
        assert np.ptp(mass) > .1
        np.testing.assert_allclose(host(props.get("slide", "mass"))[:, 1], mass, rtol=1e-5)
        force = 3.
        world.set_actuator_targets("slide", "effort", [[force]] * 3)
        for _ in range(8):
            world.step()
        np.testing.assert_allclose(host(world.state()["slide"]["joint_vel"])[:, 0],
                                   8 * world.world_timestep * force / mass, rtol=.015)
        mask = np.array([False, True, False])
        world.reset(mask=mask)
        new = drawn()
        assert new[1] != mass[1]
        np.testing.assert_array_equal(new[~mask], mass[~mask])
        np.testing.assert_allclose(host(props.get("slide", "mass"))[:, 1], new, rtol=1e-5)
    finally:
        world.close()


def test_sampled_drive_and_joint_dynamics(create_world, physics):
    fields = {"actuator.kp", "actuator.kd", "joint.damping", "joint.armature", "joint.friction"}
    if not fields <= physics.capabilities.per_env_overrides:
        pytest.skip("probe requires " + ", ".join(sorted(fields)))
    patch = AssetOverrides(joints={"slide": JointOverride(damping=Uniform(.1, .5), armature=Uniform(.1, .4),
                           friction=Uniform(.01, .05))}, actuators={"slide": ActuatorOverride(
                               kp=Uniform(3., 9.), kd=Uniform(.1, .5))})
    # Exercise introducing a gain on a drive authored with no nominal kp.
    scene = SceneSpec(.02, physics=PhysicsSpec(gravity=(0., 0., 0.)), robots=[
        RobotSpec("slide", mechanism(kind="position"), overrides=patch)])
    world = create_world(scene, num_envs=3, seed=4)
    try:
        initialize(world)
        draws = world.sampled_scene().values["slide"]["overrides"]
        joint, drive = draws["joints"]["slide"], draws["actuators"]["slide"]
        world.set_actuator_targets("slide", "position", [[1.]] * 3)
        world.step()
        vel = host(world.state()["slide"]["joint_vel"])[:, 0]
        # Friction and implicit integration can differ slightly; the first-step
        # response is dominated by kp applied to the mass plus armature.
        np.testing.assert_allclose(vel / world.world_timestep, drive["kp"] / (1 + joint["armature"]), rtol=.10)
        world.reset(mask=[True, False, False])
        world.write_state({"slide": {"joint_pos": [[0.]] * 3, "joint_vel": [[.4]] * 3}})
        world.set_actuator_targets("slide", "position", [[0.]] * 3)
        world.step()
        assert np.all(host(world.state()["slide"]["joint_vel"])[:, 0] < .4)
    finally:
        world.close()


def test_sampled_initial_coordinate_survives_until_its_phase(create_world, physics):
    if "joint.default_position" not in physics.capabilities.per_env_overrides:
        pytest.skip("joint.default_position override not declared")
    patch = AssetOverrides(joints={"slide": JointOverride(default_position=Uniform(-.7, .7))})
    scene = SceneSpec(.02, robots=[RobotSpec("slide", mechanism(), overrides=patch, resample_on="reload")])
    world = create_world(scene, num_envs=3, seed=5)
    try:
        initialize(world)
        val = host(world.state()["slide"]["joint_pos"]).copy()
        assert np.ptp(val) > .05
        world.reset(mask=[True, False, True])
        np.testing.assert_allclose(host(world.state()["slide"]["joint_pos"]), val, atol=1e-6)
        if physics.capabilities.masked_reload:
            mask = np.array([True, False, True])
            world.reload(mask=mask)
            world.reload_stage2(mask=mask)
            world.after_reload(mask=mask)
            reloaded = host(world.state()["slide"]["joint_pos"])
            np.testing.assert_array_equal(reloaded[~mask], val[~mask])
            assert np.all(np.abs(reloaded[mask] - val[mask]) > 1e-6)
        else:
            initialize(world)
            assert not np.allclose(host(world.state()["slide"]["joint_pos"]), val)
    finally:
        world.close()


def test_sampled_inertia_com_and_effort_limit_change_angular_acceleration(create_world, physics):
    required = {"link.com", "link.inertia", "actuator.effort_limit", "actuator.ctrl_range"}
    if not required <= physics.capabilities.per_env_overrides:
        pytest.skip("probe requires " + ", ".join(sorted(required)))
    from dataclasses import replace

    template = mechanism().ir
    asset = Asset(replace(template, joints=(replace(template.joints[0], type="revolute", axis=(0., 0., 1.)),)))
    patch = AssetOverrides(links={"carriage": LinkOverride(com=Uniform((.1, 0., 0.), (.4, 0., 0.)),
        inertia=Uniform((.05, .05, .05, .002, 0., 0.), (.12, .12, .12, .003, 0., 0.)))},
        actuators={"slide": ActuatorOverride(effort_limit=Uniform(1., 3.), ctrl_range=Uniform((-2., .8), (-1., 3.)))})
    world = create_world(SceneSpec(.005, physics=PhysicsSpec(gravity=(0., 0., 0.)), robots=[
        RobotSpec("slide", asset, overrides=patch)]), num_envs=3, seed=29)
    try:
        initialize(world)
        for mask in (None, np.array([True, False, True])):
            if mask is not None:
                world.reset(mask=mask)
            draw = world.sampled_scene(mask).values["slide"]["overrides"]
            link, drive = draw["links"]["carriage"], draw["actuators"]["slide"]
            n = len(link["com"])
            world.set_actuator_targets("slide", "effort", [[5.]] * n, mask=mask)
            world.step()
            moment = link["inertia"][:, 2] + link["com"][:, 0]**2
            torque = np.minimum(drive["effort_limit"], drive["ctrl_range"][:, 1])
            np.testing.assert_allclose(host(world.state(mask=mask)["slide"]["joint_vel"])[:, 0],
                                       torque * world.world_timestep / moment, rtol=.03)
    finally:
        world.close()


def test_sampled_contact_coefficients_use_link_or_geom_target(create_world, sim_backend, physics):
    caps = physics.capabilities.per_env_overrides
    if "link.friction" not in caps:
        pytest.skip("link.friction override not declared")
    opt = {"restitution": Uniform(.03, .3)} if "geom.restitution" in caps else {}
    patch = AssetOverrides(links={"re:carriage": LinkOverride(friction=Uniform(.1, .5), **opt)},
                           geoms={"carriage/box": GeomOverride(friction=Uniform(.6, .9), **opt)} if
                           "geom.friction" in caps else {})
    carriage = mechanism().ir.links[1]
    asset = Asset(AssetIR("block", "carriage", (carriage,)))
    slot = ObjectSlot("slider", [ObjectSpec("a", asset, overrides=patch, pose=Pose((0., 0., 1.)))], mode="reload")
    if "reload" not in physics.capabilities.slot_modes:
        pytest.skip("reload slot mode not declared")
    plain = ObjectSpec("plain", asset, overrides=AssetOverrides(links=patch.links), pose=Pose((2., 0., 1.)))
    world = create_world(SceneSpec(.02, slots=[slot], objects=[plain]), num_envs=3, seed=17)
    try:
        initialize(world)
        props = resolve_component(sim_backend, "BodyProperties")(world, "patch_probe")
        for mask in (None, np.array([False, True, False])):
            if mask is not None:
                world.reset(mask=mask)
            sample = world.sampled_scene()
            draw = sample.values["slider"]["choices"]["a"]["overrides"]
            key = ("geoms", "carriage/box") if patch.geoms else ("links", "re:carriage")
            for entity, expected in (("slider", draw[key[0]][key[1]]),
                                     ("plain", sample.values["plain"]["overrides"]["links"]["re:carriage"])):
                np.testing.assert_allclose(host(props.get(entity, "friction"))[:, 0], expected["friction"], rtol=1e-5)
                if opt:
                    np.testing.assert_allclose(host(props.get(entity, "restitution"))[:, 0],
                                               expected["restitution"], rtol=1e-5)
    finally:
        world.close()


def test_sampled_velocity_limit_clamps_native_drive(create_world, physics):
    if "actuator.velocity_limit" not in physics.capabilities.per_env_overrides:
        pytest.skip("actuator.velocity_limit override not declared")
    patch = AssetOverrides(actuators={"slide": ActuatorOverride(velocity_limit=Uniform(.2, .8))})
    world = create_world(SceneSpec(.02, physics=PhysicsSpec(gravity=(0., 0., 0.)), robots=[
        RobotSpec("slide", mechanism(kind="velocity", kd=3.), overrides=patch)]), num_envs=3, seed=8)
    try:
        initialize(world)
        speed = world.sampled_scene().values["slide"]["overrides"]["actuators"]["slide"]["velocity_limit"]
        world.set_actuator_targets("slide", "velocity", [[3.]] * 3)
        world.step()
        np.testing.assert_allclose(host(world.state()["slide"]["joint_vel"])[:, 0],
                                   speed * (3. * world.world_timestep), rtol=.02)
    finally:
        world.close()
