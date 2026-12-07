from dataclasses import asdict

import pytest

from unienv_sim import Graphics, PhysicsCapabilities, RenderCapabilities
from unienv_sim.world.graphics import configure_graphics


def test_distinguishes_array_devices_from_graphics_hardware():
    caps = RenderCapabilities(output_devices=("cpu",), graphics=(Graphics("vulkan", ("gpu:vulkan", "cpu"), ("gpu:vulkan",)),))
    assert asdict(caps)["graphics"] == ({"api": "vulkan", "devices": ("gpu:vulkan", "cpu"), "verified": ("gpu:vulkan",)},)
    assert caps.output_devices == ("cpu",)
    assert PhysicsCapabilities().devices == ("cuda",)
    with pytest.raises(ValueError, match="subset"):
        Graphics("vulkan", ("gpu:vulkan",), ("cpu",))
    with pytest.raises(ValueError, match="devices"):
        Graphics("vulkan", ("cuda",))
    with pytest.raises(ValueError, match="only once"):
        RenderCapabilities(graphics=caps.graphics * 2)


def test_default_prefers_first_verified_available_path_and_does_not_silently_fallback():
    caps = RenderCapabilities(graphics=(Graphics("egl", ("gpu:opengl",), ("gpu:opengl",)),
                                       Graphics("osmesa", ("cpu",), ("cpu",)),
                                       Graphics("vulkan", ("cpu",))))
    variants = {"raster": caps}
    assert configure_graphics("example", variants, {}) == {"raster": ("egl", "gpu:opengl")}
    probe = lambda _v, api, _d: "EGL unavailable" if api == "egl" else None
    assert configure_graphics("example", variants, {}, available=probe) == {"raster": ("osmesa", "cpu")}
    with pytest.raises(ValueError, match=r"example.raster.*available here: osmesa/cpu.*EGL unavailable"):
        configure_graphics("example", variants, {"device": "gpu:opengl"}, available=probe)
    assert configure_graphics("example", variants, {"graphics": {"raster": "vulkan"}}) == {"raster": ("vulkan", "cpu")}
    with pytest.raises(ValueError, match="unknown render_options"):
        configure_graphics("example", variants, {"typo": True})
    with pytest.raises(ValueError, match="unrouted variants"):
        configure_graphics("example", variants, {"device": {"typo": "cpu"}})
    with pytest.raises(ValueError, match="unverified"):
        configure_graphics("example", {"raster": RenderCapabilities(graphics=caps.graphics[-1:])}, {})
