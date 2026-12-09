"""Reference policy lifecycle: arrays in, arrays out, no simulator calls."""

from collections.abc import Mapping
from math import cos, isfinite, sqrt

from unienv_interface.policy import FuncPolicy, FuncPolicyBasedPolicy
from unienv_interface.space import DictSpace
from unienv_sim.scene.spec import Pose
from unienv_sim.state.kinematics import compose_pose, relative_pose
from xbarray import ComputeBackend
from xbarray.numpy import NumpyComputeBackend

from .motion import canonical_quat, pose_error, step_toward
from .obs import ActionMap, ObsMap, _path, _pose, _read, _world_tcp
from .program import (
    _NO_DEADLINE,
    _TICKS_PER_SECOND,
    MOVE,
    REPEAT,
    Carry,
    Check,
    EntryTCP,
    Fn,
    Graph,
    Hold,
    MoveTo,
    Obs,
    Repeat,
    Slot,
    World,
    _GraspTarget,
    _HomeCheck,
    _Raised,
    compile_graph,
)

_IDENTITY = (0., 0., 0., 1., 0., 0., 0.)
_HANDOFF_DISTANCE = .05  # m
_HANDOFF_MIN_DOT = cos(.5 / 2)  # 0.5 rad between unit quaternions


def _constant_pose(xp, value, dtype, device):
    v = (*value.position, *value.quat) if isinstance(value, Pose) else tuple(value)
    if len(v) != 7 or not all(isfinite(x) for x in v):
        raise ValueError("Expected a finite xyz + wxyz pose")
    qlen = sqrt(sum(x * x for x in v[3:]))
    if not qlen or not isfinite(qlen):
        raise ValueError("Pose quaternion must have a finite nonzero norm")
    return xp.asarray((*v[:3], *(x / qlen for x in v[3:])), dtype=dtype, device=device)


def _select(xp, mask, a, b):
    return xp.where(mask.reshape((mask.shape[0],) + (1,) * (a.ndim - 1)), a, b)


def _scaled_limit(xp, limit, scale):
    # Mask the limit before multiplication to avoid 0 * inf.
    finite = xp.isfinite(limit)
    return xp.where(finite, xp.where(finite, limit, 0.) * scale, limit)


def _boxes(space, path=()):
    if isinstance(space, DictSpace):
        for name, child in space.spaces.items():
            yield from _boxes(child, (*path, name))
    else:
        yield path, space


def _tree(leaves):
    if () in leaves:
        return leaves[()]
    out = {}
    for path, value in leaves.items():
        parent = out
        for key in path[:-1]:
            parent = parent.setdefault(key, {})
        parent[path[-1]] = value
    return out


class RefFuncPolicy(FuncPolicy):
    """Run a graph as a batched phase program. Build with the spaces of a batched environment.

    Only the bound pose/gripper leaves (not the whole observation) are retained in state. Fn and
    Check callbacks are pure batched functions and must be defined for all rows, even when their
    phase is inactive. Poses, offsets and motion limits use metres, radians and seconds. Reset
    accepts a full observation batch. Grasp graphs also accept UniEnv's packed
    observations when a mask selects only some rows.
    ``dt`` is in seconds (less than 2,147 s per step); ``t`` and ``settled`` count int32 microseconds.
    """

    def __init__(self, program, obs: ObsMap, action: ActionMap | None = None, *, observation_space,
                 action_space, batch_size: int, backend: ComputeBackend | None = None, device=None, context_space=None):
        if not isinstance(batch_size, int) or batch_size < 1:
            raise ValueError("Reference policies need a positive batch_size")
        self.backend = xp = observation_space.backend if backend is None else backend
        self.device = device = observation_space.device if device is None else device
        self.batch_size = n = batch_size
        self.observation_space, self.action_space, self.context_space = observation_space, action_space, context_space
        self._leaves = dict(obs.required_leaves)
        phases = program.phases if isinstance(program, Graph) else program.graph.phases
        self._motion = any(isinstance(p, (MoveTo, Hold)) for p in phases)
        action = ActionMap() if action is None else action
        self._codecs = action.bind(action_space, n) if self._motion else ()
        separate = action.bind_grippers(action_space, n) if self._motion else ()
        names = tuple(arm for codec in self._codecs for arm in codec.arms)
        arms = {name: i for i, name in enumerate(names)}
        if len(arms) != len(names):
            raise ValueError("Each arm must occur in exactly one controller")
        self._arm_columns = xp.arange(len(arms), dtype=xp.default_index_dtype, device=device)
        self._tcp, self._base = [], []
        dtype = xp.float32
        for name in names:
            if name not in obs.tcp:
                raise ValueError(f"No TCP observation for {name!r}")
            reader, dtype = _pose(obs.tcp[name]).bind(observation_space, n)
            base = self._bind_world(obs.base[name]) if name in obs.base else None
            if base is None and (reader.frame == "base" or any(c.frame == "base" and name in c.arms for c in self._codecs)):
                raise ValueError(f"Base-frame TCP/action for {name!r} needs a world-frame base observation")
            self._tcp.append(reader)
            self._base.append(base)
        self._dtype = dtype
        self.program = (compile_graph(program, xp=xp, device=device, dtype=dtype)
                        if isinstance(program, Graph) else program)
        if self.program.backend is not xp or self.program.device != device:
            raise ValueError("Compiled program and observation space must share a compute backend and device")
        self._identity = xp.broadcast_to(self._pose_array(_IDENTITY), (n, 7))
        self._rows = xp.arange(n, dtype=xp.default_index_dtype, device=device)
        self._slots = {name: i for i, name in enumerate(obs.slots)}
        self._slot_readers = tuple(self._bind_world(path) for path in obs.slots.values())
        binding = self.program.graph.grasp_binding
        self._grasp = None if binding is None else binding.bind(self, arms)
        if self._grasp is not None:
            retry = [isinstance(phase, Check) and phase.retry for phase in phases]
            self._retry_phases = xp.asarray(retry + [False, False], dtype=xp.bool, device=device)
        self._targets, self._carries, self._checks, self._captures = [], [], [], []
        home_phases = {codec.path: [] for codec in self._codecs if codec.home}
        arm_ids, offsets = [], []
        for i, phase in enumerate(phases):
            arm = 0
            if isinstance(phase, (MoveTo, Hold)):
                if phase.arm not in arms:
                    raise ValueError(f"Unknown arm {phase.arm!r} in phase {phase.name!r}; declared arms: {names!r}")
                arm = arms[phase.arm]
            if isinstance(phase, MoveTo) and phase.capture is not None:
                names = phase.capture.names
                if not names or len(set(names)) != len(names) or any(name not in self._slots for name in names):
                    raise ValueError(f"Invalid capture slots at {phase.name!r}: {names!r}")
                columns = {self._slots[name]: j for j, name in enumerate(names)}
                replacement = tuple(columns.get(k) for k in range(len(self._slots)))
                self._captures.append((i, len(names), replacement, phase.capture.fn))
            target = phase.target if isinstance(phase, MoveTo) else None
            if isinstance(target, Carry):
                src = Obs(target.obj) if isinstance(target.obj, (str, tuple)) else target.obj
                read = self._bind_target(src, arm)
                self._carries.append((i, arm, read))
                goal = self._bind_target(Slot(target.goal) if isinstance(target.goal, str) else target.goal, arm)

                def carried(o, st, goal=goal):
                    return compose_pose(goal(o, st), st["carry"], xp)

                self._targets.append(carried)
            else:
                self._targets.append(self._bind_target(target, arm) if target is not None else self._idle_target)
            if isinstance(phase, Check):
                check = phase.predicate
                if isinstance(check, _HomeCheck):
                    codec = next((c for c in self._codecs if check.arm in c.arms and c.home), None)
                    if codec is None or codec.arms != (check.arm,):
                        raise ValueError(f"Retry home needs a dedicated EEF controller with home_joint_speed for {check.arm!r}")
                    home_phases[codec.path].append(i)
                    arm = arms[check.arm]
                    check = self._bind_home_check(check, codec.home)
                elif self._grasp is not None:
                    check = self._grasp.bind_check(check, observation_space)
                if not callable(check):
                    raise TypeError(f"Expected a predicate for phase {phase.name!r}")
                self._checks.append((i, check))
            arm_ids.append(arm)
            offsets.append(self._pose_array(phase.offset if isinstance(phase, MoveTo) else _IDENTITY))
        self._home_phases = {path: xp.asarray([i in indices for i in range(len(phases) + 2)], dtype=xp.bool, device=device)
                             for path, indices in home_phases.items()}
        self._arm_table = xp.asarray(arm_ids + [0, 0], dtype=xp.default_index_dtype, device=device)
        self._offsets = xp.stack((*offsets, self._pose_array(_IDENTITY), self._pose_array(_IDENTITY)))
        self._grip, self._output, self._separate = [], [], []
        grip_arms = set()
        start = arm_start = 0

        def bind_grip(name, span, width, *, required):
            if name not in arms or name in grip_arms:
                raise ValueError(f"Unknown or duplicate gripper for {name!r}")
            grip_arms.add(name)
            path = _path(obs.gripper[name]) if name in obs.gripper else None
            if (required and path is None) or (path is not None and _read(observation_space, path).shape != (n, width)):
                raise ValueError(f"Expected {width} observed gripper positions for {name!r}")
            self._grip.append((path, span, *self._bind_grip(name, width, phases)))

        for codec in self._codecs:
            end, arm_end = start + codec.grip, arm_start + len(codec.arms)
            span = slice(start, end)
            self._output.append((codec, slice(arm_start, arm_end), span))
            start, arm_start = end, arm_end
            if codec.grip:
                bind_grip(codec.arms[0], span, codec.grip, required=True)
        for path, arm, dtype in separate:
            span = slice(start, start + 1)
            bind_grip(arm, span, 1, required=False)
            self._separate.append((path, span, dtype))
            start += 1
        for phase in phases:
            if isinstance(phase, (MoveTo, Hold)) and phase.gripper is not None and phase.arm not in grip_arms:
                raise ValueError(f"No gripper action for {phase.arm!r}")
        self._repeat_ids, self._repeat = self._bind_repeats(phases)
        separate_paths = {span.start: path for path, span, _ in self._separate}
        self._repeat_grip = tuple((path, None if path is not None else self._repeat[separate_paths[span.start]])
                                  for path, span, *_ in self._grip) if self._repeat and self._motion else ()
        paths = {c.path for c in self._codecs} | {p for p, _, _ in separate}
        if self._motion and {path for path, _ in _boxes(action_space)} != paths:
            raise ValueError("Motion programs must bind all action leaves (use Combined for independent actions)")

    @classmethod
    def from_env(cls, env, program, obs: ObsMap, action: ActionMap | None = None):
        """Bind against the env's spaces; do not retain or call the env."""
        return cls(program, obs, action, observation_space=env.observation_space, action_space=env.action_space,
                   context_space=env.context_space, backend=env.backend, device=env.device, batch_size=env.batch_size)

    def _idle_target(self, observation, state):
        return self._identity

    def _pose_array(self, value):
        return _constant_pose(self.backend, value, self._dtype, self.device)

    def _bind_world(self, path):
        reader, _ = _pose(path).bind(self.observation_space, self.batch_size)
        if reader.frame != "world":
            raise ValueError(f"Expected a world-frame pose at {reader.path!r}")
        return reader

    def _bind_target(self, target, arm):
        xp = self.backend
        if isinstance(target, World):
            value = xp.broadcast_to(self._pose_array(target.pose), (self.batch_size, 7))
            return lambda o, st: value
        if isinstance(target, EntryTCP):
            return lambda o, st: st["entry"][:, arm]
        if isinstance(target, Slot):
            i = self._slots[target.name]
            return lambda o, st: st["slots"][:, i]
        if isinstance(target, Obs):
            reader = self._bind_world(target.path)
            return lambda o, st: reader(xp, o)
        if isinstance(target, _GraspTarget) and self._grasp is not None:
            return self._grasp.target(target.setback)
        if isinstance(target, _Raised):
            read = self._bind_target(target.target, arm)
            dz = xp.asarray((0., 0., target.dz, 0., 0., 0., 0.), dtype=self._dtype, device=self.device)
            return lambda o, st: read(o, st) + dz
        if isinstance(target, Fn) and callable(target.fn):
            return lambda o, st: target.fn(xp, o, st)
        raise TypeError(f"Invalid pose target {target!r}")

    def _bind_home_check(self, check, home):
        xp, device = self.backend, self.device
        path = _path(check.path)
        box = _read(self.observation_space, path)
        layout = box.metadata.get("joint_slices", {})
        if len(box.shape) != 2 or box.shape[0] != self.batch_size or any(
                name not in layout or layout[name][1] != 1 or not 0 <= layout[name][0] < box.shape[1] for name in home):
            raise ValueError("Retry home needs named scalar joint coordinates in joint_pos")
        columns = xp.asarray([layout[name][0] for name in home], dtype=xp.default_index_dtype, device=device)
        target = xp.asarray(tuple(home.values()), dtype=box.dtype, device=device)
        tolerance = check.tolerance

        def at_home(xp, obs, _):
            return xp.all(xp.abs(_read(obs, path)[:, columns] - target) <= tolerance, axis=-1)

        return at_home

    def _bind_grip(self, arm, width, phases):
        xp = self.backend
        rows, active = [], []
        for phase in (*phases, None, None):
            value = phase.gripper if isinstance(phase, (MoveTo, Hold)) and phase.arm == arm else None
            active.append(value is not None)
            value = xp.asarray(0 if value is None else value, dtype=self._dtype, device=self.device)
            rows.append(xp.broadcast_to(value, (width,)))
        return xp.stack(rows), xp.asarray(active, dtype=xp.bool, device=self.device)

    def _bind_repeats(self, phases):
        xp = self.backend
        repeats = [(i, p) for i, p in enumerate(phases) if isinstance(p, Repeat)]
        if not repeats:
            if not self._motion and tuple(_boxes(self.action_space)):
                raise ValueError("A check-only program needs an empty action space or a Repeat phase")
            return None, {}
        if not self._motion and not isinstance(phases[self.program.initial], Repeat):
            raise ValueError("A non-motion program with an action must start with Repeat")
        ids = [0] * (len(phases) + 2)
        for j, (i, _) in enumerate(repeats):
            ids[i] = j
        boxes = dict(_boxes(self.action_space))
        for _, phase in repeats:
            if dict(_action_leaves(phase.action)).keys() != boxes.keys():
                raise ValueError(f"Repeat {phase.name!r} must supply the full action tree")
        values = {}
        for path, box in boxes.items():
            rows = []
            for _, phase in repeats:
                value = xp.asarray(_read(phase.action, path), dtype=box.dtype, device=self.device)
                if value.shape not in (box.shape, box.shape[1:]):
                    raise ValueError(f"Repeat {phase.name!r} has wrong action shape at {path!r}: {value.shape}")
                rows.append(xp.broadcast_to(value, box.shape))
            values[path] = xp.stack(rows)
        return xp.asarray(ids, dtype=xp.default_index_dtype, device=self.device), values

    def leaves(self):
        return dict(self._leaves)

    def _measure(self, observation):
        xp = self.backend
        bases = [self._identity if read is None else read(xp, observation) for read in self._base]
        tcp = [_world_tcp(xp, read, observation, base) for read, base in zip(self._tcp, bases)]
        # A single identity column keeps the pure timer/check path independent of any TCP input.
        measured = xp.stack(tcp or [self._identity], axis=1)
        measured = xp.concat((measured[..., :3], canonical_quat(xp, measured[..., 3:])), axis=-1)
        return measured, xp.stack(bases or [self._identity], axis=1)

    def _measure_grip(self, observation):
        xp = self.backend
        if self._grip:
            return xp.concat([_read(observation, path) if path is not None else self._identity[:, :1]
                              for path, *_ in self._grip], axis=-1)
        return xp.zeros((self.batch_size, 0), dtype=self._dtype, device=self.device)

    def _enter(self, observation, state, entering):
        xp = self.backend
        carry = state["carry"]
        p, cmd = state["phase"], state["cmd"]
        if self._motion:
            # Keep a nearby command for a smooth handoff, but do not resume stale lead.
            arm = self._arm_table[p]
            tcp = state["tcp"]
            measured, stored = tcp[self._rows, arm], cmd[self._rows, arm]
            d = measured[..., :3] - stored[..., :3]
            dot = xp.sum(measured[..., 3:] * stored[..., 3:], axis=-1)
            nearby = (xp.sum(d * d, axis=-1) < _HANDOFF_DISTANCE ** 2) & (xp.abs(dot) > _HANDOFF_MIN_DOT)
            rebase = entering & (self.program.tables["kind"][p] == MOVE) & ~nearby
            cmd = xp.where((rebase[:, None] & (arm[:, None] == self._arm_columns))[..., None], tcp, cmd)
        for i, arm, read in self._carries:
            q = relative_pose(read(observation, state), state["entry"][:, arm], xp)
            carry = _select(xp, entering & (p == i), q, carry)
        grip = [_select(xp, entering & active[p], table[p], state["grip"][:, part])
                for _, part, table, active in self._grip]
        slots = state["slots"]
        for i, size, replacement, plan in self._captures:
            targets = plan(xp, observation, state)
            if targets.shape != (self.batch_size, size, 7):
                raise ValueError("CaptureSlots planner must return batched poses [N, slots, 7]")
            selected = entering & (p == i)
            slots = xp.stack([slots[:, k] if j is None else _select(xp, selected, targets[:, j], slots[:, k])
                              for k, j in enumerate(replacement)], axis=1)
        return {**state, "cmd": cmd, "carry": carry, "slots": slots,
                "grip": xp.concat(grip, axis=-1) if grip else state["grip"]}

    def _initial_motion(self, observation):
        xp, n = self.backend, self.batch_size
        tcp, base = self._measure(observation)
        grip = self._measure_grip(observation)
        phase = xp.full((n,), self.program.initial, dtype=xp.default_index_dtype, device=self.device)
        zero = xp.zeros((n,), dtype=xp.int32, device=self.device)
        slots = [read(xp, observation) for read in self._slot_readers]
        slots = xp.stack(slots, axis=1) if slots else self._identity[:, None, :][:, :0]
        return self._enter(observation, dict(phase=phase, t=zero, settled=zero, tcp=tcp, base=base,
                                             cmd=tcp, entry=tcp, grip=grip, carry=self._identity, slots=slots,
                                             timeout=phase < 0, repeat_id=phase), phase >= 0)

    def initial(self, context, observation, *, seed=None):
        fresh = self._initial_motion(observation)
        if self._grasp is not None:
            fresh = self._grasp.reset(fresh, observation)
        return fresh

    def reset(self, state, context, observation, *, seed=None, mask=None):
        if mask is None:
            return self.initial(context, observation, seed=seed)
        xp = self.backend
        if self._grasp is None:
            fresh = self._initial_motion(observation)
            mask = xp.asarray(mask, dtype=xp.bool, device=self.device)
            return {k: _select(xp, mask, value, state[k]) for k, value in fresh.items()}

        # UniEnv supplies packed observations on a masked reset. Preserve the
        # full-batch phase kernel by repeating a selected row into the unused
        # positions; these are discarded below. Ranking sees just the packed rows.
        device_mask = xp.asarray(mask, dtype=xp.bool, device=self.device)
        if isinstance(mask, (list, tuple)) or NumpyComputeBackend.is_backendarray(mask):  # already on the host
            host = NumpyComputeBackend
            ids, = host.nonzero(host.asarray(mask, dtype=host.bool))
            rows = xp.asarray(ids, dtype=xp.default_index_dtype, device=self.device)
        else:
            rows, = xp.nonzero(device_mask)
        if rows.shape[0] == 0:
            return state
        if self._grasp.obj(xp, observation).shape[0] != self.batch_size:
            packed_id = xp.maximum(xp.cumulative_sum(xp.astype(device_mask, xp.default_index_dtype)) - 1, 0)

            def expand(tree):
                if isinstance(tree, Mapping):
                    return {key: expand(value) for key, value in tree.items()}
                return xp.take(tree, packed_id, axis=0) if xp.is_backendarray(tree) and tree.ndim else tree

            observation = expand(observation)
        fresh = self._initial_motion(observation)
        merged = {k: _select(xp, device_mask, value, state[k]) for k, value in fresh.items()}
        return self._grasp.reset(merged, observation, previous=state, mask=device_mask, rows=rows)

    def _target_pose(self, observation, state):
        xp, p = self.backend, state["phase"]
        # Static enumeration of target sources; per-row selection is entirely on device.
        targets = xp.stack([read(observation, state) for read in self._targets] + [self._identity] * 2, axis=1)
        return compose_pose(targets[self._rows, p], self._offsets[p], xp)

    def observe_transition(self, state, action_taken, new_observation, dt):
        xp, program = self.backend, self.program
        p, t = state["phase"], state["t"]
        dt = xp.full_like(t, dt, dtype=self._dtype)
        # Round up so rates like 30 Hz do not lose a fraction of a tick every step.
        # The small bias absorbs float32 noise at whole-microsecond intervals.
        ticks = xp.astype(xp.ceil(dt * (_TICKS_PER_SECOND * (1 - 4e-7))), xp.int32, copy=False)
        # Saturation keeps long-running phases from overflowing; the maximum is reserved.
        t = t + xp.minimum(ticks, _NO_DEADLINE - t)
        table = program.tables
        kind = table["kind"][p]
        tcp, base = self._measure(new_observation)
        obs = new_observation
        cmd, settled, grip = state["cmd"], state["settled"], state["grip"]
        move_ok = p < 0
        if self._motion:
            arm = self._arm_table[p]
            row = self._rows
            target = self._target_pose(obs, state)
            measured = tcp[row, arm]
            linear, angular = table["max_lin"][p], table["max_ang"][p]
            ramp = table["ramp"][p]
            elapsed = xp.astype(t, self._dtype, copy=False) / _TICKS_PER_SECOND
            positive = ramp > 0
            fraction = xp.where(positive, xp.minimum(elapsed / xp.where(positive, ramp, 1.), 1.), 1.)
            scale = dt * fraction
            lead = step_toward(xp, cmd[row, arm], target, _scaled_limit(xp, linear, scale),
                               _scaled_limit(xp, angular, scale))
            lead = step_toward(xp, measured, lead, table["leash_lin"][p], table["leash_ang"][p])
            pe, re = pose_error(xp, measured, target)
            within = (pe <= table["pos_tol"][p]) & (re <= table["rot_tol"][p])
            dwell = settled + xp.minimum(ticks, _NO_DEADLINE - settled)
            settled = xp.where(kind == MOVE, xp.where(within, dwell, 0), settled)
            move_ok = (kind == MOVE) & within & (settled >= table["settle"][p])
            active = (kind == MOVE)[:, None] & (arm[:, None] == self._arm_columns)
            cmd = xp.where(active[..., None], lead[:, None], cmd)
            for phases in self._home_phases.values():
                # Rebase the next Cartesian command to the measured home TCP,
                # not a stale pregrasp command from before the joint move.
                homing = phases[p][:, None] & (arm[:, None] == self._arm_columns)
                cmd = xp.where(homing[..., None], tcp, cmd)
            if self._repeat:
                cmd = _select(xp, kind == REPEAT, tcp, cmd)
                if self._repeat_grip:
                    # Measured grips can rebase from a raw action. Without a
                    # measurement, retain the separate normalized command.
                    raw_idx = self._repeat_ids[p]
                    repeated = xp.concat([_read(obs, path) if path is not None else raw[raw_idx, row]
                                          for path, raw in self._repeat_grip], axis=-1)
                    grip = _select(xp, kind == REPEAT, repeated, grip)
        current = {**state, "tcp": tcp, "base": base, "cmd": cmd, "t": t, "settled": settled, "grip": grip}
        duration = table["duration"][p]
        ok = move_ok | ((duration != _NO_DEADLINE) & (t >= duration))
        for i, check in self._checks:
            ok = ok | ((p == i) & check(xp, obs, current))
        timeout = table["timeout"][p]
        expired = (timeout != _NO_DEADLINE) & (t >= timeout) & ~ok
        next_p = xp.where(ok, table["ok"][p], xp.where(expired, table["fail"][p], p))
        if self._grasp is not None:
            current, exhausted = self._grasp.advance(current, obs, expired & self._retry_phases[p])
            next_p = xp.where(exhausted, program.failure, next_p)
        entering = ok | expired  # explicit self-edges restart dwell, timer and entry capture
        return self._enter(obs, {**current, "phase": next_p, "entry": _select(xp, entering, tcp, state["entry"]),
                                 "t": xp.where(entering, 0, xp.where(p < program.success, t, state["t"])),
                                 "settled": xp.where(entering, 0, settled),
                                 "timeout": state["timeout"] | (expired & (next_p == program.failure)),
                                 "repeat_id": xp.where(kind == REPEAT, p, state["repeat_id"])}, entering)

    def get_action(self, state):
        xp = self.backend
        if not self._motion:
            if not self._repeat:
                return state, {}
            p = state["phase"]
            p = xp.where(self.program.tables["kind"][p] == REPEAT, p, state["repeat_id"])
            idx = self._repeat_ids[p]
            return state, _tree({path: values[idx, self._rows] for path, values in self._repeat.items()})
        leaves = {}
        for codec, arms, grip in self._output:
            cmd, tcp, base = (state[k][:, arms] for k in ("cmd", "tcp", "base"))
            value = codec.encode(xp, cmd, tcp, base, state["grip"][:, grip])
            if codec.home:
                home = self._home_phases[codec.path][state["phase"]]
                value = xp.concat((value, xp.astype(home[:, None], value.dtype, copy=False)), axis=-1)
            if self._repeat:
                p = state["phase"]
                raw = self._repeat[codec.path][self._repeat_ids[p], self._rows]
                value = _select(xp, self.program.tables["kind"][p] == REPEAT, raw, value)
            leaves[codec.path] = value
        for path, span, dtype in self._separate:
            value = xp.astype(state["grip"][:, span], dtype, copy=False)
            if self._repeat:
                p = state["phase"]
                raw = self._repeat[path][self._repeat_ids[p], self._rows]
                value = _select(xp, self.program.tables["kind"][p] == REPEAT, raw, value)
            leaves[path] = value
        return state, _tree(leaves)

    def status(self, state):
        phase = state["phase"]
        result = dict(phase=phase, success=phase == self.program.success, failure=phase == self.program.failure,
                      timeout=state["timeout"])
        if self._grasp is not None:
            result.update(retry=state["retry"], candidate=state["candidate"])
        return result

    def _frames(self, state, observation):
        if self._motion:
            p = state["phase"]
            active = self.program.tables["kind"][p] == MOVE
            yield self._target_pose(observation, state), active, 1.
            for _, arms, _ in self._output:
                for i in range(arms.start, arms.stop):
                    yield state["cmd"][:, i], None, .6
                    yield state["tcp"][:, i], None, .4
            if self._grasp is not None:
                yield self._grasp.pose(observation, state), state["candidate"] >= 0, .8


def _action_leaves(action, path=()):
    if isinstance(action, Mapping):
        for key, value in action.items():
            yield from _action_leaves(value, (*path, key))
    else:
        yield path, action


class RefPolicy(FuncPolicyBasedPolicy):
    """Stateful UniEnv wrapper for a reference policy, including RemotePolicy hosting."""

    @classmethod
    def from_env(cls, env, program, obs: ObsMap, action: ActionMap | None = None, *, seed=None):
        return cls(RefFuncPolicy.from_env(env, program, obs, action), seed=seed)

    def status(self):
        return self.func_policy.status(self.state)

    def visualize_action(self, environment_render, observation, action, *, camera_pose=None,
                         intrinsics=None, depth=None, scale=.08):
        """Draw goal, command, measured TCP and selected grasp axes on calibrated RGB.

        Pass batched world camera poses (OpenCV convention), ``(fx, fy, cx, cy)`` and optical-axis
        depth. This explicit diagnostic path can transfer arrays to the host; rollout never calls it.
        """
        if camera_pose is None or intrinsics is None or depth is None:
            return environment_render
        from .overlay import draw_frames

        return draw_frames(environment_render, depth, camera_pose, intrinsics, scale, self.batch_size,
                           self.func_policy._frames(self.state, observation))
