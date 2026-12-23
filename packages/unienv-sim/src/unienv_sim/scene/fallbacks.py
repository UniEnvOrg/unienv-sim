"""Ordered, non-native physics fallbacks. Native support is always preferred."""
import re
from collections.abc import Mapping, Sequence

VELOCITY_LIMIT = "joint.velocity_limit"
COMMAND_LATENCY = "actuator.command_latency"
TARGET_INTERPOLATION = "actuator.target_interpolation"
DEFAULTS = {TARGET_INTERPOLATION: ("reject",), COMMAND_LATENCY: ("reject",),
            VELOCITY_LIMIT: ("device_substep_clamp", "reject")}
OPTIONS = {TARGET_INTERPOLATION: frozenset(("step_hold", "reject")),
           COMMAND_LATENCY: frozenset(("step_quantized", "reject")),
           VELOCITY_LIMIT: frozenset((*DEFAULTS[VELOCITY_LIMIT], "host_substep_clamp"))}


def normalize_fallback_policy(policy):
    """Validate and snapshot a backend -> capability -> ordered choices table."""
    if policy is None:
        return {}
    if not isinstance(policy, Mapping):
        raise TypeError("fallback_policy must map backend names (or '*') to capability rules")
    if not policy:
        return {}
    from ..plugins.registry import known_physics_backend_ids

    known = known_physics_backend_ids()
    rules = {}
    for selector, capabilities in policy.items():
        if not isinstance(selector, str) or not isinstance(capabilities, Mapping):
            raise TypeError("fallback_policy must map backend names (or '*') to capability rules")
        if selector == "*":
            backend = selector
        else:
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*(?::physics)?", selector):
                raise ValueError(f"Invalid fallback backend selector {selector!r}; use '*' or '<backend>[:physics]'")
            backend = selector.removesuffix(":physics")
            # Retired selectors can occur in the scene document of a recording.
            if backend not in known and backend != "isaaclab":
                raise ValueError(f"Unknown fallback physics backend {backend!r}; known: {', '.join(sorted(known))}")
        if backend in rules:
            raise ValueError(f"Duplicate fallback backend {backend!r} (bare/role-qualified selectors are aliases)")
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
