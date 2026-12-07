import numpy as np
import pytest

from unienv_sim import ParticleBlock
from unienv_sim import (Asset, AssetIR, CameraSpec, DeformableSpec, Intrinsics, ObjectSlot, ObjectSpec,
                        Pose, RobotSpec, SceneSpec, make_env, make_world)
from unienv_sim.assets.ir import Box, Joint, Link, VisualGeom
from unienv_sim.nodes import JointStateNode
from unienv_sim.viz import Viewer
from unienv_sim.viz.remote import capture_frame

pytest.importorskip("viser", minversion="1.1")


def _asset(name="box"):
    return Asset(AssetIR(name, "base", (Link("base", visuals=(VisualGeom("box", Box((.2, .2, .2))),)),)))


def _scene():
    visual = VisualGeom("mesh", Box((.04, .1, .2)), Pose((.15, 0, 0)))
    arm = Asset(AssetIR("arm", "base", (Link("base", visuals=(visual,)), Link("tool", visuals=(visual,))),
                        (Joint("slide", "prismatic", "base", "tool", axis=(1, 0, 0)),)))
    cameras = [CameraSpec("a", (12, 10), Intrinsics(8, 8, 6, 5), outputs={"rgb": None}),
               CameraSpec("b", (9, 7), Intrinsics(5, 5, 4, 3), outputs={"rgb": None})]
    return SceneSpec(.1, robots=[RobotSpec("arm", arm, Pose((0, 0, 2)))], cameras=cameras,
                     slots=[ObjectSlot("shared", [ObjectSpec("box", _asset()), ObjectSpec("other", _asset("other"))],
                                       p=[1, 0]), ObjectSlot("split", [ObjectSpec("box", _asset()),
                                                                      ObjectSpec("other", arm)], p=[0, 1])])


def test_viewer_headless_fk_slots_cameras_and_controls():
    world = make_world(_scene(), physics="reference", num_envs=3)
    env = make_env(world, [JointStateNode(world, "joints", "arm")])
    env.reset()
    assert not world.viz.enabled
    with Viewer(world, env, port=0, mask=[False, True, True], layout="single", camera_hz=1e6,
                plots={"Slider": ("joint_position", 0)}) as viewer:
        assert world.viz.enabled and viewer.env_ids == (1, 2)
        assert viewer._envs[1].visible and not viewer._envs[2].visible
        groups = {(g.entity, g.choice): g.handles for g in viewer._links}
        assert groups["shared", 0][0][0].visible and not groups["shared", 1][0][0].visible
        assert groups["split.other", 1][0][0].visible and not groups["split.box", 0][0][0].visible
        world.write_state({"arm": {"joint_pos": np.array([[.1], [.2], [.3]])},
                           "shared": {"choice": np.ones(3, dtype=int)},
                           "split": {"choice": np.zeros(3, dtype=int)}})
        world.viz.text((0, 0, 1), "test", name="text", mask=[False, False, True], persistent=True)
        viewer._env_select.value = "2"
        viewer.update()
        assert not viewer._envs[1].visible and viewer._envs[2].visible
        assert np.isclose(groups["arm", None][1][1].position[0], .3)
        assert not groups["shared", 0][0][0].visible and groups["shared", 1][0][0].visible
        assert not groups["split.other", 1][0][0].visible and groups["split.box", 0][0][0].visible
        assert [env_id for _, env_id in viewer._debug] == [2]
        assert viewer._images["a", "rgb"].image.shape == (10, 12, 3)
        assert viewer._images["b", "rgb"].image.shape == (7, 9, 3)
        assert viewer.tick() is not None
        assert list(viewer._histories["Slider"][0]) == pytest.approx([.3])
        viewer._pause.value = True
        assert viewer.tick() is None
        viewer._control.put("step")
        assert len(viewer.tick()) == 5 and viewer.paused
        viewer._control.put("reset")
        assert len(viewer.tick()) == 3
        np.testing.assert_array_equal(groups["arm", None][1][1].position, [0, 0, 2])
        world.viz.clear("text")
        viewer.update()
        assert not viewer._debug
    assert not world.viz.enabled
    env.close()


def test_viewer_deformable_updates_use_rest_topology(tmp_path):
    path = tmp_path / "rest.npz"
    np.savez(path, vertices=np.array([[0., 0, 0], [.2, 0, 0], [0, .2, 0]]), faces=np.array([[0, 1, 2]]))
    cloth = Asset(AssetIR("cloth", "base", (Link("base"),), deformable_rest=str(path)))
    scene = SceneSpec(.1, deformables=[DeformableSpec("cloth", "cloth", cloth)])
    with Viewer.from_scene(scene, port=0) as viewer:
        vertices = np.array([[[0., 0, 0], [.2, 0, 0], [0, .2, 0]]])
        viewer.update({"cloth": {"vertex_pos": vertices}})
        _, faces, live = viewer._surfaces["cloth"]
        np.testing.assert_array_equal(faces, [[0, 1, 2]])
        np.testing.assert_allclose(live[0][0], vertices[0])
        initial_handle = live[0][1]
        vertices[0, 0, 2] = .4
        viewer.update({"cloth": {"vertex_pos": vertices}})
        np.testing.assert_allclose(live[0][0], vertices[0])
        assert live[0][1] is initial_handle
        np.testing.assert_allclose(initial_handle.vertices, vertices[0])


def test_viewer_receives_a_unienv_subscription_frame():
    remote = pytest.importorskip("unienv_interface.remote")
    scene = _scene()
    world = make_world(scene, physics="reference", num_envs=2)
    env = make_env(world, [])
    env.reset()
    with remote.RemoteServer() as server:
        server.register("sim", env, publish_results=False)
        address = server.listen()
        with remote.RemoteClient.connect(address) as client, client.subscribe("sim") as sub:
            off = world.viz.subscribe()
            world.viz.arrow([0, 0, 1], [1, 0, 1], mask=[False, True], name="remote")
            result = env.step(None)
            world.viz.text((0, 0, 2), "remote", mask=[False, True])
            result[-1]["viewer"] = capture_frame(world, cameras=["a", "b"])
            off()
            server.publish("sim", "step", result)
            event = sub.next(timeout=5)
            with Viewer.from_scene(scene, num_envs=2, port=0, mask=[False, True]) as viewer:
                viewer.update_remote(event.value[-1]["viewer"], reward=event.value[1])
                assert viewer._links[0].handles[0][0].visible
                assert len(viewer._debug) == 1
                assert viewer._images["a", "rgb"].image.shape == (10, 12, 3)


def test_viewer_instanced_grid_positions_and_active_slot_choices():
    w = make_world(_scene(), physics="reference", num_envs=4)
    env = make_env(w, [])
    env.reset()
    with Viewer(w, port=0, spacing=2, instanced=True, cameras=()) as viewer:
        groups = {(g.entity, g.choice): g.instances for g in viewer._links}
        arm = groups["arm", None][1]
        np.testing.assert_array_equal(arm.batched_positions, [[0, 0, 2], [2, 0, 2], [0, 2, 2], [2, 2, 2]])
        w.write_state({"arm": {"joint_pos": np.array([[.1], [.2], [.3], [.4]])},
                       "shared": {"choice": np.array([0, 1, 1, 0])}})
        viewer.update()
        np.testing.assert_allclose(arm.batched_positions[:, 0], [.1, 2.2, .3, 2.4])
        np.testing.assert_array_equal(groups["shared", 1][0].batched_scales, [0, 1, 1, 0])
    env.close()


def test_viewer_splat_and_active_particles(tmp_path):
    from unienv_sim import SplatSpec

    ply = tmp_path / "sample.ply"
    fields = ("x", "y", "z", "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3",
              "f_dc_0", "f_dc_1", "f_dc_2", "opacity")
    ply.write_text("ply\nformat ascii 1.0\nelement vertex 1\n" +
                   "".join(f"property float {name}\n" for name in fields) +
                   "end_header\n0 0 0 -2 -2 -2 1 0 0 0 0 0 0 1\n")
    scene = SceneSpec(.1, deformables=[DeformableSpec("liquid", "particles", ParticleBlock((1., 1., 1.)), max_particles=4)],
                      splats=[SplatSpec("splat", str(ply))])
    with Viewer.from_scene(scene, port=0) as viewer:
        values = {"liquid": {"pos": np.ones((1, 4, 3)), "active": np.array([[True, False, False, True]])}}
        viewer.update(values, splat_poses={"splat": np.array([[0, 0, .5, 1, 0, 0, 0]])})
        splat = viewer._splats["splat"][0]
        assert splat.visible
        np.testing.assert_array_equal(splat.position, [0, 0, .5])
        points = viewer._surfaces["liquid"][2][0][1]
        assert points.points.shape == (2, 3)
        values["liquid"]["active"][:] = False
        viewer.update(values)
        assert points.points.shape == (0, 3)


@pytest.mark.parametrize("layout,instanced,expected", [("grid", None, True), ("grid", False, False), ("single", None, False)])
def test_viewer_auto_instances_only_large_supported_grids(layout, instanced, expected):
    w = make_world(_scene(), physics="reference", num_envs=8)
    env = make_env(w, [])
    try:
        env.reset()
        with Viewer(w, port=0, layout=layout, instanced=instanced, cameras=()) as viewer:
            assert bool(viewer._links[0].instances) == expected
    finally:
        env.close()
