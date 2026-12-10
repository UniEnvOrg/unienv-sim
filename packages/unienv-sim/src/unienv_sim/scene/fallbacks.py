"""Ordered, non-native physics fallbacks. Native support is always preferred."""
from collections.abc import Mapping, Sequence

VELOCITY_LIMIT = "joint.velocity_limit"
DEFAULTS = {VELOCITY_LIMIT: ("device_substep_clamp", "reject")}
OPTIONS = {VELOCITY_LIMIT: frozenset((*DEFAULTS[VELOCITY_LIMIT], "host_substep_clamp"))}


def normalize_fallback_policy(policy):
    """Validate and snapshot a backend -> capability -> ordered choices table."""
    if policy is None:
        return {}
    if not isinstance(policy, Mapping):
        raise TypeError("fallback_policy must map backend names (or '*') to capability rules")
    rules = {}
    for backend, capabilities in policy.items():
        if not isinstance(backend, str) or not backend or not isinstance(capabilities, Mapping):
            raise TypeError("fallback_policy must map backend names (or '*') to capability rules")
        rules[backend] = {}
        for feature, choices in capabilities.items():
            if feature not in OPTIONS:
                raise ValueError(f"Unknown fallback capability: {feature!r}")
            if (isinstance(choices, (str, bytes)) or not isinstance(choices, Sequence) or not choices
                    or any(not isinstance(choice, str) or choice not in OPTIONS[feature] for choice in choices)):
                raise ValueError(f"{backend}.{feature}: list non-native choices from {sorted(OPTIONS[feature])}; "
                                 "native is always first and must not be listed")
            ordered = tuple(choices)
            if len(set(ordered)) != len(ordered) or "reject" in ordered[:-1]:
                raise ValueError(f"{backend}.{feature}: choices must be unique and reject must be last when listed")
            rules[backend][feature] = ordered
    return rules


def fallback_choices(policy, backend, feature):
    """Backend-specific rules replace wildcard rules for the same capability."""
    return policy.get(backend, {}).get(feature, policy.get("*", {}).get(feature, DEFAULTS[feature]))
