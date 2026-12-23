"""Compact-device contact reduction for a mounted planar pad."""

import torch
import warp as wp
from unienv_sim.nodes.sensors import tactile_key
from unienv_sim.world._mjwarp_tactile import bind_pressure
from unienv_sim_mujoco._checkpoint_sensor import SolvedSensor


def tactile(world, entity, link, pose, size, shape, depth):
    bid = world._ordinary[entity].body_id(world._host, link)
    project = bind_pressure(world._data, world._taxel_forces, world._model.geom_bodyid, bid,
                            world._sensor_frame_ids[entity, link], pose, size, shape, depth)

    def read():
        out = torch.zeros((world.batch_size, *shape), dtype=torch.float32, device=world.device)
        with wp.ScopedStream(wp.stream_from_torch(torch.cuda.current_stream(world.device))):
            project(world._wp_sensor_frames, out)
        return torch.where(torch.isnan(world._contact[:, :1, :1]), torch.nan, out)

    return SolvedSensor(world, tactile_key(entity, link, pose, size, shape, depth), shape, read, dtype=torch.float32)
