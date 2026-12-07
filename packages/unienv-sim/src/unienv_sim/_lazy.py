"""Deferred public exports without lazy module proxies."""
from importlib import import_module


def resolve(namespace, exports, name):
    target = exports.get(name)
    if target is None:
        raise AttributeError(f"module {namespace['__name__']!r} has no attribute {name!r}")
    module, _, attr = target.partition(":")
    value = import_module(module, namespace["__name__"])
    if attr:
        value = getattr(value, attr)
    namespace[name] = value
    return value
