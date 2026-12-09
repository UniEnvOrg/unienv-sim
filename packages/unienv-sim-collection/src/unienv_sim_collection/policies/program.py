"""Typed phase graphs and their device-side tables."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from math import inf, isfinite
from types import MappingProxyType
from typing import TypeAlias

from unienv_sim.scene.spec import Pose
from xbarray import ComputeBackend

from .obs import Path, PoseObservation

SUCCESS, FAILURE = "$success", "$failure"


@dataclass(frozen=True)
class World:
    pose: Pose | Sequence[float]


@dataclass(frozen=True)
class Slot:
    name: str


@dataclass(frozen=True)
class Obs:
    path: Path | PoseObservation


@dataclass(frozen=True)
class EntryTCP:
    """The measured world TCP of the active arm when the phase was entered."""


@dataclass(frozen=True)
class Fn:
    fn: Callable


@dataclass(frozen=True)
class _GraspTarget:
    setback: float = 0.


@dataclass(frozen=True)
class _Raised:
    target: object
    dz: float


PoseTarget: TypeAlias = World | Slot | Obs | EntryTCP | Fn | _GraspTarget | _Raised


@dataclass(frozen=True)
class Carry:
    """Place an object at ``goal`` using the object-to-TCP transform at phase entry.

    A bare string in ``goal`` denotes a slot; a bare path in ``obj`` denotes an observation.
    """

    goal: PoseTarget | str
    obj: PoseTarget | Path


Target: TypeAlias = PoseTarget | Carry
Grip: TypeAlias = float | Sequence[float] | None


@dataclass(frozen=True)
class CaptureSlots:
    """On phase entry, replace named slots with a pure batched pose planner.

    ``fn(xp, obs, state)`` returns ``(N, len(names), 7)``. Inactive rows
    retain their slots. As with Fn, the callable must be valid for all rows.
    """

    names: tuple[str, ...]
    fn: Callable


@dataclass(frozen=True)
class MoveTo:
    """Move a TCP to ``target``. ``offset`` is right-composed in the target's local frame.

    ``max_lin`` (m/s) and ``max_ang`` (rad/s) cap the command's velocity. ``ramp``
    (seconds) ramps those limits up linearly from phase entry, without deceleration.
    ``leash_lin`` (m) and ``leash_ang`` (rad) optionally bound lead over the measured
    TCP on each step. At phase entry a command at least 5 cm or 0.5 rad from the
    measured TCP is discarded regardless of the leash settings.
    """

    name: str
    target: Target
    offset: Pose = Pose()
    gripper: Grip = None
    pos_tol: float = .01
    rot_tol: float = .05
    settle: float = 0.
    timeout: float = 5.
    max_lin: float | None = None
    max_ang: float | None = None
    ramp: float = 0.
    leash_lin: float | None = None
    leash_ang: float | None = None
    arm: str = "arm"
    capture: CaptureSlots | None = None


@dataclass(frozen=True)
class Hold:
    name: str
    duration: float
    gripper: Grip = None
    arm: str = "arm"


@dataclass(frozen=True)
class _HomeCheck:
    path: Path
    arm: str
    tolerance: float


@dataclass(frozen=True)
class Check:
    name: str
    predicate: Callable
    timeout: float
    retry: bool = False  # advance the candidate when this check expires


@dataclass(frozen=True)
class Repeat:
    name: str
    action: object
    duration: float | None = None


Phase: TypeAlias = MoveTo | Hold | Check | Repeat


@dataclass(frozen=True)
class Graph:
    phases: Sequence[Phase]
    on_success: Mapping[str, str] = field(default_factory=dict)
    on_failure: Mapping[str, str] = field(default_factory=dict)
    initial: str | None = None
    grasp_binding: object | None = field(default=None, repr=False)

    def __post_init__(self):
        phases = tuple(self.phases)
        names = {p.name for p in phases}
        if not phases or len(names) != len(phases) or names & {SUCCESS, FAILURE} or "" in names:
            raise ValueError("Graph needs nonempty, distinct non-terminal phase names")
        initial = phases[0].name if self.initial is None else self.initial
        if initial not in names:
            raise ValueError(f"Unknown initial phase {initial!r}")
        object.__setattr__(self, "initial", initial)
        object.__setattr__(self, "phases", phases)
        for attr in ("on_success", "on_failure"):
            edges = dict(getattr(self, attr))
            if edges.keys() - names or set(edges.values()) - names - {SUCCESS, FAILURE}:
                raise ValueError(f"Unknown phase in {attr}: {edges!r}")
            object.__setattr__(self, attr, MappingProxyType(edges))

    def embed(self, prefix: str) -> "Graph":
        """Namespace the phase names (but not the terminal names)."""
        from dataclasses import replace

        def name(key):
            return key if key in (SUCCESS, FAILURE) else f"{prefix}.{key}"

        def edges(mapping):
            return {name(src): name(dst) for src, dst in mapping.items()}

        return Graph([replace(p, name=name(p.name)) for p in self.phases],
                     edges(self.on_success), edges(self.on_failure), name(self.initial), self.grasp_binding)

    def then(self, other: "Graph", *, via: str | None = None) -> "Graph":
        """Append a graph after success, or route one named phase's success to it."""
        ok = dict(self.on_success)
        fail = dict(self.on_failure)
        exits = [p.name for p in self.phases] if via is None else (via,)
        for name in exits:
            if via is not None or ok.get(name, SUCCESS) == SUCCESS:
                ok[name] = other.initial
            if via is None and fail.get(name) == SUCCESS:
                fail[name] = other.initial
        if self.grasp_binding is not None and other.grasp_binding is not None:
            raise ValueError("Compose independent grasps with Combined")
        return Graph((*self.phases, *other.phases), ok | other.on_success,
                     fail | other.on_failure, self.initial, self.grasp_binding or other.grasp_binding)


MOVE, HOLD, CHECK, REPEAT, TERMINAL = range(5)
_TICKS_PER_SECOND = 1_000_000
_NO_DEADLINE = (1 << 31) - 1  # reserved int32 sentinel


@dataclass(frozen=True)
class Program:
    graph: Graph
    tables: Mapping[str, object]
    success: int
    failure: int
    initial: int
    backend: ComputeBackend
    device: object


def _number(value, label, *, default=None):
    if value is None and default is not None:
        return default
    if not isfinite(value) or value < 0:
        raise ValueError(f"{label} must be finite and nonnegative")
    return value


def compile_graph(graph: Graph, *, xp: ComputeBackend, device=None, dtype=None) -> Program:
    """Validate the graph and put scalar parameters and edges on the policy device.

    Pose sources and action constants are bound to the spaces by RefFuncPolicy.
    Finite phase timers are rounded to microseconds and must fit below INT32_MAX ticks.
    """
    phases = graph.phases
    types = {MoveTo: MOVE, Hold: HOLD, Check: CHECK, Repeat: REPEAT}
    ids = {name: i for i, name in enumerate([p.name for p in phases] + [SUCCESS, FAILURE])}
    succ, fail = ids[SUCCESS], ids[FAILURE]

    def edge(edges, terminal):
        return [ids[edges.get(p.name, terminal)] for p in phases] + [succ, fail]

    def floats(name, phases_of_type, default):
        return [_number(getattr(p, name), f"{p.name}.{name}", default=default)
                if isinstance(p, phases_of_type) else default for p in phases] + [default, default]

    def ticks(name, phases_of_type, default):
        def value(p):
            seconds = getattr(p, name) if isinstance(p, phases_of_type) else None
            if seconds is None:
                return default
            label = f"{p.name}.{name}"
            seconds = float(_number(seconds, label))
            if seconds >= (_NO_DEADLINE - .5) / _TICKS_PER_SECOND:
                raise ValueError(f"{label} exceeds the int32 microsecond timer range")
            return round(seconds * _TICKS_PER_SECOND)

        return xp.asarray([value(p) for p in phases] + [default, default], dtype=xp.int32, device=device)

    ints = {"kind": [types[type(p)] for p in phases] + [TERMINAL, TERMINAL],
            "ok": edge(graph.on_success, SUCCESS), "fail": edge(graph.on_failure, FAILURE)}
    scalars = {name: floats(name, MoveTo, default) for name, default in (
        ("pos_tol", 0.), ("rot_tol", 0.), ("ramp", 0.),
        ("max_lin", inf), ("max_ang", inf), ("leash_lin", inf), ("leash_ang", inf))}
    tables = {k: xp.asarray(v, dtype=xp.default_index_dtype, device=device) for k, v in ints.items()}
    tables.update(settle=ticks("settle", MoveTo, 0), timeout=ticks("timeout", (MoveTo, Check), _NO_DEADLINE),
                  duration=ticks("duration", (Hold, Repeat), _NO_DEADLINE))
    tables.update({k: xp.asarray(v, dtype=xp.float32 if dtype is None else dtype, device=device)
                   for k, v in scalars.items()})
    return Program(graph, MappingProxyType(tables), succ, fail, ids[graph.initial], xp, device)
