"""Select drawing paths independently of the physics and image-array devices."""
from __future__ import annotations

from collections.abc import Mapping

from ..errors import UnienvSimError


class GraphicsUnavailable(UnienvSimError, ValueError):
    """No usable local drawing path matched the request."""


def device_kind(device):
    return getattr(device, "platform", str(device).partition(":")[0])


def configure_graphics(backend, variants, options, *, available=None, extra_options=()):
    """Select (API, device) for each routed variant. A backend probe can return a
    reason when a declared path is unavailable, or None when it can be tried.

    `graphics` optionally pins the API, `device` the drawing device family.
    Values may be variant-keyed maps when a world routes several variants.
    """
    if unknown := options.keys() - {"graphics", "device", *extra_options}:
        raise ValueError(f"{backend}: unknown render_options {sorted(unknown)}")
    for name in ("graphics", "device"):
        value = options.get(name)
        if isinstance(value, Mapping):
            if unknown := value.keys() - variants.keys():
                raise ValueError(f"{backend}: render_options {name!r} names unrouted variants {sorted(unknown)}")
            values = value.values()
        else:
            values = (value,)
        if any(v is not None and (not isinstance(v, str) or not v) for v in values):
            raise ValueError(f"{backend}: render_options {name!r} needs a string or variant-to-string mapping")

    def requested(option, variant):
        value = options.get(option)
        return value.get(variant) if isinstance(value, Mapping) else value

    result = {}
    for variant, caps in variants.items():
        api, device = requested("graphics", variant), requested("device", variant)
        paths = [(g.api, d, d in g.verified) for g in caps.graphics for d in g.devices]
        if not paths and api is None and device is None:
            continue
        statuses = [(a, d, verified, available(variant, a, d) if available else None) for a, d, verified in paths]
        match = [(a, d) for a, d, verified, error in statuses
                 if error is None and (api is None or a == api) and (device is None or d == device)
                 and (verified or api is not None or device is not None)]
        if not match:
            usable = ", ".join(f"{a}/{d}" + (" (unverified)" if not ok else "")
                               for a, d, ok, err in statuses if err is None) or "none"
            detail = "; ".join(f"{a}/{d}: {err}" for a, d, _, err in statuses if err is not None)
            raise GraphicsUnavailable(f"{backend}.{variant}: graphics path unavailable (graphics={api!r}, device={device!r}); "
                             f"available here: {usable}" + (f"; {detail}" if detail else ""))
        result[variant] = match[0]
    return result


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
