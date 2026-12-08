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
    after_reload_priorities = {0}
    after_reset_priorities = {0}
    post_environment_step_priorities = {0}
    evaluate_at_control_boundary = False
    has_reward = True
    has_termination_signal = True
    has_truncation_signal = True

    def __init__(self, world: SimWorld, name: str = "task", *, success_terminates: bool = True,
                 max_episode_steps: Optional[int] = None):
        if max_episode_steps is not None and (not isinstance(max_episode_steps, int) or max_episode_steps < 1):
            raise ValueError("max_episode_steps must be a positive integer")
        self.world, self.name = world, name
        self.control_timestep = world.scene.control_dt
        self.success_terminates = success_terminates
        self.max_episode_steps = max_episode_steps
        self._steps = None
        self._signals = None

    def after_reload(self, *, priority=0, mask=None):
        self.after_reset(priority=priority, mask=mask)

    def after_reset(self, *, priority=0, mask=None):
        if mask is None or self._steps is None:
            self._steps = self.backend.zeros((self.world.batch_size,), dtype=self.backend.int32, device=self.device)
        else:
            self._steps = self.backend.where(self.backend.asarray(mask, device=self.device), 0, self._steps)
        self._signals = None

    def post_environment_step(self, dt, *, priority=0):
        self._steps = self._steps + 1
        self._signals = None

    def control_step_finished(self):
        """Advance an opted-in task at the result boundary of ``make_env().step()``."""
        self._steps = self._steps + 1
        self._signals = None

    def _evaluate(self):
        if self._signals is None:
            signals = self.evaluate(self.world.state())
            xp = self.backend
            reward = xp.asarray(signals.reward, dtype=xp.default_floating_dtype, device=self.device)
            terminated = xp.asarray(signals.terminated, dtype=xp.default_boolean_dtype, device=self.device)
            success = xp.asarray(signals.success, dtype=xp.default_boolean_dtype, device=self.device)
            if any(x.shape != (self.world.batch_size,) for x in (reward, terminated, success)):
                raise ValueError("Task reward, terminated and success must have shape (num_envs,)")
            if self.success_terminates:
                terminated = terminated | success
            self._signals = TaskSignals(reward, terminated, success, signals.info)
        return self._signals

    def get_reward(self):
        return self._evaluate().reward

    def get_termination(self):
        return self._evaluate().terminated

    def get_truncation(self):
        return (self.backend.zeros_like(self._steps, dtype=self.backend.default_boolean_dtype)
                if self.max_episode_steps is None else self._steps >= self.max_episode_steps)

    def get_info(self):
        signals = self._evaluate()
        return {**(signals.info or {}), "success": signals.success}

    @abstractmethod
    def evaluate(self, state: StateDict) -> TaskSignals:
        """Compute the task signals from the world state after a step (and after a reset, for success)."""
