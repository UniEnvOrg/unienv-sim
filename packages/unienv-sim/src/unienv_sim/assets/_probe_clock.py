"""Choose the loaded G7 clock from the canonical source, not a backend variant."""
from dataclasses import dataclass
from math import floor, isclose, isfinite

from unienv_interface.remote import RemoteError

from ._loaded_model import array
from ._probe_configurations import ProbeUnavailable

_HARNESS_INTERVAL = .01


def loaded_clock(adapter, entity):
    """Read the timing used by the loaded engine, not its UniEnv wrapper."""
    backend = adapter.backend_name
    if backend in {'mujoco', 'mjwarp', 'mjx'}:
        model = adapter.native_binding(entity).model if backend == 'mujoco' else adapter.native[0]
        substep = float(array(model.opt.timestep).reshape(-1)[0])
        step = substep * adapter._substeps  # Actual native calls per world.step().
    elif backend == 'genesis':
        scene = adapter.native
        substep, step = scene.rigid_solver.substep_dt, scene.dt
    elif backend == 'isaaclab-newton':
        sim = adapter.native
        # NewtonManager passes this installed substep to Solver.step. With
        # SolverMuJoCo it sets opt.timestep inside that call, not at build.
        manager = sim.physics_manager
        substep = manager.get_solver_dt()
        step = substep * sim.cfg.physics.num_substeps
        solver = getattr(manager, '_solver', None)
        if sim.get_physics_step_count() and type(solver).__name__ == 'SolverMuJoCo':
            model = solver.mj_model if solver.use_mujoco_cpu else solver.mjw_model
            substep = float(array(model.opt.timestep).reshape(-1)[0])
    elif backend in {'isaaclab', 'ovphysx'}:
        # These SimulationContext/PhysicsManager values are passed directly to
        # PhysX simulate(dt) and OvPhysX step_sync(dt), one call per world tick.
        sim = adapter.native
        step = substep = (sim.get_physics_dt() if backend == 'isaaclab' else sim.physics_manager.get_physics_dt())
    else:
        raise ProbeUnavailable(f'no native timestep readback for {backend}')
    return {'native_timestep_s': float(step), 'native_subtimestep_s': float(substep)}


def _leaf_clocks(asset):
    if asset.composition is not None:
        for part in asset.composition.parts.values():
            yield from _leaf_clocks(part)
    else:
        imported = asset._alternative_imports.get(asset._canonical_path)
        if imported is not None and imported.ir.provenance is not None:
            yield imported.ir.provenance.source_format, imported.source_timesteps


@dataclass(frozen=True)
class ProbeClock:
    mode: str
    timestep_s: float | None
    control_dt_s: float = _HARNESS_INTERVAL

    @classmethod
    def source(cls, asset):
        leaves = list(_leaf_clocks(asset))
        effective = sorted({step for _, steps in leaves for step in steps})
        if any(not isfinite(step) or step <= 0 for step in effective):
            raise ProbeUnavailable('canonical source has an invalid physics timestep')
        if len(effective) > 1:
            raise ProbeUnavailable(f'canonical source has conflicting physics timesteps (s): {effective}')
        if not effective:
            return cls('backend_default', None)
        mode = 'mjcf_effective' if any(fmt == 'mjcf' for fmt, _ in leaves) else 'authored'
        step, = effective
        # Nearest positive integer multiple to the nominal harness interval;
        # halfway ties take the longer interval. Never round the physics step.
        ratio = _HARNESS_INTERVAL / step
        if not isfinite(ratio):
            raise ProbeUnavailable('canonical timestep is too small to schedule a G7 tick')
        multiple = max(1, floor(ratio + .5))
        return cls(mode, step, multiple * step)

    def observe(self, world, evidence, *, host):
        adapter = world._composed_world
        actual = world.world_timestep
        substep = getattr(adapter, 'world_subtimestep', None)
        substep = actual if substep is None else substep
        evidence.update(world_timestep_s=actual, world_subtimestep_s=substep)
        try:
            native = (adapter._loaded_parity('asset', 'clock') if host is not None
                      else loaded_clock(adapter, 'asset'))
            step, tick = native['native_timestep_s'], native['native_subtimestep_s']
            if not all(isfinite(x) and x > 0 for x in (step, tick)):
                raise ValueError(f'invalid timestep values: {native}')
        except (RemoteError, AttributeError, KeyError, ValueError, TypeError, IndexError) as exc:
            raise ProbeUnavailable(f'native timestep readback unavailable: {exc}') from exc
        evidence.update(native)
        if self.timestep_s is not None and not all(
                x is not None and isclose(self.timestep_s, x, rel_tol=1e-7) for x in (actual, substep, step, tick)):
            raise ProbeUnavailable(f'adapter cannot honor source step {self.timestep_s:g} s '
                                   f'(loaded solver step {step:g} s, substep {tick:g} s; '
                                   f'adapter reports {actual} s, {substep} s)')
        if not isclose(actual, step, rel_tol=1e-7) or not isclose(substep, tick, rel_tol=1e-7):
            raise ProbeUnavailable(f'loaded solver timing {step:g} s / {tick:g} s differs from the adapter clock')
