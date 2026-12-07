import numpy as np
import pytest

from unienv_interface.remote import RemoteError

from unienv_sim import HostConfig, make_world
from unienv_sim.conformance.scenes import arm_scene, initialize
from unienv_sim.conformance.test_render import _projection_scene


def test_remote_world_state_and_masked_writes():
    pytest.importorskip("mujoco")
    scene = arm_scene()
    w = make_world(scene, physics="mujoco", num_envs=3, physics_host=HostConfig())
    proc = w._session.process
    try:
        initialize(w)
        mask = np.array([False, True, False])
        assert w.index["arm"].joint_names == ("shoulder", "elbow")
        w.write_state({"arm": {"joint_pos": [[.1, .2]]}}, mask)
        np.testing.assert_allclose(w.state(mask)["arm"]["joint_pos"], [[.1, .2]])
        state = w.state()["arm"]["joint_pos"]
        np.testing.assert_allclose(state[0], state[2])
        w.reset(mask=mask)
        np.testing.assert_allclose(w.state(mask)["arm"]["joint_pos"], state[:1])
        assert w.step() == w.world_timestep
    finally:
        w.close()
        w.close()
    assert proc.returncode == 0


def test_split_remote_render_mask_and_labels():
    scene = _projection_scene("reference-camera", ("depth", "seg_link"))
    world = make_world(scene, physics="reference", render="reference-camera", num_envs=3,
                       render_mask=np.array([False, True, False]), render_host=HostConfig(),
                       render_options={"reference-camera": {"graphics": "numpy", "device": "cpu"}})
    proc = world.render_pipeline.renderers["reference-camera"]._session.process
    try:
        initialize(world)
        images = world.render_pipeline.render(["camera"])["camera"]
        assert images["depth"].shape == (1, 80, 112)
        assert images["seg_link"].dtype == np.int32
        metadata = world.render_pipeline.output_metadata("camera", "depth")
        assert (metadata["render_api"], metadata["render_device"], metadata["render_gpu"]) == ("numpy", "cpu", None)
        assert set(np.unique(images["seg_link"])) <= {0, 1, 2}
    finally:
        world.close()
    assert proc.returncode == 0


def test_host_constructor_failure_includes_remote_traceback():
    with pytest.raises(RemoteError, match="unexpected_option") as err:
        make_world(arm_scene(), physics="reference", options={"unexpected_option": True}, physics_host=HostConfig())
    assert "Traceback" in str(err.value)


def test_attach_single_lease_then_reopen(tmp_path):
    import subprocess
    import sys
    from time import monotonic, sleep

    ready = tmp_path / "ready"
    proc = subprocess.Popen([sys.executable, "-m", "unienv_sim", "host", "reference",
                             "--ready-file", str(ready), "--parent-stdin"], stdin=subprocess.PIPE)
    deadline = monotonic() + 15
    try:
        while not ready.is_file():
            assert proc.poll() is None and monotonic() < deadline, "attached server failed to start"
            sleep(.02)
        address = HostConfig(address=ready.read_text().strip(), call_timeout=10)
        first = make_world(arm_scene(), physics="reference", physics_host=address)
        try:
            with pytest.raises(RemoteError, match="already owns a simulator"):
                make_world(arm_scene(), physics="reference", physics_host=address)
        finally:
            first.close()
        second = make_world(arm_scene(), physics="reference", physics_host=address)
        try:
            initialize(second)
            assert second.state()["arm"]["root_pose"].shape == (1, 7)
        finally:
            second.close()
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
    assert proc.returncode == 0


def test_remote_world_returns_effective_asset_scale():
    from unienv_sim import ObjectSpec, SceneSpec
    from unienv_sim.conformance.scenes import asset

    pytest.importorskip("mujoco")
    unit = asset("box.urdf")
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("box", unit, scale=2.)]), physics="mujoco",
                       physics_host=HostConfig())
    try:
        initialize(world)
        assert world.asset_ir("box").links[0].visuals[0].geometry.size == tuple(
            2 * v for v in unit.ir.links[0].visuals[0].geometry.size)
    finally:
        world.close()


def test_host_functional_mjx_as_stateful_world():
    from unienv_sim.plugins import backends

    if "mjx" not in backends():
        pytest.skip("MJX plugin not installed")
    pytest.importorskip("mujoco.mjx")
    w = make_world(arm_scene(), physics="mjx", num_envs=2, device="cpu",
                   physics_host=HostConfig(call_timeout=120.))
    try:
        initialize(w)
        mask = np.array([True, False])
        initial = w.state()["arm"]["joint_pos"].copy()
        w.write_state({"arm": {"joint_pos": [[.1, .2]]}}, mask=mask)
        np.testing.assert_allclose(w.state(mask)["arm"]["joint_pos"], [[.1, .2]])
        w.step()
        assert np.isfinite(w.state()["arm"]["joint_pos"]).all()
        w.reset(mask=mask)
        np.testing.assert_allclose(w.state(mask)["arm"]["joint_pos"], initial[:1])
    finally:
        w.close()


def test_remote_rejects_unavailable_drawing_device_on_host():
    scene = _projection_scene("reference-camera", ("rgb",))
    with pytest.raises(RemoteError, match="available here: numpy/cpu") as err:
        make_world(scene, physics="reference", render="reference-camera", render_host=HostConfig(),
                   render_options={"reference-camera": {"device": "gpu:vulkan"}})
    assert err.value.type == "GraphicsUnavailable"
