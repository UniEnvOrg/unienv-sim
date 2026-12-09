"""Bound fusion in the pinned MJX 4.1 position-only audit."""
from functools import lru_cache

from jax import numpy as jnp
from mujoco.mjx._src import collision_driver, constraint, smooth

from ._jax import jax

_COLLISION_BATCH = 8


def _before_collision(model, data):
    # Same order as MJX 4.1.0 fwd_position. Neither this nor the constraint
    # JIT traces the mesh-pair collision functions.
    for step in (smooth.kinematics, smooth.com_pos, smooth.camlight, smooth.tendon,
                 smooth.crb, smooth.tendon_armature, smooth.factor_m):
        data = step(model, data)
    return data


_position = jax.jit(_before_collision)
_constraints = jax.jit(constraint.make_constraint)


@lru_cache(maxsize=32)
def _pair_kernel(function):
    return jax.jit(function, static_argnums=2)


def _collide(model, data):
    if data._impl.ncon == 0:
        return data
    # Keep MJX's authored broad-phase/contact caps on the stock path; they
    # are not tuning knobs for this audit. Other models retain every pair.
    if any(collision_driver._numeric(model, key) >= 0 for key in ('max_geom_pairs', 'max_contact_points')):
        return collision_driver.collision(model, data)
    groups = {}
    for key, contact in collision_driver._contact_groups(model, data).items():
        func = collision_driver._COLLISION_FUNC[key.types]
        run = _pair_kernel(func)
        pairs = contact.geom
        output = []
        for offset in range(0, pairs.shape[0], _COLLISION_BATCH):
            chunk = pairs[offset:offset + _COLLISION_BATCH]
            size = len(chunk)
            # Pad just the tail of a multi-chunk group to reuse its compiled
            # executable. Repeat valid indices and discard only padding.
            if offset and size < _COLLISION_BATCH:
                chunk = jnp.concatenate((chunk, jnp.repeat(chunk[-1:], _COLLISION_BATCH - size, axis=0)))
            output.append(tuple(x[:size * func.ncon] for x in run(model, data, key, chunk)))
        dist, pos, frame = (jnp.concatenate(xs) for xs in zip(*output))
        if func.ncon > 1:
            contact = jax.tree.map(lambda x: jnp.repeat(x, func.ncon, axis=0), contact)
        groups.setdefault(key.condim, []).append(contact.replace(dist=dist, pos=pos, frame=frame))
    # Preserve upstream order, including the order within each condim group.
    contacts = [c for dim in sorted(groups) for c in groups[dim]]
    contact = jax.tree.map(lambda *x: jnp.concatenate(x), *contacts)
    return data.tree_replace({'_impl.contact': contact})


def bounded_position(model, data):
    """Compute only the audited rows, not the later actuator transmission."""
    return _constraints(model, _collide(model, _position(model, data)))
