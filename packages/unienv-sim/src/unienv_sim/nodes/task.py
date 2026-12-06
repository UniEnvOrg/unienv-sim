"""Tasks: reward, termination, truncation and success as one node.

Success is ``info["success"]``, a boolean of shape (N,), separate from termination; ``make_env``
promotes it to the top level of the env's info. ``success_terminates`` makes success also end the
episode. ``max_episode_steps`` truncates.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from typing import Any, Mapping, Optional

from unienv_interface.world import WorldNode

from ..state.fields import StateDict
from ..world.sim_world import SimWorld


@dataclass
class TaskSignals:
    reward: Any            # (N,) float
    terminated: Any        # (N,) bool, task failure / end condition (success is added when success_terminates)
    success: Any           # (N,) bool
    info: Optional[Mapping[str, Any]] = None


class TaskNode(WorldNode):
    has_reward = True
    has_termination_signal = True
    has_truncation_signal = True

    def __init__(self, world: SimWorld, name: str = "task", *, success_terminates: bool = True,
                 max_episode_steps: Optional[int] = None):
        raise NotImplementedError

    @abstractmethod
    def evaluate(self, state: StateDict) -> TaskSignals:
        """Compute the task signals from the world state after a step (and after a reset, for success)."""
