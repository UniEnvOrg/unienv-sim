"""Split tiled cameras must retain cloned visuals on nonsequential seeks."""
from types import SimpleNamespace

import numpy as np
import pytest


def _table_episode():
    from unienv_sim import Asset, CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets.ir import AssetIR, Box, Link, VisualGeom

    camera = CameraSpec("cam", (192, 192), Intrinsics(320, 320, 95.5, 95.5),
                        pose=Pose((0., 0., 1.15), (0., 1., 0., 0.)), outputs={})
    top = VisualGeom("top", Box((1.2, .8, .04)), origin=Pose((0., 0., .73)))
    asset = Asset(AssetIR("table", "base", (Link("base", visuals=(top,)),)))
    scene = SceneSpec(.01, objects=[ObjectSpec("table", asset, fixed=True)], cameras=[camera])
    pose = np.array([0., 0., 0., 1., 0., 0., 0.], dtype=np.float32)
    packet = {"physics": {"table": {"root_pose": pose, "body_pose": pose[None]}}}
    metadata = {"seed": {"world": 0}, "slot_modes": {}, "sampled_scene": {},
                "assets": {"physics": {}}, "backends": {"physics": "mjwarp"}}
    return SimpleNamespace(scene=lambda: scene, metadata=metadata, initial=packet)


@pytest.mark.ovrtx
@pytest.mark.gpu
@pytest.mark.parametrize("count", [2, 4])
def test_tiled_fixed_table(isaac_backend, count):
    from unienv_sim.conformance.scenes import host
    from unienv_sim.recording import EpisodeRenderer

    ovrtx = pytest.importorskip("ovrtx")
    source = _table_episode()
    outputs = {"cam": dict.fromkeys(("rgb", "seg_link", "depth"))}
    with EpisodeRenderer(source, isaac_backend + ".ovrtx", batch=[source]*count, outputs=outputs, local=True,
                         frame_packet=lambda row, index: row.initial) as replay:
        pipe = replay.world.render_pipeline
        world = pipe.renderer_for_route((isaac_backend, "ovrtx"))
        renderer = world._cameras.passes["ovrtx"].ovrtx_renderer
        # Check the detached stage, not Lab's USD stage (which always has the copies).
        meshes = list(renderer.query_prims(require_all=[(ovrtx.FilterKind.PRIM_TYPE, "Mesh")]))
        for row in range(count):
            assert sum(path.startswith(f"/World/envs/env_{row}/") for path in meshes) == 1
        ids = {v: k for k, v in pipe.segmentation_labels("cam", "link").items()}
        for i in (None, 2, 1, None):
            frame = replay.seek(i)["cam"]
            np.testing.assert_array_equal(host(frame["seg_link"])[:, 96, 96], ids["table/base"])
            np.testing.assert_allclose(host(frame["depth"])[:, 96, 96], .4, atol=.001)
            assert np.all(host(frame["rgb"])[:, 96, 96].mean(axis=1) > 0)
