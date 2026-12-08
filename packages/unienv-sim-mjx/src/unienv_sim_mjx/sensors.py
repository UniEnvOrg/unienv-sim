"""Read the solved MJX contact and reaction fields without leaving JAX."""

from ._jax import jax, jnp  # isort: skip
# isort: split
import mujoco as mj
import numpy as np
from mujoco import mjx
from unienv_sim.nodes.sensors import inverse_rotate
from unienv_sim.state.kinematics import cross, compose_pose

from ._upstream import derived_data


def add_net_contact_sensors(spec, body_names, capacity, *, constraints=512):
    """Attach native world-frame contact force sensors to collision-bearing bodies."""
    paired = {name for pair in spec.pairs for name in (pair.geomname1, pair.geomname2)}
    names = {sensor.name for sensor in spec.sensors}
    sensors = []
    for body_name in sorted(body_names):
        body = spec.body(body_name)
        if body is None or not any(g.contype or g.conaffinity or g.name in paired for g in body.geoms):
            continue
        name = f"__unienv_net_contact_{len(sensors)}"
        while name in names:
            name += '_'
        # <contact body2="..." data="force" reduce="netforce" num="1"/>.
        # body2 gives the force ON the selected body; body1 gives its reaction.
        spec.add_sensor(name=name, type=mj.mjtSensor.mjSENS_CONTACT,
                        reftype=mj.mjtObj.mjOBJ_BODY, refname=body.name, intprm=[1 << int(mj.mjtConDataField.mjCONDATA_FORCE), 3, 1])
        names.add(name)
        sensors.append(name)
    if sensors:
        size_contact_sensors(spec, capacity, constraints)
    return tuple(sensors)


def size_contact_sensors(spec, capacity, constraints):
    # Allow one row to draw on the global contact allocation, capped by the
    # constraint capacity. Under solver overflow, candidate matches can exceed it.
    matches = min(capacity, constraints)
    limit = spec.numeric("contact_sensor_maxmatch")
    if limit is None:
        spec.add_numeric(name="contact_sensor_maxmatch", data=[matches])
    elif len(limit.data) != 1 or limit.data[0] < matches:
        limit.data = [matches]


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
        spatial = jnp.where(valid, derived_data(data, "cfrc_int")[bid], jnp.nan)
        return pose, data.subtree_com[root], spatial[3:], spatial[:3]

    return lambda: read(world.world_state.data, world.world_state.parameters, world.world_state.contact_valid)


def jax_contact_forces(model, data, contacts):
    """Yield contact ids and world-frame forces grouped by static contact dimension."""
    for dim in np.unique(contacts.dim):
        ids = np.flatnonzero((contacts.dim == dim) & (contacts.efc_address >= 0))
        if not ids.size:
            continue
        pyramidal = model.opt.cone == mjx.ConeType.PYRAMIDAL
        width = max(1, 2 * (dim - 1)) if pyramidal else dim
        force = derived_data(data, "efc_force")[contacts.efc_address[ids, None] + np.arange(width)[None, :]]
        if width == 1:
            force = jnp.pad(force, ((0, 0), (0, 2)))
        elif pyramidal:
            tangents = (force[:, :4:2] - force[:, 1:4:2]) * contacts.friction[ids, :2]
            force = jnp.concatenate((force.sum(-1, keepdims=True), tangents), -1)
        yield ids, jnp.einsum("ni,nij->nj", force[:, :3], contacts.frame[ids])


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
        contact = derived_data(data, "contact")
        frame = compose_pose(jnp.concatenate((data.xpos[bid], data.xquat[bid])), local, world.backend)
        out = jnp.zeros((ny * nx,), dtype=data.qpos.dtype)
        for ids, force_world in jax_contact_forces(model, data, contact):
            geoms = contact.geom[ids]
            a, b = (jnp.asarray(model.geom_bodyid)[geoms] == bid).T
            point = inverse_rotate(frame[3:], contact.pos[ids] - frame[:3], world.backend)
            force_pad = inverse_rotate(frame[3:], jnp.where(a[:, None], -force_world, force_world), world.backend)
            x = jnp.floor((point[:, 0] + size[0] / 2) / dx).astype(jnp.int32)
            y = jnp.floor((point[:, 1] + size[1] / 2) / dy).astype(jnp.int32)
            keep = (a ^ b) & (geoms >= 0).all(axis=-1) & (jnp.abs(point[:, 2]) <= depth / 2)
            keep &= (x >= 0) & (x < nx) & (y >= 0) & (y < ny)
            pressure = jnp.where(keep, jnp.maximum(0., -force_pad[:, 2]) / (dx * dy), 0.)
            out = out.at[jnp.where(keep, y * nx + x, ny * nx)].add(pressure, mode="drop")
        return jnp.where(valid, out.reshape(shape), jnp.nan)

    return lambda: read(world.world_state.data, world.world_state.contact_valid)
