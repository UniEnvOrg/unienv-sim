"""Lifecycle of Isaac Lab's process-wide runtime and current simulation context."""
import atexit
from contextlib import ExitStack
import os
import sys

from unienv_sim.errors import UnienvSimError
from unienv_sim.plugins._metadata import installed_version
from unienv_sim.plugins.upstream import satisfies

from .spec import NEWTON_MUJOCO, PYTHON_VERSION

_stack = ExitStack()
_mode = None


def _shutdown():
    _stack.close()


def cuda_device(device=None):
    """Normalize the explicit CUDA device before launching either runtime."""
    import torch

    selected = torch.device(device or "cuda:0")
    if selected.type != "cuda":
        raise ValueError("Isaac Lab plugin requires CUDA")
    return str(selected if selected.index is not None else torch.device("cuda:0"))


def prepare_kit_assets(*, device=None):
    """Start Kit before local USD imports can load the standalone USD ABI."""
    launch(uses_kit=True, device=cuda_device(device))


def optix_unavailable(reason):
    from unienv_sim.errors import unsupported
    from unienv_sim.world.build_report import OUTPUT_RULES

    route = "isaaclab-newton.optix"
    return unsupported(OUTPUT_RULES, "output.instance.unsupported", f"renderer/{route}",
                       f"{route} unavailable: {reason}", role="render", consumer=route)


def require_optix(device):
    """Check the selected device and optional Lab renderer before launching a world."""
    try:
        import warp as wp
        import warp_optix
        from isaaclab_newton.renderers import NewtonOptixRendererCfg  # noqa: F401

        warp_optix.get_context(wp.get_device(str(device)))
    except Exception as exc:
        raise optix_unavailable("requires unienv-sim-isaaclab[optix], Isaac Lab 3.1.0 "
                                f"and an RTX GPU ({exc})") from exc


def require_newton_mujoco():
    """Newton 1.6.1 uses add_geom(solmix=...) and the 3.12 contact_force_fn signature."""
    newton = installed_version("newton")
    if not newton or not satisfies(newton, "==1.6.1"):
        return  # Other Newton releases (e.g. the OptiX stack) have different requirements.
    # MuJoCo 4.x can install the bindings via mujoco-core without the metapackage.
    core = installed_version("mujoco-core")
    mujoco = core or installed_version("mujoco") or "not installed"
    mjwarp = installed_version("mujoco-warp") or "not installed"
    if not (satisfies(mujoco, NEWTON_MUJOCO) and satisfies(mjwarp, NEWTON_MUJOCO)):
        raise UnienvSimError(
            f"isaaclab-newton: Newton {newton} requires mujoco{NEWTON_MUJOCO} and mujoco-warp{NEWTON_MUJOCO}; "
            f"found {'mujoco-core' if core else 'mujoco'} {mujoco} and mujoco-warp {mjwarp}. "
            "Install the matching pair in a separate Newton environment."
        )


def prepare_newton_assets(*, device=None):
    # The first USD stage can initialize the schema registry. Register the
    # Newton schemas before eager ranked conversion opens that stage.
    import newton_usd_schemas  # noqa: F401


def prepare_ovphysx_assets(*, device=None):
    """Load the wheel's codeless PhysX schemas before any asset opens a stage."""
    from ._ovphysx import prepare_schemas

    prepare_schemas()


def launch(*, uses_kit, device, options=None, physics_scene=None, proxy_bodies=(), kit_pair_hint=None,
           ovrtx=False, ovphysx=False):
    global _mode
    if sys.version_info[:2] != PYTHON_VERSION:
        raise RuntimeError("Isaac Lab 3 requires Python 3.12; see the plugin installation instructions")
    from isaaclab.app import launch_simulation
    from isaaclab.sim import SimulationCfg, SimulationContext
    from isaaclab.utils.version import has_kit

    backend = "ovphysx" if ovphysx else "isaaclab-newton"
    if ovrtx and has_kit():
        from ._ovrtx import unavailable

        raise unavailable("OVRTX and Kit cannot share a process; host one renderer separately", backend)
    if SimulationContext.instance() is not None:
        raise RuntimeError("Isaac Lab 3 allows only one live SimulationContext per process; close the existing world first")
    if (_mode is not None and _mode != (uses_kit, device)) or (not uses_kit and has_kit()):
        raise RuntimeError("Kit and kit-less Isaac Lab (or multiple Isaac devices) require separate processes")
    from ._native_options import configure

    if not uses_kit and _mode is None:
        # Register NewtonMimicAPI before the first stage initializes OpenUSD's
        # schema registry, even for an ordinary unranked physics asset.
        prepare_newton_assets()
    if ovphysx:
        prepare_ovphysx_assets()

    if physics_scene is not None and physics_scene.deformables and not (uses_kit or ovphysx):
        from ._deformables import newton_config

        physics = newton_config(physics_scene, options or {}, proxy_bodies)
    else:
        physics = configure(uses_kit=uses_kit, options=options, kit_pair_hint=kit_pair_hint, ovphysx=ovphysx)
    if ovrtx:
        from ._ovrtx import launch_ovrtx

        launch_ovrtx(backend)
    if _mode is None:
        if uses_kit and not has_kit() and "pxr.Tf" in sys.modules:
            raise RuntimeError("Standalone USD is already loaded. Start Kit with prepare_kit_assets() before loading USD, "
                               "or run the Isaac Lab backend in a separate host.")
        if not has_kit():
            atexit.register(_shutdown)
            audit_root = os.environ.get("UNIENV_SIM_KIT_AUDIT_ROOT") if uses_kit else None
            if audit_root:
                # Pass separate argv tokens (KitLauncher splits kit_args on spaces).
                # Kit's default portable mode writes into the installed package.
                from unienv_sim.assets.cache_store import cache_home

                # Only RTX/MDL derived caches may survive the audit. In
                # particular, omni_cache also holds generated Python code.
                cache = cache_home() / "kit-audit-cache"
                cache.mkdir(parents=True, exist_ok=True, mode=0o700)
                argv = sys.argv.copy()
                sys.argv.extend(("--portable-root", audit_root, "--reset-user",
                                 "--/app/extensions/registryEnabled=false",
                                 f"--/rtx/shaderDb/shaderCachePath={cache}/shadercache",
                                 f"--/rtx/shaderDb/driverShaderCachePath={cache}/nv_shadercache",
                                 f"--/UJITSO/datastore/localCachePath={cache}/DerivedDataCache"))
            try:
                _stack.enter_context(launch_simulation(SimulationCfg(physics=physics, device=device), dict(
                    headless=True, device=device, livestream=0, require_kit=uses_kit, enable_cameras=uses_kit,
                    kit_args="--/renderer/multiGpu/enabled=false" if uses_kit else "")))
            finally:
                if audit_root:
                    sys.argv[:] = argv
        _mode = (uses_kit, device)
    return physics
