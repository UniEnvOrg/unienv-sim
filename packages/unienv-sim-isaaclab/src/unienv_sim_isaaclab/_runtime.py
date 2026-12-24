"""Lifecycle of Isaac Lab's process-wide runtime and current simulation context."""
import atexit
from contextlib import ExitStack
import sys

from unienv_sim.errors import UnienvSimError
from unienv_sim.plugins._metadata import installed_version
from unienv_sim.plugins.upstream import satisfies

from . import prepare_newton_assets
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
    """Check the solver bindings against Newton's [sim] requirements."""
    newton = installed_version("newton")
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


def prepare_ovphysx_assets(*, device=None):
    """Load the wheel's codeless PhysX schemas before any asset opens a stage."""
    from ._ovphysx import prepare_schemas

    prepare_schemas()


def launch(*, device, options=None, physics_scene=None, proxy_bodies=(),
           ovrtx=False, ovphysx=False):
    global _mode
    if sys.version_info[:2] != PYTHON_VERSION:
        raise RuntimeError("Isaac Lab 3 requires Python 3.12; see the plugin installation instructions")
    from isaaclab.app import launch_simulation
    from isaaclab.sim import SimulationCfg, SimulationContext

    backend = "ovphysx" if ovphysx else "isaaclab-newton"
    if SimulationContext.instance() is not None:
        raise RuntimeError("Isaac Lab 3 allows only one live SimulationContext per process; close the existing world first")
    if _mode is not None and _mode != device:
        raise RuntimeError("Multiple Isaac devices require separate processes")
    from ._native_options import configure

    if _mode is None:
        # Register NewtonMimicAPI before the first stage initializes OpenUSD's
        # schema registry, even for an ordinary unranked physics asset.
        prepare_newton_assets()
    if ovphysx:
        prepare_ovphysx_assets()

    if physics_scene is not None and physics_scene.deformables and not ovphysx:
        from ._deformables import newton_config

        physics = newton_config(physics_scene, options or {}, proxy_bodies)
    else:
        physics = configure(options=options, ovphysx=ovphysx)
        if physics_scene is not None and not ovphysx:
            from unienv_sim.world._mjwarp_capacity import contact_floor

            # Seed rigid MJWarp with the minimum automatic floor so ordinary
            # small scenes don't need a second solver construction after S0.
            cfg = physics.solver_cfg
            if cfg.nconmax is None and cfg.use_mujoco_contacts and not cfg.use_mujoco_cpu and not cfg.disable_contacts:
                cfg.nconmax = contact_floor(0)
    if ovrtx:
        from ._ovrtx import launch_ovrtx

        launch_ovrtx(backend)
    if _mode is None:
        atexit.register(_shutdown)
        _stack.enter_context(launch_simulation(SimulationCfg(physics=physics, device=device), dict(
            headless=True, device=device, livestream=0, require_kit=False, enable_cameras=False)))
        _mode = device
    return physics
