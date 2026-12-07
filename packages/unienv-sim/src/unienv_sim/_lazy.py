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


def install(namespace, exports):
    """Install deferred attribute access and keep exports visible to introspection."""
    def get(name):
        return resolve(namespace, exports, name)

    def names():
        return sorted(set(namespace) | exports.keys())

    namespace.update(__getattr__=get, __dir__=names)
