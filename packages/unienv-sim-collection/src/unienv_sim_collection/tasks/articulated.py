"""A task bound to one finite-travel hinge or slide on a scene fixture."""
from math import isfinite
from numbers import Real

import numpy as np
from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim.errors import unsupported
from unienv_sim.scene import Choice, Dist, Fixed, Normal
from unienv_sim.scene.parity import ParityRule, ParityRules
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import compose_pose

from ..state import Leaf, _binding
from . import Task, TaskSignals
from .predicates import open_fraction

_RULES = ParityRules("task", (
    ParityRule("task.open_joint.layout", "task.open_joint", "refused", "require a bound scalar joint state"),
))


def _check_fraction_support(name, dist):
    missing = object()
    low, high = (getattr(dist, attr, missing) for attr in ("low", "high"))
    if isinstance(dist, Fixed):
        values = (dist.value,)
    elif isinstance(dist, Choice):
        values = dist.options
    elif isinstance(dist, Normal) and isinstance(dist.std, Real) and dist.std == 0:
        # A zero-variance normal is a fixed point; its clipped value is
        # validated by the build draw, including any broadcast bounds.
        values = ()
    else:
        values = tuple(value for value in (low, high) if value is not missing)
    if any(isinstance(value, bool) or not isinstance(value, Real) or not 0 <= value <= 1 for value in values):
        raise ValueError(f"{name} must draw scalar fractions in [0, 1]")
    if low is not missing and high is not missing and low is not None and high is not None and low > high:
        raise ValueError(f"{name} must have ordered bounds")


class OpenArticulatedJointTask(Task):
    """Open one fixture joint from a sampled initial fraction to a sampled target.

    By default the lower joint limit is closed; use ``open_direction=-1``
    when the upper limit is closed. The handle defaults to the joint's child
    link; a named fixture link or IR frame can override it. Observations expose
    the current fraction, world-frame handle pose, and both sampled fractions.
    The reward is opening progress (0 at closed, 1 at open); success holds when
    the fraction is at least ``target - tol`` for ``success_hold`` control steps.
    Custom C3 distributions must always return scalar fractions in [0, 1];
    the task checks the build draw, not subsequent draws.
    """

    def __init__(self, world, robot, fixture, joint, handle=None, *, initial, target,
                 tol=.05, open_direction=1, name="task", **episode):
        super().__init__(world, name, **episode)
        if robot._world is not world:
            raise ValueError("The embodiment must be attached to the task's world")
        if type(open_direction) is not int or open_direction not in (-1, 1):
            raise ValueError("open_direction must be +1 or -1")
        if not isfinite(tol) or not 0 <= tol <= 1:
            raise ValueError("tol must be a finite fraction in [0, 1]")
        if not isinstance(initial, Dist) or not isinstance(target, Dist):
            raise TypeError("initial and target must be C3 distributions")
        self.params = {"initial": initial, "target": target}
        self._fixture, self._joint, self._handle = fixture, joint, handle
        self._tol, self._direction = tol, open_direction

    def leaves(self):
        return {"joint_pos": Leaf(self._fixture, f.JOINT_POS, (self._joint,))}

    def _parameter_space(self, key, draw):
        # Task calls this once with its actual C3 build draw, on the host.
        _check_fraction_support(key, self._distributions[key])
        value = np.asarray(draw)
        if (value.shape != (self.world.batch_size,) or value.dtype.kind not in "fiu" or
                not np.all(np.isfinite(value) & (0 <= value) & (value <= 1))):
            raise ValueError(f"{key} must draw one real finite fraction in [0, 1] per environment")
        return BoxSpace(self.backend, shape=value.shape, dtype=self.backend.default_floating_dtype,
                        low=0., high=1., device=self.device, metadata=metadata("task"))

    def _refuse_layout(self, detail):
        raise unsupported(_RULES, "task.open_joint.layout", f"{self._fixture}/{self._joint}", detail,
                          consumer=self.world.backend_name, role="physics")

    def after_reload(self, *, priority=0, mask=None):
        if mask is not None and self._steps is not None:
            super().after_reload(priority=priority, mask=mask)
            return
        world, xp = self.world, self.backend
        if self._fixture in world.slot_modes:
            self._refuse_layout("Opening tasks need a named fixture, not an object-slot alias")
        ir = world.asset_ir(self._fixture)
        joint = next((j for j in ir.joints if j.name == self._joint), None)
        if joint is None:
            raise ValueError(f"Fixture {self._fixture!r} has no joint {self._joint!r}")
        limits = joint.limits
        if (joint.type not in ("prismatic", "revolute") or limits is None or
                not all(map(isfinite, (limits.lower, limits.upper))) or limits.lower >= limits.upper):
            raise ValueError(f"Joint {self._fixture}/{self._joint} needs finite, distinct hinge or slide limits")
        self._closed, self._opened = (limits.lower, limits.upper) if self._direction == 1 else (limits.upper, limits.lower)
        space = world.state_space[self._fixture]
        q_space = space[f.JOINT_POS] if f.JOINT_POS in space.keys() else None
        joint_slice = None if q_space is None else q_space.metadata.get("joint_slices", {}).get(self._joint)
        if joint_slice is None or joint_slice[1] != 1:
            self._refuse_layout(f"Backend {world.backend_name!r} did not expose a scalar joint for {self._joint!r}")
        self._column = slice(joint_slice[0], joint_slice[0] + 1)
        self._q_dtype = q_space.dtype

        handle = joint.child if self._handle is None else self._handle
        frame = next((frame for frame in ir.frames if frame.name == handle), None)
        link = handle if frame is None else frame.link
        if link not in {link.name for link in ir.links}:
            raise ValueError(f"Fixture {self._fixture!r} has no handle link or frame {handle!r}")
        _, read = _binding(world, Leaf(self._fixture, f.BODY_POSE, (link,)))
        dtype = space[f.ROOT_POSE].dtype
        if frame is None:
            self._read_handle = lambda state: read(state)[:, 0]
        else:
            local = xp.asarray((*frame.origin.position, *frame.origin.quat), dtype=dtype, device=self.device)
            self._read_handle = lambda state: compose_pose(read(state)[:, 0], local, xp)
        super().after_reload(priority=priority, mask=mask)
        spaces = {key: self.observation_space[key] for key in self.observation_space.keys()}
        spaces["open_fraction"] = BoxSpace(xp, shape=(world.batch_size,), dtype=self._q_dtype, low=0., high=1.,
                                           device=self.device, metadata=metadata("privileged"))
        spaces["handle_pose"] = BoxSpace(xp, shape=(world.batch_size, 7), dtype=dtype, low=-float("inf"),
                                         high=float("inf"), device=self.device, metadata=metadata(
                                             "privileged", frame="world", rotation="quat_wxyz", units=["m"] * 3 + ["1"] * 4))
        self.observation_space = DictSpace(xp, spaces, device=self.device)

    def _apply_parameters(self, packed, mask):
        xp = self.backend
        initial = packed["initial"]
        if not len(initial):
            return
        # The portable write takes packed rows, not individual joint IDs.
        # Preserve the other columns in the selected rows, without a readback.
        q = self.world.state(mask)[self._fixture][f.JOINT_POS]
        value = self._closed + xp.astype(initial[:, None], self._q_dtype) * (self._opened - self._closed)
        q = xp.at(q)[:, self._column].set(value, copy=True)
        self.world.write_state({self._fixture: {f.JOINT_POS: q}}, mask=mask)

    def _fraction(self, joint_pos):
        return open_fraction(self.backend, joint_pos[:, 0], self._closed, self._opened)

    def get_observation(self):
        state = self.world.state()
        fraction = self._fraction(self._readers["joint_pos"](state))
        return {**super().get_observation(), "open_fraction": fraction, "handle_pose": self._read_handle(state)}

    def evaluate(self, state):
        fraction = self._fraction(state["joint_pos"])
        success = fraction >= self.parameters["target"] - self._tol
        return TaskSignals(fraction, self.backend.zeros_like(success), success)
