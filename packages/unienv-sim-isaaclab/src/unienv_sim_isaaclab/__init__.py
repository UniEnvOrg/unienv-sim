"""Isaac Lab 3 plugin; discovery never imports the simulator."""


def prepare_newton_assets(*, device=None):
    """Register Newton schemas before opening the first USD stage."""
    from importlib.util import find_spec

    import newton_usd_schemas  # noqa: F401

    # An earlier Newton or core USD stage would freeze the shared registry.
    if find_spec("physx_usd_schemas") is not None:
        import physx_usd_schemas  # noqa: F401


def _prepare_usd_schemas():
    """Core preimport hook for standalone USD."""
    from importlib.util import find_spec

    if find_spec("newton_usd_schemas") is not None and find_spec("pxr") is not None:
        prepare_newton_assets()
