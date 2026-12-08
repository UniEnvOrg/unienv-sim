"""A task bound to one finite-travel hinge or slide on a scene fixture."""
from math import isfinite
from numbers import Real

from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata

from unienv_sim.errors import unsupported
from unienv_sim.scene import Choice, Fixed, Normal, Uniform
from unienv_sim.scene.parity import ParityRule, ParityRules
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import compose_pose

from ..state import Leaf, _bind_leaves, _read_leaves
from . import Task, TaskSignals
from .predicates import open_fraction

_RULES = ParityRules("task", (
    ParityRule("task.open_joint.layout", "task.open_joint", "refused", "require a bound scalar joint state"),
))


def _check_fraction_dist(name, dist):
    if isinstance(dist, Fixed):
        values = (dist.value,)
    elif isinstance(dist, Choice):
        values = dist.options
    elif isinstance(dist, (Uniform, Normal)):
        values = (dist.low, dist.high)
    else:
        raise TypeError(f"{name} needs a bounded scalar Fixed, Choice, Uniform or clipped Normal")
    if not len(values) or any(not isinstance(value, Real) or not 0 <= value <= 1 for value in values):
        raise ValueError(f"{name} must draw scalar fractions in [0, 1]")
    if isinstance(dist, (Uniform, Normal)) and dist.low > dist.high:
        raise ValueError(f"{name} must have ordered bounds")


class OpenArticulatedJointTask(Task):
    """Open one fixture joint from a sampled initial fraction to a sampled target.

    By default the lower joint limit is closed; use ``open_direction=-1``
    when the upper limit is closed. The handle defaults to the joint's child
    link; a named fixture link or IR frame can override it. Observations expose
    the current fraction, world-frame handle pose, and both sampled fractions.
    The reward is opening progress (0 at closed, 1 at open); success holds when
    the fraction is at least ``target - tol`` for ``success_hold`` control steps.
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
        _check_fraction_dist("initial", initial)
        _check_fraction_dist("target", target)
        self.params = {"initial": initial, "target": target}
        self._fixture, self._joint, self._handle = fixture, joint, handle
        self._tol, self._direction = tol, open_direction

    def leaves(self):
        return {"joint_pos": Leaf(self._fixture, f.JOINT_POS, (self._joint,))}

    def _parameter_space(self, key, draw):
        return BoxSpace(self.backend, shape=(self.world.batch_size,), dtype=self.backend.default_floating_dtype,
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
        if f.JOINT_POS not in space.keys() or self._joint not in space[f.JOINT_POS].metadata["joint_slices"]:
            self._refuse_layout(f"Backend {world.backend_name!r} did not expose canonical joint position for {self._joint!r}")
        q, nq, _, _ = space[f.JOINT_POS].metadata["joint_slices"][self._joint]
        if nq != 1:
            self._refuse_layout(f"Backend {world.backend_name!r} did not expose a scalar joint for {self._joint!r}")
        self._column = slice(q, q + nq)
        self._q_dtype = space[f.JOINT_POS].dtype

        handle = joint.child if self._handle is None else self._handle
        frame = next((frame for frame in ir.frames if frame.name == handle), None)
        link = handle if frame is None else frame.link
        if link not in {link.name for link in ir.links}:
            raise ValueError(f"Fixture {self._fixture!r} has no handle link or frame {handle!r}")
        _, self._handle_readers = _bind_leaves(world, {"handle": Leaf(self._fixture, f.BODY_POSE, (link,))})
        dtype = space[f.ROOT_POSE].dtype
        self._handle_local = None if frame is None else xp.asarray(
            (*frame.origin.position, *frame.origin.quat), dtype=dtype, device=self.device)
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
        handle = _read_leaves(self._handle_readers, state)["handle"][:, 0]
        if self._handle_local is not None:
            handle = compose_pose(handle, self._handle_local, self.backend)
        return {**super().get_observation(), "open_fraction": fraction, "handle_pose": handle}

    def evaluate(self, state):
        fraction = self._fraction(state["joint_pos"])
        success = fraction >= self.parameters["target"] - self._tol
        return TaskSignals(fraction, self.backend.zeros_like(success), success)
