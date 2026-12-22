"""Control-rate rigid and cloth playback from MJWarp on a Kit-less Isaac renderer."""

from contextlib import ExitStack
from importlib.metadata import version
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest


@pytest.mark.parametrize("backend", ["isaaclab-newton", "ovphysx"])
def test_split_ovrtx_accepts_only_cloth(backend):
    from unienv_sim import UnsupportedError
    from unienv_sim.plugins import get_backend
    from unienv_sim_isaaclab._graphics import check_split_cloth_shading

    caps = get_backend(backend).render.capabilities
    variant = caps.for_variant("ovrtx")
    assert variant.draws_deformable("cloth", "seg_link", split=True)
    assert variant.draws_deformable("volume", "depth")
    assert not variant.draws_deformable("rod", "depth", split=True)
    with pytest.raises(UnsupportedError, match="smooth vertex normals") as exc:
        check_split_cloth_shading(backend, {"deformable_shading": "flat"})
    assert exc.value.items[0].rule_id == "output.isaac.deformable_ovrtx_flat"


@pytest.mark.parametrize("backend", ["isaaclab-newton", "ovphysx"])
@pytest.mark.parametrize("kind", ["volume", "rod"])
def test_split_ovrtx_rejects_noncloth_before_build(backend, kind):
    from types import SimpleNamespace
    from unienv_sim import CameraSpec, DeformableSpec, Intrinsics, Rod, SceneSpec, UnsupportedError, VolumeGrid
    from unienv_sim.recording import EpisodeRenderer

    camera = CameraSpec("cam", (64, 60), Intrinsics(60, 60, 32, 30), outputs={})
    asset = VolumeGrid((.3, .2, .5), (4, 3, 4)) if kind == "volume" else Rod(.2, 4)
    scene = SceneSpec(.01, deformables=[DeformableSpec("soft", kind, asset)], cameras=[camera])
    episode = SimpleNamespace(scene=lambda: scene, metadata={"seed": {"world": 0}, "slot_modes": {}})
    with pytest.raises(UnsupportedError, match=f"{kind} surface") as exc:
        EpisodeRenderer(episode, backend + ".ovrtx", outputs={"cam": {"depth": None}}, local=True)
    assert exc.value.items[0].rule_id == "output.deformables.unsupported"


def test_split_ovrtx_vertex_normals_are_area_weighted():
    torch = pytest.importorskip("torch")
    from unienv_sim_isaaclab._ovrtx_cloth import _vertex_normals

    points = torch.tensor([[[0., 0., 0.], [1., 0., 0.], [0., 3., 0.], [0., 0., 4.]]])
    triangles = torch.tensor([[0, 1, 2], [1, 0, 3]]).T
    expected = torch.tensor([[[0., .8, .6], [0., .8, .6], [0., 0., 1.], [0., 1., 0.]]])
    torch.testing.assert_close(_vertex_normals(points, triangles), expected)


@pytest.mark.parametrize("sdk,count", [("0.5.1.385782", 1), ("0.7.0.1794596436", 4)])
def test_split_cloth_unchanged_submission(monkeypatch, sdk, count):
    """No CUDA or renderer: compare the bytes sent to the original two bindings."""
    from types import SimpleNamespace
    from unittest.mock import Mock

    torch = pytest.importorskip("torch")
    pytest.importorskip("ovrtx")  # binding enums only
    from unienv_sim_isaaclab import _ovrtx_cloth as cloth

    monkeypatch.setattr(cloth, "version", lambda name: sdk)
    renderer = Mock()
    renderer.bind_array_attribute.side_effect = [Mock(), Mock()]
    mirror = cloth.ClothMirror.__new__(cloth.ClothMirror)
    mirror.name, mirror.paths, mirror.bindings = "sheet", [f"/face{i}" for i in range(2 * count)], {}
    mirror.points = np.zeros((count, 3, 3), dtype=np.float32)
    mirror.normals = np.zeros_like(mirror.points)
    mirror.triangles = torch.tensor([[0], [1], [2]])
    mirror.bind(renderer)
    origins = torch.arange(3 * count, dtype=torch.float32).reshape(count, 3)
    world = SimpleNamespace(_array=torch.as_tensor, _origins=origins)
    xyz = torch.tensor([[-.15, .1, -.4], [.3, 0., .1], [0., .25, .2]]).repeat(count, 1, 1)
    mirror.write(world, {"sheet": {"vertex_pos": xyz}}, torch.arange(count))
    normals = cloth._vertex_normals(xyz, mirror.triangles).numpy()
    expected = {"points": (xyz + origins[:, None]).numpy().repeat(2, axis=0),
                "normals": np.stack([normals, -normals], axis=1)}
    for name, values in expected.items():
        submitted, = mirror.bindings[name].write.call_args.args
        assert np.stack(submitted).tobytes() == values.tobytes()
    renderer.write_attribute.assert_not_called()


def _record(directory):
    import torch
    from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec, make_env, make_world
    from unienv_sim.conformance.scenes import arm_scene, asset
    from unienv_sim.nodes import ActuatorTargetNode, RecordingNode

    camera = CameraSpec("cam", (640, 480), Intrinsics(640, 640, 319.5, 239.5),
                        pose=Pose((.25, -1., .93), (.5, -np.sqrt(.75), 0., 0.)), outputs={})
    scene = SceneSpec(.02, robots=arm_scene().robots, objects=[
        ObjectSpec("left", asset("box.urdf"), pose=Pose((.14, -.1, .34))),
        ObjectSpec("right", asset("box.urdf"), pose=Pose((.4, .05, .38)))], cameras=[camera])
    world = make_world(scene, physics="mjwarp", seed=17)
    recorder = RecordingNode(world, directory=directory, level="L0")
    env = make_env(world, [ActuatorTargetNode(world, "targets", "arm"), recorder])
    try:
        env.reset()
        for i in range(12):
            env.step(torch.tensor([[.3 + i*.05, .2]], device=world.device))
    finally:
        env.close()
    return recorder.episodes[0]


def _record_cloth(directory, *, textured=False):
    from unienv_sim import CameraSpec, ClothGrid, DeformableSpec, Intrinsics, Pose, SceneSpec, make_env, make_world
    from unienv_sim.conformance.scenes import host
    from unienv_sim.nodes import RecordingNode

    camera = CameraSpec("cam", (640, 480), Intrinsics(600, 600, 319.5, 239.5),
                        pose=Pose((0., 0., 1.3), (0., 1., 0., 0.)), outputs={})
    sheet = DeformableSpec("soft", "cloth", ClothGrid((.56, .56), (49, 49)),
                           pose=Pose((0., 0., .4)), color=(.1, .7, .27, 1.))
    if textured:
        from unienv_sim.conformance.render_probes import cloth_tile

        sheet.visual_material = cloth_tile(directory)
        sheet.uv_tile_m = .14
    # The large grid exceeds the 3080's shared-memory budget for Newton's Cholesky tiles.
    world = make_world(SceneSpec(.001, cameras=[camera], deformables=[sheet]), physics="mjwarp",
                       seed=1, render=False, options={"option": {"solver": "cg"}})
    recorder = RecordingNode(world, directory=directory, level="L0", include_render=False)
    env = make_env(world, [recorder])
    try:
        env.reset()
        rest = host(world.state()["soft"]["vertex_pos"]).copy()
        triangles = world.host_model.flex_elem.reshape(-1, 3)
        np.testing.assert_array_equal(triangles, world.rest_geometry("soft").faces)
        np.save(directory / "triangles.npy", triangles)
        x, y = rest[0, :, :2].T
        for i in range(12):
            # Translate past the rest bounds; frame 3 shows the back face.
            a = i * np.pi / 6
            points = rest.copy()
            points[..., 0] += .105 * np.sin(a)
            points[..., 2] += .055 * np.sin(x*23 + a) * np.cos(y*13 - a) + .035 * np.cos(a)
            if i == 3:
                points[..., 0] *= -1
            world.write_state({"soft": {"vertex_pos": points, "vertex_vel": np.zeros_like(points)}})
            env.step(None)
    finally:
        env.close()
    return recorder.episodes[0]


def _record_source(directory, kind):
    if kind == "rigid":
        return _record(directory)
    return _record_cloth(directory, textured=kind == "textured")


def _source(isaac_backend, tmp_path, kind):
    from importlib.util import find_spec

    torch = pytest.importorskip("torch")
    runtime = "ovphysx" if isaac_backend == "ovphysx" else "newton"
    required = (runtime, "isaaclab", "isaaclab_ov", "ovrtx", "ovstage")
    if not torch.cuda.is_available() or any(find_spec(k) is None for k in required):
        pytest.skip("requires OVRTX and CUDA")
    if python := os.getenv("UNIENV_TEST_MJWARP_PYTHON"):
        subprocess.run([python, __file__, str(tmp_path), kind], check=True)
        return tmp_path / "episode"
    pytest.importorskip("unienv_sim_mjwarp")
    pytest.importorskip("mujoco_warp", minversion="4.1")
    return _record_source(tmp_path, kind)


@pytest.mark.gpu
@pytest.mark.ovrtx
def test_mjwarp_rigid_playback(tmp_path, isaac_backend):
    """Set UNIENV_TEST_MJWARP_PYTHON when Isaac pins an older MuJoCo Warp."""
    from unienv_sim.conformance.scenes import host
    from unienv_sim.recording import Episode, EpisodeRenderer
    from unienv_sim.state.kinematics import body_poses_from_joints

    source = _source(isaac_backend, tmp_path, "rigid")
    outputs = {"cam": {"rgb": None, "depth": None, "seg_link": None}}
    with Episode(source) as ep, EpisodeRenderer(ep, f"{isaac_backend}.ovrtx", outputs=outputs, local=True) as replay:
        assert len(ep) == 12
        pipe = replay.world.render_pipeline
        mirror = pipe.renderer_for_route((isaac_backend, "ovrtx"))._mirror
        assert not mirror.world.native.stage.GetPrimAtPath("/World/envs/env_0/_unienv_clone_anchor")
        labels = pipe.segmentation_labels("cam", "link")
        assert [link.name for link in mirror.irs["arm"].links] == ["world", "base", "upper", "lower"]
        assert [j.name for j in mirror.irs["arm"].joints] == ["__mj_fixed_base", "shoulder", "elbow"]
        box_id = next(k for k, link in labels.items() if link == "left/box")
        box_y = {}
        for i in (0, 11, 5):  # backwards seek must not depend on the preceding pose
            images = replay.seek(i)["cam"]
            recorded = ep.frame(i)["state"]["physics"]
            assert mirror.state.keys() == recorded.keys() == {"arm", "left", "right"}
            for name, fields in recorded.items():
                np.testing.assert_array_equal(host(mirror.state[name])[0], fields["body_pose"])
                np.testing.assert_array_equal(fields["body_pose"][0], fields["root_pose"])
            # Verify the kinematic bodies themselves, not just the input cache.
            for (name, link), obj in mirror.visuals.items():
                physical = host(obj.data.root_link_pose_w.torch)[0]
                local = physical[[0, 1, 2, 6, 3, 4, 5]]  # Lab xyzw -> canonical wxyz
                local[:3] -= host(mirror.world._origins)[0]
                np.testing.assert_allclose(local, recorded[name]["body_pose"][link], atol=1e-6)
            arm = recorded["arm"]
            np.testing.assert_array_equal(replay.world.state()["arm"]["joint_pos"][0], arm["joint_pos"])
            # The fixture's actuators are in reverse joint order and its elbow
            # has a nonzero reference and pivot. Reconstruct the link frames.
            poses = body_poses_from_joints(mirror.irs["arm"], arm["root_pose"][None], arm["joint_pos"][None])
            np.testing.assert_allclose(poses[0], arm["body_pose"], atol=1e-6)
            seg, depth = host(images["seg_link"])[0], host(images["depth"])[0]
            assert {labels[k] for k in np.unique(seg)} == {
                "background", "arm/base", "arm/upper", "arm/lower", "left/box", "right/box"}
            assert np.all((depth[seg != 0] > .7) & (depth[seg != 0] < 1.7))
            assert host(images["rgb"])[0].std() > 1
            box_y[i] = np.nonzero(seg == box_id)[0].mean()
        assert box_y[0] < box_y[5] < box_y[11]  # rendered free fall, including after a backward seek


def _check_meshes(world, triangles, count):
    from pxr import UsdGeom

    stage = world.native.stage
    paths = world._mirror.cloths["soft"].paths
    assert len(set(paths)) == 2 * count
    for row in range(count):
        anchor = stage.GetPrimAtPath(f"/World/envs/env_{row}/_unienv_clone_anchor")
        assert anchor and not anchor.GetChildren()
        for side, expected in enumerate((triangles, triangles[:, ::-1])):
            path = paths[2 * row + side]
            assert path.startswith(f"/World/unienv_cloth/env_{row}/")
            mesh = UsdGeom.Mesh.Get(stage, path)
            assert not mesh.GetDoubleSidedAttr().Get()
            assert not any("Physics" in api for api in mesh.GetPrim().GetAppliedSchemas())
            np.testing.assert_array_equal(mesh.GetFaceVertexIndicesAttr().Get(), expected.ravel())


def _check_world_points(world, points):
    from unienv_sim_isaaclab._ovrtx_cloth import _moving_origin

    cloth = world._mirror.cloths["soft"]
    expected = points + world._origins.cpu().numpy()[:, None, :]
    np.testing.assert_array_equal(cloth.points, expected)
    renderer = world._cameras.passes["ovrtx"].ovrtx_renderer
    arrays = renderer.read_array_attribute("points", cloth.paths)
    vertices = np.stack([np.from_dlpack(array).reshape(-1, 3) for array in arrays.values()])
    if _moving_origin(len(points)):
        matrices = np.from_dlpack(renderer.read_attribute("omni:xform", cloth.paths)).reshape(-1, 4, 4)
        np.testing.assert_array_equal(vertices.min(axis=1), 0.)
        vertices = vertices + matrices[:, None, 3, :3]
        np.testing.assert_allclose(vertices, expected.repeat(2, axis=0), atol=1e-7)
    else:
        np.testing.assert_array_equal(vertices, expected.repeat(2, axis=0))


def _projection(vertices, triangles):
    """Independently project triangle centers and the silhouette of the MJWarp mesh."""
    from PIL import Image, ImageDraw

    xy = (319.5, 239.5) + vertices[:, :2] * (600., -600.) / (1.3 - vertices[:, 2:])
    centers = np.rint(xy[triangles].mean(axis=1)).astype(int)
    mask = Image.new("L", (640, 480))
    draw = ImageDraw.Draw(mask)
    for triangle in np.rint(xy).astype(int)[triangles]:
        draw.polygon(triangle.ravel().tolist(), fill=1)
    return np.asarray(mask, dtype=bool), centers


def _seek(replay, index):
    from unienv_sim.conformance.scenes import host

    return {key: host(value).copy() for key, value in replay.seek(index)["cam"].items()}


def _mae(a, b):
    return np.abs(a.astype(float) - b).mean()


@pytest.mark.gpu
@pytest.mark.ovrtx
@pytest.mark.parametrize("count", [1, 4])
def test_mjwarp_cloth_playback(tmp_path, isaac_backend, count, monkeypatch):
    from unienv_sim.recording import Episode, EpisodeRenderer

    source = _source(isaac_backend, tmp_path, "cloth")
    from unienv_sim_isaaclab import _ovrtx_cloth

    triangles = np.load(tmp_path / "triangles.npy")
    outputs = {"cam": dict.fromkeys(("rgb", "depth", "seg_link"))}
    with ExitStack() as stack:
        episodes = [stack.enter_context(Episode(source)) for _ in range(count)]

        def packet(ep, i):
            if i is None:
                return ep.initial
            # Offset each row in time: shared geometry and stale clone bounds
            # would otherwise produce convincing but incorrect tiles.
            frame = ep.frame((i - 2 * episodes.index(ep)) % len(ep))["state"]
            if i == 5:  # move the cloth out of sight to reveal any anchor geometry
                points = frame["physics"]["soft"]["vertex_pos"].copy()
                points[:, 0] += 1.5
                return {**frame, "physics": {"soft": {"vertex_pos": points}}}
            if i == 6:
                return {**frame, "physics": {"soft": {}}}
            return frame

        def renderer(**kwargs):
            return EpisodeRenderer(episodes[0], isaac_backend + ".ovrtx", outputs=outputs, local=True,
                                   batch=episodes if count > 1 else None, frame_packet=packet, **kwargs)

        with renderer() as replay:
            pipe = replay.world.render_pipeline
            labels = pipe.segmentation_labels("cam", "link")
            assert labels == {0: "background", 1: "soft/surface"}
            world = pipe.renderer_for_route((isaac_backend, "ovrtx"))
            assert not world._native_assets and not world._mirror.visuals
            _check_meshes(world, triangles, count)
            first = None
            for i in (0, 8, 3, 11, 0):
                im = _seek(replay, i)
                batch = np.stack([packet(ep, i)["physics"]["soft"]["vertex_pos"] for ep in episodes])
                for row, points in enumerate(batch):
                    expected, centers = _projection(points, triangles)
                    mask = im["seg_link"][row] == 1
                    assert mask[centers[:, 1], centers[:, 0]].mean() >= .99, (i, row)
                    assert mask[expected].mean() >= .99, (i, row)
                    assert expected[mask].mean() >= .99, (i, row)
                    np.testing.assert_array_equal(np.isfinite(im["depth"][row]), mask)
                if i == 3:
                    _check_world_points(world, batch)
                if i == 8:
                    jump = im
                if i == 0:
                    if first is None:
                        first = im
                    else:
                        np.testing.assert_array_equal(im["seg_link"], first["seg_link"])
                        np.testing.assert_allclose(im["depth"], first["depth"], atol=1e-6)
                        # Moving the mesh transform each frame raises 0.5.1 tiled re-seek noise to ~0.7/255.
                        moving = _ovrtx_cloth._moving_origin(count) and version("ovrtx").startswith("0.5.1.")
                        assert _mae(im["rgb"], first["rgb"]) < (1. if moving else .5)

            if count > 1:
                # The points binding spans every tile even on a partial update.
                batch[0] = packet(episodes[0], 8)["physics"]["soft"]["vertex_pos"]
                world._mirror.cloths["soft"].write(world, {"soft": {"vertex_pos": batch[:1]}}, world._all_rows[:1])
                _check_world_points(world, batch)
            if count == 1:
                # Same points/winding, but deliberately incorrect normals.
                def tilt(points, triangles):
                    return points.new_tensor((.92, 0., .39)).expand_as(points)

                with monkeypatch.context() as patch:
                    patch.setattr(_ovrtx_cloth, "_vertex_normals", tilt)
                    tilted = _seek(replay, 0)
                np.testing.assert_array_equal(tilted["depth"], first["depth"])
                inside = first["seg_link"] == 1
                assert _mae(tilted["rgb"][inside], first["rgb"][inside]) > 5
            assert world.native.get_physics_step_count() == 0
            empty = _seek(replay, 5)
            assert not empty["seg_link"].any() and np.isinf(empty["depth"]).all()
            assert np.ptp(empty["rgb"]) == 0
            with pytest.raises(ValueError, match="soft.*vertex_pos"):
                replay.seek(6)

        if count == 1:
            with renderer() as replay:
                fresh = _seek(replay, 8)
            with renderer(reset_history="never") as replay:
                replay.seek(0)
                stale = _seek(replay, 8)
            outside = fresh["seg_link"] == 0
            assert _mae(jump["rgb"][outside], fresh["rgb"][outside]) < .02
            assert _mae(stale["rgb"][outside], fresh["rgb"][outside]) > .02


@pytest.mark.gpu
@pytest.mark.ovrtx
def test_mjwarp_cloth_material(tmp_path, isaac_backend):
    from unienv_sim.conformance.render_probes import check_cloth_tile
    from unienv_sim.recording import Episode, EpisodeRenderer

    source = _source(isaac_backend, tmp_path, "textured")
    route = isaac_backend + ".ovrtx"
    with Episode(source) as ep, EpisodeRenderer(ep, route, local=True, outputs={"cam": {"rgb": None}}) as replay:
        from pxr import UsdGeom, UsdShade

        check_cloth_tile(replay.seek(None)["cam"])
        world = replay.world.render_pipeline.renderer_for_route((isaac_backend, "ovrtx"))
        stage = world.native.stage
        paths = world._mirror.cloths["soft"].paths
        for path in paths:
            prim = stage.GetPrimAtPath(path)
            st = UsdGeom.PrimvarsAPI(prim).GetPrimvar("st")
            assert st.GetInterpolation() == "vertex" and len(st.Get()) == 49**2
            mat = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
            shader = mat.ComputeSurfaceSource()[0]
            for field, channel in (("metallic", "b"), ("roughness", "g"), ("occlusion", "r"), ("normal", "rgb")):
                node, output, _ = shader.GetInput(field).GetConnectedSource()
                assert output == channel and node.GetInput("wrapS").Get() == node.GetInput("wrapT").Get() == "repeat"
        # The recorded back-face frame is deformed; all three primary colours must still appear.
        rgb = _seek(replay, 3)["rgb"][0]
        for channel in range(3):
            assert np.sum((rgb[..., channel] > 100) & ((rgb > 90).sum(-1) == 1)) > 1000


if __name__ == "__main__":
    from unienv_sim.recording import export_episode

    directory = Path(sys.argv[1])
    export_episode(_record_source(directory, sys.argv[2]), directory / "episode")
