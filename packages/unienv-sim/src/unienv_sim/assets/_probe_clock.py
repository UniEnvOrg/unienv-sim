"""Choose the loaded G7 clock from the canonical source, not a backend variant."""
from dataclasses import dataclass
from math import floor, isclose, isfinite

from ._probe_configurations import ProbeUnavailable

_HARNESS_INTERVAL = .01
_MJCF_DEFAULT = .002


def _leaf_clocks(asset):
    if asset.composition is not None:
        for part in asset.composition.parts.values():
            yield from _leaf_clocks(part)
    else:
        imported = asset._alternative_imports.get(asset._canonical_path)
        if imported is not None and imported.ir.provenance is not None:
            yield imported.ir.provenance.source_format, imported.authored_timesteps


@dataclass(frozen=True)
class ProbeClock:
    mode: str
    timestep_s: float | None
    control_dt_s: float = _HARNESS_INTERVAL

    @classmethod
    def source(cls, asset):
        leaves = list(_leaf_clocks(asset))
        declared = sorted({step for _, steps in leaves for step in steps})
        if any(not isfinite(step) or step <= 0 for step in declared):
            raise ProbeUnavailable('canonical source has an invalid physics timestep')
        if len(declared) > 1:
            raise ProbeUnavailable(f'canonical source has conflicting physics timesteps (s): {declared}')
        if declared:
            mode, step = 'authored', declared[0]
        elif any(fmt == 'mjcf' for fmt, _ in leaves):
            mode, step = 'mjcf_default', _MJCF_DEFAULT
        else:
            return cls('backend_default', None)
        # Nearest positive integer multiple to the nominal harness interval;
        # halfway ties take the longer interval. Never round the physics step.
        ratio = _HARNESS_INTERVAL / step
        if not isfinite(ratio):
            raise ProbeUnavailable('canonical timestep is too small to schedule a G7 tick')
        multiple = max(1, floor(ratio + .5))
        return cls(mode, step, multiple * step)

    def observe(self, world, evidence):
        actual = world.world_timestep
        substep = getattr(world._composed_world, 'world_subtimestep', None)
        substep = actual if substep is None else substep
        evidence.update(world_timestep_s=actual, world_subtimestep_s=substep)
        if self.timestep_s is not None and not all(
                x is not None and isclose(self.timestep_s, x, rel_tol=1e-7) for x in (actual, substep)):
            raise ProbeUnavailable(f'adapter cannot honor source step {self.timestep_s:g} s '
                                   f'(world step {actual} s, substep {substep} s)')
