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


def warp_net_contact(model, data):
    """Reduce the 4.0.1 Warp batch-global contact table into world-frame body forces."""
    import jax.numpy as jp
    from mujoco import mjx

    native = data._impl
    count = data.qpos.shape[0]
    result = jp.zeros((count, model.nbody, 3), dtype=data.qpos.dtype)
    efc = native.efc__force
    if not efc.shape[1] or not model.ngeom:
        return result
    gi = native.contact__geom
    world = native.contact__worldid
    addr = native.contact__efc_address[:, 0]
    valid = ((jp.arange(len(world)) < native.nacon[0]) & (addr >= 0)
             & (world >= 0) & (world < count) & (gi >= 0).all(axis=-1))
    world = world.clip(0, count-1)
    if model.opt.cone == mjx.ConeType.PYRAMIDAL:
        # Three translation components; spin/roll change only the sum of the
        # pyramid coordinates used to recover normal load.
        dim = native.contact__dim
        n = jp.maximum(1, 2 * (dim - 1))
        off = jp.arange(10)
        force = efc[world[:, None], (addr[:, None] + off).clip(0, efc.shape[1]-1)]
        force = jp.where(off < n[:, None], force, 0.)
        tangent = (force[:, :4:2] - force[:, 1:4:2]) * native.contact__friction[:, :2]
        xyz = jp.concatenate((force.sum(-1, keepdims=True), jp.where(dim[:, None] > 1, tangent, 0.)), -1)
    else:
        addresses = native.contact__efc_address[:, :3]
        xyz = efc[world[:, None], addresses.clip(0, efc.shape[1]-1)]
        xyz = jp.where((jp.arange(3) < native.contact__dim[:, None]) & (addresses >= 0), xyz, 0.)
    xyz = xyz.at[:, 0].add(-native.contact__adhesion)
    force_world = jp.where(valid[:, None], jp.einsum('ni,nij->nj', xyz, native.contact__frame), 0.)
    a, b = jp.asarray(model.geom_bodyid)[gi.clip(0, model.ngeom-1)].T
    return result.at[world, a].add(-force_world).at[world, b].add(force_world)


def warp_full_mass(model, data, host):
    """Expand Warp's packed lower triangular mass matrix using the host topology."""
    import jax.numpy as jp
    import numpy as np

    raw = data._impl.M
    if raw.ndim == 2:
        return raw
    i = np.repeat(np.arange(host.nv), host.M_rownnz)
    j = host.M_colind
    mat = jp.zeros((model.nv, model.nv), dtype=raw.dtype).at[i, j].set(raw)
    return mat + jp.tril(mat, -1).T
