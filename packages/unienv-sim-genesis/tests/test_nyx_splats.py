"""Nyx-specific coverage for file placement and mixed-render output provenance."""
from dataclasses import replace
import gzip
import math
import struct

import numpy as np
import pytest

from unienv_sim import CameraSpec, Intrinsics, Pose, SceneSpec, SplatSpec, make_env, make_world
from unienv_sim.nodes import CameraNode
from unienv_sim.scene import Lighting, Uniform
from unienv_sim.scene.sample import SceneSampler


def test_nyx_rejects_per_env_splat_placement(tmp_path):
    pytest.importorskip("genesis")
    from unienv_sim_genesis._render import _splat_placements

    spec = SceneSpec(.02, splats=[SplatSpec("cloud", str(tmp_path / "cloud.ply"),
                     Uniform(Pose(), Pose((1., 0., 0.))))])
    samples = SceneSampler(spec, num_envs=2, seed=1).sample("build")
    with pytest.raises(ValueError, match="genesis.nyx splat 'cloud'.*per-environment"):
        _splat_placements(spec, samples)


def _spz_v2(path, positions):
    # SPZ v2, degree 0: gzip-wrapped header + separate XYZ, alpha, RGB,
    # scale and rotation blocks. Identity quaternions are encoded as 128s.
    n = len(positions)
    fixed = b"".join((round(v * 4096) & 0xffffff).to_bytes(3, "little") for xyz in positions for v in xyz)
    colors = bytes([195, 60, 60, 60, 195, 60, 60, 60, 195])
    scales = bytes(round((x + 10.) * 16.) for x in (-2.8, -2.5, -4.)) * n
    path.write_bytes(gzip.compress(struct.pack("<IIIBBBB", 0x5053474e, 2, n, 0, 12, 0, 0)
                                   + fixed + bytes([254] * n) + colors + scales + bytes([128] * 3 * n)))


def test_nyx_spz_pose_and_rigid_only_depth_and_segmentation(tmp_path):
    pytest.importorskip("genesis")
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("Nyx requires CUDA")
    pytest.importorskip("gs_nyx_plugin.nyx_camera_options")
    path = tmp_path / "three.spz"
    points = np.array([[.3, .04, .0], [-.1, -.26, .12], [-.17, .26, -.16]])
    _spz_v2(path, points)
    half = math.sqrt(.5)
    intr = Intrinsics(100., 100., 80., 60.)
    cam = CameraSpec("mixed", (160, 120), intr, near=.05, far=10., outputs={"rgb": "genesis.nyx", "depth": "genesis.raster",
                                                        **dict.fromkeys(("seg_entity", "seg_link", "seg_visual", "seg_class"), "genesis.raster")})
    other = replace(cam, name="second", outputs={"rgb": "genesis.nyx"})
    scene = SceneSpec(.02, cameras=[cam, other], splats=[SplatSpec("cloud", str(path),
                      Pose((.1, -.12, 2.5), (half, 0., 0., half)))],
                      lighting=Lighting(lights=(), dome=None, exposure_ev100=7.))
    world = make_world(scene, physics="reference", render="genesis", num_envs=2)
    try:
        env = make_env(world, [CameraNode(world, "images", "mixed")], render_mode=None)
        env.reset()
        pipeline = world.render_pipeline
        for output in cam.outputs:
            assert env.observation_space[output].metadata["includes_splats"] == (output == "rgb")
        for idx in range(2):
            result = pipeline.render(["mixed", "second"], np.arange(2) == idx)
            for output in ("seg_entity", "seg_link", "seg_visual", "seg_class"):
                assert not result["mixed"][output].any()
                assert not world.render_pipeline.output_metadata("mixed", output)["includes_splats"]
            assert (result["mixed"]["depth"] >= cam.far - .01).all()
            x, y, z = points.T
            expected = np.c_[intr.cx + intr.fx * (.1 - y)/(2.5 + z), intr.cy + intr.fy * (-.12 + x)/(2.5 + z)]
            for camera in result.values():
                rgb = camera["rgb"][0].cpu().numpy().astype(float)
                for c, uv in enumerate(expected):
                    dominance = rgb[..., c] - rgb[..., [(c+1) % 3, (c+2) % 3]].max(axis=-1)
                    assert dominance.max() > 20
                    r, u = np.where(dominance > .65 * dominance.max())
                    np.testing.assert_allclose((u.mean(), r.mean()), uv, atol=2.)
        cameras = pipeline.renderers["genesis"]._cameras
        assert sum(len(native._options.light_fields) for (_name, variant), native in cameras._native.items()
                   if variant == "nyx") == 1
    finally:
        world.close()
