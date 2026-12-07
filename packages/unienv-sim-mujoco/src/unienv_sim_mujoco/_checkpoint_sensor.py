"""Checkpoint a last-solve sensor input that cannot be recovered by forward kinematics."""


class SolvedSensor:
    """Fixed-size leaf read only when a consumer or checkpoint requests it."""

    def __init__(self, world, key, shape, read, *, dtype=None):
        self.world, self.read = world, read
        self.saved = world.backend.zeros((world.batch_size, *shape),
                                         dtype=dtype or world.backend.default_floating_dtype, device=world.device)
        world._checkpoint_sensors[key] = self

    def __call__(self):
        rows = self.world._native_sensor_rows
        result = self.read()
        return self.world.backend.where(rows.reshape((len(rows),) + (1,) * (self.saved.ndim - 1)), self.saved, result)
