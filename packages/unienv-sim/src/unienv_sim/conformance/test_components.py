"""Component contracts apply only when explicitly claimed by the selected plugin."""

import numpy as np
import pytest
from unienv_interface.space.space_utils.metadata_utils import validate_metadata

from unienv_sim import ObjectSpec, Pose, make_env
from unienv_sim.plugins import resolve_component

from .scenes import assert_close, assert_equal, asset, contact_scene, host, initialize


def test_contact_lifecycle_space_and_mask(create_world, sim_backend, physics):
    if "Contact" not in physics.components:
        pytest.skip("Contact not claimed")
    scene = contact_scene()
    scene.objects.append(ObjectSpec("other", asset("box.urdf"), pose=Pose((.5, 0, .13))))
    world = create_world(scene, num_envs=3)
    cls = resolve_component(sim_backend, "Contact")
    c = cls(world, "touch", entity="box", bodies=["box"])
    nodes = [c]
    if physics.capabilities.contact_partner_filter:
        nodes.extend((cls(world, "floor_force", entity="box", partner=("floor", None)),
                      cls(world, "other_force", entity="box", partner=("other", ["box"]))))
    env = make_env(world, nodes, direct_return=len(nodes) == 1)

    def touch(obs):
        return obs if len(nodes) == 1 else obs["touch"]

    try:
        _, obs, _ = env.reset()
        space = touch(env.observation_space)["net_force"]
        validate_metadata(env.observation_space)
        assert space.metadata["frame"] == "world"
        assert tuple(space.metadata["units"]) == ("N", "N", "N")
        assert space.shape == (3, 1, 3)
        assert np.isnan(host(touch(obs)["net_force"])).all()
        for _ in range(round(.5 / world.world_timestep)):
            world.step()
        force = host(c.get_observation()["net_force"])
        assert np.isfinite(force).all()
        assert np.any(np.abs(force) > 1e-3)
        if len(nodes) > 1:
            floor, other = nodes[1:]
            floor_force = host(floor.get_observation()["net_force"]).copy()
            assert_close(floor_force, force, atol=.002)
            assert_equal(other.get_observation()["net_force"], np.zeros_like(force))
        mask = np.array([True, False, True])
        saved = host(world.state(mask=mask)["box"]["root_pose"]).copy()
        world.write_state({"box": {"root_pose": saved}}, mask)
        assert np.isnan(host(c.get_observation()["net_force"])[mask]).all()
        assert_equal(c.get_observation()["net_force"][~mask], force[~mask])
        if len(nodes) > 1:
            assert np.isnan(host(floor.get_observation(mask=mask)["net_force"])).all()
            assert_equal(floor.get_observation(mask=~mask)["net_force"], floor_force[~mask])
        world.step()
        _, obs, _ = env.reset(mask=mask)
        assert touch(obs)["net_force"].shape == (2, 1, 3)
        assert np.isnan(host(touch(obs)["net_force"])).all()
    finally:
        env.close()


def test_body_properties(create_world, sim_backend, physics):
    if "BodyProperties" not in physics.components:
        pytest.skip("BodyProperties not claimed")
    options = {"runtime_body_properties": True} if sim_backend in {"genesis", "mujoco", "mjwarp", "mjx"} else {}
    world = initialize(create_world(contact_scene(), num_envs=3, options=options))
    props = resolve_component(sim_backend, "BodyProperties")(world, "props")
    mask = np.array([True, False, True])
    assert_close(props.get("box", "mass", mask), [[2.], [2.]])
    for prop, val in [("mass", 3.5), ("friction", .43)]:
        try:
            props.set("box", prop, np.full((3, 1), val))
        except (NotImplementedError, ValueError) as exc:
            assert prop != "mass", "BodyProperties must support mass on a basic inertial body"
            assert sim_backend in str(exc), "unsupported properties must identify the backend"
        else:
            assert_close(props.get("box", prop, mask), [[val], [val]], atol=1e-6)
            assert props.get("box", prop, mask & False).shape == (0, 1)

    if physics.capabilities.body_properties_per_env:
        before = host(props.get("box", "mass")).copy()
        props.set("box", "mass", np.array([[1.5], [4.]]), mask)
        assert_close(props.get("box", "mass", mask), [[1.5], [4.]])
        assert_equal(props.get("box", "mass", ~mask), before[~mask])
        if sim_backend == "mjx":
            one = np.array([False, True, False])
            props.set("box", "mass", np.array([[3.]], dtype=np.float32), one)
            assert_close(props.get("box", "mass"), [[1.5], [3.], [4.]])
        with pytest.raises((ValueError, TypeError)):
            props.set("box", "mass", [[5.]], mask)
        if sim_backend in {"mjx", "isaaclab", "isaaclab-newton", "ovphysx"}:
            with pytest.raises(ValueError, match="mass"):
                props.set("box", "mass", [[5.], [-1.]], mask)
        assert_close(props.get("box", "mass", mask), [[1.5], [4.]])
        props.set("box", "mass", np.full((3,1), 2.))
        assert_close(props.get("box", "mass"), [[2.], [2.], [2.]])


def test_body_restitution_changes_bounce(create_world, sim_backend, physics, record_property):
    if "BodyProperties" not in physics.components:
        pytest.skip("BodyProperties not claimed")
    options = {"runtime_body_properties": True} if sim_backend in {"genesis", "mujoco", "mjwarp", "mjx"} else {}
    world = initialize(create_world(contact_scene(), num_envs=1, options=options))
    props = resolve_component(sim_backend, "BodyProperties")(world, "props")
    pose = host(world.state()["box"]["root_pose"]).copy()
    pose[:, 2] = .6

    def drop():
        world.write_state({"box": {"root_pose": pose, "root_twist": np.zeros((1, 6))}})
        vz = []
        for _ in range(round(.58 / world.world_timestep)):
            world.step()
            vz.append(float(host(world.state()["box"]["root_twist"])[0, 2]))
        first_contact = int(np.argmin(vz))
        assert vz[first_contact] < -2.5, vz
        return max(vz[first_contact + 1:])

    soft = drop()
    try:
        props.set("box", "restitution", [[.95]])
    except (NotImplementedError, ValueError) as exc:
        assert sim_backend in str(exc) and "restitution" in str(exc)
        # Refusal may not have partially applied an edit. The same drop still
        # gives the control rebound on this backend (not necessarily zero).
        assert drop() == pytest.approx(soft, abs=.025)
        record_property("restitution", {"supported": False, "rebound_m_s": soft})
    else:
        assert_close(props.get("box", "restitution"), [[.95]], atol=1e-6)
        lively = drop()
        record_property("restitution", {"supported": True, "before_m_s": soft, "after_m_s": lively})
        # Different engines mix the two contacting materials differently, so
        # do not assert a universal coefficient or a universal rebound ratio.
        assert lively > soft + .1, (soft, lively)


@pytest.mark.parametrize('union', [False, True])
def test_contact_pairs(create_world, physics, union):
    """A departing box touches only at the first solve; the other row stays put."""
    from dataclasses import replace
    from unienv_sim import ContactPairsSpec

    if not physics.capabilities.contact_pairs:
        pytest.skip('contact_pairs not claimed')
    scene = contact_scene()
    scene.objects[1] = replace(scene.objects[1], pose=Pose((0., 0., .0899)))
    scene.contact_pairs = ContactPairsSpec(capacity=4, union=union)
    w = initialize(create_world(scene, num_envs=2, render=False, options={'timestep': .002}))
    assert not host(w.contact_pairs().valid).any()
    w.write_state({'box': {'root_twist': [[0., 0., .5, 0., 0., 0.]]}}, mask=[True, False])
    refresh = w.contact_pairs(refresh='collision')
    assert not refresh.solved and host(refresh.valid).all()
    assert host(refresh.count).tolist() == [1, 1] and np.isnan(host(refresh.normal_force)[:, 0]).all()
    w.step()
    w.step()
    result = w.contact_pairs(clear_union=False)
    assert result.solved and host(result.valid).all()
    assert host(result.count).tolist() == [0, 1]
    assert host(result.normal_force)[1, 0] > 0.
    names = w.contact_pair_names
    assert names[host(result.a)[1, 0]][0] == 'box' and names[host(result.b)[1, 0]][0] == 'floor'
    if union:
        assert host(result.union.count).tolist() == [1, 1]
        assert host(result.union_steps).tolist() == [2, 2]
    else:
        assert result.union is result.union_steps is None
    w.reset(mask=[True, False])
    partial = w.contact_pairs()
    assert host(partial.valid).tolist() == [False, True]
    assert host(result.valid).all()  # owned, not live
    if union:
        assert host(partial.union_steps).tolist() == [0, 2]
        assert not host(w.contact_pairs().union_steps).any()


def test_cloth_grasp_contact_pairs(create_world, sim_backend, tmp_path):
    """Two opposed sliding pads squeeze a 10 mm thick cloth into a 9.8 mm gap."""
    from unienv_sim import ClothGrid, ContactPairsSpec, DeformableSpec, SceneSpec

    if sim_backend not in {'mujoco', 'mjwarp'}:
        pytest.skip('requires native MuJoCo flex pairs')
    path = tmp_path / 'gripper.xml'
    path.write_text('''<mujoco><worldbody><body name="hand">
      <body name="top" pos="0 0 .0149"><joint name="grip_top" type="slide" axis="0 0 1"/>
        <geom type="box" size=".02 .06 .01" name="upper"/></body>
      <body name="bottom" pos="0 0 -.0149"><joint name="grip_bottom" type="slide" axis="0 0 1"/>
        <geom type="box" size=".02 .06 .01" name="lower"/></body>
    </body></worldbody></mujoco>''')
    scene = SceneSpec(.001, objects=[ObjectSpec('hand', str(path), fixed=True)],
                      deformables=[DeformableSpec('towel', 'cloth', ClothGrid((.06, .09), (4, 4)))],
                      contact_pairs=ContactPairsSpec(8))
    w = initialize(create_world(scene, num_envs=1, render=False, options={'option': {'solver': 'cg'}}))
    assert w.contact_pair_names == (('hand', 'bottom', 'lower'), ('hand', 'top', 'upper'), ('towel', 'surface', 'surface'))
    fresh = w.contact_pairs(refresh='collision')
    assert host(fresh.count)[0] == 2 and np.isnan(host(fresh.normal_force)[0, :2]).all()
    snapshots = []
    for _ in range(5):
        w.step()
        r = w.contact_pairs(clear_union=False)
        assert host(r.count)[0] == 2 and not host(r.skipped_flex)[0]
        np.testing.assert_equal(host(r.a)[0, :2], [0, 1])
        np.testing.assert_equal(host(r.b)[0, :2], [2, 2])
        snapshots.append(host(r.normal_force)[0, :2])
    assert np.min(snapshots) > 0 and np.all(snapshots[0] > snapshots[-1])
    peak = w.contact_pairs()
    assert host(peak.union_steps)[0] == len(snapshots)
    np.testing.assert_allclose(host(peak.union.normal_force)[0, :2], np.max(snapshots, axis=0))
    assert not host(w.contact_pairs().union.count).any()
