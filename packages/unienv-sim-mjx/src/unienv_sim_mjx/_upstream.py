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


def put_checked_model(host, device):
    """Do not start a simulation with invalid JAX-cooked convex normals."""
    import warnings
    from pathlib import Path

    import numpy as np
    from mujoco import mjx

    # In 4.0.1 an over-decimated facet can have fewer than three corners.
    # Inspect the uploaded shapes only if that cooker reports an invalid
    # division; ordinary uploads don't need an extra device round trip.
    with warnings.catch_warnings(record=True) as emitted:
        warnings.simplefilter('always', RuntimeWarning)
        model = mjx.put_model(host, device=device, impl="jax")
    suspect = False
    for w in emitted:
        path = Path(w.filename).parts
        if (path[-3:] == ('mjx', '_src', 'mesh.py') and issubclass(w.category, RuntimeWarning)
                and 'encountered in divide' in str(w.message)):
            suspect = True
        else:
            warnings.warn_explicit(w.message, w.category, w.filename, w.lineno)
    if suspect:
        invalid = {}
        for i, shape in enumerate(model._impl.mesh_convex):
            if shape is None:
                continue
            for field in ('face_normal', 'edge_face_normal'):
                values = np.asarray(getattr(shape, field))
                count = int(np.count_nonzero(~np.isfinite(values).all(axis=-1)))
                if count:
                    invalid.setdefault(host.mesh(i).name, {})[field] = count
        if invalid:
            raise ValueError(f"non-finite normals in the upstream MJX mesh cooker: {invalid}; "
                             "use native MuJoCo or supply a valid explicit collision mesh")
    return model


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
