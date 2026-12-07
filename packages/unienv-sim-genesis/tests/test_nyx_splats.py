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
    from unienv_sim_genesis._render.nyx import _splat_placements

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


@pytest.mark.gpu
@pytest.mark.nyx
@pytest.mark.parametrize("as_backdrop", [False, True])
def test_nyx_spz_pose_and_rigid_only_depth_and_segmentation(tmp_path, as_backdrop, monkeypatch):
    gs = pytest.importorskip("genesis")
    torch = pytest.importorskip("torch")
    path = tmp_path / "three.spz"
    points = np.array([[.3, .04, .0], [-.1, -.26, .12], [-.17, .26, -.16]])
    _spz_v2(path, points)
    half = math.sqrt(.5)
    intr = Intrinsics(100., 100., 80., 60.)
    cam = CameraSpec("mixed", (160, 120), intr, near=.05, far=10., outputs={"rgb": "genesis.nyx", "depth": "genesis.raster",
                                                        **dict.fromkeys(("seg_entity", "seg_link", "seg_visual", "seg_class"), "genesis.raster")})
    other = replace(cam, name="second", outputs={"rgb": "genesis.nyx"})
    splat = SplatSpec("cloud", str(path), Pose((.1, -.12, 2.5), (half, 0., 0., half)))
    scene = SceneSpec(.02, cameras=[cam, other], splats=[splat], lighting=Lighting(lights=(), dome=None, exposure_ev100=7.))
    if as_backdrop:
        from unienv_sim import Alternative, Alternatives, SplatBackdrop

        scene = replace(scene, splats=[], backdrop=Alternatives(Alternative(10, SplatBackdrop(splat), "cloud"),
                                                                  Alternative(0, None, "without")))
    settings = {"nyx_spp": 1, "nyx_denoise": False}
    if as_backdrop:
        settings["gpu_vendor"] = "amd" if torch.version.hip else "nvidia"
    world = make_world(scene, physics="reference", render="genesis", num_envs=2,
                       render_options={"genesis": settings})
    sensor_options = []
    add_sensor = gs.Scene.add_sensor

    def record_options(scene, options):
        sensor_options.append(options)
        return add_sensor(scene, options)

    try:
        # make_env builds the render scene before the first reset. Inspect what
        # it passes through the public native sensor API without reading sensors.
        with monkeypatch.context() as m:
            m.setattr(gs.Scene, "add_sensor", record_options)
            env = make_env(world, [CameraNode(world, "images", "mixed")], render_mode=None)
            env.reset()
        from gs_nyx import nyx_py_sdk as nps

        native_vendor = nps.EGPUVendor.AMD if torch.version.hip else nps.EGPUVendor.Nvidia
        assert [options.gpu_vendor for options in sensor_options] == [native_vendor if as_backdrop else None, None]
        assert [options.spp for options in sensor_options] == [1, 1]
        assert [len(options.light_fields) for options in sensor_options] == [1, 0]
        pipeline = world.render_pipeline
        metadata = pipeline.output_metadata("mixed", "rgb")
        assert metadata["render_api"] == "vulkan"
        assert metadata["render_device"] == ("amd:hip" if torch.version.hip else "nvidia:cuda")
        assert metadata["render_vendor"] == ("AMD" if torch.version.hip else "NVIDIA")
        assert metadata["render_path_verified"] is (not torch.version.hip)
        assert metadata["render_hardware"] == torch.cuda.get_device_name(metadata["render_gpu"])
        for output in cam.outputs:
            assert env.observation_space[output].metadata["includes_splats"] == (output == "rgb")
        for idx in range(2):
            result = pipeline.render(["mixed", "second"], np.arange(2) == idx)
            for output in ("seg_entity", "seg_link", "seg_visual", "seg_class"):
                assert not result["mixed"][output].any()
                assert not world.render_pipeline.output_metadata("mixed", output)["includes_splats"]
            assert torch.isposinf(result["mixed"]["depth"]).all()
            x, y, z = points.T
            expected = np.c_[intr.cx + intr.fx * (.1 - y)/(2.5 + z), intr.cy + intr.fy * (-.12 + x)/(2.5 + z)]
            for camera in result.values():
                rgb = camera["rgb"][0].cpu().numpy().astype(float)
                for c, uv in enumerate(expected):
                    dominance = rgb[..., c] - rgb[..., [(c+1) % 3, (c+2) % 3]].max(axis=-1)
                    assert dominance.max() > 20
                    r, u = np.where(dominance > .65 * dominance.max())
                    np.testing.assert_allclose((u.mean(), r.mean()), uv, atol=2.)
        if as_backdrop:
            assert pipeline.output_metadata("mixed", "rgb")["backdrop"]["option"] == "cloud"
            assert pipeline.output_metadata("mixed", "depth")["backdrop"]["option"] == "without"
    finally:
        world.close()
