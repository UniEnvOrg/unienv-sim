"""An L2 checkpoint must restore integration memory, not just the displayed L1 pose."""

import numpy as np
import pytest

from unienv_sim.plugins import get_backend, resolve_component
from unienv_sim.scene.native import NativeElement
from unienv_sim.state import fields as f

from .scenes import arm_scene, assert_close, assert_equal, host, initialize


def _assert_tree(a, b, *, atol=0):
    assert a.keys() == b.keys()
    for k, x in a.items():
        if isinstance(x, dict):
            _assert_tree(x, b[k], atol=atol)
        elif not atol or host(x).dtype.kind != "f":
            assert_equal(x, b[k], err_msg=k)
        else:
            assert_close(x, b[k], atol=atol, rtol=atol, err_msg=k)


def test_native_checkpoint_branch(create_world, sim_backend, physics):
    if "mujoco" not in get_backend(sim_backend).families or not physics.capabilities.native_checkpoint:
        pytest.skip("native checkpoints not claimed")
    options = {"runtime_body_properties": True} if sim_backend in {"mujoco", "mjwarp", "mjx"} else {}
    world = create_world(arm_scene(), num_envs=2, options=options)

    def filtered_servo(ctx, element):
        # Add an unbound native actuator to exercise activation memory without
        # claiming that this transmission is part of the portable control API.
        from mujoco import mjtDyn, mjtTrn

        spec = ctx.builder
        drive = next(a for a in spec.actuators if a.name.endswith("raise"))
        native = spec.add_actuator(name="filtered", target=drive.target, trntype=mjtTrn.mjTRN_JOINT,
                                   dyntype=mjtDyn.mjDYN_FILTEREXACT, ctrllimited=True, ctrlrange=(.2, 1))
        native.dynprm[0] = .04
        native.gainprm[0] = 1.

    world.scene.add(NativeElement("filter", f"{sim_backend}:physics", "filter", callback=filtered_servo))
    initialize(world)
    props = resolve_component(sim_backend, "BodyProperties")(world, "props")
    mask = np.array([True, False])
    other = ~mask
    world.set_actuator_targets("arm", "position", [[.9], [-.6]], actuator_ids=[1])
    for _ in range(5):
        world.step()
    original_mass = props.get("arm", "mass", mask)
    saved = world.state(mask, include_native=True)
    all_saved = world.state(include_native=True)
    assert f.NATIVE not in world.state()  # portable state reads never copy solver buffers
    for _ in range(7):
        world.step()
    reference = world.state(mask, include_native=True)
    world.write_state(all_saved)
    for _ in range(7):
        world.step()
    # Warp's contact/constraint assembly can change floating-point reduction order.
    atol = 2e-5 if physics.capabilities.deterministic == "none" else 0
    _assert_tree(world.state(mask, include_native=True), reference, atol=atol)

    props.set("arm", "mass", original_mass * 1.7, mask)
    world.set_actuator_targets("arm", "position", [[-1.]], actuator_ids=[1], mask=mask)
    for _ in range(4):
        world.step()
    assert np.max(np.abs(host(world.state(mask)["arm"][f.JOINT_POS]) - host(reference["arm"][f.JOINT_POS]))) > 1e-3
    untouched = world.state(other, include_native=True)
    world.write_state(saved, mask)
    assert_equal(props.get("arm", "mass", mask), original_mass)
    _assert_tree(world.state(other, include_native=True), untouched)
    _assert_tree(world.state(mask, include_native=True), saved, atol=atol)
    for _ in range(7):
        world.step()
    _assert_tree(world.state(mask, include_native=True), reference, atol=atol)

    empty = np.zeros(2, bool)
    world.write_state(world.state(empty, include_native=True), empty)
    initialize(world)
    before = world.state(include_native=True)
    malformed = world.native_state()
    malformed[f.NATIVE][sim_backend].pop("integration")
    from unienv_sim import NativeStateMismatch

    with pytest.raises(NativeStateMismatch, match="incompatible checkpoint keys"):
        world.write_native_state(malformed)
    _assert_tree(world.state(include_native=True), before)
    world.write_state(all_saved)
    _assert_tree(world.state(), {key: value for key, value in all_saved.items() if key != f.NATIVE})

    # The filtered actuator deliberately has real activation history. Zeroing
    # it leaves the current L0/L1 alone but must change the next integration.
    from mujoco import mj_stateSize, mjtState

    world.step()
    expected_velocity = host(world.state()["arm"][f.JOINT_VEL]).copy()
    edited = world.native_state()
    packet = edited[f.NATIVE][sim_backend]
    original = all_saved[f.NATIVE][sim_backend]
    if sim_backend == "mujoco":
        packed = host(original["integration"]).copy()
        prefix = sum(mj_stateSize(world.host_model, flag) for flag in (mjtState.mjSTATE_TIME, mjtState.mjSTATE_QPOS, mjtState.mjSTATE_QVEL))
        activation = packed[:, prefix:prefix + world.host_model.na]
        assert np.any(activation != 0)
        activation.fill(0.)
        packet.update(original, integration=packed)
    else:
        integration = dict(original["integration"])
        activation = host(integration["act"])
        assert np.any(activation != 0)
        integration["act"] = np.zeros_like(activation)
        packet.update(original, integration=integration)
    world.write_native_state(edited)
    world.step()
    assert np.max(np.abs(host(world.state()["arm"][f.JOINT_VEL]) - expected_velocity)) > 1e-6


def test_native_checkpoint_refuses_sleeping(create_world, sim_backend):
    if sim_backend not in {"mujoco", "mjwarp"}:
        pytest.skip("MuJoCo-family sleeping checkpoint refusal")
    from unienv_sim.errors import UnsupportedError

    world = initialize(create_world(arm_scene(), num_envs=2, options={"option": {"enableflags": ["sleep"]}}))
    with pytest.raises(UnsupportedError, match="sleeping") as refused:
        world.native_state()
    assert refused.value.items[0].rule_id == "world.native.state"


def test_native_checkpoint_validates_schema(create_world, sim_backend, physics):
    if "mujoco" not in get_backend(sim_backend).families or not physics.capabilities.native_checkpoint:
        pytest.skip("MuJoCo-family native leaves")
    from dataclasses import replace

    from unienv_sim import NativeStateMismatch, ObjectSlot, ObjectSpec

    from .scenes import asset

    slot = ObjectSlot("options", [ObjectSpec("a", asset("box.urdf")), ObjectSpec("b", asset("box.urdf"))],
                      p=[1., 0.], mode="reload" if sim_backend == "mjx" else "park")
    options = {"runtime_body_properties": True} if sim_backend in {"mujoco", "mjwarp", "mjx"} else {}
    world = initialize(create_world(replace(arm_scene(), slots=[slot]), num_envs=2, options=options))
    before = world.native_state()
    assert "fingerprint" not in world.native_state_space.metadata
    assert not {"model", "version"} & before[f.NATIVE][sim_backend].keys()

    def replace_leaf(packet, path, change):
        group = packet[f.NATIVE][sim_backend]
        for part in path[:-1]:
            group = group[part]
        group[path[-1]] = change(host(group[path[-1]]).copy())

    params = ("parameters", "body_mass")
    invalid = [(params, lambda a: a[..., :-1], "schema"),
               (params, lambda a: a.astype(np.int32), "schema")]
    if sim_backend in ("mujoco", "mjwarp"):
        invalid.extend([(("choices", "options"), lambda a: np.full_like(a, 99), "index"),
                        (("choices", "options"), lambda a: np.full_like(a, -3), "index")])
    for path, change, reason in invalid:
        packet = world.native_state()
        replace_leaf(packet, path, change)
        with pytest.raises(NativeStateMismatch) as refused:
            world.write_native_state(packet)
        assert refused.value.reason == reason and refused.value.path.endswith(".".join(path))
        _assert_tree(world.native_state(), before)

    # Non-physical floats in fields that are not indices are passed through.
    space = world.state_space["arm"][f.ACTUATOR_TARGET_POS]
    world._controller_state.register("arm", "raw", space, world.backend.zeros(space.shape, dtype=space.dtype,
                                                                            device=world.device))
    packet = world.native_state()
    replace_leaf(packet, ("controllers", "arm", "raw"), lambda a: np.full_like(a, np.nan))
    world.write_native_state(packet)
    assert np.isnan(host(world.native_state()[f.NATIVE][sim_backend]["controllers"]["arm"]["raw"])).all()


def test_mjwarp_native_checkpoint_accepts_different_capacity_with_same_schema(create_world, sim_backend):
    if sim_backend != "mjwarp":
        pytest.skip("MJWarp capacity options")
    from .scenes import contact_scene

    source = initialize(create_world(contact_scene(), num_envs=2, options={"njmax": 6}))
    target = initialize(create_world(contact_scene(), num_envs=2))
    target.write_native_state(source.native_state())
    _assert_tree(target.state(), source.state())


def test_native_checkpoint_cross_process(sim_backend, physics, tmp_path):
    if "mujoco" not in get_backend(sim_backend).families or not physics.capabilities.native_checkpoint:
        pytest.skip("native checkpoint process fixture uses MuJoCo-family sensors")
    import subprocess
    import sys

    path = str(tmp_path / "checkpoint.npz")
    for mode in ("capture", "restore"):
        result = subprocess.run([sys.executable, "-m", "unienv_sim.conformance._native_state_process", mode,
                                 sim_backend, path], capture_output=True, text=True, timeout=240., check=False)
        assert result.returncode == 0, result.stdout + result.stderr


def test_native_batch_checkpoint(create_world, sim_backend, physics, record_property):
    if not physics.capabilities.native_batch_checkpoint:
        pytest.skip("no separate whole-batch-only checkpoint contract declared")
    from dataclasses import replace

    from unienv_sim.errors import UnsupportedError

    from .parity_evidence import claim
    from .scenes import contact_scene

    world = initialize(create_world(replace(contact_scene(), robots=arm_scene().robots), num_envs=2))
    template = world.state_space["arm"][f.ACTUATOR_TARGET_POS]
    controller = world.backend.zeros(template.shape, dtype=template.dtype, device=world.device)
    world._controller_state.register("arm", "fixture", template, controller)
    world.set_actuator_targets("arm", "position", [[.8], [-.6]], actuator_ids=[1])
    for _ in range(40):
        world.step()
    saved = world.state(include_native=True)
    mask = np.array([True, False])
    with pytest.raises(UnsupportedError):
        world.state(mask, include_native=True)
    with pytest.raises(UnsupportedError):
        world.write_state({f.NATIVE: saved[f.NATIVE]}, mask)
    _assert_tree(world.state(include_native=True), saved)
    for _ in range(20):
        world.step()
    expected = world.state()
    world.set_actuator_targets("arm", "position", [[-.4], [.4]], actuator_ids=[1])
    world.write_state({"arm": {f.CONTROLLER: {"fixture": controller + 1.}}})
    if sim_backend == "genesis" and str(world.device).startswith("cuda"):
        # The previous Genesis layout captured this upstream host flag on CUDA.
        scene_state = saved[f.NATIVE]["genesis"]["batch"]["scene"]
        assert scene_state["modified"].device.type == "cpu"
        scene_state["modified"] = scene_state["modified"].to(world.device)
    world.write_state({f.NATIVE: saved[f.NATIVE]})
    _assert_tree(world.state(), {k: v for k, v in saved.items() if k != f.NATIVE})
    for _ in range(20):
        world.step()
    _assert_tree(world.state(), expected)
    record_property("parity", [claim(f"{sim_backend}:physics", "adapter.batch_checkpoint", "native")])


def test_genesis_native_checkpoint_cross_process(sim_backend, physics, tmp_path, record_property):
    if sim_backend != "genesis" or not physics.capabilities.native_batch_checkpoint:
        pytest.skip("Genesis whole-batch checkpoint only")
    import os
    import subprocess
    import sys

    from .parity_evidence import claim

    path = str(tmp_path / "genesis.npz")
    device = os.environ.get("UNIENV_GENESIS_TEST_DEVICE", "cpu")
    for mode in ("capture", "restore", "different_model", "different_batch"):
        result = subprocess.run([sys.executable, "-m", "unienv_sim.conformance._genesis_checkpoint_process",
                                 mode, path, device], capture_output=True, text=True, timeout=240., check=False)
        assert result.returncode == 0, f"{mode}: {result.stdout}{result.stderr}"
    record_property("parity", [claim("genesis:physics", "adapter.batch_checkpoint", "native")])
