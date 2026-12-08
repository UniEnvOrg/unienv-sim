"""Lifecycle of Isaac Lab's process-wide runtime and current simulation context."""
import atexit
from contextlib import ExitStack
import sys

from .spec import PYTHON_VERSION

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
            _stack.enter_context(launch_simulation(SimulationCfg(physics=physics, device=device), dict(
                headless=True, device=device, livestream=0, require_kit=uses_kit, enable_cameras=uses_kit,
                kit_args="--/renderer/multiGpu/enabled=false" if uses_kit else "")))
        _mode = (uses_kit, device)
    return physics
