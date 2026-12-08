"""Repeat a fixed, full action, optionally finishing after a duration in seconds."""

from .program import Graph, Repeat


def repeat(action, *, duration=None, name="repeat"):
    return Graph((Repeat(name, action, duration),))
