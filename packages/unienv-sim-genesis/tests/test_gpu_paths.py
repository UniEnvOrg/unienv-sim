"""Selection tests: the ROCm compatibility API is mocked, not hardware verification."""

import pytest

from unienv_sim.world.graphics import GraphicsUnavailable


@pytest.mark.parametrize("runtime", ["nvidia", "amd", "cpu"])
def test_nyx_gpu_backends(runtime, monkeypatch):
    import torch
    from unienv_sim_genesis import _graphics
    from unienv_sim_genesis.spec import BATCH, NYX

    monkeypatch.setattr(_graphics, "find_spec", lambda name: object())
    monkeypatch.setattr(_graphics, "_require_nyx_layout", lambda: None)
    monkeypatch.setattr(_graphics, "require_madrona_layout", lambda: None)
    monkeypatch.setattr(torch.version, "cuda", "12.8" if runtime == "nvidia" else None)
    monkeypatch.setattr(torch.version, "hip", "7.0" if runtime == "amd" else None)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: runtime != "cpu")
    assert NYX.output_devices == ("cuda",)
    assert NYX.graphics[0].devices == ("nvidia:cuda", "amd:hip")
    assert NYX.graphics[0].verified == ("nvidia:cuda",)
    variants = {"nyx": NYX}
    with pytest.raises(ValueError, match="gpu_vendor must be"):
        _graphics.setup("genesis", variants, {"gpu_vendor": "Intel"})
    if runtime == "cpu":
        with pytest.raises(GraphicsUnavailable, match="Nyx AMD needs a visible AMD GPU and a ROCm PyTorch build"):
            _graphics.setup("genesis", variants, {})
    else:
        family = "amd:hip" if runtime == "amd" else "nvidia:cuda"
        other = "nvidia" if runtime == "amd" else "amd"
        for options in ({}, {"gpu_vendor": runtime.upper()}, {"graphics": {"nyx": "nyx"}}):
            assert _graphics.setup("genesis", variants, options) == {"nyx": ("vulkan", family)}
        with pytest.raises(GraphicsUnavailable, match="does not match Nyx gpu_vendor"):
            _graphics.setup("genesis", variants, {"gpu_vendor": other})
    if runtime == "amd":
        with pytest.raises(GraphicsUnavailable, match="no visible NVIDIA CUDA device"):
            _graphics.setup("genesis", {"batch": BATCH}, {})


def test_genesis_amdgpu_not_vulkan(monkeypatch):
    gs = pytest.importorskip("genesis")
    import torch
    from unienv_sim_genesis._logging import physics_backend, validate_physics_device

    device = torch.device("cuda", 2)
    monkeypatch.setattr(torch.version, "hip", None)
    assert physics_backend(device) == gs.cuda
    monkeypatch.setattr(torch.version, "hip", "7.0")
    assert physics_backend(device) == gs.amdgpu
    assert physics_backend(torch.device("cpu")) == gs.cpu
    from unienv_sim import DeformableSpec, SceneSpec, VolumeGrid
    from unienv_sim.errors import UnsupportedError

    scene = SceneSpec(.02, deformables=[DeformableSpec("sample", "volume", VolumeGrid((.1, .1, .1), (2, 2, 2)))])
    with pytest.raises(UnsupportedError, match="rigid physics only") as refusal:
        validate_physics_device(device, scene)
    assert refusal.value.items[0].rule_id == "physics.genesis.amdgpu.nonrigid"


def test_amd_paths_are_marked_unverified(monkeypatch):
    from types import SimpleNamespace

    import torch
    from unienv_sim_genesis._render import nyx
    from unienv_sim_genesis._report import WorldReports

    monkeypatch.setattr(torch.version, "hip", "7.0")
    mock = SimpleNamespace(backend_name="genesis", scene=None, device=torch.device("cuda:0"),
                           _loaded={}, sensor_selections={}, graphics_paths={"nyx": ("vulkan", "amd:hip")})
    physics, = WorldReports.physics_adapter_decisions(mock)
    assert physics.rule_id == "physics.genesis.amdgpu"
    assert "experimental upstream, unverified here; rigid physics only" in physics.detail
    monkeypatch.setattr(nyx, "nyx_render_device", lambda _: mock.device)
    monkeypatch.setattr(torch.cuda, "get_device_name", lambda _: "Fake AMD")
    adapter = SimpleNamespace(cameras=SimpleNamespace(world=mock), name="nyx", native={"camera": None})
    assert nyx.Nyx.graphics_metadata(adapter, None)["render_path_verified"] is False
