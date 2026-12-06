"""Assets as users give them, and the lazy handles backends receive.

``Asset.load`` accepts one file, or a mapping from backend keys to hand-tuned files. One
source is canonical: the IR is built from it, and it defines canonical joint / body order,
the kinematics generic nodes and IK rely on, and the state space. Supplied per-backend files
are used verbatim after a consistency check against the canonical IR; everything else is
generated from the IR on first access, through a content-addressed cache.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Literal, Mapping, Optional, Sequence, Tuple, Union

from .convert import ExportResult, LossReport, Role
from .ir import AssetIR
from .overrides import AssetOverrides


@dataclass(frozen=True)
class ConsistencyReport:
    """Result of checking a supplied per-backend file against the canonical IR (names, tree structure,
    forward kinematics at random configurations, joint limits, and inertia for physics files)."""
    key: str
    ok: bool
    problems: Tuple[str, ...] = ()


class Asset:
    """A robot or object asset with its canonical IR and optional per-backend files."""

    @classmethod
    def load(
        cls,
        source: Union[str, Path, Mapping[str, Union[str, Path]]],
        *,
        canonical: str = "*",
        strict: bool = True,
        joint_map: Optional[Mapping[str, Mapping[str, str]]] = None,
        body_map: Optional[Mapping[str, Mapping[str, str]]] = None,
        overrides: Optional[AssetOverrides] = None,
        name: Optional[str] = None,
    ) -> "Asset":
        """Load an asset.

        ``source`` is one file, or a mapping whose keys are ``"*"``, ``"*:<role>"``, a backend name
        (``"genesis"``), a backend family (``"mujoco"`` covers mujoco / mjx / mjwarp), either with a
        role suffix (``"genesis:physics"``, ``"blender:render"``). Unknown keys raise, listing the
        installed backends. ``canonical`` names the key the IR is built from (a mapping without
        ``"*"`` must name one). Supplied files that disagree with the canonical IR raise unless
        ``strict=False`` (then they warn and are flagged). ``joint_map`` / ``body_map`` map, per key,
        that file's names to canonical names when they differ. ``overrides`` patches the imported IR
        (materials, masses, gains, ...; see ``assets.overrides``); supplied per-backend files get the same
        overrides applied by their exporters / backends.
        """
        raise NotImplementedError

    @property
    def name(self) -> str:
        raise NotImplementedError

    @property
    def ir(self) -> AssetIR:
        """The canonical IR with the build-time overrides applied (built on first access)."""
        raise NotImplementedError

    @property
    def overrides(self) -> AssetOverrides:
        raise NotImplementedError

    def export(self, target: str, out_dir: Union[str, Path], *, role: Optional[Role] = None) -> ExportResult:
        """Write this asset (IR with overrides) as ``target``: "mjcf" (through mjSpec), "urdf+glb", "usd",
        "gltf", or "ir-json" (lossless: the IR as JSON plus its mesh / texture files). ``role`` restricts it
        to physics or render content (``None``: both). The result's loss report and diagnostics say what the
        target couldn't express; nothing is dropped silently."""
        raise NotImplementedError

    def with_overrides(self, overrides: AssetOverrides) -> "Asset":
        """A new Asset sharing the sources, with ``overrides`` merged over the current ones."""
        raise NotImplementedError

    def to_dict(self) -> dict:
        """JSON form: the sources (by path), canonical key, maps and overrides."""
        raise NotImplementedError

    @classmethod
    def from_dict(cls, data: dict) -> "Asset":
        raise NotImplementedError

    @property
    def sources(self) -> Mapping[str, Path]:
        raise NotImplementedError

    def handle(self, backend: str, role: Role) -> "AssetHandle":
        """The lazy handle a backend receives for one role (resolution order:
        backend:role, backend, family:role, family, *:role, *, then generated from the IR)."""
        raise NotImplementedError


class AssetHandle:
    """What a backend gets for one asset and one role. Nothing is exported or converted until asked for."""

    @property
    def ir(self) -> AssetIR:
        raise NotImplementedError

    @property
    def role(self) -> Role:
        raise NotImplementedError

    def file(self, target: str) -> Path:
        """The asset as ``target`` (an exporter target such as "mjcf", "urdf+glb", "usd"): the supplied
        file for this backend and role if there is one (converted if it's in another format), otherwise
        exported from the IR for this role, through the cache."""
        raise NotImplementedError

    def proxy(self, target: str) -> Path:
        """Like ``file`` but with decimated, untextured visuals (for a physics backend's own viewer)."""
        raise NotImplementedError

    def loss(self, target: str) -> LossReport:
        """What the conversion to ``target`` dropped or approximated."""
        raise NotImplementedError

    @property
    def supplied(self) -> bool:
        """Whether this backend / role uses a user-supplied file rather than a generated export."""
        raise NotImplementedError

    @property
    def consistency(self) -> Optional[ConsistencyReport]:
        """The consistency check of the supplied file, if one is used."""
        raise NotImplementedError


class Assets(Mapping[str, AssetHandle]):
    """The handles for every entity of a scene, for one backend and one role (entity name -> handle)."""

    def __init__(self, handles: Mapping[str, AssetHandle], role: Role):
        self._handles = dict(handles)
        self.role = role

    def __getitem__(self, entity: str) -> AssetHandle:
        return self._handles[entity]

    def __iter__(self) -> Iterator[str]:
        return iter(self._handles)

    def __len__(self) -> int:
        return len(self._handles)
