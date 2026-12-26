"""OVRTX availability and public Isaac Lab renderer configuration."""
import os
import subprocess
import sys
from functools import lru_cache
from importlib.metadata import version
from importlib.util import find_spec

from unienv_sim.errors import UnsupportedError, unsupported
from unienv_sim.plugins.torch_cuda import cuda_unavailable
from unienv_sim.world.build_report import OUTPUT_RULES


def unavailable(detail, backend="isaaclab-newton"):
    route = f"{backend}.ovrtx"
    extra = "ovphysx" if backend == "ovphysx" else "newton"
    alternate = ('Use a separate renderer host if installing OVRTX locally is not possible.' if backend == "ovphysx"
                 else 'Alternatively, explicitly select renderer="warp".')
    message = (f"{route}: {detail}. Install unienv-sim-isaaclab[{extra}] using "
               f"--extra-index-url https://pypi.nvidia.com and use an RTX GPU with the supported NVIDIA driver. {alternate}")
    item = OUTPUT_RULES.decide("output.instance.unsupported", f"renderer/{route}",
                               consumer=route, role="render", detail=message)
    return UnsupportedError(message, items=(item,))


def check_available(backend="isaaclab-newton"):
    missing = [name for name in ("ovrtx", "ovstage") if find_spec(name) is None]
    if missing:
        raise unavailable("missing " + ", ".join(missing), backend)
    if reason := cuda_unavailable():
        raise unavailable(reason, backend)


@lru_cache(maxsize=1)
def _rtpt_conflicting_gpu():
    # CUDA enumeration alone cannot tell whether the other graphics device is
    # still accessible. NVML (via nvidia-smi) is independent of CUDA remapping
    # and reports only the RTX 3080 in the tested CDI-isolated container.
    try:
        output = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"],
            text=True, stderr=subprocess.DEVNULL, timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return "NVIDIA RTX PRO 6000 Blackwell Max-Q Workstation Edition, 595.99.02" in output.splitlines()


def require_rgb(device, backend):
    """Refuse the measured multi-GPU RTPT RGB failure, not Ampere RGB in general."""
    import torch

    from ._parity import RENDER_RULES

    if (sys.platform != "linux" or torch.cuda.get_device_name(device) != "NVIDIA GeForce RTX 3080"
            or not _rtpt_conflicting_gpu()):
        return
    route = f"{backend}.ovrtx"
    message = (f"{route}: OVRTX {version('ovrtx')} real-time path tracing can return black RGB on the RTX 3080 "
               "with driver 595.99.02 and the RTX PRO 6000 Blackwell still visible to graphics. "
               "Select the Blackwell GPU or isolate the RTX 3080 by physical UUID (e.g. NVIDIA CDI); "
               "CUDA_VISIBLE_DEVICES alone is not sufficient.")
    raise unsupported(RENDER_RULES, "output.isaac.ovrtx_rgb_device", f"renderer/{route}/rgb", message,
                      consumer=route, role="render")


@lru_cache(maxsize=1)
def launch_ovrtx(backend):
    try:
        from isaaclab_ov.app import OvrtxLauncher

        OvrtxLauncher()
    except (ImportError, OSError, RuntimeError) as exc:
        raise unavailable(f"could not load NVIDIA's OVRTX runtime: {exc}", backend) from exc


def renderer_cfg(options, backend="isaaclab-newton"):
    for key in ("ISAAC_LAB_OVRTX_USE_OVSTAGE", "ISAAC_LAB_SHARE_OVSTAGE"):
        if os.environ.get(key, "0").strip() == "1":
            raise unavailable(f"unset {key}; the portable lighting policy requires Lab's detached USD stage", backend)
    try:
        from isaaclab_ov.renderers import OVRTXRendererCfg
    except (ImportError, OSError, RuntimeError) as exc:
        raise unavailable(f"could not load the Isaac Lab OVRTX renderer: {exc}", backend) from exc
    asynchronous = options.get("async_rendering", False)
    # Lab decodes the named OVRTX identifier tensors into idToLabels. Keep
    # the integer IDs rather than converting them to RGBA and packing back.
    return OVRTXRendererCfg(async_rendering=asynchronous, colorize_semantic_segmentation=False, log_level="warn")


def route_ovrtx_clones(configs, *, newton):
    """Include already-authored assets in the detached OVRTX clone plan."""
    from isaaclab_ov import cloner

    if newton:
        from isaaclab_newton.cloner import NewtonReplicateContext

        physics = NewtonReplicateContext
    else:
        physics = cloner.OvPhysxReplicateContext
    # With per-asset routing, spawn=None defaults to physics alone. Lab
    # removes unrouted subtrees from *every* env before cloning for OVRTX.
    # Explicit contexts replace, not extend, the physics default.
    for cfg in configs:
        if cfg.spawn is None and cfg.cloning_contexts is None:
            cfg.cloning_contexts = (physics, cloner.OvrtxReplicateContext)


def partition_mesh(mesh, row):
    """Assign a world-space mirror to Lab's clone before OVRTX loads the USD.

    These meshes are outside the partitioned env roots. A default
    write_attribute on the detached stage skips a missing primvar.
    """
    from pxr import Sdf, UsdGeom

    partition = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar(
        "omni:scenePartition", Sdf.ValueTypeNames.Token, UsdGeom.Tokens.constant)
    if not partition.Set(f"env_{row}"):
        raise RuntimeError(f"Could not set OVRTX scene partition on {mesh.GetPath()}")


# At the default three bounces OVRTX can omit objects behind two glass surfaces.
EXTRA_SPECULAR_AND_TRANSMISSIVE_BOUNCES = 2


def ray_offset(extent_m):
    # OVRTX 0.7 automatic bias darkens large tiles. 5 µm avoided darkening out to
    # 100 m in the box sweep; 16 m keeps it ≥2.6× float32 spacing as a margin.
    return 5e-6 if extent_m <= 16. else 3e-5


def placement_extent(scene, sample, origins):
    """Largest absolute coordinate at build, not mesh bounds or parking poses."""
    import numpy as np
    from unienv_sim.state.kinematics import compose_pose

    extent = np.abs(origins).max()
    for spec in (*scene.robots, *scene.objects, *scene.deformables, *scene.splats):
        values = sample.values[spec.name]
        pose = values.get("base_pose", values.get("pose"))
        extent = max(extent, np.abs(origins + pose[:, :3]).max())
    for slot in scene.slots:
        values = sample.values[slot.name]
        for choice in values["choices"].values():
            pose = compose_pose(values["pose"], choice["pose"])
            extent = max(extent, np.abs(origins + pose[:, :3]).max())
    return extent


def set_ray_offset(renderer, paths, extent_m):
    """Configure products of standalone SDK stills that do not use Lab CameraCfg."""
    import numpy as np
    from ovrtx import FilterKind, PrimMode

    key = "omni:rtx:geometry:rayOffset"
    existing = set(renderer.query_prims(require_all=[(FilterKind.HAS_ATTRIBUTE, key)]))
    # A product without an authored value still needs it created explicitly.
    value = np.array([ray_offset(extent_m)], dtype=np.float32)
    for path in paths:
        mode = PrimMode.MUST_EXIST if path in existing else PrimMode.CREATE_NEW
        renderer.write_attribute([path], key, value, prim_mode=mode)
        if not np.array_equal(np.from_dlpack(renderer.read_attribute(key, [path])), value):
            raise RuntimeError(f"OVRTX did not apply {key} on {path}")


def product_settings(extent_m):
    """CameraCfg authors these on *each* product before the detached stage loads."""
    return {"omni:rtx:geometry:rayOffset": ("Float", ray_offset(extent_m)),
            "omni:rtx:rtpt:extraSpecularAndTransmissiveBounces": ("UInt", EXTRA_SPECULAR_AND_TRANSMISSIVE_BOUNCES),
            "omni:rtx:rt:ambientLight:intensity": ("Float", 0.)}


def check_products(renderer, paths, settings):
    import numpy as np

    for key, (_, target) in settings.items():
        expected = np.array([target], dtype=np.float32)
        for path in paths:
            if not np.array_equal(np.from_dlpack(renderer.read_attribute(key, [path])), expected):
                raise RuntimeError(f"OVRTX did not apply {key} on {path}")


def tune_products(sim, configs, backend, *, isolate_clones):
    """Set stable scene exposure and isolate cloned cameras."""
    import numpy as np
    from ovrtx import FilterKind

    try:
        renderer = _renderer(sim, configs)
        paths = list(renderer.query_prims(require_all=[(FilterKind.PRIM_TYPE, "RenderProduct")]))
        if not paths:
            raise RuntimeError("no camera render products registered")
        check_products(renderer, paths, configs[0][1].render_settings)
        if isolate_clones:
            # Lab enables this viewer option in its detached export. OVRTX 0.7
            # can then show neighbours even to partitioned cameras when the
            # partition bounds are large (e.g. a room floor). This is a scene
            # setting, not a CameraCfg product attribute.
            option = "omni:rtx:scenePartitioning:showAllPartitionsByDefault"
            settings = list(renderer.query_prims(require_all=[(FilterKind.PRIM_TYPE, "RenderSettings"),
                                                               (FilterKind.HAS_ATTRIBUTE, option)]))
            if settings:
                renderer.write_attribute(settings, option, np.zeros(len(settings), dtype=np.bool_))
        if not callable(renderer.reset):
            raise TypeError("OVRTX history reset is unavailable")
    except (AttributeError, TypeError, ValueError, RuntimeError) as exc:
        raise unavailable(f"could not configure OVRTX camera products: {exc}", backend) from exc
    return renderer


def _renderer(sim, configs):
    # Public Lab lookup; the renderer's detached stage and SDK owner are the
    # pinned Lab/OVRTX boundary audited in isaaclab-newton.yaml.
    return sim.get_or_create_backend(configs[0][1].renderer_cfg).backend.renderer


def light_root(row):
    root = "/World/UniEnvOvrtxLights"
    return root if row is None else f"{root}/env_{row}"


def update_lights(sim, renderer, rigs, *, reset):
    """Copy changed USD Lux opinions into the detached legacy OVRTX scene."""
    import numpy as np
    from pxr import UsdGeom, UsdLux

    stage = sim.stage
    paths = [f"{light_root(row if len(rigs) > 1 else None)}/light_{spec.name.encode().hex()}"
             for row, rig in enumerate(rigs) for spec in rig.lights]
    if rigs[0].dome is not None:
        paths.append("/World/UniEnvDome")
    lights = [UsdLux.LightAPI(stage.GetPrimAtPath(path)) for path in paths]
    if not lights:
        return
    from ovrtx import Semantic

    renderer.write_attribute(paths, "inputs:intensity", np.asarray([light.GetIntensityAttr().Get() for light in lights], np.float32))
    renderer.write_attribute(paths, "inputs:color", np.asarray([light.GetColorAttr().Get() for light in lights], np.float32))
    cache = UsdGeom.XformCache()
    matrices = np.asarray([cache.GetLocalToWorldTransform(light.GetPrim()) for light in lights], dtype=np.float64)
    renderer.write_attribute(paths, "omni:xform", matrices, semantic=Semantic.XFORM_MAT4x4)
    if reset:
        renderer.reset()
