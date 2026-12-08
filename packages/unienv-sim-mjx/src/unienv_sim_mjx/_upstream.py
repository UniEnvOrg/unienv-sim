"""Compatibility boundary for MJX 4.0.1 and the optional JAX diagnostic."""


def contact_force_dim(model, data, dim):
    # Unlike public contact_force, this enumerates a static contact dimension
    # in one call (with the native contact IDs for the tactile reducer).
    from mujoco.mjx._src.support import contact_force_dim as native

    return native(model, data, dim)


def data_field(data, key):
    # 4.0.1 moves several derived fields to the implementation-specific data.
    # Keep this bridge in one place; the old public forwarding is deprecated.
    return getattr(data, key) if key in type(data).__annotations__ else getattr(data._impl, key)


def checkpoint_solver_fields(data, *, position=False, wrench=False, friction=True):
    """Last-solve arrays with stable semantics in the pinned MJX JAX Data."""
    contact = data_field(data, "contact")
    names = ("geom", "frame") + (("pos",) if position else ()) + (("friction",) if friction else ())
    result = {"efc_force": data_field(data, "efc_force"),
              "contact": {name: getattr(contact, name) for name in names}}
    if wrench:
        result["cinert"] = data_field(data, "cinert")
    return result


def restore_checkpoint_solver_fields(data, fields):
    # Data.tree_replace is the public PyTree helper. The paths into the JAX
    # implementation payload are specific to the pinned mujoco-mjx 4.0.1.
    updates = {f"_impl.{name}": value for name, value in fields.items() if name != "contact"}
    updates.update((f"_impl.contact.{name}", value) for name, value in fields["contact"].items())
    return data.tree_replace(updates)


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
