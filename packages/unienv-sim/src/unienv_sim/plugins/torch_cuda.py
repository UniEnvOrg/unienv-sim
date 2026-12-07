"""Opt-in CUDA drawing path for adapters that use a PyTorch CUDA device."""
from ..world.graphics import configure_graphics


def cuda_unavailable():
    """Check NVIDIA CUDA, not PyTorch's CUDA-shaped ROCm compatibility API."""
    try:
        import torch
    except ImportError:
        return "CUDA-enabled PyTorch is not installed"
    if torch.version.cuda is None or not torch.cuda.is_available():
        return "no visible NVIDIA CUDA device (check the driver and CUDA_VISIBLE_DEVICES)"
    return None


def configure_cuda_graphics(backend, variants, options):
    return configure_graphics(backend, variants, options, available=lambda *_: cuda_unavailable())


def cuda_metadata(api, device):
    """Report CUDA's process-local ordinal and actual drawing hardware."""
    import torch

    ordinal = device.index if device.index is not None else torch.cuda.current_device()
    return {"render_api": api, "render_device": "nvidia:cuda", "render_gpu": ordinal,
            "render_hardware": torch.cuda.get_device_name(ordinal), "render_vendor": "NVIDIA"}
