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
    from unienv_sim_isaaclab._kit_contact import _skip_reason

    stage = Usd.Stage.CreateInMemory()
    root = UsdGeom.Xform.Define(stage, "/Body").GetPrim()
    body = UsdPhysics.RigidBodyAPI.Apply(root)
    for name in ("A", "B"):
        mesh = UsdGeom.Mesh.Define(stage, f"/Body/{name}").GetPrim()
        collision = UsdPhysics.CollisionAPI.Apply(mesh)
        approx = UsdPhysics.MeshCollisionAPI.Apply(mesh).CreateApproximationAttr("convexHull")
    assert _skip_reason(root, 2) is None
    assert _skip_reason(root, 3) == "shape_count"
    body.CreateKinematicEnabledAttr(True)
    assert _skip_reason(root, 2) == "kinematic"
    body.GetKinematicEnabledAttr().Set(False)
    collision.CreateCollisionEnabledAttr(False)
    approx.Set("convexDecomposition")
    assert _skip_reason(root, 2) is None
    assert _skip_reason(root, 1) == "shape_count"
    mesh.CreateAttribute("physxCollision:contactOffset", Sdf.ValueTypeNames.Float).Set(.001)
    assert _skip_reason(root, 2) == "authored_offset"
    mesh.RemoveProperty("physxCollision:contactOffset")
    collision.GetCollisionEnabledAttr().Set(True)
    for mode in ("convexDecomposition", "sdf", "none"):
        approx.Set(mode)
        assert _skip_reason(root, 2) == "not_convex_hull"
    approx.Set("convexHull")
    assert _skip_reason(root, 2) is None
    mesh.CreateAttribute("physxCollision:contactOffset", Sdf.ValueTypeNames.Float).Set(.001)
    assert _skip_reason(root, 2) == "authored_offset"


def test_kit_contact_floor_primitives():
    pytest.importorskip("pxr.UsdPhysics")
    from pxr import Usd, UsdGeom, UsdPhysics
    from unienv_sim_isaaclab._kit_contact import _skip_reason

    stage = Usd.Stage.CreateInMemory()
    root = UsdGeom.Xform.Define(stage, "/Body").GetPrim()
    UsdPhysics.RigidBodyAPI.Apply(root)
    for i, kind in enumerate((UsdGeom.Cube, UsdGeom.Sphere, UsdGeom.Capsule, UsdGeom.Cylinder)):
        prim = kind.Define(stage, f"/Body/C{i}").GetPrim()
        UsdPhysics.CollisionAPI.Apply(prim)
    assert _skip_reason(root, 4) is None
    for prim in root.GetChildren():
        UsdPhysics.CollisionAPI(prim).CreateCollisionEnabledAttr(False)
    assert _skip_reason(root, 4) == "disabled_shape"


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
    monkeypatch.setattr(_kit_contact, "_skip_reason", lambda path, count: None if path == "/A" else "disabled_shape")
    assert _kit_contact.apply_convex_floor(stage, view, .002) == "disabled_shape"
    assert not hasattr(view, "updated")
    monkeypatch.setattr(_kit_contact, "_skip_reason", lambda path, count: None)
    assert _kit_contact.apply_convex_floor(stage, view, 0) == "disabled"
    assert _kit_contact.apply_convex_floor(stage, view, .0001) == "already_at_floor"
    assert _kit_contact.apply_convex_floor(stage, view, .002) is None
    offsets, ids = view.updated
    np.testing.assert_allclose(offsets, [[.002, .004], [.003, .002]])
    np.testing.assert_array_equal(ids, [0, 1])


def test_kit_contact_coverage():
    from unienv_sim.world.native_options import effective_native_options, publish
    from unienv_sim_isaaclab._native_options import publish_contact_coverage

    world = SimpleNamespace()
    publish(world, "physics", {"convex_contact_offset_floor": .002})
    publish_contact_coverage(world, {"mug": None, "book": "disabled_shape", "paper": "not_convex_hull"})
    assert effective_native_options(world)["physics"] == {
        "convex_contact_offset_floor": .002,
        "convex_contact_offset_coverage": {
            "applied_count": 1, "applied": ["mug"], "skipped": {"book": "disabled_shape", "paper": "not_convex_hull"}},
    }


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
    coverage = opts["convex_contact_offset_coverage"]
    assert "mug_0" in coverage["applied"]
    assert "mug_1" in coverage["applied"]
    mug = world.native_assets["mug_0"].root_view
    np.testing.assert_allclose(mug.get_contact_offsets().numpy(), .002)
    np.testing.assert_array_equal(mug.get_rest_offsets().numpy(), 0.)
    # B01 has 16 hulls plus a disabled original mesh in the native array.
    np.testing.assert_allclose(world.native_assets["mug_1"].root_view.get_contact_offsets().numpy(), .002)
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
