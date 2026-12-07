"""Discover parity rules declared by the core and selected backend specs."""
from collections.abc import Mapping
from functools import lru_cache
from types import MappingProxyType

from ..scene.parity import ParityRule, ParityRules
from .registry import get_backend, load_symbol


@lru_cache(maxsize=1)
def _core_rules():
    from ..assets.loss_policy import ASSET_RULES
    from ..assets.materials import MATERIAL_RULES
    from ..world.backdrop import BACKDROP_RULES
    from ..world.build_report import DEFORMABLE_RULES, OUTPUT_RULES, OVERRIDE_RULES, SENSOR_RULES, SLOT_RULES, WORLD_RULES
    from ..world.lighting import LIGHTING_RULES

    return _merge_rules((ASSET_RULES, BACKDROP_RULES, MATERIAL_RULES, DEFORMABLE_RULES, OUTPUT_RULES,
                         OVERRIDE_RULES, SENSOR_RULES, SLOT_RULES, WORLD_RULES, LIGHTING_RULES))


def _merge_rules(tables, core=()):
    rules = dict(core)
    for table in tables:
        if not isinstance(table, ParityRules):
            raise TypeError("Expected a ParityRules table")
        for key, rule in table.rules.items():
            if rules.setdefault(key, rule) != rule:
                raise ValueError(f"Conflicting parity rule {key!r}")
    return MappingProxyType(rules)


def parity_rule_catalog(*backend_names: str) -> Mapping[str, ParityRule]:
    """Immutable lookup by stable rule ID; loading a table never starts an engine.

    Enabled backend names are resolved on each request; only the core catalog
    is cached. Equal duplicate definitions are allowed, conflicts are errors.
    """
    core = _core_rules()
    if not backend_names:
        return core
    return _merge_rules((load_symbol(path) for name in dict.fromkeys(backend_names)
                         for path in get_backend(name).parity_rule_tables), core)
