"""OptiX dependency and fallback guards independent of the default ray tracer."""
from importlib.util import find_spec
import sys
from types import SimpleNamespace

import pytest

from unienv_sim import make_world
from unienv_sim.conformance.helpers import projection_scene
from unienv_sim.conformance.scenes import initialize
from unienv_sim.errors import UnsupportedError

pytestmark = pytest.mark.skipif(find_spec("mujoco_warp") is None or not pytest.importorskip("torch").cuda.is_available(),
                                reason="requires CUDA and the mjwarp[sim] dependencies")


def test_missing_optix_refused_before_first_render(monkeypatch):
    monkeypatch.setitem(sys.modules, "warp_optix", None)
    with pytest.raises(UnsupportedError, match=r"mjwarp\[optix\]"):
        world = make_world(projection_scene("mjwarp.optix", ["depth"]), physics="mjwarp")
        try:
            initialize(world)
        finally:
            world.close()


def test_native_optix_fallback_refused(monkeypatch):
    pytest.importorskip("warp_optix")
    import mujoco_warp
    world = make_world(projection_scene("mjwarp.optix", ["depth"]), physics="mjwarp")
    try:
        initialize(world)
        monkeypatch.setattr(mujoco_warp, "create_render_context", lambda *a, **kw: SimpleNamespace(backend="warp"))
        with pytest.raises(UnsupportedError, match="refusing Warp fallback"):
            world.render_pipeline.render(["camera"])
    finally:
        world.close()
