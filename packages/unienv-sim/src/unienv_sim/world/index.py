"""Index maps between the canonical order (from the asset IR) and a backend's native order."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Tuple


@dataclass(frozen=True)
class EntityIndex:
    """For one entity: canonical joint / body names, and where each sits in the backend's native order
    (``native_joint_ids[i]`` is the native index of canonical joint ``i``)."""
    joint_names: Tuple[str, ...]
    body_names: Tuple[str, ...]
    native_joint_ids: Tuple[int, ...]
    native_body_ids: Tuple[int, ...]


#: entity name -> its index maps
IndexMaps = Mapping[str, EntityIndex]
