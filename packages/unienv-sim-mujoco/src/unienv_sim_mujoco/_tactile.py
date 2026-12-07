"""Use MuJoCo's dense contact sensor as a batched transport, not as a pressure model."""
from hashlib import sha256

import numpy as np
from unienv_sim.nodes.sensors import inverse_rotate
from unienv_sim.state.kinematics import rotate, compose_pose

from ._checkpoint_sensor import SolvedSensor
from .model import mj

# The found field contains the full count (including contacts beyond the array).
# Dense storage is bounded independently of the number of geoms in the scene;
# crowded rows fall back to exact ragged solver data, never a truncated sum.
_SLOTS = 32
_FIELDS = ("FOUND", "FORCE", "POS", "NORMAL", "TANGENT")
_WIDTH = 13


def prepare(world):
    names = {}
    for setting in world.sensor_selections.values():
        if setting["kind"] != "Tactile" or setting["computed"] != "derived":
            continue
        entity, link = key = tuple(setting["config"]["mount"])
        if key in names:
            continue
        body = world._ordinary[entity].body_name(link)
        prefix = f"__unienv_tactile:{len(names)}:"
        names[key] = tuple(prefix + s for s in ("contacts", "position", "quaternion"))
        contact = world._spec.add_sensor(name=names[key][0], type=mj.mjtSensor.mjSENS_CONTACT,
                                         objtype=mj.mjtObj.mjOBJ_BODY, objname=body)
        contact.intprm[0] = sum(1 << int(getattr(mj.mjtConDataField, "mjCONDATA_" + f)) for f in _FIELDS)
        contact.intprm[2] = _SLOTS
        for name, kind in zip(names[key][1:], (mj.mjtSensor.mjSENS_FRAMEPOS, mj.mjtSensor.mjSENS_FRAMEQUAT)):
            world._spec.add_sensor(name=name, type=kind, objtype=mj.mjtObj.mjOBJ_XBODY, objname=body)
    world._dense_tactile = names


def tactile(world, entity, link, pose, size, shape, depth):
    key = tactile_key(entity, link, pose, size, shape, depth)
    return SolvedSensor(world, key, shape, _tactile(world, entity, link, pose, size, shape, depth), dtype=np.float64)


def tactile_key(entity, link, pose, size, shape, depth):
    return 'tactile:' + sha256(repr((entity, link, pose, tuple(size), tuple(shape), depth)).encode()).hexdigest()


def _tactile(world, entity, link, pose, size, shape, depth):
    names = world._dense_tactile.get((entity, link))
    if names is None:
        return _ragged_tactile(world, entity, link, pose, size, shape, depth)
    world._enable_contacts()
    ids = [world._host.sensor(name).id for name in names]
    slices = [slice(int(world._host.sensor_adr[i]), int(world._host.sensor_adr[i] + world._host.sensor_dim[i])) for i in ids]
    ny, nx = shape
    dx, dy = size[0] / nx, size[1] / ny
    local = np.asarray((*pose.position, *pose.quat))
    ragged = _ragged_tactile(world, entity, link, pose, size, shape, depth)

    def read():
        data = world.sensor_field("sensordata")
        contact, pos, quat = (data[:, s] for s in slices)
        contact = contact.reshape(world.batch_size, _SLOTS, _WIDTH)
        valid = world._contact_valid
        overflow = valid & (contact[:, 0, 0] > _SLOTS)
        active = valid & ~overflow
        rows, slots = np.nonzero(active[:, None] & (contact[..., 0] > 0))
        matched = contact[rows, slots]
        frame = compose_pose(np.concatenate((pos[rows], quat[rows]), axis=-1), local)
        points = inverse_rotate(frame[:, 3:], matched[:, 4:7] - frame[:, :3], world.backend)
        normal, tangent = matched[:, 7:10], matched[:, 10:13]
        pad_normal = rotate(frame[:, 3:], np.broadcast_to((0., 0., 1.), (len(rows), 3)), world.backend)
        # The normal points *away* from our link. The reported contact wrench
        # applies to its opposite side. Thus its +Z projection is compression.
        world_force = (matched[:, 1:2] * normal + matched[:, 2:3] * tangent
                       + matched[:, 3:4] * np.cross(normal, tangent))
        compressive = np.maximum(0., np.einsum("ni,ni->n", world_force, pad_normal))
        x = np.floor((points[:, 0] + size[0] / 2) / dx).astype(np.intp)
        y = np.floor((points[:, 1] + size[1] / 2) / dy).astype(np.intp)
        keep = (abs(points[:, 2]) <= depth / 2) & (x >= 0) & (x < nx) & (y >= 0) & (y < ny)
        out = np.bincount((rows * ny * nx + y * nx + x)[keep], compressive[keep] / (dx * dy),
                          minlength=world.batch_size * ny * nx).reshape(world.batch_size, ny, nx).astype(np.float64, copy=False)
        out[~valid] = np.nan
        if overflow.any():
            out[overflow] = ragged(np.flatnonzero(overflow), pos, quat)[overflow]
        return out

    return read


def _ragged_tactile(world, entity, link, pose, size, shape, depth):
    bid = world._ordinary[entity].body_id(world._host, link)
    world._enable_contacts()
    ny, nx = shape
    dx, dy = size[0] / nx, size[1] / ny
    local_rot = np.empty(9)
    mj.mju_quat2Mat(local_rot, np.asarray(pose.quat))
    local_rot = local_rot.reshape(3, 3)

    def read(selected=None, positions=None, quaternions=None):
        out = np.zeros((world.batch_size, ny, nx))
        valid = world._contact_valid
        out[~valid] = np.nan
        # MjData's contact arrays are ragged, so the Batch API cannot bind them.
        # Retrieve each solver snapshot once. Its array fields are strided views
        # of the contact arena, much cheaper than materializing each mjContact.
        rows, points, forces, centers, rotations = [], [], [], [], []
        force_buffer = np.empty((0, 6))
        for row in np.flatnonzero(valid) if selected is None else selected:
            data = world._sim.snapshot(row)
            if not data.ncon:
                continue
            model = world._host if world.native_batch is not None else world._sim.model_at(row)
            contacts = data.contact
            geoms = contacts.geom
            owners = model.geom_bodyid[geoms]
            first, second = owners[:, 0] == bid, owners[:, 1] == bid
            indices = np.flatnonzero((first ^ second) & (geoms >= 0).all(axis=1) & (contacts.efc_address >= 0))
            if not len(indices):
                continue
            if len(force_buffer) < len(indices):
                force_buffer = np.empty((len(indices), 6))
            for i, index in enumerate(indices):
                mj.mj_contactForce(model, data, int(index), force_buffer[i])
            if positions is None:
                p, center = data.xmat[bid].reshape(3, 3), data.xpos[bid]
            else:
                matrix = np.empty(9)
                mj.mju_quat2Mat(matrix, quaternions[row])
                p, center = matrix.reshape(3, 3), positions[row]
            centers.append(center + p @ pose.position)
            rotations.append(p @ local_rot)
            rows.append(np.full(len(indices), row, np.intp))
            points.append(contacts.pos[indices])
            force = np.einsum("cij,ci->cj", contacts.frame[indices].reshape(-1, 3, 3), force_buffer[:len(indices), :3])
            forces.append(np.where(first[indices, None], force, -force))
        if not rows:
            return out
        row_ids, counts = np.concatenate(rows), [len(row) for row in rows]
        rot = np.repeat(rotations, counts, axis=0)
        point = np.einsum("cij,ci->cj", rot, np.concatenate(points) - np.repeat(centers, counts, axis=0))
        x = np.floor((point[:, 0] + size[0] / 2) / dx).astype(np.intp)
        y = np.floor((point[:, 1] + size[1] / 2) / dy).astype(np.intp)
        keep = (abs(point[:, 2]) <= depth / 2) & (x >= 0) & (x < nx) & (y >= 0) & (y < ny)
        normal = np.einsum("ci,ci->c", rot[:, :, 2], np.concatenate(forces))
        np.add.at(out, (row_ids[keep], y[keep], x[keep]), np.maximum(0., normal[keep]) / (dx * dy))
        return out

    return read
