"""Installed native observations for MuJoCo's host-local World."""
import numpy as np
from unienv_interface.space import BoxSpace
from unienv_interface.space.space_utils.metadata_utils import proprio_metadata
from unienv_interface.world import WorldNode


class SolverTime(WorldNode):
    """Time (seconds) of each underlying MjData, not the task clock."""
    after_reload_priorities = {0}

    def __init__(self, world, name):
        self.world, self.name = world, name

    def after_reload(self, *, priority=0, mask=None):
        self.observation_space = BoxSpace(self.backend, 0., np.inf, shape=(self.world.batch_size,),
                                          dtype=self.backend.float64, metadata=proprio_metadata(units='s'))

    def get_observation(self):
        batch = self.world.native_batch
        if batch is not None:
            # mjSTATE_INTEGRATION starts with mjSTATE_TIME. Do not request live
            # MjData here: doing so would disable the native batched path.
            return np.array(batch.state[:, 0], copy=True)
        _, rows = self.world.native
        return np.asarray([row.time for row in rows], dtype=np.float64)
