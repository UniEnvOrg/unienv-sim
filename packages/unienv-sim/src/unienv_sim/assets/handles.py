"""Structural contract for the asset handle an adapter consumes."""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol, TYPE_CHECKING, runtime_checkable

if TYPE_CHECKING:
    from .composition import CompositionHandle
    from .convert import Role
    from .ir import AssetIR
    from .overrides import AssetOverrides


@runtime_checkable
class AdapterAssetHandle(Protocol):
    """Local, hosted or derived asset; query ``native`` after resolving ``file``."""

    @property
    def ir(self) -> AssetIR: ...

    @property
    def role(self) -> Role | None: ...

    @property
    def joint_map(self) -> Mapping[str, str]: ...

    @property
    def body_map(self) -> Mapping[str, str]: ...

    @property
    def overrides(self) -> AssetOverrides: ...

    @property
    def source_key(self) -> str | None: ...

    @property
    def source_path(self) -> Path | None: ...

    @property
    def supplied(self) -> bool: ...

    @property
    def has_selection(self) -> bool: ...

    @property
    def selected_target(self) -> str | None: ...

    @property
    def consistency_passed(self) -> bool: ...

    @property
    def native(self) -> bool:
        """Whether the selected artifact is consumed verbatim, not converted."""
        ...

    @property
    def composition(self) -> CompositionHandle | None: ...

    def file(self, target: str) -> Path: ...
