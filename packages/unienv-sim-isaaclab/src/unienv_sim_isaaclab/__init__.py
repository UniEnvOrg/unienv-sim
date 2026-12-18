"""Isaac Lab 3 plugin; discovery never imports the simulator."""


def prepare_newton_assets(*, device=None):
    """Register Newton schemas before opening the first Kit-less USD stage."""
    import newton_usd_schemas  # noqa: F401


def _prepare_usd_schemas():
    """Core preimport hook. Kit supplies its own USD plugins and ABI."""
    from importlib.util import find_spec

    if find_spec("newton_usd_schemas") is None or find_spec("pxr") is None:
        return
    try:
        from isaaclab.utils.version import has_kit
    except ImportError:
        return  # The plugin can be installed without the Isaac Lab runtime.
    if not has_kit():
        prepare_newton_assets()
