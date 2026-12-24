"""Versioned MJX derived-data boundary and optional JAX diagnostic."""


from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version

from unienv_sim.errors import UnienvSimError
from unienv_sim.plugins.upstream import satisfies

_LAYOUT = ">=4.1.0,<4.3"


@lru_cache(maxsize=1)
def _supported_data_layout():
    try:
        return satisfies(version("mujoco-mjx"), _LAYOUT)
    except PackageNotFoundError:
        return False


def derived_data(data, key):
    """Read the migration path named by MJX's own deprecation warning.

    No Warp contact layout is used here. MJX does not publish replacements
    for the JAX contact enumeration and tendon Jacobian, or postconstraint
    reaction wrenches. Fail closed on any other wheel or layout.
    """
    if not _supported_data_layout():
        raise UnienvSimError(f"mjx: derived data layout is verified only for mujoco-mjx {_LAYOUT}")
    if key not in {"contact", "cinert", "cfrc_int", "efc_J", "efc_force", "efc_type", "efc_D", "efc_pos", "efc_frictionloss", "ten_J"}:
        raise UnienvSimError(f"mjx: no verified accessor for derived field {key!r}")
    if key != "cfrc_int" and data.impl.value != "jax":
        raise UnienvSimError(f"mjx: {key!r} is only verified for JAX derived data")
    try:
        return getattr(data._impl, key)
    except AttributeError as exc:
        raise UnienvSimError(f"mjx: engine no longer exposes the verified derived field {key!r}") from exc


def data_field(data, key):
    """Read a public field or a pinned derived value used by JAX checkpoints."""
    return getattr(data, key) if key in type(data).__annotations__ else derived_data(data, key)


def _check_normal_shape(mesh, field, shape):
    if field == "edge_face_normal" and shape == (0,):
        # MJX cannot construct the edge axes needed for convex collision.
        # This isn't an unknown storage layout or a malformed scene.
        raise NotImplementedError(f"MJX mesh cooker produced no edge face normals for {mesh!r}")
    if len(shape) < 2 or shape[-1] != 3:
        raise ValueError(f"unknown normal shape for {field}: {shape}")


# UPSTREAM(asset_parity.convex_cooker_nonfinite_normals)
def put_checked_model(host, device):
    """Refuse invalid JAX-cooked convex normals even when no warning is emitted."""
    import numpy as np
    from mujoco import mjx
    from ._jax import jax

    model = mjx.put_model(host, device=device, impl="jax")
    if not host.nmesh:
        return model
    try:
        # ModelJAX mesh storage is a version-sensitive schema; reject changes
        # in shape or layout rather than treating them as valid normals.
        shapes = model._impl.mesh_convex
        if len(shapes) != host.nmesh:
            raise ValueError("mesh table does not address every authored mesh")
        fields = ('face_normal', 'edge_face_normal')
        normals = jax.device_get([tuple(getattr(shape, field) for field in fields)
                                  if shape is not None else () for shape in shapes])
        invalid = {}
        for i, entry in enumerate(normals):
            for field, values in zip(fields, entry):
                _check_normal_shape(host.mesh(i).name, field, values.shape)
                count = int(np.count_nonzero(~np.isfinite(values).all(axis=-1)))
                if count:
                    invalid.setdefault(host.mesh(i).name, {})[field] = count
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError(f"upstream MJX mesh cooker normals unavailable: {exc}") from exc
    if invalid:
        raise ValueError(f"non-finite normals in the upstream MJX mesh cooker: {invalid}; "
                         "use native MuJoCo or supply a valid explicit collision mesh")
    return model


# UPSTREAM(physics.actuator_response.constraint_impedance)
def audit_position_constraints(row_model, state):
    """Read the loaded JAX constraint system at rest without a dynamics step."""
    from ._jax import jax
    from mujoco import mjx

    fwd_position = getattr(mjx, "fwd_position", None)
    if fwd_position is None:
        return None

    data, params = jax.tree.map(lambda a: a[0], (state.data, state.parameters))
    model = row_model(data, params)
    # Compiling the entire position pipeline fuses every static mesh pair.
    # Use the pinned MJX stages and bounded blocks of its existing kernels.
    if _supported_data_layout():
        from ._position_audit import bounded_position

        data = bounded_position(model, data)
    else:
        data = fwd_position(model, data)
    return tuple(data_field(data, key) for key in (
        "efc_type", "efc_J", "efc_D", "efc_pos", "efc_frictionloss"))


def audit_active_contacts(data):
    # MJX statically allocates potential contacts. A solver address alone
    # does not make a slot active; an actual populated constraint row does.
    import numpy as np
    from mujoco import mjtConstraint
    from ._jax import jax

    try:
        kind, jac = (data_field(data, key) for key in ('efc_type', 'efc_J'))
    except (AttributeError, UnienvSimError):
        return None
    if jac.size > 1024**2:
        return None
    kinds, jacobian = jax.device_get((kind, jac))
    if (jacobian.shape[:-2] != (1,) or kinds.shape not in (jacobian.shape[:-1], jacobian.shape[1:-1])
            or not np.isfinite(jacobian).all()):
        return None
    first_contact = int(mjtConstraint.mjCNSTR_CONTACT_FRICTIONLESS)
    last_contact = int(mjtConstraint.mjCNSTR_CONTACT_ELLIPTIC)
    mask = (kinds >= first_contact) & (kinds <= last_contact) & np.any(jacobian != 0, axis=-1)
    return {'engine': 'mjx', 'active_contacts': int(np.count_nonzero(mask)), 'unit': 'constraint_rows'}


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
    # implementation payload are specific to the verified mujoco-mjx range.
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


def warp_surface_field(model):
    if _supported_data_layout() and model.impl.value == "warp":
        return getattr(model._impl, "geom_surfacevel", None)
    return None


def with_surface_field(model, params):
    fields = dict(params)
    fields["_impl.geom_surfacevel"] = fields.pop("geom_surfacevel")
    return model.tree_replace(fields)
