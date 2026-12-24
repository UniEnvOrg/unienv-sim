"""Native MuJoCo-family surface motion. The enable flag is static at capture."""

import numpy as np

from unienv_sim.assets._kinematics import rotation
from unienv_sim.components.contracts import SurfaceVelocity as SurfaceVelocityContract

from ._identity import geom_identity


def enable_surfaces(world, model, fields):
    if world._surface_velocities:
        if not hasattr(model, "geom_surfacevel"):
            world._surface_velocities[0]._refuse("requires MuJoCo >= 4.1")
        model.flg_surfacevel = True
        fields.add("geom_surfacevel")


class FamilySurfaceVelocity(SurfaceVelocityContract):
    def _bind_model(self, world, model, *, skip_bodies=()):
        part = world._ordinary[self.entity]
        pairs = self._select(part.ir, part.fixed)
        indices = {key: i for i, key in enumerate(geom_identity(model, world._parts, skip_bodies=skip_bodies))}
        try:
            self._ids = np.asarray([indices[self.entity, link, geom] for link, geom in pairs])
        except KeyError as exc:
            self._refuse(f"cannot bind the compiled collision geom {exc.args[0]}")
        positions, quats = model.geom_pos[self._ids], model.geom_quat[self._ids]
        # At the geom origin: R.T @ (v + w x p), R.T @ w. Build both maps once.
        transform = np.zeros((len(positions), 6, 6))
        for matrix, p, q in zip(transform, positions, quats, strict=True):
            r = rotation(q).T
            matrix[:3, :3] = matrix[3:, 3:] = r
            matrix[:3, 3:] = r @ np.cross(np.eye(3), p).T
        self._to_geom = self._array(transform)
        self._to_link = self._array(np.linalg.inv(transform))
        shape = (self.world.batch_size, len(positions), 6)
        self._initial = world.backend.broadcast_to(world.backend.asarray(self._array(self._velocity), device=world.device, copy=True), shape)


class SurfaceVelocity(FamilySurfaceVelocity):
    @staticmethod
    def _array(value):
        return np.asarray(value, dtype=np.float64)

    def _reset(self, rows):
        self._write(rows, self._initial[rows])

    def _write(self, rows, values):
        native = (self._to_geom * values[..., None, :]).sum(-1)
        self.world._sim.set_model_field("geom_surfacevel", rows, (self._ids,), native)

    def set(self, velocity, mask=None):
        rows = self.world.env_ids(mask)
        self._write(rows, np.broadcast_to(self._array(velocity), (len(rows), len(self._ids), 6)))

    def get(self, mask=None):
        native = self.world._sim.model_values("geom_surfacevel", self.world.env_ids(mask), self._ids)
        return (self._to_link * native[..., None, :]).sum(-1)
