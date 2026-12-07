"""Read the solved MJX contact and reaction fields without leaving JAX."""

from ._jax import jax, jnp  # isort: skip
# isort: split
import numpy as np
from mujoco import mjx
from unienv_sim.nodes.sensors import inverse_rotate
from unienv_sim.state.kinematics import cross, compose_pose

from ._upstream import contact_force_dim, data_field


def motion(world, entity, link):
    bid = world._ordinary[entity].body_id(world._host, link)
    root = int(world._host.body_rootid[bid])

    @jax.jit
    def read(data):
        pose = jnp.concatenate((data.xpos[:, bid], data.xquat[:, bid]), axis=-1)
        spatial = data.cvel[:, bid]
        omega = spatial[:, :3]
        velocity = spatial[:, 3:] + cross(omega, pose[:, :3] - data.subtree_com[:, root], world.backend)
        return pose, velocity, omega

    return read


def wrench(world, entity, link):
    part = world._ordinary[entity]
    bid = part.body_id(world._host, link)
    root = int(world._host.body_rootid[bid])
    func = world.func_world

    @jax.jit
    @jax.vmap
    def read(data, params, valid):
        if not func._warp:
            data = mjx.rne_postconstraint(func._row_model(data, params), data)
        pose = jnp.concatenate((data.xpos[bid], data.xquat[bid]))
        spatial = jnp.where(valid, data_field(data, "cfrc_int")[bid], jnp.nan)
        return pose, data.subtree_com[root], spatial[3:], spatial[:3]

    return lambda: read(world.world_state.data, world.world_state.parameters, world.world_state.contact_valid)


def tactile(world, entity, link, pose, size, shape, depth):
    if world.impl == "warp":
        raise ValueError("mjx: the tactile reducer requires the JAX per-world contact layout")
    part = world._ordinary[entity]
    bid = part.body_id(world._host, link)
    local = world.backend.asarray((*pose.position, *pose.quat), dtype=world._dtype, device=world.device)
    model = world.func_world.model
    ny, nx = shape
    dx, dy = size[0] / nx, size[1] / ny

    @jax.jit
    @jax.vmap
    def read(data, valid):
        contact = data_field(data, "contact")
        frame = compose_pose(jnp.concatenate((data.xpos[bid], data.xquat[bid])), local, world.backend)
        out = jnp.zeros((ny * nx,), dtype=data.qpos.dtype)
        for dim in np.unique(contact.dim):
            force, ids = contact_force_dim(model, data, dim)
            if not ids.size:
                continue
            geoms = contact.geom[ids]
            a, b = (jnp.asarray(model.geom_bodyid)[geoms] == bid).T
            point = inverse_rotate(frame[3:], contact.pos[ids] - frame[:3], world.backend)
            force_world = jnp.einsum("ni,nij->nj", force[:, :3], contact.frame[ids])
            force_pad = inverse_rotate(frame[3:], jnp.where(a[:, None], -force_world, force_world), world.backend)
            x = jnp.floor((point[:, 0] + size[0] / 2) / dx).astype(jnp.int32)
            y = jnp.floor((point[:, 1] + size[1] / 2) / dy).astype(jnp.int32)
            keep = (a ^ b) & (geoms >= 0).all(axis=-1) & (jnp.abs(point[:, 2]) <= depth / 2)
            keep &= (x >= 0) & (x < nx) & (y >= 0) & (y < ny)
            pressure = jnp.where(keep, jnp.maximum(0., -force_pad[:, 2]) / (dx * dy), 0.)
            out = out.at[jnp.where(keep, y * nx + x, ny * nx)].add(pressure, mode="drop")
        return jnp.where(valid, out.reshape(shape), jnp.nan)

    return lambda: read(world.world_state.data, world.world_state.contact_valid)
