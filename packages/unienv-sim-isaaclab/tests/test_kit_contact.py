"""Kit compound contact margins: cold admission tests and an opt-in pinned drop."""
import os
from types import SimpleNamespace

import numpy as np
import pytest


def test_kit_contact_floor_option():
    from unienv_sim_isaaclab._native_options import KIT_CONTACT_FLOOR as key
    from unienv_sim_isaaclab._native_options import adapter_keys, kit_contact_floor

    assert key in adapter_keys("isaaclab")
    for other in ("isaaclab-newton", "ovphysx"):
        assert key not in adapter_keys(other)
    assert kit_contact_floor({}) == .002
    for value in (0, .003):
        assert kit_contact_floor({key: value}) == value
    for value in (-.001, True, "1", float("nan"), float("inf")):
        with pytest.raises(ValueError, match=key):
            kit_contact_floor({key: value})


def test_kit_contact_floor_requires_all_shapes():
    pytest.importorskip("pxr.UsdPhysics")
    from pxr import Sdf, Usd, UsdGeom, UsdPhysics
    from unienv_sim_isaaclab._kit_contact import _eligible

    stage = Usd.Stage.CreateInMemory()
    root = UsdGeom.Xform.Define(stage, "/Body").GetPrim()
    body = UsdPhysics.RigidBodyAPI.Apply(root)
    for name in ("A", "B"):
        mesh = UsdGeom.Mesh.Define(stage, f"/Body/{name}").GetPrim()
        collision = UsdPhysics.CollisionAPI.Apply(mesh)
        approx = UsdPhysics.MeshCollisionAPI.Apply(mesh).CreateApproximationAttr("convexHull")
    assert _eligible(root, 2) and not _eligible(root, 3)
    body.CreateKinematicEnabledAttr(True)
    assert not _eligible(root, 2)
    body.GetKinematicEnabledAttr().Set(False)
    collision.CreateCollisionEnabledAttr(False)
    assert not _eligible(root, 2) and not _eligible(root, 1)
    collision.GetCollisionEnabledAttr().Set(True)
    approx.Set("convexDecomposition")
    assert not _eligible(root, 2)
    approx.Set("convexHull")
    assert _eligible(root, 2)
    mesh.CreateAttribute("physxCollision:contactOffset", Sdf.ValueTypeNames.Float).Set(.001)
    assert not _eligible(root, 2)


def test_kit_contact_floor_preserves_larger_values(monkeypatch):
    wp = pytest.importorskip("warp")
    from unienv_sim_isaaclab import _kit_contact

    class View:
        prim_paths = ("/A", "/B")
        count = max_shapes = 2

        def get_contact_offsets(self):
            return wp.array([[.001, .004], [.003, .0005]], dtype=wp.float32, device="cpu")

        def set_contact_offsets(self, offsets, indices):
            self.updated = offsets.numpy(), indices.numpy()

    stage = SimpleNamespace(GetPrimAtPath=lambda path: path)
    view = View()
    monkeypatch.setattr(_kit_contact, "_eligible", lambda path, count: path == "/A")
    _kit_contact.apply_convex_floor(stage, view, .002)
    assert not hasattr(view, "updated")
    monkeypatch.setattr(_kit_contact, "_eligible", lambda path, count: True)
    _kit_contact.apply_convex_floor(stage, view, .002)
    offsets, ids = view.updated
    np.testing.assert_allclose(offsets, [[.002, .004], [.003, .002]])
    np.testing.assert_array_equal(ids, [0, 1])


@pytest.mark.gpu
@pytest.mark.kit
def test_kit_kitchen_mug_drop(isaac_backend, isaac_world, monkeypatch):
    """Prime the release cache, then run this test in its own Kit process."""
    if not os.getenv("UNIENV_TEST_KIT_ROOM"):
        pytest.skip("Set UNIENV_TEST_KIT_ROOM=1 with kitchen_0@0.4.0 and its pins cached")
    from unienv_sim import SceneSpec
    from unienv_sim.plugins.registry import get_backend, load_symbol
    from unienv_sim_collection.scenes import build_room

    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("UNIENV_SIM_ASSETS_STRICT", "1")
    ref = ("hf://UniEnvOrg/unienv-sim-assets/layouts/kitchen_0@0.4.0"
           "#sha256:8e5ab6981c85587ebebad5adf5e7988229762b2475a9b18ee41a845d8efdd2cc")
    world = isaac_world(SceneSpec(.005), physics=isaac_backend, device="cuda", num_envs=1, render=False, seed=1)
    load_symbol(get_backend(isaac_backend).prepare_assets)(device="cuda:0")
    build_room(world, ref)
    world.reload(seed=1)
    world.reload_stage2()
    path, = world.sensor_paths("mug_0").values()
    world.activate_contact(path)
    world.after_reload()
    opts = world.build_report()["native_options"]["physics"]["effective"]
    assert opts["convex_contact_offset_floor"] == .002
    mug = world.native_assets["mug_0"].root_view
    np.testing.assert_allclose(mug.get_contact_offsets().numpy(), .002)
    np.testing.assert_array_equal(mug.get_rest_offsets().numpy(), 0.)
    # B01 has a disabled whole mesh mixed into the native array. Skip it all.
    assert world.native_assets["mug_1"].root_view.get_contact_offsets().numpy().max() < .002
    support = world.native_assets["drawers_60_0"].root_view
    contacts = world.native.physics_sim_view.create_rigid_contact_view(
        mug.prim_paths[0], support.link_paths[0], max_contact_data_count=1024)
    initial = world.state()["mug_0"]["root_pose"].clone()
    for _ in range(500):
        world.step()
    pose = initial.clone()
    pose[:, 2] += .12
    world.write_state({"mug_0": {"root_pose": pose, "root_twist": pose.new_zeros((1, 6))}})
    first = None
    peak = 0.
    for _ in range(200):
        world.step()
        state = world.state()["mug_0"]
        peak = max(peak, state["root_twist"][0, 3:].norm().item())
        if first is None:
            _, _, _, distances, counts, starts = contacts.get_normal_contact_data(world.world_timestep)
            for count, start in zip(counts.numpy().flat, starts.numpy().flat, strict=True):
                if count:
                    first = distances.numpy()[start:start + count].min()
                    break
    assert first is not None and first > 0  # Previously -5.72 mm, with a 37.5 rad/s kick.
    assert peak < 1.
    landed = state["root_pose"][0]
    assert landed[4:6].norm().item() < np.sin(np.deg2rad(.5))  # tilt < 1 degree
    assert (landed[:2] - initial[0, :2]).norm().item() < .002
    assert abs((landed[2] - initial[0, 2]).item()) < .001
