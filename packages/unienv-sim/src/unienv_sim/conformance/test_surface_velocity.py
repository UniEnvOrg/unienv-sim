"""Surface motion is a contact velocity, not a pose or a force update."""

from dataclasses import replace

import numpy as np
import pytest

from unienv_sim import Asset, ObjectSlot, ObjectSpec, PhysicsSpec, Pose, SceneSpec
from unienv_sim.errors import UnsupportedError
from unienv_sim.plugins import resolve_component

from .scenes import arm_scene, asset, host, initialize


@pytest.fixture
def surface(sim_backend, physics):
    if "SurfaceVelocity" not in physics.components:
        pytest.skip("SurfaceVelocity not declared")
    if sim_backend == "mjx":
        import jax

        pytest.importorskip("warp")
        if jax.default_backend() != "gpu":
            pytest.skip("MJX-Warp requires CUDA")
    return resolve_component(sim_backend, "SurfaceVelocity")


def _scene(backend, *, cone="pyramidal", park=False):
    floor = asset("floor.xml").ir
    link, = floor.links
    collider, = link.collisions
    q = 2 ** -.5
    origin = Pose((.35, .2, -.05), (q, 0., 0., q))
    belt = Asset(replace(floor, links=(replace(link, collisions=(replace(collider, origin=origin),)),)))
    objects = [ObjectSpec("belt", belt, fixed=True)]
    ir = asset("box.urdf").ir
    body, = ir.links
    geom, = body.collisions
    # At equal priority MuJoCo takes max(belt=1, load=.5), not the mean.
    load = replace(body, collisions=(replace(geom, contact=replace(geom.contact, friction=.5)),))
    box = ObjectSpec("box", Asset(replace(ir, links=(load,))), pose=Pose((.5, 0., .04), (q, 0., q, 0.)))
    if not park:
        objects.append(box)
    slots = [ObjectSlot("load", [box, replace(box, name="other")], mode="park")] if park else []
    adapter = {"timestep": .002}
    if backend == "mjx":
        adapter["impl"] = "warp"
    group = "solver" if backend == "isaaclab-newton" else "option"
    physics = PhysicsSpec(backends={backend: {group: {"cone": cone}, "adapter": adapter}})
    return SceneSpec(.02, objects=objects, slots=slots, physics=physics)


def _step(world, seconds, *, fold=False):
    ticks = round(seconds / world.world_timestep)
    with world.control_interval(ticks, seconds, fold=fold):
        for _ in range(ticks):
            world.step()


@pytest.mark.parametrize("cone", ["pyramidal", "elliptic"])
def test_belt(surface, sim_backend, create_world, cone):
    w = create_world(_scene(sim_backend, cone=cone), num_envs=1)
    belt = surface(w, "drive", "belt", ["floor"])
    initialize(w)
    pose = host(w.state()["belt"]["root_pose"]).copy()
    belt.set([1., 0., 0., 0., 0., 0.])
    # Average over sliding contact; individual steps include normal impulses.
    samples = []
    for _ in range(8):
        _step(w, .01)
        samples.append(host(w.state()["box"]["root_twist"])[0, 0].item())
    a = np.dot(samples, np.arange(1, 9)) / (.01 * np.sum(np.arange(1, 9) ** 2))
    assert a == pytest.approx(9.81, rel=.05)
    _step(w, .28)
    state = w.state()
    assert host(state["box"]["root_twist"])[0, 0] == pytest.approx(1., rel=.01)
    np.testing.assert_array_equal(host(state["belt"]["root_pose"]), pose)
    np.testing.assert_array_equal(host(state["belt"]["root_twist"]), 0.)


def test_turntable_and_masked_reset(surface, sim_backend, create_world):
    w = create_world(_scene(sim_backend), num_envs=2)
    initial = np.array([[[0., 0., 0., 0., 0., .5]], [[.25, 0., 0., 0., 0., 0.]]])
    belt = surface(w, "drive", "belt", velocity=initial)
    initialize(w)
    second = np.array([False, True])
    belt.set([-.3, 0., 0., 0., 0., 0.], mask=second)
    np.testing.assert_allclose(host(belt.get(~second)), initial[:1], atol=1e-6)
    _step(w, .24)
    load = w.state()["box"]
    xy = host(load["root_pose"])[0, :2]
    v = host(load["root_twist"])[:, :2]
    np.testing.assert_allclose(v[0], .5 * np.array([-xy[1], xy[0]]), atol=.005)
    np.testing.assert_allclose(v[1], [-.3, 0.], atol=.003)
    snapshot = w.state()
    w.write_state(snapshot)
    np.testing.assert_allclose(host(belt.get(second))[0, 0, 0], -.3, atol=1e-6)
    if w.capabilities.native_checkpoint:
        packet = w.native_state()
        belt.set(0.)
        w.write_native_state(packet)
        np.testing.assert_allclose(host(belt.get(second))[0, 0, 0], -.3, atol=1e-6)
    first = w.backend.asarray(~second, device=w.device)
    command = w.backend.asarray([[[.15, 0., 0., 0., 0., 0.]]], device=w.device)
    belt.set(command, mask=first)
    np.testing.assert_allclose(host(belt.get())[:, 0, 0], [.15, -.3], atol=1e-6)
    belt.set(0., mask=first)
    w.reset(mask=second)
    np.testing.assert_allclose(host(belt.get()), [np.zeros((1, 6)), initial[1]], atol=1e-6)


def test_zero_preserves_stationary_solution(surface, sim_backend, create_world):
    def run(with_component):
        w = create_world(_scene(sim_backend), num_envs=1)
        if with_component:
            surface(w, "drive", "belt")
        initialize(w)
        _step(w, .02)
        result = host(w.state()["box"]["root_pose"]).copy()
        w.close()
        return result

    np.testing.assert_array_equal(run(False), run(True))


def test_fold(surface, sim_backend, create_world):
    w = create_world(_scene(sim_backend), num_envs=1)
    surface(w, "drive", "belt", velocity=[.4, 0., 0., 0., 0., 0.])
    initialize(w)
    _step(w, .02)
    twist = host(w.state()["box"]["root_twist"]).copy()
    w.reset()
    _step(w, .02, fold=True)
    np.testing.assert_array_equal(host(w.state()["box"]["root_twist"]), twist)


def test_park(surface, sim_backend, create_world, physics):
    if "park" not in physics.capabilities.slot_modes:
        pytest.skip("park not declared")
    w = create_world(_scene(sim_backend, park=True), num_envs=2)
    surface(w, "drive", "belt", velocity=[.4, 0., 0., 0., 0., 0.])
    initialize(w)
    if sim_backend == "isaaclab-newton":
        assert "load" in w._rigid_slots
    _step(w, .2)
    np.testing.assert_allclose(host(w.state()["load"]["root_twist"])[:, 0], .4, rtol=.01)


def test_refusals(surface, sim_backend, create_world, physics):
    w = create_world(_scene(sim_backend), num_envs=1)
    surface(w, "drive", "belt", ["bad"])
    with pytest.raises(ValueError, match="valid colliders.*floor"):
        initialize(w)
    w.close()
    w = create_world(replace(arm_scene(), physics=_scene(sim_backend).physics), num_envs=1)
    surface(w, "drive", "arm", ["upper_bar"])
    with pytest.raises(UnsupportedError, match="fixed links"):
        initialize(w)
    w.close()
    if "park" in physics.capabilities.slot_modes:
        w = create_world(_scene(sim_backend, park=True), num_envs=1)
        with pytest.raises(UnsupportedError, match="slot"):
            surface(w, "drive", "load")
            initialize(w)


def test_unsupported(sim_backend, create_world, physics):
    if sim_backend == "mjx":
        world = create_world(arm_scene(), num_envs=1)
        resolve_component(world, "SurfaceVelocity")(world, "drive", "arm", ["pedestal"])
        with pytest.raises(UnsupportedError, match="impl='warp'"):
            world.freeze_scene()
    elif "SurfaceVelocity" not in physics.components:
        with pytest.raises(ValueError, match="does not provide"):
            resolve_component(sim_backend, "SurfaceVelocity")
    else:
        pytest.skip("SurfaceVelocity supported")


def test_pose_write_and_contact(surface, sim_backend, create_world):
    w = create_world(_scene(sim_backend), num_envs=1)
    belt = surface(w, "drive", "belt")
    contact = resolve_component(sim_backend, "Contact")(w, "reaction", "belt")
    initialize(w)
    contact.after_reload()
    _step(w, .24)
    before = host(contact.get_observation()["net_force"]).copy()
    belt.set([.25, 0., 0., 0., 0., 0.])
    # Changing the surface does not modify the last solved contact snapshot.
    np.testing.assert_array_equal(host(contact.get_observation()["net_force"]), before)
    q = 2 ** -.5
    w.write_state({"belt": {"root_pose": [[0., 0., 0., q, 0., 0., q]]}})
    _step(w, .24)
    state = w.state()
    np.testing.assert_allclose(host(state["box"]["root_twist"])[0, :2], [0., .25], atol=.003)
    np.testing.assert_array_equal(host(state["belt"]["root_twist"]), 0.)
    np.testing.assert_allclose(host(contact.get_observation()["net_force"]), before, atol=.05)


def test_multiple_colliders(surface, sim_backend, create_world):
    scene = _scene(sim_backend)
    ir = scene.objects[0].asset.ir
    link, = ir.links
    geom, = link.collisions
    other = replace(geom, name="extra", origin=Pose((0., 0., -1.)))
    scene.objects[0].asset = Asset(replace(ir, links=(replace(link, collisions=(geom, other)),)))
    w = create_world(scene, num_envs=2)
    if sim_backend != "isaaclab-newton":
        belt = surface(w, "drive", "belt", ["extra", "floor"])
        initialize(w)
        values = np.array([[0., 0., 0., 0., 0., .5], [.25, 0., 0., 0., 0., 0.]])
        belt.set(values)
        np.testing.assert_allclose(host(belt.get()), np.stack([values, values]), atol=1e-6)
        _step(w, .24)
        np.testing.assert_allclose(host(w.state()["box"]["root_twist"])[:, 0], .25, rtol=.01)
        return
    surface(w, "drive", "belt", ["floor"])
    with pytest.raises(UnsupportedError, match="all root colliders"):
        initialize(w)
    w.close()
    w = create_world(scene, num_envs=2)
    belt = surface(w, "drive", "belt")
    initialize(w)
    with pytest.raises(UnsupportedError, match="one twist per body"):
        belt.set(np.zeros((2, 2, 6)))
    values = np.array([[.2, 0., 0., 0., 0., 0.], [-.2, 0., 0., 0., 0., 0.]])
    belt.set(values)
    np.testing.assert_allclose(host(belt.get()), np.repeat(values[:, None], 2, axis=1))


def test_reload_keeps_one_binding(surface, sim_backend, create_world, physics):
    scene = _scene(sim_backend, park=True)
    scene.slots = [replace(scene.slots[0], mode="reload")]
    w = create_world(scene, num_envs=2)
    belt = surface(w, "drive", "belt", velocity=[.25, 0., 0., 0., 0., 0.])
    initialize(w)
    belt.set(0.)
    initialize(w)
    assert w._surface_velocities == [belt]
    np.testing.assert_allclose(host(belt.get())[:, 0, 0], .25)
    if not physics.capabilities.masked_reload:
        return
    belt.set([[[-.3, 0., 0., 0., 0., 0.]], [[.4, 0., 0., 0., 0., 0.]]])
    mask = np.array([False, True])
    w.reload(mask=mask)
    w.reload_stage2(mask=mask)
    w.after_reload(mask=mask)
    assert w._surface_velocities == [belt]
    np.testing.assert_allclose(host(belt.get())[:, 0, 0], [-.3, .25])
    _step(w, .24)
    np.testing.assert_allclose(host(w.state()["load"]["root_twist"])[:, 0], [-.3, .25], rtol=.01)
