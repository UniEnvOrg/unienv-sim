"""Ranked alternatives: several complete options for one thing, chosen separately per consumer.

A user writes each option as a whole (an HDRI-lit look, a background-plus-lights look, a
lights-only look; or a USD, a URDF + GLB and an MJCF source) and ranks it with a priority.
Each consumer (a renderer variant such as ``"mujoco.gl"``, or a backend role such as
``"genesis:physics"``) gets the option that suits it best:

1. An entry in ``overrides`` for the consumer pins an option outright.
2. Otherwise the highest-priority option it supports without any fallback wins.
3. If every option needs some fallback, ``select`` decides: ``"fewest_fallbacks"`` (default)
   takes the option with the fewest affected subjects, ties broken by priority; ``"priority"``
   takes the highest priority. ``fallback="strict"`` turns this case into an error.

Native and exact decisions are free. Refused decisions make an option ineligible,
even when pinned; meaning-changing rules need explicit opt-in before they can be applied. The choice depends only on the options and the consumer's
declared capabilities, so it is deterministic and known before any simulator is imported.

The kind-specific part is the ``evaluate`` callable passed to :func:`choose`: it lists the
fallback items one option would need on one consumer (lighting: ``world.lighting``; assets:
the import/export loss report).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import (
    Any,
    Callable,
    Collection,
    Generic,
    Iterable,
    Literal,
    Mapping,
    Optional,
    Sequence,
    Tuple,
    TypeVar,
    Union,
)

from .parity import FallbackItem  # re-exported for existing callers

T = TypeVar("T")

#: An option is referenced by its priority or its name.
OptionRef = Union[int, str]
SelectRule = Literal["fewest_fallbacks", "priority"]
FallbackPolicy = Literal["approximate", "strict"]


class SelectionError(ValueError):
    """No option can be used, with the refused decisions available for reporting."""

    def __init__(self, message, *, items: Iterable[FallbackItem] = ()):
        super().__init__(message)
        self.items = tuple(items)


@dataclass(frozen=True)
class Alternative(Generic[T]):
    """One complete option with its rank (higher is preferred) and an optional name for overrides."""
    priority: int
    value: T
    name: Optional[str] = None

    def label(self) -> str:
        return f"{self.name!r} (priority {self.priority})" if self.name else f"priority {self.priority}"


@dataclass(frozen=True, init=False)
class Alternatives(Generic[T]):
    """Ranked options for one value; see the module docstring for how one is chosen.

    ``overrides`` pins an option for given consumers, keyed like asset sources: a renderer
    variant (``"genesis.nyx"``), a backend (``"genesis"``), a backend role
    (``"genesis:physics"``), a family (``"mujoco"``, also with a role) or ``"*"`` for every
    consumer. Values are an option's priority or name. The most specific key wins. A pinned
    option is used even if it needs fallbacks (``fallback="strict"`` still rejects it).
    Unknown keys are rejected when the world is made, against the installed backends.

        Alternatives(
            Alternative(100, Lighting(dome=DomeLight(texture="studio.exr")), name="hdri"),
            Alternative(50, Lighting(background=Background(texture="studio.exr"), lights=[...])),
            Alternative(0, Lighting(lights=[...])),
            overrides={"genesis.raster": 50, "blender": "hdri"},
        )
    """
    options: Tuple[Alternative[T], ...]
    select: SelectRule = "fewest_fallbacks"
    fallback: FallbackPolicy = "approximate"
    overrides: Mapping[str, OptionRef] = field(default_factory=dict)

    def __init__(self, *args: Alternative[T], options: Iterable[Alternative[T]] = (),
                 select: SelectRule = "fewest_fallbacks", fallback: FallbackPolicy = "approximate",
                 overrides: Optional[Mapping[str, OptionRef]] = None):
        opts = tuple(args) + tuple(options)
        object.__setattr__(self, "options", opts)
        object.__setattr__(self, "select", select)
        object.__setattr__(self, "fallback", fallback)
        object.__setattr__(self, "overrides", dict(overrides or {}))
        self._validate()

    def _validate(self) -> None:
        if not self.options:
            raise ValueError("Alternatives needs at least one option")
        if any(not isinstance(o, Alternative) for o in self.options):
            raise TypeError("Alternatives options must be Alternative(priority, value[, name])")
        priorities = [o.priority for o in self.options]
        if any(isinstance(p, bool) or not isinstance(p, int) for p in priorities):
            raise TypeError("Alternative priorities must be integers")
        if len(set(priorities)) != len(priorities):
            raise ValueError(f"Alternative priorities must be unique, got {priorities}")
        names = [o.name for o in self.options if o.name is not None]
        if any(not isinstance(n, str) or not n for n in names):
            raise ValueError("Alternative names must be non-empty strings")
        if len(set(names)) != len(names):
            raise ValueError(f"Alternative names must be unique, got {names}")
        if self.select not in ("fewest_fallbacks", "priority"):
            raise ValueError(f"select must be 'fewest_fallbacks' or 'priority', got {self.select!r}")
        if self.fallback not in ("approximate", "strict"):
            raise ValueError(f"fallback must be 'approximate' or 'strict', got {self.fallback!r}")
        for key, ref in self.overrides.items():
            if not isinstance(key, str) or not key:
                raise ValueError(f"Override keys must be non-empty strings, got {key!r}")
            self.index(ref)

    def index(self, ref: OptionRef) -> int:
        """The position of the option with this priority (int) or name (str)."""
        for i, option in enumerate(self.options):
            if (option.name == ref) if isinstance(ref, str) else (type(ref) is int and option.priority == ref):
                return i
        known = ", ".join(o.label() for o in self.options)
        raise ValueError(f"No alternative {ref!r}; options are {known}")

    def ranked(self) -> Tuple[int, ...]:
        """Option indices from the highest priority down."""
        return tuple(sorted(range(len(self.options)), key=lambda i: -self.options[i].priority))


def as_alternatives(value: Union[T, Alternatives[T]]) -> Alternatives[T]:
    """A plain value is a single option (priority 0)."""
    return value if isinstance(value, Alternatives) else Alternatives(Alternative(0, value))


def check_override_keys(alternatives: Any, known: Collection[str], *, what: str = "alternatives") -> None:
    """Reject override keys that name no installed backend, renderer variant, family or role.

    ``known`` is the complete set of valid keys, ``"*"`` included, built by the caller from the
    plugin registry, so a typo (``"isaac"`` for ``"isaaclab"``) can't silently never match.
    """
    if not isinstance(alternatives, Alternatives):
        return
    unknown = sorted(set(alternatives.overrides) - set(known))
    if unknown:
        raise SelectionError(f"{what}: unknown override key(s) {unknown}; valid keys are {sorted(known)}")


@dataclass(frozen=True)
class Selection(Generic[T]):
    """Which option a consumer got, the fallbacks it needs, and why (shown in reports and metadata)."""
    consumer: str
    index: int
    option: Alternative[T]
    fallbacks: Tuple[FallbackItem, ...]
    reason: str
    #: Every option looked at, highest priority first: (index, its fallback items). Options not
    #: evaluated (selection stopped at an earlier one without fallbacks) are left out.
    considered: Tuple[Tuple[int, Tuple[FallbackItem, ...]], ...] = ()

    @property
    def value(self) -> T:
        return self.option.value

    def describe(self) -> str:
        head = f"{self.consumer}: option {self.option.label()} ({self.reason})"
        return "\n  ".join([head, *map(str, self.fallbacks)])

    def to_metadata(self) -> dict:
        return {
            "option": self.option.name if self.option.name is not None else self.option.priority,
            "priority": self.option.priority,
            "reason": self.reason,
            "fallbacks": [str(item) for item in self.fallbacks],
        }


def _refused(items: Iterable[FallbackItem]) -> Tuple[FallbackItem, ...]:
    return tuple(item for item in items if item.category == "refused")


def _count(items: Iterable[FallbackItem]) -> int:
    return len({(item.consumer, item.role, item.subject_id) for item in items if item.counted})


def choose(value: Union[T, Alternatives[T]], evaluate: Callable[[T], Iterable[FallbackItem]], *,
           consumer: str, override_keys: Sequence[str] = ()) -> Selection[T]:
    """Pick the eligible option with no counted fallbacks, or apply the configured ranking.

    ``override_keys`` are ordered from most to least specific. Even a pinned
    option must be eligible and, under strict policy, have no counted fallbacks.
    """
    alts = as_alternatives(value)

    def items_of(i):
        return tuple(replace(item, consumer=consumer) if item.consumer is None else item
                     for item in evaluate(alts.options[i].value))

    def strict_items(items):
        return tuple(item.reject_strict() for item in items if item.counted)

    for key in override_keys:
        if key in alts.overrides:
            i = alts.index(alts.overrides[key])
            items = items_of(i)
            label = alts.options[i].label()
            if refused := _refused(items):
                raise SelectionError(f"{consumer}: option {label}, pinned by override {key!r}, cannot be used: "
                                     + "; ".join(map(str, refused)), items=refused)
            if alts.fallback == "strict" and (refused := strict_items(items)):
                raise SelectionError(f"{consumer}: option {label}, pinned by override {key!r}, needs fallbacks and "
                                     "fallback='strict': " + "; ".join(map(str, refused)), items=refused)
            return Selection(consumer, i, alts.options[i], items, f"override {key!r}", ((i, items),))

    considered, eligible = [], []
    for i in alts.ranked():
        items = items_of(i)
        considered.append((i, items))
        if _refused(items):
            continue
        count = _count(items)
        if count == 0:
            reason = "only option" if len(alts.options) == 1 else "highest priority without fallback"
            return Selection(consumer, i, alts.options[i], items, reason, tuple(considered))
        eligible.append((i, items, count))

    def error(message, rejected):
        details = "; ".join(f"option {alts.options[i].label()}: " + ", ".join(map(str, items))
                            for i, items in rejected)
        return SelectionError(f"{consumer}: {message} ({details})", items=(item for _, seq in rejected for item in seq))

    if not eligible:
        raise error("no option can be used without changing its meaning", [(i, _refused(items)) for i, items in considered])
    if alts.fallback == "strict":
        raise error("every option needs fallbacks and fallback='strict'",
                    [(i, _refused(items) or strict_items(items)) for i, items in considered])
    if alts.select == "priority":
        i, items, _ = eligible[0]
        reason = "highest priority; every option needs fallbacks"
    else:
        i, items, _ = min(eligible, key=lambda entry: entry[2])
        reason = "fewest fallbacks; every option needs some"
    return Selection(consumer, i, alts.options[i], items, reason, tuple(considered))
