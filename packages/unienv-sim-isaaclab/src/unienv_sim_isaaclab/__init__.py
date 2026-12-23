"""Isaac Lab 3 plugin; discovery never imports the simulator."""


def prepare_newton_assets(*, device=None):
    """Register Newton schemas before opening the first USD stage."""
    import newton_usd_schemas  # noqa: F401


def _prepare_usd_schemas():
    """Core preimport hook for standalone USD."""
    from importlib.util import find_spec

    if find_spec("newton_usd_schemas") is not None and find_spec("pxr") is not None:
        prepare_newton_assets()
