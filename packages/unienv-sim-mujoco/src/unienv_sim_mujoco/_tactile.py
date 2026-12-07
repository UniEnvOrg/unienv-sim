"""Use MuJoCo's dense contact sensor as a batched transport, not as a pressure model."""
import numpy as np

from .model import mj
from .native_elements import body_name

# The found field contains the full count (including contacts beyond the array).
# Dense storage is bounded independently of the number of geoms in the scene;
# crowded rows fall back to exact ragged solver data, never a truncated sum.
_SLOTS = 32
_FIELDS = ("FOUND", "FORCE", "POS", "NORMAL", "TANGENT")
_WIDTH = 13


def prepare(world):
    names = {}
    for setting in world._sensor_choices.values():
        if setting["kind"] != "Tactile" or setting["computed"] != "derived":
            continue
        entity, link = key = tuple(setting["config"]["mount"])
        if key in names:
            continue
        body = body_name(world._ordinary[entity], link)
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
    from .sensors import _ragged_tactile

    names = world._dense_tactile.get((entity, link))
    if names is None:
        return _ragged_tactile(world, entity, link, pose, size, shape, depth)
    world._enable_contacts()
    ids = [world._model.sensor(name).id for name in names]
    slices = [slice(int(world._model.sensor_adr[i]), int(world._model.sensor_adr[i] + world._model.sensor_dim[i])) for i in ids]
    ny, nx = shape
    dx, dy = size[0] / nx, size[1] / ny
    from unienv_sim.nodes.sensors import inverse_rotate
    from unienv_sim.state.kinematics import _rotate, compose_pose

    local = np.asarray((*pose.position, *pose.quat))
    ragged = _ragged_tactile(world, entity, link, pose, size, shape, depth)

    def read():
        data = world._sim.sensor_field("sensordata")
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
        pad_normal = _rotate(frame[:, 3:], np.broadcast_to((0., 0., 1.), (len(rows), 3)), world.backend)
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
