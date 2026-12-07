"""Source-side options for importing a loose triangle mesh as a rigid object."""

from dataclasses import dataclass
from math import isfinite
from typing import Literal


@dataclass(frozen=True)
class MeshImport:
    """Interpret coordinates and derive physics for OBJ, STL, PLY, DAE and OFF.

    ``unit`` is metres per source unit. The default density is 1000 kg/m³
    when neither density nor mass is given. ``mesh`` collision is static only.
    """

    up: Literal['x', 'y', 'z'] = 'z'
    unit: float = 1.0
    collision: Literal['convex_hull', 'convex_decomposition', 'primitive_fit', 'mesh', 'none'] = 'convex_hull'
    density: float | None = None
    mass: float | None = None

    def __post_init__(self):
        if self.up not in ('x', 'y', 'z'):
            raise ValueError('MeshImport.up must be x, y or z')
        if self.collision not in ('convex_hull', 'convex_decomposition', 'primitive_fit', 'mesh', 'none'):
            raise ValueError(f'Unknown MeshImport.collision: {self.collision!r}')
        if self.density is not None and self.mass is not None:
            raise ValueError('MeshImport accepts density or mass, not both')
        for name in ('unit', 'density', 'mass'):
            value = getattr(self, name)
            if name != 'unit' and value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value <= 0:
                raise ValueError(f'MeshImport.{name} must be finite and positive')
            object.__setattr__(self, name, float(value))
