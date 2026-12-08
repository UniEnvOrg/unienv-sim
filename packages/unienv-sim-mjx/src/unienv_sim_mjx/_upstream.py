"""Versioned MJX derived-data boundary and optional JAX diagnostic."""


from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from warnings import catch_warnings, filterwarnings

from unienv_sim.errors import UnienvSimError


@lru_cache(maxsize=1)
def _supported_data_layout():
    try:
        return version("mujoco-mjx") == "4.0.1"
    except PackageNotFoundError:
        return False


def derived_data(data, key):
    """Read the 4.0.1 migration path named by MJX's own deprecation warning.

    No Warp contact layout is used here. MJX does not publish replacements
    for the JAX contact enumeration and tendon Jacobian, or postconstraint
    reaction wrenches. Fail closed on any other wheel or layout.
    """
    if not _supported_data_layout():
        raise UnienvSimError("mjx: derived data layout is verified only for mujoco-mjx 4.0.1")
    if key not in {"contact", "cinert", "cfrc_int", "efc_J", "efc_force", "ten_J"}:
        raise UnienvSimError(f"mjx: no verified accessor for derived field {key!r}")
    if key != "cfrc_int" and data.impl.value != "jax":
        raise UnienvSimError(f"mjx: {key!r} is only verified for JAX derived data")
    try:
        return getattr(data._impl, key)
    except AttributeError as exc:
        raise UnienvSimError(f"mjx: 4.0.1 no longer exposes the verified derived field {key!r}") from exc


def data_field(data, key):
    """Read a public field or a pinned derived value used by JAX checkpoints."""
    return getattr(data, key) if key in type(data).__annotations__ else derived_data(data, key)


def checkpoint_solver_fields(data, *, position=False, wrench=False, friction=True):
    """Last-solve arrays with stable semantics in the pinned MJX JAX Data."""
    contact = derived_data(data, "contact")
    names = ("geom", "frame") + (("pos",) if position else ()) + (("friction",) if friction else ())
    result = {"efc_force": derived_data(data, "efc_force"),
              "contact": {name: getattr(contact, name) for name in names}}
    if wrench:
        result["cinert"] = derived_data(data, "cinert")
    return result


def restore_checkpoint_solver_fields(data, fields):
    # Data.tree_replace is the public PyTree helper. The paths into the JAX
    # implementation payload are specific to the pinned mujoco-mjx 4.0.1.
    updates = {f"_impl.{name}": value for name, value in fields.items() if name != "contact"}
    updates.update((f"_impl.contact.{name}", value) for name, value in fields["contact"].items())
    return data.tree_replace(updates)
def warp_contact_counts(data):
    """Return the global encounter count and per-row constraint counts.

    4.0.1 has no dedicated device getter (get_data transfers the full tree).
    Use its attribute compatibility API for the two counters only. This
    does not read or depend on the layout of contact/constraint buffers.
    """
    if not _supported_data_layout() or data.impl.value != "warp":
        raise UnienvSimError("mjx-warp: device contact counts are verified only for mujoco-mjx 4.0.1")
    try:
        with catch_warnings():
            filterwarnings("ignore", message=r"Accessing `(nacon|nefc)` directly from `Data` is deprecated\.",
                           category=DeprecationWarning)
            return data.nacon, data.nefc
    except AttributeError as exc:
        raise UnienvSimError("mjx-warp: no verified device contact count accessor") from exc



def has_initialized_gpu_client() -> bool:
    # Avoid starting a GPU client just to diagnose the allocator policy.
    try:
        from jax._src.xla_bridge import backends_are_initialized
        from jax.extend.backend import backends

        return backends_are_initialized() and any(
            client.platform in {"gpu", "cuda", "rocm"} for client in backends().values()
        )
    except Exception:
        # The diagnostic is best-effort across supported JAX versions.
        return False
