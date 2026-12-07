"""Portable observations and surface export for deformable entities."""
from pathlib import Path

import numpy as np
from unienv_interface.space import BinarySpace
from unienv_interface.space.space_utils.metadata_utils import proprio_metadata

from ..assets.deformables import surface_mesh
from ..state import fields as f
from ..state._arrays import to_numpy as _numpy
from .generic import _GenericNode


class PointCloudNode(_GenericNode):
    """World-space positions (optionally velocities) of vertices or particle slots."""

    def __init__(self, world, name, entity, *, velocities=False):
        super().__init__(world, name)
        self.entity, self.velocities = entity, velocities

    def after_reload(self, *, priority=0, mask=None):
        source = self.world.state_space[self.entity]
        particles = f.PARTICLE_POS in source.keys()
        self._fields = {"points": f.PARTICLE_POS if particles else f.VERTEX_POS}
        if self.velocities:
            self._fields["velocities"] = f.PARTICLE_VEL if particles else f.VERTEX_VEL
        if particles:
            self._fields["active"] = f.PARTICLE_ACTIVE
        self._fallbacks = self.world._parity.output_fallbacks(
            f"observation/{self.name}", physics_subject=f"deformable/{self.entity}")
        self.observation_space = self._dict({name: source[field].with_metadata(fallbacks=self._fallbacks)
                                            for name, field in self._fields.items()})

    def get_observation(self):
        values = self.world.state()[self.entity]
        return {name: values[field] for name, field in self._fields.items()}


class DeformableKeypointsNode(PointCloudNode):
    """Track explicit canonical vertex or particle indices in the given order."""

    def __init__(self, world, name, entity, vertex_ids, *, velocities=False):
        super().__init__(world, name, entity, velocities=velocities)
        self.vertex_ids = tuple(vertex_ids)

    def after_reload(self, *, priority=0, mask=None):
        super().after_reload(priority=priority, mask=mask)
        old = self.observation_space
        if not self.vertex_ids or any(type(i) is not int or not 0 <= i < old['points'].shape[1] for i in self.vertex_ids):
            raise ValueError(f"Invalid keypoint indices for {self.entity!r}: {self.vertex_ids}")
        self._ids = self._array(self.vertex_ids, dtype=self.backend.int64)
        self.observation_space = self._dict({k: (BinarySpace(self.backend, (self.world.batch_size, len(self.vertex_ids)),
                                                              device=self.device, metadata={"fallbacks": self._fallbacks})
                                                 if k == "active" else
                                                  self._box((len(self.vertex_ids), 3), dtype=old[k].dtype,
                                                            meta=proprio_metadata(frame="world", names=["x", "y", "z"],
                                                                                 units=["m" if k == "points" else "m/s"]*3,
                                                                                 vertex_ids=list(self.vertex_ids),
                                                                                 fallbacks=self._fallbacks)))
                                             for k in old.keys()})

    def get_observation(self):
        return {key: self.backend.take(value, self._ids, axis=1) for key, value in super().get_observation().items()}


def export_deformable_mesh(world, entity, path, *, env_id=0):
    """Export the selected L0 surface to OBJ (rods are rendered as tubes)."""
    if not 0 <= env_id < world.batch_size:
        raise ValueError(f"Invalid environment index {env_id}")
    path = Path(path)
    if path.suffix.lower() != ".obj":
        raise ValueError("Use an .obj path for deformable mesh export")
    spec = next((s for s in world.scene.deformables if s.name == entity), None)
    if spec is None or spec.representation == "particles":
        raise ValueError(f"{entity!r} does not have a deformable surface")
    mask = np.arange(world.batch_size) == env_id
    rest = world.rest_geometry(entity)
    v, faces = surface_mesh(rest, _numpy(world.state(mask=mask)[entity][f.VERTEX_POS][0]), spec.material.radius or .005)
    with path.open("w", encoding="utf-8") as out:
        np.savetxt(out, v, fmt="v %.9g %.9g %.9g")
        np.savetxt(out, faces + 1, fmt="f %d %d %d")
    return path
