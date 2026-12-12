"""A batched task with recorded parameters and consecutive-step success."""
from types import MappingProxyType
from typing import Mapping

import numpy as np
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata

from unienv_sim import Pose
from unienv_sim.nodes import TaskNode, TaskSignals
from unienv_sim.scene import Choice, Dist, Fixed, Normal, PlanarPose, Uniform

from ..state import Leaf, _bind_leaves, _read_leaves

__all__ = ["DrillBoardTask", "HammerOnShelfTask", "ObjectRelocateTask", "OpenArticulatedJointTask",
           "ReachTask", "SweepTrashTask", "Task", "TaskSignals", "TowelFoldTask"]


def _is_pose(dist):
    if isinstance(dist, PlanarPose):
        return True
    if isinstance(dist, Choice):
        return any(isinstance(option, Pose) for option in dist.options)
    if isinstance(dist, Fixed):
        return isinstance(dist.value, Pose)
    if isinstance(dist, Uniform):
        return isinstance(dist.low, Pose) or isinstance(dist.high, Pose)
    return isinstance(dist, Normal) and isinstance(dist.mean, Pose)


class Task(TaskNode):
    """Read a declared state subset and maintain per-environment success holds.

    ``evaluate`` receives a flat mapping with keys from ``leaves()`` and may
    read ``parameters`` (device arrays sampled once per reset). Reward and
    early termination are independent of whether a success hold has completed.
    ``goal`` is an optional parameter, also exposed as a top-level observation.
    """
    # Bind and evaluate after the ordinary observation and sensor setup hooks.
    after_reload_priorities = {-1}
    post_environment_step_priorities = frozenset()
    evaluate_at_control_boundary = True
    params: Mapping[str, Dist] = MappingProxyType({})

    def __init__(self, world, name="task", *, success_hold=1, success_terminates=True, max_episode_steps=None):
        if type(success_hold) is not int or not 1 <= success_hold < 2**31 - 1:
            raise ValueError("success_hold must be a positive int32 step count")
        super().__init__(world, name, success_terminates=success_terminates, max_episode_steps=max_episode_steps)
        self.success_hold = success_hold
        self.parameters = {}

    def leaves(self) -> Mapping[str, Leaf]:
        return {}

    def _draw(self, phase, host_mask=None):
        return {key: self.world.sampler.draw(dist, f"{self.name}.{key}", host_mask, phase=phase, pose=key in self._poses)
                for key, dist in self._distributions.items()}

    def _parameter_space(self, key, draw):
        xp = self.backend
        kind = draw.dtype.kind
        if kind == "b":
            return BinarySpace(xp, shape=draw.shape, device=self.device, metadata=metadata("task"))
        if kind in "iu":
            # Use int32 on all backends (JAX need not have int64 enabled).
            dtype = xp.int32
            limits = xp.iinfo(dtype)
            low, high = int(limits.min), int(limits.max)
            dist = self._distributions[key]
            values = np.asarray(dist.options) if isinstance(dist, Choice) else draw
            if values.size and (int(values.min()) < low or int(values.max()) > high):
                raise ValueError(f"Task parameter {key!r} exceeds int32 range")
        elif kind == "f" and np.isfinite(draw).all():
            dtype = xp.default_floating_dtype
            low, high = -float("inf"), float("inf")
        else:
            raise ValueError(f"Task parameter {key!r} needs finite real numeric or boolean values")
        return BoxSpace(xp, shape=draw.shape, dtype=dtype, low=low, high=high, device=self.device,
                        metadata=metadata("task"))

    def after_reload(self, *, priority=0, mask=None):
        xp = self.backend
        if self._steps is not None and mask is not None:
            self._resample("reload", mask)
            return
        self._distributions = dict(self.params)
        if any(not isinstance(k, str) or not k or not isinstance(v, Dist) for k, v in self._distributions.items()):
            raise ValueError("Task params must map nonempty names to scene distributions")
        _, self._readers = _bind_leaves(self.world, self.leaves())
        self._poses = {k for k, dist in self._distributions.items() if _is_pose(dist)}
        # The initial episode uses the build stream. On the first real reset
        # the reset stream is still at episode zero and must be a new draw.
        draws = self._draw("build")
        self._param_spaces = {k: self._parameter_space(k, v) for k, v in draws.items()}
        spaces = {"params": DictSpace(xp, self._param_spaces, device=self.device)}
        if "goal" in self._param_spaces:
            spaces["goal"] = self._param_spaces["goal"]
        self.observation_space = DictSpace(xp, spaces, device=self.device)
        self.parameters = {k: self._param(v, k) for k, v in draws.items()}
        self._apply_parameters(self.parameters, None)
        TaskNode.after_reset(self, priority=priority)
        self._held = xp.zeros_like(self._steps)
        # Validate the user-provided signal layout once, before rollout.
        self._signals = self._read_signals(check=True)

    def _param(self, draw, key):
        return self.backend.asarray(draw, dtype=self._param_spaces[key].dtype, device=self.device)

    def after_reset(self, *, priority=0, mask=None):
        self._resample("reset", mask)

    def _resample(self, phase, mask):
        xp = self.backend
        super().after_reset(mask=mask)
        if mask is None:
            self.parameters = {k: self._param(v, k) for k, v in self._draw(phase).items()}
            self._held = xp.zeros_like(self._held)
            self._apply_parameters(self.parameters, None)
        else:
            self._held = xp.where(xp.asarray(mask, device=self.device), 0, self._held)
            if self._distributions:
                ids = self.world.env_ids(mask)
                host = np.zeros(self.world.batch_size, dtype=bool)
                host[ids] = True
                rows = xp.asarray(ids, dtype=xp.default_index_dtype, device=self.device)
                packed = {k: self._param(v, k) for k, v in self._draw(phase, host).items()}
                self._apply_parameters(packed, host)
                self.parameters = {k: xp.at(self.parameters[k])[rows].set(v, copy=True) for k, v in packed.items()}

    def _apply_parameters(self, packed, mask):
        """Optional state initialization from the same packed draws exposed in params."""

    def get_observation(self):
        out = {"params": self.parameters}
        if "goal" in self.parameters:
            out["goal"] = self.parameters["goal"]
        return out

    def _read_signals(self, *, advance=False, check=False):
        xp = self.backend
        state = _read_leaves(self._readers, self.world.state()) if self._readers else {}
        result = self.evaluate(state)
        reward = xp.asarray(result.reward, dtype=xp.default_floating_dtype, device=self.device)
        terminated = xp.asarray(result.terminated, dtype=xp.default_boolean_dtype, device=self.device)
        raw_success = xp.asarray(result.success, dtype=xp.default_boolean_dtype, device=self.device)
        if check and any(x.shape != (self.world.batch_size,) for x in (reward, terminated, raw_success)):
            raise ValueError("Task reward, terminated and success must have shape (num_envs,)")
        if advance:
            self._held = xp.where(raw_success, xp.minimum(self._held + 1, self.success_hold), 0)
        success = self._held >= self.success_hold
        if self.success_terminates:
            terminated = terminated | success
        return TaskSignals(reward, terminated, success, result.info)

    def control_step_finished(self):
        self._steps = self._steps + 1
        self._signals = self._read_signals(advance=True)

    def _evaluate(self):
        if self._signals is None:
            self._signals = self._read_signals()
        return self._signals


from .articulated import OpenArticulatedJointTask
from .drill_board import DrillBoardTask
from .hammer_on_shelf import HammerOnShelfTask
from .sweep_trash import SweepTrashTask
from .tabletop import ObjectRelocateTask, ReachTask
from .towel_fold import TowelFoldTask
