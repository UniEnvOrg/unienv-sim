"""Index maps between the canonical order (from the asset IR) and a backend's native order."""

from __future__ import annotations

from dataclasses import dataclass
from operator import index as integer_index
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


@dataclass(frozen=True)
class NativeBinding:
    """Model and canonical-to-native indices for one entity and environment.

    Re-query after rebuilding. The backend owns the handle and decides whether
    the model is a snapshot or a live object. This view does not copy it.
    """

    model: object
    index: EntityIndex


def _native_binding_row(env_id, batch_size):
    try:
        row = integer_index(env_id)
    except TypeError:
        raise ValueError(f"Invalid environment row {env_id!r}") from None
    if not 0 <= row < batch_size:
        raise ValueError(f"Invalid environment row {env_id!r}")
    return row


def _native_binding_unavailable(backend_name, entity):
    from ..errors import unsupported
    from .build_report import WORLD_RULES

    return unsupported(WORLD_RULES, "world.native.binding", f"entity/{entity}",
                       f"{backend_name}: no compiled local native binding for {entity!r}",
                       consumer=backend_name, role="physics")
