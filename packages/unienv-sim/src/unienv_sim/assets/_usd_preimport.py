"""Prepare the process-wide OpenUSD schema registry before the first stage."""
from contextvars import ContextVar
from threading import Lock

# Scene discovery may recurse through packages before a handle exists.
world_preparation = ContextVar("prepare_usd_import", default=None)
_lock = Lock()
_ready = False


def prepare_usd_import():
    """Run world-specific preparation first, then each installed schema hook once.

    A world may need to start its own USD runtime before a plugin can import
    pxr. Hooks are zero-argument registration functions; they must not open stages.
    """
    global _ready
    if (prepare := world_preparation.get()) is not None:
        prepare()
    with _lock:
        if _ready:
            return
        from ..plugins._metadata import installed_entries

        # Editable and wheel metadata can both be present on sys.path.
        hooks = {(ep.name, ep.value): ep for ep in installed_entries("unienv_sim.usd_preimport")}
        for key in sorted(hooks):
            register = hooks[key].load()
            register()
        _ready = True
