"""Selection tests: the ROCm compatibility API is mocked, not hardware verification."""

import pytest

from unienv_sim.world.graphics import GraphicsUnavailable


@pytest.mark.parametrize("runtime", ["nvidia", "amd", "cpu"])
def test_nyx_gpu_backends(runtime, monkeypatch):
    import torch
    from unienv_sim_genesis import _graphics
    from unienv_sim_genesis.spec import BATCH, NYX

    monkeypatch.setattr(_graphics, "find_spec", lambda name: object())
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
    from unienv_sim_genesis._logging import physics_backend

    device = torch.device("cuda", 2)
    monkeypatch.setattr(torch.version, "hip", None)
    assert physics_backend(device) == gs.cuda
    monkeypatch.setattr(torch.version, "hip", "7.0")
    assert physics_backend(device) == gs.amdgpu
    assert physics_backend(torch.device("cpu")) == gs.cpu
