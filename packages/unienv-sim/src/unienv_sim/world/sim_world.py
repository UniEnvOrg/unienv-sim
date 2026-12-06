"""The physics role: a UniEnv ``World`` that is the handler of one simulator.

``SimWorld`` implements UniEnv's World lifecycle (reload, reload_stage2, after_reload, reset,
after_reset, step) on top of a small set of backend hooks, and owns everything that must live in
one place: the simulator, canonical <-> native index maps, cache invalidation after a state write,
reset masks and both reload stages. Nothing else writes simulator state.

Backend authors implement:
- ``build``: add the scene's entities (not compiled yet). Called on every full reload.
- ``compile``: compile / start the simulation. Called in after_reload.
- ``step``, ``state``, ``state_space``, ``write_state``, ``set_joint_targets``, ``index``, ``native``.
Optional: ``prepare`` (reload stage 2, e.g. spawn and clone before starting), ``reset_envs``
(clear transient solver state), ``reload_envs`` (masked reload, with the ``masked_reload`` capability).

The core does the rest: it samples the scene per environment, writes the sampled initial states
through ``write_state`` after compile and on every reset, parks inactive slot choices, and checks
capabilities before any simulator is imported.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, FrozenSet, Literal, Mapping, Optional, Sequence

from unienv_interface.space import DictSpace
from unienv_interface.world import World

from ..assets.asset import Assets
from ..scene.sample import SceneSample, SceneSampler
from ..scene.spec import SceneSpec
from ..state.fields import StateDict
from .capabilities import PhysicsCapabilities
from .index import IndexMaps

Role = Literal["physics", "render"]
JointTargetKind = Literal["position", "velocity", "effort"]


class SimWorld(World, ABC):
    """A simulator in the physics role. ``batch_size`` is the number of environments; arrays are on
    ``backend`` / ``device``. ``world_timestep`` is set by the backend (its physics step times its
    substeps) and must divide ``scene.control_dt``."""

    capabilities: PhysicsCapabilities
    scene: SceneSpec
    sampler: SceneSampler
    #: The roles this instance plays in the current pairing ({"physics"} or {"physics", "render"}).
    roles: FrozenSet[Role]
    #: Set by make_world: the render pipeline cameras go through, and the debug-drawing API.
    render_pipeline: Any = None
    viz: Any = None

    def __init__(self, scene: SceneSpec, *, num_envs: int, device: Any = None,
                 seed: Optional[int] = None, options: Optional[Mapping[str, Any]] = None):
        """``options`` are this backend's section of ``scene.physics.backends`` merged with make_world's
        ``options``; unknown keys must raise."""
        raise NotImplementedError

    # ------------------------------------------------------------ lifecycle (implemented by the core)
    def reload(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Full reload: sample the scene ("build" phase) and call ``build``. Masked reload: sample the
        reload-time fields of the selected envs and call ``reload_envs``."""
        raise NotImplementedError

    def reload_stage2(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Calls ``prepare``; nodes then edit the built, not yet compiled scene."""
        raise NotImplementedError

    def after_reload(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Calls ``compile`` (full reload), then writes the sampled initial state."""
        raise NotImplementedError

    def reset(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Samples the reset-time fields of the selected envs, calls ``reset_envs`` and writes the state."""
        raise NotImplementedError

    # ------------------------------------------------------------ backend hooks
    @abstractmethod
    def build(self, scene: SceneSpec, sample: SceneSample, physics_assets: Assets,
              visual_assets: Assets, roles: FrozenSet[Role]) -> None:
        """Add every entity of ``scene`` (with the build-time values in ``sample``). Both asset sets are
        always given; they are lazy, so load only what the roles you play need. Don't compile yet."""

    def prepare(self, mask: Any = None) -> None:
        """Reload stage 2: build what can exist before compiling (e.g. Isaac: spawn and clone)."""

    @abstractmethod
    def compile(self) -> None:
        """Compile / start the simulation; afterwards ``state_space`` and ``index`` are final."""

    def reset_envs(self, mask: Any = None) -> None:
        """Clear transient solver state (warm starts, contact caches) of the selected envs."""

    def reload_envs(self, sample: SceneSample, mask: Any) -> None:
        """Rebuild only the selected envs. Only called with the ``masked_reload`` capability."""
        raise NotImplementedError

    @abstractmethod
    def step(self) -> float:
        """Advance every environment by ``world_timestep``; returns the elapsed time."""

    # ------------------------------------------------------------ state and actuation
    @property
    @abstractmethod
    def state_space(self) -> DictSpace:
        """Describes ``state()`` (entity -> field -> array), with names, units, frames in metadata."""

    @abstractmethod
    def state(self, mask: Any = None) -> StateDict:
        """L0 + L1 state, batched, cached until the next step or write. With ``mask``, only the
        selected envs' rows, in env order."""

    @abstractmethod
    def write_state(self, fields: StateDict, mask: Any = None) -> None:
        """Write any subtree of the state for the selected envs (``fields`` hold their rows in env order)."""

    @abstractmethod
    def set_joint_targets(self, entity: str, kind: JointTargetKind, values: Any,
                          joint_ids: Optional[Sequence[int]] = None, mask: Any = None) -> None:
        """Set actuator targets; ``joint_ids`` are canonical joint indices (``None``: all movable joints)."""

    @property
    @abstractmethod
    def index(self) -> IndexMaps:
        """Canonical <-> native joint / body index maps per entity."""

    @property
    @abstractmethod
    def native(self) -> Any:
        """The backend's own handle (mjModel / mjData, gs.Scene, Isaac stage, ...), for native nodes."""
