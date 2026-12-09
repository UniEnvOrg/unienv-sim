"""Reference parallel-jaw grasp and pick/place built on the phase program."""
from dataclasses import dataclass
from math import isfinite

from unienv_sim.state.kinematics import compose_pose

from .grasp import _rank
from .grasp_providers import GraspTable
from .move_object import move_object
from .obs import PoseObservation, _path, _read
from .program import (
    Check,
    EntryTCP,
    Graph,
    Hold,
    MoveTo,
    Obs,
    PoseTarget,
    Slot,
    World,
    _GraspTarget,
    _HomeCheck,
    _Raised,
)


@dataclass(frozen=True)
class _ForceCheck:
    path: object
    minimum: float
    pads: int


@dataclass(frozen=True)
class _Grasp:
    obj: object
    table: GraspTable
    choices: object
    joint_pos: object
    reach: object
    arm: str
    attempts: int
    filter: object
    cost: object
    rerank: bool

    def bind(self, policy, arms):
        xp, device, n = policy.backend, policy.device, policy.batch_size
        table = self.table
        if not isinstance(table, GraspTable):
            raise TypeError("Prepare a GraspTable at build with GraspCache.table()")
        if table.values.ndim != 3:
            raise ValueError("GraspTable.values must have shape [assets, candidates, 11]")
        a, k, fields = table.values.shape
        if (not a or not k or fields != 11 or table.counts.shape != (a,) or table.quaternion.shape != (a, k, 4)
                or any(not xp.is_backendarray(leaf) or xp.device(leaf) != xp.device(policy._identity)
                       for leaf in (table.values, table.counts, table.quaternion))):
            raise ValueError("GraspTable and policy must be built on the same backend and device")
        if self.arm not in arms:
            raise ValueError(f"Unknown grasp arm {self.arm!r}")
        index = arms[self.arm]
        obj = policy._bind_world(self.obj)
        if self.choices is None:
            if table.values.shape[0] != 1:
                raise ValueError("A multi-asset GraspTable needs an asset choice observation")
            choices = xp.zeros((n,), dtype=xp.default_index_dtype, device=device)

            def read_choices(obs):
                return choices
        else:
            choice_path = _path(self.choices)
            leaf = _read(policy.observation_space, choice_path)
            if leaf.shape != (n,) or not xp.isdtype(leaf.dtype, "integral"):
                raise ValueError("Grasp choices must be canonical integer [N] observations")

            def read_choices(obs):
                return _read(obs, choice_path)
        joints = None
        if self.joint_pos is not None:
            joint_path = _path(self.joint_pos)
            leaf = _read(policy.observation_space, joint_path)
            if len(leaf.shape) != 2 or leaf.shape[0] != n:
                raise ValueError("ReachScorer needs full canonical joint positions [N, J]")

            def joints(obs):
                return _read(obs, joint_path)
        if self.reach is not None and policy._base[index] is None:
            raise ValueError("ReachScorer needs an observed world-frame base pose")
        return _BoundGrasp(self, xp, device, index, policy.program.failure, obj, read_choices, joints)


class _BoundGrasp:
    def __init__(self, spec, xp, device, arm, failure, obj, choices, joints):
        self.spec, self.xp, self.arm = spec, xp, arm
        self.failure = failure
        self.obj, self.choices, self.joints = obj, choices, joints
        self.count = spec.table.values.shape[1]
        self.cost_for_rows = self._bind_scorer(spec.cost)
        self.filter_for_rows = self._bind_scorer(spec.filter)
        if spec.rerank:
            self.columns = xp.arange(self.count, dtype=xp.default_index_dtype, device=device)

    @staticmethod
    def _bind_scorer(scorer):
        # Custom scorers may expose for_rows(xp, view, rows) for batched
        # inputs. Plain functions already receive a packed GraspView.
        select = getattr(scorer, "for_rows", None)
        if select is None:
            return lambda rows: scorer
        return lambda rows: lambda xp, view: select(xp, view, rows)

    def bind_check(self, check, space):
        if not isinstance(check, _ForceCheck):
            return check
        path = _path(check.path)
        box = _read(space, path)
        if len(box.shape) != 3 or box.shape[-1] != 3 or box.shape[1] < check.pads:
            raise ValueError("Grasp check needs object-partner pad forces [N, pads, 3]")
        minimum = check.minimum ** 2

        def has_contact(xp, obs, _):
            force = _read(obs, path)
            known = xp.all(xp.isfinite(force), axis=-1)
            loaded = xp.sum(force * force, axis=-1) > minimum
            return xp.sum(known & loaded, axis=-1) >= check.pads

        return has_contact

    def _rank(self, state, obs, rows, exclude=None):
        xp, spec = self.xp, self.spec
        reach = spec.reach
        if reach is not None:
            q = None if self.joints is None else self.joints(obs)[rows]
            reach = reach.bind(base_pose=state["base"][rows, self.arm], joint_pos=q)
        return _rank(xp, spec.table, self.choices(obs)[rows], self.obj(xp, obs)[rows], state["tcp"][rows, self.arm],
                     k=spec.attempts, filter=self.filter_for_rows(rows), cost=self.cost_for_rows(rows), reach=reach, exclude=exclude)

    def reset(self, fresh, obs, *, previous=None, mask=None, rows=None):
        xp = self.xp
        if mask is None:
            rank = self._rank(fresh, obs, slice(None))
            retry = xp.zeros_like(fresh["t"])
            candidate = rank[:, 0]
            tried = xp.zeros_like(candidate[:, None] == self.columns) if self.spec.rerank else None
        else:
            rank = xp.at(previous["rank"])[rows].set(self._rank(fresh, obs, rows), copy=True)
            candidate = xp.where(mask, rank[:, 0], previous["candidate"])
            retry = xp.where(mask, 0, previous["retry"])
            tried = xp.where(mask[:, None], False, previous["tried"]) if self.spec.rerank else None
        out = {**fresh, "rank": rank, "retry": retry, "candidate": candidate}
        # Starting with an empty rank must not issue a motion to a padding pose.
        active = (candidate < 0) if mask is None else (candidate < 0) & mask
        out["phase"] = xp.where(active, self.failure, fresh["phase"])
        if self.spec.rerank:
            out["tried"] = tried
        return out

    def advance(self, state, obs, failed):
        xp, spec = self.xp, self.spec
        retry = state["retry"] + xp.astype(failed, state["retry"].dtype, copy=False)
        rank = state["rank"]
        if spec.rerank:
            tried = state["tried"] | (failed[:, None] & (self.columns == state["candidate"][:, None]))
            # The opt-in eager route needs one scalar query on every step to
            # decide whether to run ranking. The default never enters here.
            if bool(xp.any(failed)):
                revised = self._rank(state, obs, slice(None), tried)
                rank = xp.where(failed[:, None], revised, rank)
            candidate = rank[:, 0]
        else:
            offset = xp.clip(retry, 0, spec.attempts - 1)[:, None]
            candidate = xp.take_along_axis(rank, offset, axis=1)[:, 0]
        exhausted = failed & ((retry >= spec.attempts) | (candidate < 0))
        candidate = xp.where(failed, xp.where(exhausted, -1, candidate), state["candidate"])
        out = {**state, "rank": rank, "retry": retry, "candidate": candidate}
        if spec.rerank:
            out["tried"] = tried
        return out, exhausted

    def pose(self, observation, state, setback=0.):
        xp, table = self.xp, self.spec.table
        choice = xp.clip(self.choices(observation), 0, table.values.shape[0] - 1)
        candidate = xp.clip(state["candidate"], 0, self.count - 1)
        local = table.values[choice, candidate]
        tcp = xp.concat((local[:, :3] - setback * local[:, 3:6], table.quaternion[choice, candidate]), axis=-1)
        return compose_pose(self.obj(xp, observation), tcp, xp)

    def target(self, setback):
        return lambda obs, state: self.pose(obs, state, setback)


def grasp(obj, provider: GraspTable, *, pad_force, gripper, arm="arm", asset_choice=None, joint_pos=None, reach=None,
          attempts=4, filter=None, cost=None, min_force=.1, min_pads=2, pregrasp=.075,
          open_seconds=.3, close_seconds=.45, check_seconds=.2, rerank_on_retry=False,
          retry_home=False, retry_joint_tol=.03, **motion):
    """Return a grasp graph. ``provider`` is a P2 GraspTable prepared at build.

    ``obj`` is a world pose observation, ``pad_force`` the object's partner
    forces (e.g. ObjectRelocateTask(..., observe_contact=True)). ``asset_choice``
    is optional for one fixed asset; for object slots it selects a table row.
    Reset ranks the selected rows. Targets follow the live object in pregrasp,
    approach and closing. Failed pad checks walk the saved rank, without any
    host synchronization on the default path. Custom filter/cost callbacks
    that capture batch data can implement ``for_rows(xp, view, rows)``.
    With ``retry_home=True``, a missed grasp reopens, retreats up by ``pregrasp``
    metres and commands the arm's authored home joints before the next pregrasp.
    This needs an EEF controller with ``home_joint_speed`` enabled and a named
    canonical ``joint_pos`` observation. All controlled joints must be within
    ``retry_joint_tol`` of home (rad or m) before the next attempt starts.
    """
    if type(attempts) is not int or attempts < 1 or type(min_pads) is not int or min_pads < 1:
        raise ValueError("Grasp needs at least one attempt and one pad")
    for name, value in dict(min_force=min_force, pregrasp=pregrasp, open_seconds=open_seconds,
                            close_seconds=close_seconds, check_seconds=check_seconds, retry_joint_tol=retry_joint_tol).items():
        if not isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and positive")
    if type(rerank_on_retry) is not bool or type(retry_home) is not bool:
        raise TypeError("rerank_on_retry and retry_home must be boolean")
    if retry_home and joint_pos is None:
        raise ValueError("retry_home needs a named joint_pos observation")
    binding = _Grasp(obj, provider, asset_choice, joint_pos, reach, arm, attempts, filter, cost, rerank_on_retry)
    close = {**motion, "settle": close_seconds, "timeout": motion.get("timeout", 5.) + close_seconds}
    phases = (Hold("open", open_seconds, gripper.open, arm),
              MoveTo("pregrasp", _GraspTarget(pregrasp), gripper=gripper.open, arm=arm, **motion),
              MoveTo("approach", _GraspTarget(), gripper=gripper.open, arm=arm, **motion),
              MoveTo("close", _GraspTarget(), gripper=gripper.close, arm=arm, **close),
              Check("grasped", _ForceCheck(pad_force, min_force, min_pads), check_seconds, retry=True))
    ok = {a.name: b.name for a, b in zip(phases, phases[1:])}
    if retry_home:
        recovery = (Hold("retry_open", open_seconds, gripper.open, arm),
                    MoveTo("retry_clear", _Raised(EntryTCP(), pregrasp), gripper=gripper.open, arm=arm, **motion),
                    Check("retry_home", _HomeCheck(_path(joint_pos), arm, retry_joint_tol), motion.get("timeout", 5.)))
        ok.update(retry_open="retry_clear", retry_clear="retry_home", retry_home="pregrasp")
        return Graph((*phases, *recovery), ok, {"grasped": "retry_open"}, grasp_binding=binding)
    return Graph(phases, ok, {"grasped": "open"}, grasp_binding=binding)


def pick_place(obj, provider: GraspTable, *, gripper, goal=Obs("goal"), arm="arm", lift=.10, retreat=.08,
               release_seconds=.45, place_clearance=.008, lower_speed=.09, grasp_options=None, **motion):
    """Grasp, lift, transfer above the T2 goal, lower, release and retreat.

    The episode's placement success remains the ObjectRelocateTask's result;
    policy status reports graph completion independently.
    """
    for name, value in dict(lift=lift, retreat=retreat, release_seconds=release_seconds,
                            place_clearance=place_clearance).items():
        if not isfinite(value) or value < 0:
            raise ValueError(f"{name} must be finite and nonnegative")
    if not isfinite(lower_speed) or lower_speed <= 0:
        raise ValueError("lower_speed must be finite and positive")
    goal = Slot(goal) if isinstance(goal, str) else goal if isinstance(goal, PoseTarget) else World(goal)
    start = grasp(obj, provider, gripper=gripper, arm=arm, **{**motion, **(grasp_options or {})})
    carry = dict(motion, arm=arm, gripper=gripper.close)
    obj = Obs(obj) if isinstance(obj, PoseObservation) else obj
    lower = {**carry, "max_lin": min(carry.get("max_lin", lower_speed) or lower_speed, lower_speed)}
    return (start.then(Graph((MoveTo("lift", _Raised(EntryTCP(), lift), **carry),)))
            .then(move_object(_Raised(goal, lift), obj, name="transport", **carry))
            .then(move_object(_Raised(goal, place_clearance), obj, name="lower", **lower))
            .then(Graph((Hold("release", release_seconds, gripper.open, arm),)))
            .then(Graph((MoveTo("retreat", _Raised(EntryTCP(), retreat), gripper=gripper.open, arm=arm, **motion),))))
