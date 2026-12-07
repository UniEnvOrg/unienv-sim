"""Lifecycle of Isaac Lab's process-wide runtime and current simulation context."""
import atexit
from contextlib import ExitStack
import sys

_stack = ExitStack()
_mode = None


def _shutdown():
    _stack.close()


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
        if not has_kit():
            atexit.register(_shutdown)
            _stack.enter_context(launch_simulation(SimulationCfg(physics=physics, device=device), dict(
                headless=True, device=device, livestream=0, require_kit=kit, enable_cameras=kit,
                kit_args="--/renderer/multiGpu/enabled=false" if kit else "")))
        _mode = (kit, device)
    return physics
