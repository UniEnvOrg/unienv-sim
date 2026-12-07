"""Typed parity decisions shared by scene selection, build reports and capability probes."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from types import MappingProxyType
from typing import Iterable, Literal, Optional, get_args

ParityCategory = Literal["native", "exact", "mapped", "baked", "approximated", "dropped", "refused"]
ParityRole = Literal["physics", "render"]
RefusalCode = Literal["no_rule", "unsupported", "opt_in_required", "strict", "inconsistent", "unavailable"]


@dataclass(frozen=True)
class ParityRefusal:
    """Machine-readable cause for rejection; ``detail`` on the item is for humans."""

    code: RefusalCode
    requested_category: Optional[ParityCategory] = None


@dataclass(frozen=True)
class FallbackItem:
    """One rule decision for a stable subject in a particular consumer's scope.

    ``feature``, ``subject`` and ``action`` are the human-readable description;
    ``rule_id`` and ``subject_id`` identify the decision independently of that
    description. ``changes_meaning`` is kept for older plugins constructing an
    item; selection uses the typed category and refusal only.
    """

    feature: str
    subject: str
    action: str
    detail: str = ""
    changes_meaning: bool = False
    category: Optional[ParityCategory] = None
    rule_id: str = ""
    subject_id: str = ""
    consumer: Optional[str] = None
    role: Optional[ParityRole] = None
    requires_opt_in: bool = False
    opted_in: bool = False
    refusal: Optional[ParityRefusal] = None

    def __post_init__(self):
        category = self.category
        if category is None:
            category = "refused" if self.changes_meaning else "approximated"
        if category not in get_args(ParityCategory):
            raise ValueError(f"Invalid parity category: {category!r}")
        refusal = self.refusal
        if isinstance(refusal, dict):
            refusal = ParityRefusal(**refusal)
        if self.requires_opt_in and not self.opted_in and category != "refused":
            refusal = ParityRefusal("opt_in_required", category)
            category = "refused"
        if category == "refused":
            refusal = refusal or ParityRefusal("unsupported")
        elif refusal is not None:
            raise ValueError("Only a refused parity decision can have a refusal cause")
        if self.role is not None and self.role not in get_args(ParityRole):
            raise ValueError(f"Invalid parity role: {self.role!r}")
        object.__setattr__(self, "category", category)
        object.__setattr__(self, "refusal", refusal)
        object.__setattr__(self, "rule_id", self.rule_id or self.feature)
        object.__setattr__(self, "subject_id", self.subject_id or self.subject)
        object.__setattr__(self, "changes_meaning", self.changes_meaning or self.requires_opt_in or category == "refused")

    @property
    def counted(self) -> bool:
        """Whether to count this applied item against an otherwise eligible option."""
        return self.category in {"mapped", "baked", "approximated", "dropped"}

    def reject_strict(self) -> FallbackItem:
        return replace(self, category="refused", refusal=ParityRefusal("strict", self.category))

    def to_metadata(self) -> dict:
        return asdict(self)

    def __str__(self) -> str:
        text = f"[{self.category}] {self.subject}: {self.feature} -> {self.action}"
        return f"{text} ({self.detail})" if self.detail else text


@dataclass(frozen=True)
class ParityRule:
    """A named path for a domain feature; only listed paths may be applied."""

    id: str
    feature: str
    category: ParityCategory
    action: str
    requires_opt_in: bool = False
    refusal_code: RefusalCode = "unsupported"


class ParityRules:
    """Read-only domain rule table. Unknown IDs refuse, including unknown plugin features."""

    def __init__(self, domain: str, rules: Iterable[ParityRule]):
        table: dict[str, ParityRule] = {}
        for rule in rules:
            if not rule.id.startswith(domain + ".") or rule.id in table:
                raise ValueError(f"Invalid or duplicate {domain} parity rule ID: {rule.id!r}")
            if rule.category not in get_args(ParityCategory):
                raise ValueError(f"Invalid category for {rule.id!r}: {rule.category!r}")
            table[rule.id] = rule
        self.domain = domain
        self.rules = MappingProxyType(table)

    def decide(self, rule_id: str, subject_id: str, *, subject: Optional[str] = None, detail: str = "",
               consumer: Optional[str] = None, role: Optional[ParityRole] = None,
               accepted: Iterable[str] = ()) -> FallbackItem:
        rule = self.rules.get(rule_id)
        if rule is None:
            text = f"No {self.domain} parity rule for {rule_id!r}"
            return FallbackItem(rule_id, subject or subject_id, "reject", f"{text}: {detail}" if detail else text,
                                category="refused", rule_id=rule_id, subject_id=subject_id, consumer=consumer,
                                role=role, refusal=ParityRefusal("no_rule"))
        return FallbackItem(rule.feature, subject or subject_id, rule.action, detail, category=rule.category,
                            rule_id=rule.id, subject_id=subject_id, consumer=consumer, role=role,
                            requires_opt_in=rule.requires_opt_in, opted_in=rule.requires_opt_in and rule.id in accepted,
                            refusal=ParityRefusal(rule.refusal_code) if rule.category == "refused" else None)
