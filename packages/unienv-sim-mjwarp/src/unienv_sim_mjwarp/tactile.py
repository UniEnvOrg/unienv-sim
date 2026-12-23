"""Compact-device contact reduction for a mounted planar pad."""

import torch
from unienv_sim.nodes.sensors import tactile_key
from unienv_sim.world._mjwarp_tactile import PressureBatch
from unienv_sim_mujoco._checkpoint_sensor import SolvedSensor


def tactile(world, entity, link, pose, size, shape, depth):
    key = tactile_key(entity, link, pose, size, shape, depth)
    if key in world._checkpoint_sensors:
        return world._checkpoint_sensors[key]
    bid = world._ordinary[entity].body_id(world._host, link)
    if world._tactile is None:
        world._tactile = PressureBatch(world._data, world._taxel_forces)
    frame = world._sensor_frames[:, world._sensor_frame_ids[entity, link]]
    project = world._tactile.add(world._model.geom_bodyid, bid, pose, size, shape, depth, frame=frame)

    sentinel = world._contact[:, :1, :1]

    def read():
        return torch.where(torch.isnan(sentinel), torch.nan, project())

    return SolvedSensor(world, key, shape, read, dtype=torch.float32)
