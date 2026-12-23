"""MJX-specific behavior not exercised by the shared physics conformance kit."""
import jax
import jax.numpy as jnp
import numpy as np
import pytest
from unienv_interface.world import FuncWorldBasedWorld, FuncWorldNodeBasedNode
from unienv_sim import (
    CameraSpec,
    Fixed,
    Intrinsics,
    ObjectSlot,
    ObjectSpec,
    Pose,
    SceneSpec,
    make_world,
)
from unienv_sim.conformance.scenes import (
    arm_scene,
    asset,
    contact_scene,
    host,
    initialize,
)
from unienv_sim.errors import UnienvSimError
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode
from unienv_sim_mjx.components import FuncBodyProperties, FuncContact, declare_contact
from unienv_sim_mjx.nodes import (
    FuncActuatorTargetNode,
    FuncJointStateNode,
    FuncLinkPoseNode,
    FuncRootPoseNode,
)


def test_joint_observations_share_only_full_immutable_snapshots():
    world = initialize(make_world(arm_scene(), physics="mjx", num_envs=3))
    try:
        full = JointStateNode(world, "all", "arm")
        elbow = JointStateNode(world, "elbow", "arm", joints=["elbow"])
        full.after_reload()
        elbow.after_reload()
        world.set_actuator_targets("arm", "position", jnp.full((3, 2), .25))
        world.step()
        state = world.state()["arm"]
        retained = full.get_observation()
        subset = elbow.get_observation()
        expected = {}
        for name, key in (("joint_position", "joint_pos"), ("joint_velocity", "joint_vel")):
            expected[name] = np.asarray(state[key][:, jnp.array([0, 1])])
            assert retained[name] is state[key]
            np.testing.assert_array_equal(retained[name], expected[name])
            np.testing.assert_array_equal(subset[name], expected[name][:, 1:])
        for _ in range(3):
            world.step()
        assert not np.array_equal(full.get_observation()["joint_position"], expected["joint_position"])
        for name, value in retained.items():
            np.testing.assert_array_equal(value, expected[name])
    finally:
        world.close()


def test_pure_rollout_matches_adapter_and_masked_lifecycle():
    world = initialize(make_world(arm_scene(), physics="mjx", num_envs=3, seed=4))
    try:
        pure = world.func_world
        start = pure.initial()
        root = FuncRootPoseNode(pure, "root", "arm")
        root_read = jax.jit(root.get_observation)(start)
        for key, field in (("pose", "root_pose"), ("twist", "root_twist")):
            np.testing.assert_array_equal(root_read[key], world.state()["arm"][field])
        position = FuncJointStateNode(pure, "joints", "arm", joints=".*")
        target = FuncActuatorTargetNode(pure, "act", "arm", normalized=True, mode="delta")
        observation = FuncLinkPoseNode(pure, "tip", "arm", links=["tcp"], frame="base")
        mask = jnp.array([True, False, True])
        controls = jnp.broadcast_to(jnp.array([.05, -.1], dtype=jnp.float32), (4, 3, 2))

        @jax.jit
        def rollout(s):
            def tick(carry, action):
                carry, _ = pure.step(target.apply(carry, action))
                return carry, position.get_observation(carry)
            s, q = jax.lax.scan(tick, s, controls)
            return s, q, observation.get_observation(s)

        last, trajectory, link = rollout(start)
        assert link["orientation"].shape == (3, 1, 4)
        q = JointStateNode(world, "joint", "arm")
        u = ActuatorTargetNode(world, "act", "arm", normalized=True, mode="delta")
        for node in (q, u):
            node.after_reload()
        assert q.observation_space["joint_position"].metadata == position.observation_space["joint_position"].metadata
        for i, action in enumerate(controls):
            u.set_next_action(action)
            u.pre_environment_step(world.world_timestep)
            world.step()
            for field, value in q.get_observation().items():
                np.testing.assert_allclose(value, trajectory[field][i], atol=1e-6, rtol=0)
        for lifecycle in (pure.reset, pure.reload):
            restored = jax.jit(lambda st, m: lifecycle(st, mask=m))(last, mask)
            leaves = jax.tree.leaves((restored, last, start))
            n = len(leaves)//3
            for out, old, init in zip(leaves[:n], leaves[n:2*n], leaves[2*n:]):
                np.testing.assert_array_equal(out[mask], init[mask])
                np.testing.assert_array_equal(out[~mask], old[~mask])
        # Independently exercise UniEnv's functional-node adapter over the same FuncWorld.
        adapted = FuncWorldBasedWorld(pure)
        adapted.reload()
        action = FuncWorldNodeBasedNode(target, adapted)
        read = FuncWorldNodeBasedNode(position, adapted)
        action.set_next_action(controls[0])
        action.pre_environment_step(pure.world_timestep)
        adapted.step()
        np.testing.assert_allclose(read.get_observation()["joint_position"], trajectory["joint_position"][0], atol=1e-6)
    finally:
        world.close()


@pytest.mark.parametrize("cone", ["pyramidal", "elliptic"])
def test_functional_contact_and_body_properties(cone):
    from contextlib import closing

    from unienv_sim.errors import UnsupportedError
    from unienv_sim.plugins import resolve_component

    scene = contact_scene()
    scene.objects[1].mass = Fixed(1.4)
    with closing(initialize(make_world(scene, physics="mjx", num_envs=2))) as default:
        props = resolve_component(default, "BodyProperties")(default, "properties")
        np.testing.assert_allclose(props.get("box", "mass"), 1.4)
        assert "body_mass" not in default.world_state.parameters
        with pytest.raises(UnsupportedError, match="runtime_body_properties=True"):
            FuncBodyProperties(default.func_world, "box", "friction")
        with pytest.raises(UnsupportedError, match="runtime_body_properties=True"):
            props.set("box", "mass", [[3.], [3.]])
    world = initialize(make_world(contact_scene(), physics="mjx", num_envs=3, options={"adapter": {"cone": cone, "runtime_body_properties": True}}))
    try:
        pure = world.func_world
        s = pure.initial()
        contact = FuncContact(pure, "contact", "box")
        properties = FuncBodyProperties(pure, "box", "mass")
        mask = jnp.array([False, True, False])

        @jax.jit
        def rollout(s):
            s = properties.set(s, jnp.full((3, 1), 3.), mask)
            s = jax.lax.fori_loop(0, 250, lambda _, v: pure.step(v)[0], s)
            return properties.get(s), contact.get_observation(s)["net_force"]

        assert np.isnan(contact.get_observation(s)["net_force"]).all()
        mass, force = rollout(s)
        np.testing.assert_allclose(mass[:, 0], [2., 3., 2.])
        np.testing.assert_allclose(force[:, 0, 2], [19.62, 29.43, 19.62], atol=.3)
        np.testing.assert_allclose(force[:, 0, :2], 0., atol=.05)
        np.testing.assert_array_equal(properties.get(s), [[2.], [2.], [2.]])
    finally:
        world.close()


def test_reload_slot_with_distinct_layouts_and_runtime_properties():
    scene = SceneSpec(.02, slots=[ObjectSlot("pick", [ObjectSpec("box", asset("box.urdf")),
          ObjectSpec("jointed", asset("ball.xml"), fixed=True)], mode="reload", p=[1, 0])])
    world = initialize(make_world(scene, physics="mjx", num_envs=2, options={"runtime_body_properties": True}))
    try:
        snapshot = world.state()
        assert set(snapshot) == {"pick", "pick.box", "pick.jointed"}
        np.testing.assert_array_equal(snapshot["pick.box"]["active"], [True, True])
        np.testing.assert_array_equal(snapshot["pick.jointed"]["active"], [False, False])
        assert np.isfinite(snapshot["pick.jointed"]["body_pose"]).all()
        world.write_state({"pick.jointed": {"active": [True]}}, mask=[True, False])
        np.testing.assert_array_equal(world.state()["pick.jointed"]["active"], [False, False])
        pure = world.func_world
        edited = FuncBodyProperties(pure, "pick.box", "restitution").set(pure.initial(), jnp.full((2, 1), .27))
        np.testing.assert_allclose(FuncBodyProperties(pure, "pick.box", "restitution").get(edited), .27, atol=1e-6)
    finally:
        world.close()


@pytest.mark.parametrize("renderer", ["mujoco", "mjwarp"])
def test_split_projection_after_step_and_mask(renderer):
    from unienv_sim.plugins import backends
    if renderer not in backends():
        pytest.skip(f"{renderer} plugin not installed")
    if renderer == "mjwarp" and jax.devices()[0].platform != "gpu":
        pytest.skip("MJWarp renderer requires CUDA")
    camera = CameraSpec("front", (48, 48), Intrinsics(50, 50, 23.5, 23.5),
                        outputs={"depth": None, "seg_link": None})
    scene = SceneSpec(.02, cameras=[camera], objects=[ObjectSpec("box", asset("box.urdf"), pose=Pose((0, 0, 1)))])
    world = initialize(make_world(scene, physics="mjx", render=renderer, num_envs=3, render_mask=[False, False, True]))
    try:
        world.write_state({"box": {"root_pose": [[0., 0., 1.2, 1., 0., 0., 0.]]}}, mask=[False, False, True])
        for _ in range(40):
            world.step()
        pipe = world.render_pipeline
        frame = pipe.render(["front"])["front"]
        depth, ids = map(host, (frame["depth"], frame["seg_link"]))
        expected = world.state()["box"]["body_pose"][2, 0, 2] - .09
        assert depth.shape == (1, 48, 48)
        assert depth[0, 24, 24] == pytest.approx(float(expected), abs=.002)
        assert pipe.segmentation_labels("front", "link")[ids[0, 24, 24]] == "box/box"
        pipe.schedule("front", ["depth"])
        obs = pipe.observation("front", ["depth"])["depth"]
        assert isinstance(obs, jax.Array) and obs.device == world.device
        assert np.isnan(obs[:2]).all()
        assert float(obs[2, 24, 24]) == pytest.approx(float(expected), abs=.002)
        if renderer == "mjwarp":
            src = world.state()["box"]["body_pose"]
            dst = pipe.renderers[renderer]._tensor(src)
            assert dst.is_cuda and src.unsafe_buffer_pointer() == dst.data_ptr()
    finally:
        world.close()


def test_reverse_mode_through_single_iteration_solver():
    # MJX's multi-iteration solver uses a data-dependent while loop, which
    # supports JVP but not reverse mode. Its one-iteration path is traceable.
    world = initialize(make_world(arm_scene(), physics="mjx", num_envs=1, options={"adapter": {"iterations": 1}}))
    try:
        pure = world.func_world

        def objective(u):
            state = pure.set_actuator_targets(pure.initial(), "arm", "position", u)
            state, _ = pure.step(state)
            return pure.state(state, fields=(("arm", "joint_pos"),))["arm"]["joint_pos"][0, 0]

        grad = jax.jit(jax.grad(objective))(jnp.array([[.1, .2]], dtype=jnp.float32))
        assert np.isfinite(grad).all() and abs(float(grad[0, 0])) > 1e-6
    finally:
        world.close()


def test_scene_contribution_is_present_in_pure_jitted_state():
    from unienv_sim import NativeElement, SceneOpenError

    scene = arm_scene()
    world = make_world(SceneSpec(scene.control_dt), physics="mjx", num_envs=2)
    world.scene.add_robot(scene.robots[0], owner="task")
    world.scene.add_native_element(NativeElement("elbow_encoder", "mjx:physics", "sensor",
                                                 {"type": "jointpos", "joint": ["arm", "elbow"]}), owner="encoder")
    with pytest.raises(SceneOpenError, match="still open"):
        _ = world.state_space
    try:
        initialize(world)
        native = world.native_element("elbow_encoder")
        pure = world.func_world

        @jax.jit
        def rollout(state):
            state, _ = pure.step(state)
            return state.data.sensordata[:, native.slice]

        np.testing.assert_allclose(rollout(pure.initial()), .15, atol=.001)
        assert world.scene.owners["elbow_encoder"] == "encoder"
        with pytest.raises(RuntimeError, match="scene is frozen|Scene is frozen"):
            world.scene.remove("elbow_encoder", owner="encoder")
    finally:
        world.close()


@pytest.mark.parametrize("kind", ["IMU", "ForceTorque", "JointTorque", "Range"])
def test_functional_native_sensor_scan_matches_stateful(kind):
    from unienv_sim import make_env
    from unienv_sim.conformance.helpers import CASES, sensor_case
    from unienv_sim_mjx.nodes import FuncSensorNode

    scene, params = sensor_case(kind, "mjx")
    world = make_world(scene, physics="mjx", num_envs=2)
    sensor = CASES[kind](world, "sensor", **params)
    env = make_env(world, [sensor])
    try:
        env.reset()
        functional = FuncSensorNode(sensor)
        pure = world.func_world

        @jax.jit
        def rollout(start):
            def tick(s, _):
                state, _ = pure.step(s)
                return state, functional.get_observation(state)
            return jax.lax.scan(tick, start, xs=None, length=3)[1]

        trace = rollout(world.world_state)
        for index in range(3):
            world.step()
            expected = sensor.get_observation()
            assert trace.keys() == expected.keys()
            for key, sequence in trace.items():
                assert sequence.shape == (3, *sensor.observation_space[key].shape)
                np.testing.assert_allclose(sequence[index], expected[key], atol=1e-6, rtol=0)
    finally:
        env.close()


def test_functional_position_speed_cap_is_jittable_and_reads_previous_command():
    from unienv_sim.state import fields as f

    world = initialize(make_world(arm_scene(), physics="mjx", num_envs=2, device="cpu"))
    try:
        pure = world.func_world
        node = FuncActuatorTargetNode(pure, "ctrl", "arm", max_joint_speed=.4)
        start = pure.initial()
        previous = jnp.array([[.5, -.5], [-.5, .5]])
        start = pure.set_actuator_targets(start, "arm", "position", previous)
        target = jnp.array([[-1., 1.], [1., -1.]])
        end = jax.jit(node.apply)(start, target, jnp.array([True, False]))
        actual = pure.state(end, fields=(("arm", f.ACTUATOR_TARGET_POS),))["arm"][f.ACTUATOR_TARGET_POS]
        delta = host(actual).astype(np.float64) - host(previous)
        step = .4 * pure.control_dt
        assert np.all(np.abs(delta) <= step)
        np.testing.assert_allclose(delta[0], [-step, step], atol=1e-7)
        np.testing.assert_array_equal(delta[1], 0.)
    finally:
        world.close()


def test_functional_staged_controller_state_is_static_in_scan():
    world = initialize(make_world(arm_scene(), physics="mjx", num_envs=3))
    try:
        pure = world.func_world
        stage = FuncActuatorTargetNode(pure, "ctrl", "arm", normalized=True)
        mask = jnp.array([True, False, True])

        @jax.jit
        def rollout(s):
            def tick(carry, _):
                state, command = carry
                command = stage.stage(state, command, jnp.full((3, 2), .25), mask)
                state, command = stage.pre_environment_step(state, command, pure.world_timestep)
                return (pure.step(state)[0], command), command.enabled
            return jax.lax.scan(tick, stage.initial(s), xs=None, length=4)

        (last, command), enabled = rollout(pure.initial())
        assert not np.any(enabled)
        assert command.action.shape == (3, 2)
        assert np.isfinite(last.data.qpos).all()
        assert not np.allclose(last.data.qpos[0], last.data.qpos[1])
    finally:
        world.close()


def test_fused_command_tick_matches_separate_masked_calls_and_validates_before_stepping():
    world = initialize(make_world(arm_scene(), physics="mjx", num_envs=3))
    try:
        mask = np.array([True, False, True])
        values = jnp.array([[.1], [.3]], dtype=jnp.float32)
        fields = (("arm", "joint_pos"), ("arm", "joint_vel"))
        initial = world.world_state
        world.set_actuator_targets("arm", "position", values, (0,), mask)
        dt = world.step()
        expected = world.func_world.state(world.world_state, fields=fields)
        expected_state = world.world_state
        world.world_state = initial
        fused_dt, actual = world.step_with_targets([("arm", "position", values, (0,))], mask=mask, fields=fields)
        assert fused_dt == dt
        for a, b in zip(jax.tree.leaves(actual), jax.tree.leaves(expected)):
            np.testing.assert_allclose(a, b, atol=1e-7, rtol=0)
        for a, b in zip(jax.tree.leaves(world.world_state), jax.tree.leaves(expected_state)):
            np.testing.assert_allclose(a, b, atol=1e-7, rtol=0)
        committed = world.world_state
        with pytest.raises(ValueError, match="shape"):
            world.step_with_targets([("arm", "position", values, (0,)),
                                     ("arm", "position", values[:1], (0,))], mask=mask)
        assert world.world_state is committed
        device_mask = jax.device_put(mask, world.device)
        world.world_state = initial
        _, actual = world.step_with_targets([("arm", "position", values, (0,))], mask=device_mask, fields=fields)
        for a, b in zip(jax.tree.leaves(actual), jax.tree.leaves(expected)):
            np.testing.assert_allclose(a, b, atol=1e-7, rtol=0)
    finally:
        world.close()


def test_masked_host_writes_and_resets_do_not_compile_per_row_count(caplog):
    world = initialize(make_world(arm_scene(), physics="mjx", num_envs=64, seed=4))
    try:
        initial = world.state()["arm"]
        order = np.random.default_rng(4).permutation(64)
        values = np.linspace(.05, .3, 128, dtype=np.float32).reshape(64, 2)
        for k in (32, 1, 2, 3, 5, 17, 31, 30, 63, 64):
            selected = order < k
            mask = jax.device_put(selected, world.device) if k % 2 else selected
            before = world.state()["arm"]
            caplog.clear()
            with jax.log_compiles(True):
                world.reset(mask=mask)
                reset = world.world_state
                world.write_state({"arm": {"joint_pos": values[selected]}}, mask=selected)
                world.set_actuator_targets("arm", "position", -values[selected], mask=selected)
            if k != 32:  # the first iteration warms every masked write signature
                assert not [msg for msg in caplog.messages if "Compiling jit(" in msg]
            for name, value in world.func_world.state(reset)["arm"].items():
                expected = np.array(before[name], copy=True)
                expected[selected] = np.asarray(initial[name])[selected]
                np.testing.assert_array_equal(value, expected)
            compact = world.state(mask=selected)["arm"]
            np.testing.assert_array_equal(compact["joint_pos"], values[selected])
            np.testing.assert_array_equal(compact["actuator_target_pos"], -values[selected])
            np.testing.assert_array_equal(np.asarray(world.state()["arm"]["joint_pos"])[~selected],
                                          np.asarray(before["joint_pos"])[~selected])
        with pytest.raises(ValueError, match="expected packed shape"):
            world.write_state({"arm": {"joint_pos": values}}, mask=order < 3)
    finally:
        world.close()


def test_bucketed_checkpoint_packing_and_scatter_preserve_mask_and_order():
    from unienv_sim_mjx.world import _bucket_ids

    np.testing.assert_array_equal(_bucket_ids(np.array([0, 2, 4]), 7), [0, 2, 4, 7])
    np.testing.assert_array_equal(_bucket_ids(np.array([0, 1, 3, 4, 5, 6]), 7), [0, 1, 3, 4, 5, 6, 7])
    world = initialize(make_world(arm_scene(), physics="mjx", num_envs=7))
    try:
        take = np.array([True, False, True, False, False, True, False])
        checkpoint = world.state(mask=take, include_native=True)
        assert checkpoint["arm"]["joint_pos"].shape == (3, 2)
        assert world.state(mask=np.zeros(7, bool))["arm"]["joint_pos"].shape == (0, 2)
        changed = np.broadcast_to(np.array([.17, -.2], dtype=np.float32), (7, 2))
        world.write_state({"arm": {"joint_pos": changed}})
        world.write_state(checkpoint, mask=take)
        got = np.asarray(world.state()["arm"]["joint_pos"])
        np.testing.assert_array_equal(got[take], checkpoint["arm"]["joint_pos"])
        np.testing.assert_array_equal(got[~take], changed[~take])
    finally:
        world.close()



def test_native_checkpoint_rejects_float64_leaf_before_jax_narrows_it():
    from unienv_sim import NativeStateMismatch

    with jax.enable_x64(False):
        world = initialize(make_world(arm_scene(), physics="mjx", device="cpu", num_envs=2,
                                      options={"runtime_body_properties": True}))
        try:
            packet = world.native_state()
            parameters = packet["_native"]["mjx"]["parameters"]
            saved = np.array(parameters["body_mass"])
            assert saved.dtype == np.float32
            parameters["body_mass"] = saved.astype(np.float64) * 2
            assert jax.device_put(parameters["body_mass"]).dtype == np.float32
            with pytest.raises(NativeStateMismatch, match="incompatible checkpoint dtype") as exc:
                world.write_native_state(packet)
            assert exc.value.reason == "schema"
            assert exc.value.path.endswith(".parameters.body_mass")
            np.testing.assert_array_equal(world.native_state()["_native"]["mjx"]["parameters"]["body_mass"], saved)
        finally:
            world.close()


def test_mjx_warp_refuses_tactile_before_scene_freezes():
    from unienv_sim import PhysicsSpec
    from unienv_sim.errors import UnsupportedError
    from unienv_sim.nodes import TactileNode

    scene = contact_scene()
    params = dict(mount=('box', 'box'), size=(.1, .1), shape=(2, 2))
    default = make_world(scene, physics='mjx')
    assert 'Tactile' in default.capabilities.derived_sensors
    TactileNode(default, 'touch', **params)
    scene.physics = PhysicsSpec(backends={'mjx': {'adapter': {'impl': 'warp'}}})
    warp = make_world(scene, physics='mjx')
    assert not warp.scene_frozen
    with pytest.raises(UnsupportedError, match='does not provide derived Tactile') as exc:
        TactileNode(warp, 'touch', **params)
    assert exc.value.items[0].rule_id == 'sensor.unsupported'
    override = make_world(scene, physics='mjx', options={'adapter': {'impl': 'jax'}})
    assert 'Tactile' in override.capabilities.derived_sensors


def _require_mjx_warp():
    from mujoco import mjx

    try:
        has_cuda = bool(jax.devices('gpu'))
    except RuntimeError:
        has_cuda = False
    if not has_cuda or not mjx.warp.WARP_INSTALLED:
        pytest.skip('MJX-Warp requires its optional CUDA runtime')


@pytest.mark.parametrize('cone', ['elliptic', 'pyramidal'])
def test_mjx_warp_batched_contact_and_masked_reset(cone):
    _require_mjx_warp()
    world = make_world(contact_scene(), physics='mjx', num_envs=3,
        options={'impl': 'warp', 'cone': cone, 'naconmax': 96, 'njmax': 256, 'runtime_body_properties': True})
    declare_contact(world, 'box')
    try:
        initialize(world)
        pure = world.func_world
        start = pure.initial()
        contact = FuncContact(pure, 'contact', 'box')
        props = FuncBodyProperties(pure, 'box', 'mass')
        initial = props.set(start, jnp.full((3, 1), 3.), jnp.array([False, True, False]))
        moved = jax.jit(lambda st: jax.lax.fori_loop(0, 165, lambda _, s: pure.step(s)[0], st))(initial)
        force = contact.get_observation(moved)['net_force']
        np.testing.assert_allclose(force[:, 0, 2], [19.62, 29.43, 19.62], atol=.4)
        reset = pure.reset(moved, mask=jnp.array([True, False, False]))
        np.testing.assert_array_equal(reset.data.qpos[0], start.data.qpos[0])
        np.testing.assert_array_equal(reset.data.qpos[1:], moved.data.qpos[1:])
        assert np.isnan(contact.get_observation(reset)['net_force'][0]).all()
        # Warp sums matching contacts in nondeterministic float32 order.
        np.testing.assert_allclose(contact.get_observation(reset)['net_force'][1:], force[1:], rtol=1e-5, atol=1e-6)
    finally:
        world.close()


def test_mjx_warp_contact_reduces_more_than_64_matches_in_one_row():
    _require_mjx_warp()
    floor = contact_scene().objects[0]
    boxes = [ObjectSpec(f'box_{i}', asset('box.urdf'), pose=Pose((.18 * (i % 8), .19 * (i // 8), .091)))
             for i in range(40)]
    world = make_world(SceneSpec(.004, objects=[floor, *boxes]), physics='mjx', num_envs=2,
        options={'impl': 'warp', 'cone': 'elliptic', 'naconmax': 256, 'njmax': 1024})
    declare_contact(world, 'floor')
    try:
        initialize(world)
        assert world._host.nsensor == 1
        pure = world.func_world
        mask = jnp.array([False, True])
        # Keep all 160 contacts in one row: equal per-row slices of the global
        # allocation would still truncate the floor sensor in this case.
        for obj in boxes:
            world.write_state({obj.name: {'root_pose': [[*obj.pose.position[:2], .4, 1., 0., 0., 0.]]}}, mask=mask)
        stepped = jax.jit(lambda st: jax.lax.fori_loop(0, 25, lambda _, current: pure.step(current)[0], st))(world.world_state)
        contact = FuncContact(pure, 'floor_force', 'floor')
        fz = np.asarray(contact.get_observation(stepped)['net_force'])[:, :, 2].sum(axis=1)
        np.testing.assert_allclose(fz, [-40 * 2 * 9.81, 0.], atol=16.)
    finally:
        world.close()


def test_mjx_warp_contact_sensors_are_opt_in():
    _require_mjx_warp()
    world = initialize(make_world(contact_scene(), physics='mjx', options={'impl': 'warp'}))
    try:
        assert world._host.nsensor == 0
        with pytest.raises(UnienvSimError, match='declare_contact'):
            FuncContact(world.func_world, 'contact', 'box')
    finally:
        world.close()


def test_mjx_warp_steps_static_only_world():
    _require_mjx_warp()
    world = initialize(make_world(SceneSpec(.02, objects=[ObjectSpec('box', asset('box.urdf'), fixed=True)]),
                                  physics='mjx', options={'impl': 'warp'}, num_envs=2))
    try:
        before = world.state()['box']['body_pose']
        assert world.step() > 0
        np.testing.assert_array_equal(world.state()['box']['body_pose'], before)
    finally:
        world.close()


def test_jax_unimplemented_collision_pair_is_a_typed_refusal(tmp_path):
    from unienv_sim.errors import UnsupportedError

    model = tmp_path / "cylinder.xml"
    model.write_text("""<mujoco><worldbody><body name="prop"><freejoint/>
        <geom type="cylinder" size=".08 .1" mass="1"/></body></worldbody></mujoco>""")
    scene = SceneSpec(.005, objects=[ObjectSpec("table", asset("box.urdf"), fixed=True),
                                     ObjectSpec("mug", model, pose=Pose((0., 0., .3)))])
    world = make_world(scene, physics="mjx", device="cpu")
    try:
        with pytest.raises(UnsupportedError, match="impl='jax'.*CYLINDER.*collisions") as error:
            initialize(world)
        assert error.value.items[0].rule_id == "physics.mjx.model.unsupported"
        assert isinstance(error.value.__cause__, NotImplementedError)
    finally:
        world.close()


@pytest.mark.parametrize('base', ['box', 'mesh', 'hfield'])
@pytest.mark.parametrize('moving', ['cylinder', 'ellipsoid'])
def test_mjx_warp_collision_pairs_denied_by_jax(base, moving):
    _require_mjx_warp()
    # Insert the native collision shapes in stage 1, including a heightfield
    # for which the portable asset IR has no representation.
    import mujoco
    from mujoco import mjx

    assets = ('<mesh name="tet" vertex="-.3 -.3 0 .3 -.3 0 0 .3 0 0 0 .3"/>'
              '<hfield name="hill" nrow="2" ncol="2" size=".4 .4 .3 .1" elevation="0 0 0 0"/>')
    shape = {'box': 'size=".3 .3 .3" pos="0 0 -.3"', 'mesh': 'mesh="tet"', 'hfield': 'hfield="hill"'}[base]
    spec = mujoco.MjSpec.from_string(f'<mujoco><asset>{assets}</asset><worldbody>'
        f'<geom type="{base}" {shape}/><body name="hit" pos="0 0 .04"><freejoint/>'
        f'<geom type="{moving}" size=".08 .10 .08" mass="1"/></body></worldbody></mujoco>')
    with pytest.raises(NotImplementedError, match='collision'):
        mjx.put_model(spec.compile(), impl='jax')
    from unienv_sim_mjx.sensors import add_net_contact_sensors

    name, = add_net_contact_sensors(spec, ('hit',), 32, constraints=64)
    model = spec.compile()
    adr = int(model.sensor(name).adr[0])
    warp = mjx.put_model(model, impl='warp')
    initial = jax.vmap(lambda _: mjx.make_data(model, impl='warp', naconmax=32, njmax=64))(jnp.arange(2))
    solved = jax.jit(jax.vmap(lambda d: mjx.step(warp, d)))(initial)
    assert np.isfinite(solved.qvel).all()
    assert (np.linalg.norm(np.asarray(solved.sensordata)[:, adr:adr+3], axis=-1) > 1.).all()


@pytest.mark.parametrize('impl', ['jax', 'warp'])
def test_mjx_per_world_geom_margin_masks_dynamic_pair(impl):
    import mujoco
    from mujoco import mjx

    if impl == 'warp':
        _require_mjx_warp()
    native = mujoco.MjModel.from_xml_string('<mujoco><worldbody><geom type="plane" size="0 0 .1"/>'
        '<body pos="0 0 .08"><freejoint/><geom size=".1" mass="1"/></body></worldbody></mujoco>')
    model = mjx.put_model(native, impl=impl)
    kwargs = {'naconmax': 8, 'njmax': 16} if impl == 'warp' else {}
    data = jax.vmap(lambda _: mjx.make_data(native, impl=impl, **kwargs))(jnp.arange(2))
    margins = jnp.stack((model.geom_margin, model.geom_margin.at[1].set(-5.)))
    stepped = jax.jit(jax.vmap(lambda row, margin: mjx.step(model.replace(geom_margin=margin), row)))(data, margins)
    assert float(stepped.qvel[0, 2]) > 0
    assert float(stepped.qvel[1, 2]) == pytest.approx(-9.81 * native.opt.timestep, abs=1e-6)


@pytest.mark.parametrize('kind', ['rod', 'cloth', 'volume'])
def test_mjx_warp_flex_lifecycle_and_attachment(kind):
    from unienv_sim import (
        Attachment,
        ClothGrid,
        DeformableSpec,
        PhysicsSpec,
        Rod,
        VolumeGrid,
    )
    from unienv_sim.errors import UnsupportedError

    _require_mjx_warp()
    geometry = {'rod': Rod(.2, 5), 'cloth': ClothGrid((.2, .2), (3, 3)), 'volume': VolumeGrid((.2, .2, .2), (2, 2, 2))}
    mount = ObjectSpec('mount', asset('box.urdf'), fixed=True, pose=Pose((-.3, 0, .8)))
    soft = DeformableSpec('soft', kind, geometry[kind], pose=Pose((0, 0, .8)),
                          attachments=[Attachment([0], 'mount', 'box')])
    scene = SceneSpec(.002, objects=[mount], deformables=[soft], physics=PhysicsSpec(gravity=(0, 0, 0)))
    default = make_world(scene, physics='mjx')
    with pytest.raises(UnsupportedError, match='deformables'):
        default.freeze_scene()
    world = initialize(make_world(scene, physics='mjx', options={'adapter': {'impl': 'warp'}}, num_envs=2))
    try:
        initial = world.state()['soft']
        assert kind in world.capabilities.deformables
        assert not world.capabilities.native_checkpoint
        with pytest.raises(UnsupportedError, match='batch-global'):
            world.state(mask=[False, True], include_native=True)
        with pytest.raises(UnsupportedError, match='batch-global'):
            world.write_state({'_native': {'mjx': {}}}, mask=[False, True])
        mask = np.array([False, True])
        moved = initial['vertex_pos'][1:] + jnp.array([.0, .03, .0])
        world.write_state({'soft': {'vertex_pos': moved}}, mask=mask)
        np.testing.assert_allclose(world.state(mask)['soft']['vertex_pos'], moved, atol=1e-7)
        np.testing.assert_array_equal(world.state()['soft']['vertex_pos'][0], initial['vertex_pos'][0])
        world.reset(mask=mask)
        np.testing.assert_allclose(world.state()['soft']['vertex_pos'], initial['vertex_pos'], atol=1e-7)
        world.write_state({'mount': {'root_pose': [[-.3, .03, .8, 1, 0, 0, 0]]}}, mask=mask)
        pure = world.func_world
        final = jax.jit(lambda st: jax.lax.fori_loop(0, 70, lambda _, s: pure.step(s)[0], st))(world.native[1])
        positions = pure.state(final)['soft']['vertex_pos']
        np.testing.assert_allclose(positions[:, 0] - initial['vertex_pos'][:, 0], [[0, 0, 0], [0, .03, 0]], atol=.008)
    finally:
        world.close()


def test_mjx_warp_native_renderer_produces_rgb_and_metric_depth():
    _require_mjx_warp()
    import mujoco
    from mujoco import mjx

    model = mujoco.MjModel.from_xml_string('''<mujoco><worldbody>
      <camera name="camera" pos="0 0 2" resolution="24 16"/>
      <light pos="0 0 2" diffuse="1 1 1"/>
      <geom type="box" size=".25 .25 .25" rgba="1 .3 .1 1"/>
    </worldbody></mujoco>''')
    warp = mjx.put_model(model, impl='warp')
    initial = jax.vmap(lambda _: mjx.make_data(model, impl='warp'))(jnp.arange(2))
    ctx = mjx.create_render_context(model, nworld=2, devices=['cuda:0'], cam_res=(24, 16),
                                    render_rgb=[True], render_depth=[True])

    @jax.jit
    def draw(data, context):
        data = jax.vmap(lambda d: mjx.forward(warp, d))(data)
        data = mjx.refit_bvh(warp, data, context)
        rgb, depth, _ = mjx.render(warp, data, context)
        return mjx.get_rgb(context, 0, rgb), depth.reshape(2, 16, 24)

    rgb, depth = (np.asarray(x) for x in draw(initial, ctx.pytree()))
    assert (rgb[:, 8, 12, 0] > rgb[:, 8, 12, 2] + .1).all()
    np.testing.assert_allclose(depth[:, 8, 12], 1.75, atol=.01)


def test_mjx_warp_public_render_context_clips_model_wide():
    """The native 4.1 renderer traverses past geometry in front of znear."""
    _require_mjx_warp()
    import mujoco
    from mujoco import mjx

    host = mujoco.MjModel.from_xml_string('''<mujoco>
      <statistic extent="1"/><visual><map znear=".5" zfar="3"/></visual>
      <worldbody>
        <camera name="camera" pos="0 0 2" resolution="24 16"/>
        <geom name="foreground" type="box" size=".1 .1 .05" pos="0 0 1.8"/>
        <geom name="target" type="box" size=".25 .25 .25"/>
      </worldbody>
    </mujoco>''')
    model = mjx.put_model(host, impl='warp')
    rows = jax.vmap(lambda _: mjx.make_data(host, impl='warp'))(jnp.arange(2))
    ctx = mjx.create_render_context(host, nworld=2, devices=['cuda:0'],
                                    render_rgb=False, render_depth=True)

    @jax.jit
    def draw(data, context):
        data = jax.vmap(lambda d: mjx.forward(model, d))(data)
        data = mjx.refit_bvh(model, data, context)
        _, depth, _ = mjx.render(model, data, context)
        return depth.reshape(2, 16, 24)

    assert host.vis.map.znear * host.stat.extent == pytest.approx(.5)
    # The foreground at .15 m is ignored rather than masking the target.
    np.testing.assert_allclose(draw(rows, ctx.pytree())[:, 8, 12], 1.75, atol=.01)
    host.vis.map.zfar = 1.
    far_ctx = mjx.create_render_context(host, nworld=2, devices=['cuda:0'],
                                        render_rgb=False, render_depth=True)
    np.testing.assert_array_equal(draw(rows, far_ctx.pytree())[:, 8, 12], 0.)


@pytest.mark.parametrize('impl,x64', [('jax', True), ('jax', False), ('warp', False)])
@pytest.mark.parametrize('source', ['authored', 'sampled', 'component'])
def test_mjx_portable_direct_restitution(impl, x64, source):
    """Exercise the compiled asset and both parameter-edit paths, not raw MJX."""
    from unienv_sim import Asset, Choice, PhysicsSpec
    from unienv_sim.assets.ir import (
        AssetIR,
        CollisionGeom,
        ContactParams,
        Inertial,
        Link,
        Plane,
        Sphere,
    )

    if impl == 'warp':
        _require_mjx_warp()
    coefficients = np.array([.1, .2, .5, .8, .9, .95, .99])
    dt = .002

    def obj(name, shape, coefficient=None, sampled=None, fixed=False):
        link = Link(name, None if fixed else Inertial(1., inertia=(.02, .02, .02, 0., 0., 0.)),
                    collisions=(CollisionGeom(name, shape, contact=ContactParams(friction=.01,
                                                                                 restitution=coefficient)),))
        return ObjectSpec(name, Asset(AssetIR(name, name, (link,))), fixed=fixed, restitution=sampled)

    # The ground's canonical zero restitution mixes with the sphere via max(e).
    # Test authored retiming once; the functional batch spans the full range.
    groups = [[.95]] if source == 'authored' else [coefficients]
    with jax.enable_x64(x64):
        for batch in groups:
            scene = SceneSpec(.008, physics=PhysicsSpec(gravity=(0., 0., 0.)), objects=[
                obj('ground', Plane((2., 2.)), coefficient=0., fixed=True),
                obj('impact', Sphere(.1), coefficient=batch[0] if source == 'authored' else None,
                    sampled=Choice(coefficients) if source == 'sampled' else None)])
            world = initialize(make_world(scene, physics='mjx', num_envs=len(batch),
                                          options={'impl': impl, 'timestep': dt, 'cone': 'elliptic',
                                                   'runtime_body_properties': source == 'component',
                                                   'option': {'tolerance': 1e-10}}))
            try:
                if source == 'component':
                    pure = world.func_world
                    props = FuncBodyProperties(pure, 'impact', 'restitution')
                    world.world_state = props.set(world.world_state, jnp.asarray(batch)[:, None])
                expected = world.sampled_scene().values['impact']['restitution'] if source == 'sampled' else batch
                if source != 'component':
                    decision, = [d for d in world.build_report()['decisions'] if d['feature'] == 'physics.restitution']
                    assert decision['category'] == 'mapped'
                params = world.world_state.parameters
                if source == 'authored':
                    native = world.func_world.model
                    params = {k: np.asarray(getattr(native, k)).reshape(1, world.host_model.ngeom, -1)
                              for k in ('geom_solref', 'geom_solimp')}
                collider = np.flatnonzero(world.host_model.geom_bodyid == world.index['impact'].native_body_ids[0])
                np.testing.assert_allclose(np.asarray(params['geom_solref'])[:, collider, 0], -3000.)
                e = np.asarray(expected)
                damping = -(1 + e - .4 * np.maximum(e - .9, 0.) - 1500 * dt**2) / dt
                np.testing.assert_allclose(np.asarray(params['geom_solref'])[:, collider[0], 1], damping, rtol=2e-7)
                np.testing.assert_allclose(np.asarray(params['geom_solimp'])[:, collider[0], :3],
                                           np.tile([.995, .995, .001], (len(batch), 1)))
                world.write_state({'impact': {'root_pose': np.tile([0., 0., .101, 1., 0., 0., 0.], (len(batch), 1)),
                                              'root_twist': np.tile([0., 0., -1., 0., 0., 0.], (len(batch), 1))}})
                world.step()
                world.step()
                ratios = host(world.state()['impact']['root_twist'])[:, 2]
                assert np.isfinite(ratios).all()
                np.testing.assert_allclose(ratios, e - .4 * np.maximum(e - .9, 0.), atol=.025, rtol=0.)
                np.testing.assert_allclose(ratios, e, atol=.055, rtol=0.)
            finally:
                world.close()


@pytest.mark.parametrize('impl', ['jax', 'warp'])
@pytest.mark.parametrize('cone', ['elliptic', 'pyramidal'])
def test_mjx_real_inertia_box_restitution(impl, cone):
    import runpy
    from pathlib import Path

    if impl == 'warp':
        _require_mjx_warp()
    suite = Path(__file__).resolve().parents[2] / 'unienv-sim-mujoco/tests/test_direct_restitution.py'
    # Newton's pyramidal float32 solve on JAX/CPU is already an approximation
    # (this box can return 1.09 at e=.99). Test the realistic-inertia impact
    # across the full e range on the documented double-precision JAX route;
    # the existing portable mapping test covers float32 and its report.
    with jax.enable_x64(impl == 'jax' and cone == 'pyramidal'):
        runpy.run_path(str(suite))['test_direct_restitution_batched_impact'](f'mjx.{impl}', 'box', 0., .001, cone)


@pytest.mark.parametrize("impl,explicit,expected", [("jax", None, False), ("warp", None, True), ("warp", False, False)])
def test_world_debug_only_enables_warp_solver_checks(impl, explicit, expected):
    if impl == "warp":
        _require_mjx_warp()
    adapter = {"impl": impl}
    if explicit is not None:
        adapter["debug_checks"] = explicit
    world = initialize(make_world(arm_scene(), physics="mjx", debug=True, options={"adapter": adapter}))
    try:
        assert world.func_world.debug_checks is expected
    finally:
        world.close()


@pytest.mark.parametrize('debug', [False, True])
def test_mjx_warp_debug_state_checks_are_opt_in(debug):
    import runpy
    from pathlib import Path

    _require_mjx_warp()
    suite = Path(__file__).resolve().parents[2] / 'unienv-sim-mujoco/tests/test_direct_restitution.py'
    runpy.run_path(str(suite))['check_debug_state']('mjx', debug)


def test_mjx_warp_masked_mass_recomputes_only_edited_rows(monkeypatch):
    from copy import copy

    import mujoco

    _require_mjx_warp()
    world = initialize(make_world(arm_scene(), physics='mjx', num_envs=32, options={'impl': 'warp', 'runtime_body_properties': True}))
    try:
        pure = world.func_world
        state = pure.initial()
        props = FuncBodyProperties(pure, 'arm', 'mass')
        calls = []
        set_const = mujoco.mj_setConst

        def observe(model, data):
            calls.append(1)
            set_const(model, data)

        monkeypatch.setattr(mujoco, 'mj_setConst', observe)
        mask = np.arange(32) == 10
        edited = props.set(state, props.get(state) * 1.5, mask)
        output = np.asarray(edited.parameters['dof_invweight0'])
        assert len(calls) == 1
        np.testing.assert_array_equal(output[~mask], np.asarray(state.parameters['dof_invweight0'])[~mask])
        native = copy(pure.host_template)
        for name in ('body_mass', 'body_inertia'):
            getattr(native, name)[:] = np.asarray(edited.parameters[name])[10]
        set_const(native, mujoco.MjData(native))
        np.testing.assert_allclose(output[10], native.dof_invweight0, rtol=1e-6)
    finally:
        world.close()


@pytest.mark.parametrize('batch', [1, 8])
def test_bounded_position_constraint_audit_matches_fused_rows(monkeypatch, batch):
    from types import SimpleNamespace

    import mujoco
    from mujoco import mjx
    from unienv_sim_mjx import _position_audit
    from unienv_sim_mjx._upstream import audit_position_constraints, data_field

    monkeypatch.setattr(_position_audit, '_COLLISION_BATCH', batch)
    host_model = mujoco.MjModel.from_xml_string('''<mujoco><worldbody>
        <geom type="plane" size="1 1 0.1"/>
        <body name="base" pos="0 0 .04">
          <freejoint/><geom type="box" size=".05 .05 .05"/>
          <body name="tip" pos=".1 0 0">
            <joint name="tip_joint" limited="true" range="-30 30"/>
            <geom type="sphere" size=".01"/>
          </body>
        </body>
        </worldbody></mujoco>''')
    model = mjx.put_model(host_model, impl="jax")
    first = mjx.make_data(model)
    second = first.replace(qpos=first.qpos.at[2].set(.1))
    state = SimpleNamespace(data=jax.tree.map(lambda a, b: jnp.stack((a, b)), first, second), parameters={})
    fields = ("efc_type", "efc_J", "efc_D", "efc_pos", "efc_frictionloss")

    def rows(d):
        d = mjx.fwd_position(model, d)
        return tuple(data_field(d, name) for name in fields)

    fused = jax.jit(rows)(first)
    eager = audit_position_constraints(lambda _data, _params: model, state)
    assert np.any(np.asarray(fused[3]) < 0.)  # The first world has real penetrating contacts.
    np.testing.assert_array_equal(eager[0], fused[0])
    for actual, expected in zip(eager[1:], fused[1:]):
        assert actual.dtype == expected.dtype and actual.shape == expected.shape
        np.testing.assert_allclose(actual, expected, rtol=1e-6, atol=1e-7)


def test_mjx_derived_data_rejects_unverified_wheels(monkeypatch):
    from unienv_sim.errors import UnienvSimError
    from unienv_sim_mjx import _upstream

    monkeypatch.setattr(_upstream, 'version', lambda _: '4.3.0')
    _upstream._supported_data_layout.cache_clear()
    try:
        with pytest.raises(UnienvSimError, match='only for mujoco-mjx >=4.1.0,<4.3'):
            _upstream.derived_data(object(), 'contact')
    finally:
        _upstream._supported_data_layout.cache_clear()


def test_jax_missing_convex_edges_are_distinct_from_unknown_layout():
    from unienv_sim_mjx._upstream import _check_normal_shape

    _check_normal_shape('mug', 'edge_face_normal', (12, 2, 3))
    with pytest.raises(NotImplementedError, match="no edge face normals for 'mug'"):
        _check_normal_shape('mug', 'edge_face_normal', (0,))
    with pytest.raises(ValueError, match='unknown normal shape'):
        _check_normal_shape('mug', 'edge_face_normal', (12, 2, 4))


def test_active_contacts_exclude_capstan_friction(monkeypatch):
    from unienv_sim_mjx import _upstream

    rows = {'efc_type': np.array([4, 5, 6, 7, 8, 6]), 'efc_J': np.ones((1, 6, 1))}
    rows['efc_J'][0, -1] = 0  # padding
    monkeypatch.setattr(_upstream, 'data_field', lambda data, key: data[key])
    assert _upstream.audit_active_contacts(rows)['active_contacts'] == 3


@pytest.mark.parametrize('impl', ['jax', 'warp'])
def test_scheduled_targets_reuse_trace(monkeypatch, impl):
    from functools import wraps
    from unienv_sim.conformance.helpers import check_target_schedule
    from unienv_sim_mjx.functional import MjxFuncWorld

    if impl == 'warp':
        _require_mjx_warp()
    traces = []
    tick = MjxFuncWorld._scheduled_tick

    @wraps(tick)
    def trace(self, state, controls, *args):
        traces.append(controls)
        return tick(self, state, controls, *args)

    monkeypatch.setattr(MjxFuncWorld, '_scheduled_tick', trace)
    world = initialize(make_world(arm_scene(), physics='mjx', num_envs=2,
                                  options={'adapter': {'impl': impl, 'substeps': 2}}))
    try:
        check_target_schedule(world)
        assert len(traces) == 1
    finally:
        world.close()
