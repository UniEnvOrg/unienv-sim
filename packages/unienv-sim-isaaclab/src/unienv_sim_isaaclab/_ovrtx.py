"""OVRTX availability, Kit exclusion and public Isaac Lab renderer configuration."""
import os
from functools import lru_cache
from importlib.util import find_spec

from unienv_sim.errors import UnsupportedError
from unienv_sim.plugins.torch_cuda import cuda_unavailable
from unienv_sim.world.build_report import OUTPUT_RULES


_FIX = ('Install unienv-sim-isaaclab[newton] using --extra-index-url https://pypi.nvidia.com '
        'and use an RTX GPU with the supported NVIDIA driver, or explicitly select renderer="warp".')


def unavailable(detail):
    message = f"isaaclab-newton.ovrtx: {detail}. {_FIX}"
    item = OUTPUT_RULES.decide("output.instance.unsupported", "renderer/isaaclab-newton.ovrtx",
                               consumer="isaaclab-newton.ovrtx", role="render", detail=message)
    return UnsupportedError(message, items=(item,))


def check_available():
    missing = [name for name in ("ovrtx", "ovstage") if find_spec(name) is None]
    if missing:
        raise unavailable("missing " + ", ".join(missing))
    if reason := cuda_unavailable():
        raise unavailable(reason)


@lru_cache(maxsize=1)
def launch_ovrtx():
    from isaaclab.utils.version import has_kit

    if has_kit():
        raise unavailable("OVRTX and Kit cannot share a process; host one renderer separately")
    try:
        from isaaclab_ov.app import OvrtxLauncher

        OvrtxLauncher()
    except (ImportError, OSError, RuntimeError) as exc:
        raise unavailable(f"could not load NVIDIA's OVRTX runtime: {exc}") from exc


def renderer_cfg(options):
    if os.environ.get("ISAAC_LAB_OVRTX_USE_OVSTAGE", "0").strip() == "1":
        raise unavailable("unset ISAAC_LAB_OVRTX_USE_OVSTAGE; the portable lighting policy uses Lab's legacy detached stage")
    try:
        from isaaclab_ov.renderers import OVRTXRendererCfg
    except (ImportError, OSError, RuntimeError) as exc:
        raise unavailable(f"could not load the Isaac Lab OVRTX renderer: {exc}") from exc
    asynchronous = options.get("async_rendering", False)
    return OVRTXRendererCfg(async_rendering=asynchronous, colorize_semantic_segmentation=True, log_level="warn")


def tune_products(sim, configs):
    """Set stable scene exposure for the portable RGB contract."""
    import numpy as np
    from ovrtx import FilterKind

    try:
        renderer = _renderer(sim, configs)
        paths = list(renderer.query_prims(require_all=[(FilterKind.PRIM_TYPE, "RenderProduct")]))
        if not paths:
            raise RuntimeError("no camera render products registered")
        renderer.write_attribute(paths, "omni:rtx:rt:ambientLight:intensity", np.zeros(len(paths), dtype=np.float32))
    except (AttributeError, TypeError, ValueError, RuntimeError) as exc:
        raise unavailable(f"could not disable OVRTX's implicit ambient fill: {exc}") from exc


def reset_history(sim, configs):
    """Retire temporal RGB history at a discontinuous portable camera edit."""
    try:
        _renderer(sim, configs).reset()
    except (AttributeError, TypeError, ValueError, RuntimeError) as exc:
        raise unavailable(f"could not reset OVRTX capture history: {exc}") from exc


def _renderer(sim, configs):
    # Public Lab lookup; the renderer's detached stage and SDK owner are the
    # pinned Lab/OVRTX boundary audited in isaaclab-newton.yaml.
    return sim.get_or_create_backend(configs[0][1].renderer_cfg).backend.renderer


def update_lights(sim, configs, rigs, *, reset):
    """Copy changed USD Lux opinions into the detached legacy OVRTX scene."""
    import numpy as np
    from pxr import UsdGeom, UsdLux

    stage = sim.stage
    paths = [f"/World/UniEnvOvrtxLights/light_{spec.name.encode().hex()}" for spec in rigs[0].lights]
    if rigs[0].dome is not None:
        paths.append("/World/UniEnvDome")
    lights = [UsdLux.LightAPI(stage.GetPrimAtPath(path)) for path in paths]
    if not lights:
        return
    from ovrtx import Semantic

    try:
        renderer = _renderer(sim, configs)
        renderer.write_attribute(paths, "inputs:intensity", np.asarray([light.GetIntensityAttr().Get() for light in lights], np.float32))
        renderer.write_attribute(paths, "inputs:color", np.asarray([light.GetColorAttr().Get() for light in lights], np.float32))
        cache = UsdGeom.XformCache()
        matrices = np.asarray([cache.GetLocalToWorldTransform(light.GetPrim()) for light in lights], dtype=np.float64)
        renderer.write_attribute(paths, "omni:xform", matrices, semantic=Semantic.XFORM_MAT4x4)
        if reset:
            renderer.reset()
    except (AttributeError, TypeError, ValueError, RuntimeError) as exc:
        raise unavailable(f"could not update detached light attributes: {exc}") from exc
