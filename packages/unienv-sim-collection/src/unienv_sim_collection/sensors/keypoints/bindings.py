"""Portable snapshots of link-local anchors."""
from dataclasses import dataclass
from typing import Any

import numpy as np
from unienv_interface.backends import get_backend_from_tensor
from unienv_sim.state.arrays import to_numpy


def link_ids(names, keys):
    ids = {key: i for i, key in enumerate(keys)}
    try:
        return np.asarray([ids[name] for name in names.flat], dtype=np.int32).reshape(names.shape)
    except KeyError as exc:
        raise ValueError(f"Unknown catalogue link {exc.args[0]!r}") from exc


@dataclass(frozen=True)
class KeypointBindings:
    """Batched int32 catalogue IDs, float32 local XYZ, and the ID-to-name table.

    Arrays may reside on the simulation device. Serialization is explicitly
    host-side and uses names, including the empty string for unbound points.
    """
    link: Any
    local: Any
    keys: tuple[str, ...]

    def __post_init__(self):
        xp = get_backend_from_tensor(self.link)
        if self.link.ndim != 2 or self.local.shape != (*self.link.shape, 3):
            raise ValueError("Expected link (n,P) and local (n,P,3)")
        if self.link.dtype != xp.int32 or self.local.dtype != xp.float32:
            raise ValueError("Expected int32 link and float32 local")
        if not self.keys or self.keys[0] != "":
            raise ValueError("Catalogue ID 0 must be unbound")

    def to_dict(self):
        """JSON-compatible snapshot, independent of the original device."""
        return {"keys": list(self.keys), "link": np.asarray(self.keys)[to_numpy(self.link)].tolist(),
                "local": to_numpy(self.local).tolist()}

    @classmethod
    def from_dict(cls, data, catalog=None):
        """Read a NumPy snapshot, optionally resolving names in a new catalogue."""
        keys = tuple(data["keys"]) if catalog is None else catalog.keys
        return cls(link_ids(np.asarray(data["link"]), keys), np.asarray(data["local"], dtype=np.float32), keys)
