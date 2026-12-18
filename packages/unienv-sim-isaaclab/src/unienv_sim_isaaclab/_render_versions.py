"""Evaluation-only render gates; do not import simulator libraries during discovery."""
from unienv_sim.plugins._metadata import installed_version
from unienv_sim.plugins.upstream import satisfies


def lab31():
    return installed_version("isaaclab") == "3.1.0"


def ovrtx_range_from_camera():
    return satisfies(installed_version("ovrtx") or "", ">=0.7")
