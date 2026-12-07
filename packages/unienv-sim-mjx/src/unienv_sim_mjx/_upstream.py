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


def audit_position_constraints(func, state):
    """Read the loaded JAX constraint system at rest without a dynamics step."""
    from ._jax import jax
    from mujoco.mjx._src.forward import fwd_position

    def position_rows(data, params):
        model = func._row_model(data, params)
        data = fwd_position(model, data)
        return tuple(data_field(data, key) for key in (
            "efc_type", "efc_J", "efc_D", "efc_pos", "efc_frictionloss"))

    # Bounded by the caller before dispatch. No native mass or actuator
    # Jacobian is returned: the predictor must use the canonical model.
    return jax.jit(position_rows)(jax.tree.map(lambda a: a[0], state.data),
                                  jax.tree.map(lambda a: a[0], state.parameters))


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
