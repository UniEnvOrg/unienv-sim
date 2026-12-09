"""Reach and object relocation tasks with recorded world-frame targets."""
from math import isfinite, pi

from unienv_interface.space import DictSpace
from unienv_sim.plugins import resolve_component
from unienv_sim.scene import Dist
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import compose_pose

from ..embodiments import EmbodimentHandle, _frames
from ..scenes import Region
from ..state import Leaf
from . import Task, TaskSignals
from .predicates import at_rest, dist, within


def _eef(world, robot, side):
    if robot._world is not world:
        raise ValueError("The embodiment must be attached to the task's world")
    sides = robot.embodiment.frames
    if side is None and len(sides) == 1:
        return next(iter(sides))
    if side not in sides:
        raise ValueError(f"Select an embodiment TCP from {tuple(sides)}")
    return side


def _positive(**values):
    for key, value in values.items():
        if not isfinite(value) or value <= 0:
            raise ValueError(f"{key} must be finite and positive")


class _PoseTask(Task):
    def __init__(self, world, name, key, source, **episode):
        super().__init__(world, name, **episode)
        distribution = source.pose_dist() if isinstance(source, Region) else source
        if not isinstance(distribution, Dist):
            raise TypeError(f"{key} must be a Region or a pose distribution")
        self.params = {key: distribution}

    def _draw(self, phase, host_mask=None):
        # These parameters are poses by contract, even for custom Dist types.
        return {key: self.world.sampler.draw(dist, f"{self.name}.{key}", host_mask, phase=phase, pose=True)
                for key, dist in self._distributions.items()}


class ReachTask(_PoseTask):
    """Reach the selected embodiment TCP target. Rotation is optional.

    Position is in metres and orientation tolerance is in radians. Reward is
    negative position error, plus negative shortest-angle error if enabled.
    """

    def __init__(self, world, robot: EmbodimentHandle, target: Region | Dist, pos_tol=.02, rot_tol=None,
                 *, name="task", side=None, **episode):
        super().__init__(world, name, "target", target, **episode)
        _positive(pos_tol=pos_tol)
        if rot_tol is not None and not (isfinite(rot_tol) and 0 < rot_tol <= pi):
            raise ValueError("rot_tol must be in (0, pi] radians")
        self._entity = robot.entity
        side = _eef(world, robot, side)
        self._tcp = _frames(robot.embodiment.asset)[robot.embodiment.frames[side]]
        self._pos_tol, self._rot_tol = pos_tol, rot_tol

    def leaves(self):
        return {"tcp_body": Leaf(self._entity, f.BODY_POSE, (self._tcp.link,))}

    def after_reload(self, *, priority=0, mask=None):
        if mask is None or self._steps is None:
            pose = self._tcp.origin
            self._tcp_local = self.backend.asarray((*pose.position, *pose.quat), device=self.device,
                                                    dtype=self.world.state_space[self._entity][f.ROOT_POSE].dtype)
        super().after_reload(priority=priority, mask=mask)

    def evaluate(self, state):
        xp = self.backend
        tcp = compose_pose(state["tcp_body"][:, 0], self._tcp_local, xp)
        target = self.parameters["target"]
        p, g = tcp[:, :3], target[:, :3]
        error = dist(xp, p, g)
        success = within(xp, p, g, self._pos_tol)
        if self._rot_tol is not None:
            q, goal = tcp[:, 3:], target[:, 3:]
            a, b = dist(xp, q, goal), dist(xp, q, -goal)
            angle = 4 * xp.atan2(xp.minimum(a, b), xp.maximum(a, b))
            error = error + angle
            success = success & (angle < self._rot_tol)
        return TaskSignals(-error, xp.zeros_like(success), success)


class ObjectRelocateTask(_PoseTask):
    """Move an ordinary rigid object to a goal, settle, and optionally release.

    Only contact between this object's bodies and the selected EEF pads counts.
    The distance term tracks the object root in metres (goal orientation is
    recorded but not required). The grasp bonus is added while touching above
    ``min_force`` newtons. Rest tolerances are in m/s and rad/s.
    """

    def __init__(self, world, robot: EmbodimentHandle, object: str, goal: Region | Dist,
                 place_tol=.03, require_release=True, *, name="task", side=None,
                 linear_tol=.02, angular_tol=.1, min_force=.1, grasp_bonus=.05, observe_contact=False, **episode):
        super().__init__(world, name, "goal", goal, **episode)
        _positive(place_tol=place_tol, linear_tol=linear_tol, angular_tol=angular_tol, min_force=min_force)
        if not isfinite(grasp_bonus) or grasp_bonus < 0:
            raise ValueError("grasp_bonus must be finite and nonnegative")
        if type(require_release) is not bool or type(observe_contact) is not bool:
            raise TypeError("require_release and observe_contact must be boolean")
        side = _eef(world, robot, side)
        eef = robot.embodiment.eefs[side]
        pads = eef.gripper.pads if eef.gripper else tuple(eef.hand.pads.values()) if eef.hand else ()
        if not pads:
            raise ValueError("ObjectRelocateTask needs an EEF with contact pads")
        self._object, self._require_release = object, require_release
        self._observe_contact = observe_contact
        self._place_tol, self._linear_tol, self._angular_tol = place_tol, linear_tol, angular_tol
        self._min_force, self._grasp_bonus = min_force, grasp_bonus
        # Declare native sensors before scene freeze, but keep the raw contact
        # output private to the task rather than adding it to observations.
        contact = resolve_component(world, "Contact")
        self._contact = contact(world, f"{name}_object_pads", robot.entity, pads, partner=(object, None))
        self._contact_priority = next(iter(self._contact.after_reload_priorities))

    def leaves(self):
        return {"object_pose": Leaf(self._object, f.ROOT_POSE), "object_twist": Leaf(self._object, f.ROOT_TWIST)}

    def after_reload(self, *, priority=0, mask=None):
        self._contact.after_reload(priority=self._contact_priority, mask=mask)
        rebuild = mask is None or self._steps is None
        super().after_reload(priority=priority, mask=mask)
        if rebuild and self._observe_contact:
            spaces = {key: self.observation_space[key] for key in self.observation_space.keys()}
            spaces["pad_force"] = self._contact.observation_space["net_force"]
            self.observation_space = DictSpace(self.backend, spaces, device=self.device)

    def get_observation(self):
        output = super().get_observation()
        if self._observe_contact:
            output["pad_force"] = self._contact.get_observation()["net_force"]
        return output

    def evaluate(self, state):
        xp = self.backend
        p, g = state["object_pose"][:, :3], self.parameters["goal"][:, :3]
        distance = dist(xp, p, g)
        force = self._contact.get_observation()["net_force"]
        known = xp.all(xp.isfinite(force), axis=-1)
        squared = xp.sum(force * force, axis=-1)
        threshold = self._min_force * self._min_force
        holding = xp.any(known & (squared > threshold), axis=-1)
        success = within(xp, p, g, self._place_tol) & at_rest(xp, state["object_twist"], self._linear_tol, self._angular_tol)
        if self._require_release:
            # An unavailable pad reading is not evidence of release.
            success = success & xp.all(known & (squared < threshold), axis=-1)
        bonus = xp.where(holding, self._grasp_bonus, 0.)
        return TaskSignals(bonus - distance, xp.zeros_like(success), success)
