"""Lifecycle of Isaac Lab's process-wide runtime and current simulation context."""
import atexit
from contextlib import ExitStack
import sys

_stack = ExitStack()
_mode = None


def _shutdown():
    _stack.close()


def prepare_kit_assets(*, device=None):
    """Start Kit before local USD imports can load the standalone USD ABI."""
    import torch

    selected = torch.device(device or "cuda:0")
    if selected.type != "cuda":
        raise ValueError("Isaac Lab plugin requires CUDA")
    launch(kit=True, physx=True, device=str(selected if selected.index is not None else torch.device("cuda:0")))


def prepare_newton_assets(*, device=None):
    # The first USD stage can initialize the schema registry. Register the
    # Newton schemas before eager ranked conversion opens that stage.
    import newton_usd_schemas  # noqa: F401


def launch(*, kit, physx, device):
    global _mode
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError("Isaac Lab 3 requires Python 3.12; see the plugin installation instructions")
    from isaaclab.app import launch_simulation
    from isaaclab.sim import SimulationCfg, SimulationContext
    from isaaclab.utils.version import has_kit

    if SimulationContext.instance() is not None:
        raise RuntimeError("Isaac Lab 3 allows only one live SimulationContext per process; close the existing world first")
    if (_mode is not None and _mode != (kit, device)) or (not kit and has_kit()):
        raise RuntimeError("Kit and kit-less Isaac Lab (or multiple Isaac devices) require separate processes")
    if physx:
        from isaaclab_physx.physics import PhysxCfg

        physics = PhysxCfg()
    else:
        from isaaclab_newton.physics import MJWarpSolverCfg, NewtonCfg

        physics = NewtonCfg(solver_cfg=MJWarpSolverCfg(integrator="implicitfast"))
    if _mode is None:
        if kit and not has_kit() and "pxr.Tf" in sys.modules:
            raise RuntimeError("Standalone USD is already loaded. Start Kit with prepare_kit_assets() before loading USD, "
                               "or run the Isaac Lab backend in a separate host.")
        if not has_kit():
            atexit.register(_shutdown)
            _stack.enter_context(launch_simulation(SimulationCfg(physics=physics, device=device), dict(
                headless=True, device=device, livestream=0, require_kit=kit, enable_cameras=kit,
                kit_args="--/renderer/multiGpu/enabled=false" if kit else "")))
        _mode = (kit, device)
    return physics
