"""Component contracts apply only when explicitly claimed by the selected plugin."""

import numpy as np
import pytest
from unienv_interface.space.space_utils.metadata_utils import validate_metadata

from unienv_sim import make_env
from unienv_sim.plugins import resolve_component

from .scenes import assert_close, assert_equal, contact_scene, host, initialize


def test_contact_lifecycle_space_and_mask(create_world, sim_backend, physics):
    if "Contact" not in physics.components:
        pytest.skip("Contact not claimed")
    world = create_world(contact_scene(), num_envs=3)
    cls = resolve_component(sim_backend, "Contact")
    c = cls(world, "touch", entity="box", bodies=["box"])
    env = make_env(world, [c])
    try:
        _, obs, _ = env.reset()
        space = env.observation_space["net_force"]
        validate_metadata(env.observation_space)
        assert space.metadata["frame"] == "world"
        assert tuple(space.metadata["units"]) == ("N", "N", "N")
        assert space.shape == (3, 1, 3)
        assert np.isnan(host(obs["net_force"])).all()
        for _ in range(round(.5 / world.world_timestep)):
            world.step()
        force = host(c.get_observation()["net_force"])
        assert np.isfinite(force).all()
        assert np.any(np.abs(force) > 1e-3)
        mask = np.array([True, False, True])
        saved = host(world.state(mask=mask)["box"]["root_pose"]).copy()
        world.write_state({"box": {"root_pose": saved}}, mask)
        assert np.isnan(host(c.get_observation()["net_force"])[mask]).all()
        assert_equal(c.get_observation()["net_force"][~mask], force[~mask])
        world.step()
        _, obs, _ = env.reset(mask=mask)
        assert obs["net_force"].shape == (2, 1, 3)
        assert np.isnan(host(obs["net_force"])).all()
    finally:
        env.close()


def test_body_properties(create_world, sim_backend, physics):
    if "BodyProperties" not in physics.components:
        pytest.skip("BodyProperties not claimed")
    world = initialize(create_world(contact_scene(), num_envs=3))
    props = resolve_component(sim_backend, "BodyProperties")(world, "props")
    mask = np.array([True, False, True])
    assert_close(props.get("box", "mass", mask), [[2.], [2.]])
    for prop, val in [("mass", 3.5), ("friction", .43), ("restitution", .25)]:
        try:
            props.set("box", prop, np.full((3, 1), val))
        except (NotImplementedError, ValueError) as exc:
            assert prop != "mass", "BodyProperties must support mass on a basic inertial body"
            assert sim_backend in str(exc), "unsupported properties must identify the backend"
        else:
            assert_close(props.get("box", prop, mask), [[val], [val]], atol=1e-6)
            assert props.get("box", prop, mask & False).shape == (0, 1)

    if physics.capabilities.body_properties_per_env:
        before = props.get("box", "mass").copy()
        props.set("box", "mass", np.array([[1.5], [4.]]), mask)
        np.testing.assert_allclose(props.get("box", "mass", mask), [[1.5], [4.]])
        np.testing.assert_array_equal(props.get("box", "mass", ~mask), before[~mask])
        with pytest.raises((ValueError, TypeError)):
            props.set("box", "mass", [[5.], [-1.]], mask)
        np.testing.assert_allclose(props.get("box", "mass", mask), [[1.5], [4.]])
        props.set("box", "mass", np.full((3,1), 2.))
        np.testing.assert_allclose(props.get("box", "mass"), [[2.], [2.], [2.]])
