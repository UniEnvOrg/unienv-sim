"""Ranked alternatives: several complete options for one thing, chosen separately per consumer.

A user writes each option as a whole (an HDRI-lit look, a background-plus-lights look, a
lights-only look; or a USD, a URDF + GLB and an MJCF source) and ranks it with a priority.
Each consumer (a renderer variant such as ``"mujoco.gl"``, or a backend role such as
``"genesis:physics"``) gets the option that suits it best:

1. An entry in ``overrides`` for the consumer pins an option outright.
2. Otherwise the highest-priority option it supports without any fallback wins.
3. If every option needs some fallback, ``select`` decides: ``"fewest_fallbacks"`` (default)
   takes the option with the fewest fallback items, ties broken by priority; ``"priority"``
   takes the highest priority. ``fallback="strict"`` turns this case into an error.

A fallback item that changes meaning rather than appearance (for example per-environment
variation that the consumer cannot express) is never applied: an option that needs one is
ineligible, also when pinned. The choice depends only on the options and the consumer's
declared capabilities, so it is deterministic and known before any simulator is imported.

The kind-specific part is the ``evaluate`` callable passed to :func:`choose`: it lists the
fallback items one option would need on one consumer (lighting: ``world.lighting``; assets:
the import/export loss report).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import (Any, Callable, Collection, Generic, Iterable, Literal, Mapping, Optional, Sequence, Tuple,
                    TypeVar, Union)

T = TypeVar("T")

#: An option is referenced by its priority or its name.
OptionRef = Union[int, str]
SelectRule = Literal["fewest_fallbacks", "priority"]
FallbackPolicy = Literal["approximate", "strict"]
ParityCategory = Literal["native", "exact", "mapped", "baked", "approximated", "dropped", "refused"]


class SelectionError(ValueError):
    """No option of an ``Alternatives`` can be used by a consumer, or an override is invalid."""


@dataclass(frozen=True)
class FallbackItem:
    """One thing an option needs a consumer to approximate or drop.

    ``feature`` is a dotted identifier from a fixed vocabulary per kind (``"light.rect"``,
    ``"dome.texture"``, ``"material.normal_map"``); ``subject`` names what it applies to
    (``"light 'panel'"``); ``action`` is the replacement used (``"spot"``, ``"ambient+key"``,
    ``"drop"``). ``changes_meaning`` marks items that are not appearance differences (e.g.
    per-environment variation the consumer cannot express); those are never applied.
    """
    feature: str
    subject: str
    action: str
    detail: str = ""
    changes_meaning: bool = False
    #: Existing users may omit the category until their rule tables are migrated.
    category: Optional[ParityCategory] = None

    def __str__(self) -> str:
        text = f"{self.subject}: {self.feature} -> {self.action}"
        if self.category:
            text = f"[{self.category}] {text}"
        return f"{text} ({self.detail})" if self.detail else text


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


def _meaning(items: Sequence[FallbackItem]) -> Tuple[FallbackItem, ...]:
    return tuple(item for item in items if item.changes_meaning or item.category == "refused")


def choose(value: Union[T, Alternatives[T]], evaluate: Callable[[T], Iterable[FallbackItem]], *,
           consumer: str, override_keys: Sequence[str] = ()) -> Selection[T]:
    """Pick the option for one consumer.

    ``override_keys`` are the consumer's keys from most to least specific (e.g.
    ``("genesis.nyx", "genesis", "*")``). Options are evaluated lazily, highest priority first,
    stopping at the first one that needs no fallback.
    """
    alts = as_alternatives(value)

    def items_of(i):
        return tuple(evaluate(alts.options[i].value))

    def fallbacks(items):
        return tuple(item for item in items if item.category not in ("native", "exact"))

    for key in override_keys:
        if key in alts.overrides:
            i = alts.index(alts.overrides[key])
            items = items_of(i)
            label = alts.options[i].label()
            if _meaning(items):
                raise SelectionError(f"{consumer}: option {label}, pinned by override {key!r}, cannot be used: "
                                     + "; ".join(map(str, _meaning(items))))
            if fallbacks(items) and alts.fallback == "strict":
                raise SelectionError(f"{consumer}: option {label}, pinned by override {key!r}, needs fallbacks and "
                                     "fallback='strict': " + "; ".join(map(str, items)))
            return Selection(consumer, i, alts.options[i], items, f"override {key!r}", ((i, items),))

    considered = []
    for i in alts.ranked():
        items = items_of(i)
        considered.append((i, items))
        if not fallbacks(items) and not _meaning(items):
            reason = "only option" if len(alts.options) == 1 else "highest priority without fallback"
            return Selection(consumer, i, alts.options[i], items, reason, tuple(considered))

    eligible = [(i, items) for i, items in considered if not _meaning(items)]
    if not eligible:
        details = "; ".join(f"option {alts.options[i].label()}: " + ", ".join(map(str, _meaning(items)))
                            for i, items in considered)
        raise SelectionError(f"{consumer}: no option can be used without changing its meaning ({details})")
    if alts.fallback == "strict":
        details = "; ".join(f"option {alts.options[i].label()}: " + ", ".join(map(str, items)) for i, items in considered)
        raise SelectionError(f"{consumer}: every option needs fallbacks and fallback='strict' ({details})")
    if alts.select == "priority":
        i, items = eligible[0]
        reason = "highest priority; every option needs fallbacks"
    else:
        i, items = min(eligible, key=lambda entry: (len({item.subject for item in fallbacks(entry[1])}), -alts.options[entry[0]].priority))
        reason = "fewest fallbacks; every option needs some"
    return Selection(consumer, i, alts.options[i], items, reason, tuple(considered))
