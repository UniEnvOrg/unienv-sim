"""Importers and exporters between file formats and the asset IR, with loss reports.

Importers and exporters are registered through the ``unienv_sim.asset_importers`` and
``unienv_sim.asset_exporters`` entry-point groups (first-party ones too). Every conversion
reports what it dropped or approximated, so nothing is lost silently.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib.metadata import entry_points
from pathlib import Path
from typing import Literal, Mapping, Optional, Protocol, Tuple, runtime_checkable

from ..plugins._metadata import installed_entries
from ..scene.parity import ParityCategory
from .._quality import Quality
from .ir import AssetIR, SourceLocation

Role = Literal["physics", "render"]


@dataclass(frozen=True)
class LossEntry:
    """One thing a conversion dropped or approximated."""
    feature: str                    # e.g. "tendon", "occlusion_texture", "loop_closure"
    item: str                       # the element concerned, e.g. "finger_coupling"
    action: Literal["dropped", "approximated"]
    detail: str = ""                # e.g. "converted to a mimic joint (linear)"
    category: Optional[ParityCategory] = None
    #: Whether this finding preserves the active contact set; None if unrelated.
    collision_exact: Optional[bool] = None

    def __post_init__(self):
        if self.category is None:
            from .loss_policy import category

            object.__setattr__(self, "category", category(self.feature, self.action))


@dataclass(frozen=True)
class LossReport:
    entries: Tuple[LossEntry, ...] = ()

    def __bool__(self) -> bool:
        return bool(self.entries)

    def features(self) -> Tuple[str, ...]:
        return tuple(sorted({e.feature for e in self.entries}))


Severity = Literal["info", "warning", "error"]


@dataclass(frozen=True)
class NativeDiagnostic:
    """Original library text, without rephrasing; exceptions optionally name their type."""
    library: str
    text: str
    exception_type: Optional[str] = None


def native_exception(library: str, exc: BaseException) -> Tuple[NativeDiagnostic, ...]:
    """Outermost exception first, then explicit causes or unsuppressed contexts."""
    messages, seen = [], set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        messages.append(NativeDiagnostic(library, str(exc), type(exc).__name__))
        exc = exc.__cause__ or (None if exc.__suppress_context__ else exc.__context__)
    return tuple(messages)


@dataclass(frozen=True)
class Diagnostic:
    """One finding while parsing or converting an asset, reported like a compiler / simulator parser does.

    ``code`` is a stable identifier (e.g. "URDF_MISSING_INERTIAL", "MESH_NOT_FOUND",
    "JOINT_LIMIT_INVERTED", "UNSUPPORTED_ELEMENT") so reports can be grouped and filtered;
    ``element`` is the path to the offending element (e.g. "robot/link[@name='hand']/inertial");
    ``hint`` says how to fix it. ``__str__`` renders ``file:line:col: severity [code] message (element) -- hint``.
    """
    severity: Severity
    code: str
    message: str
    file: Optional[str] = None
    line: Optional[int] = None
    element: Optional[str] = None
    hint: Optional[str] = None

    column: Optional[int] = None
    stage: Optional[str] = None
    native: Tuple[NativeDiagnostic, ...] = ()
    target: Optional[str] = None
    role: Optional[str] = None
    field: Optional[str] = None
    expected: Optional[str] = None
    actual: Optional[str] = None
    tolerance: Optional[str] = None

    def __post_init__(self):
        # Reports and export cache manifests decode Python tuples as JSON arrays.
        if not isinstance(self.native, tuple) or any(isinstance(n, dict) for n in self.native):
            object.__setattr__(self, "native", tuple(NativeDiagnostic(**n) if isinstance(n, dict) else n for n in self.native))

    @classmethod
    def at(cls, severity, code, message, source: Optional[SourceLocation], *, file=None, element=None, **kwargs):
        """Prefer an element's source pointer over the caller's asset-level fallback."""
        if source is None:
            return cls(severity, code, message, file, element=element, **kwargs)
        return cls(severity, code, message, source.file or file, source.line, source.element_path or element,
                   column=source.column, **kwargs)

    def __str__(self) -> str:
        where = self.file or ""
        if self.line is not None:
            where += f":{self.line}"
            if self.column is not None:
                where += f":{self.column}"
        out = f"{where + ': ' if where else ''}{self.severity} [{self.code}] {self.message}"
        if self.element:
            out += f" ({self.element})"
        if self.hint:
            out += f" -- {self.hint}"
        for index, detail in enumerate(self.native):
            cause = "caused by " if index and detail.exception_type else ""
            kind = f" {detail.exception_type}" if detail.exception_type else ""
            out += f"\n  {cause}{detail.library}{kind}: " + detail.text.replace("\n", "\n    ")
        return out


class AssetError(Exception):
    """Raised when an asset can't be imported or exported. Carries every diagnostic gathered before
    stopping (parsers continue past recoverable problems to report as many as possible at once)."""

    def __init__(self, message: str, diagnostics: Tuple[Diagnostic, ...] = ()):
        self.diagnostics = tuple(diagnostics)
        details = "\n".join("  " + str(d) for d in self.diagnostics)
        super().__init__(message + (("\n" + details) if details else ""))


@dataclass(frozen=True)
class ImportResult:
    ir: AssetIR
    diagnostics: Tuple[Diagnostic, ...] = ()
    loss: LossReport = field(default_factory=LossReport)
    # Native dependency hashes captured with the import; None means unpinnable.
    native_files: Mapping[str, str | None] | None = field(default=None, compare=False, repr=False)
    authored_equality_tuning: bool = field(default=False, compare=False, repr=False)
    # Native scene timing (effective for MJCF, authored only for USD), not mechanical IR.
    source_timesteps: tuple[float, ...] = field(default=(), compare=False, repr=False)


@dataclass(frozen=True)
class ExportResult:
    """``path``: the main file the backend loads; ``files``: everything written (meshes, textures)."""
    path: Path
    files: Tuple[Path, ...]
    loss: LossReport = field(default_factory=LossReport)
    diagnostics: Tuple[Diagnostic, ...] = ()


@runtime_checkable
class Importer(Protocol):
    #: File formats handled, e.g. ("usd", "usda", "usdz") or ("urdf",) or ("mjcf", "xml").
    formats: Tuple[str, ...]
    version: str

    def load(self, path: Path) -> ImportResult:
        """Read ``path`` into the IR. (Lossless round trips go through IR JSON, so there is no sidecar.)

        Robustness contract: never crash on malformed input with a bare exception. Recoverable problems
        (missing inertia, inverted limits, unknown elements, unreadable textures, degenerate meshes) become
        warnings with a stated fallback; unrecoverable ones raise ``AssetError`` with every diagnostic
        gathered so far. Each diagnostic names the file, line and element where possible.
        """
        ...


@runtime_checkable
class Exporter(Protocol):
    #: The target name used in ``BackendSpec`` asset targets, e.g. "mjcf", "urdf+glb", "usd", "gltf".
    target: str
    version: str

    def export(self, ir: AssetIR, out_dir: Path, *, role: Optional[Role] = None,
               proxy_visuals: bool = False, visual_quality: Quality = "lossless",
               collision_quality: Quality = "lossless", static: bool = False) -> ExportResult:
        """Write ``ir`` into ``out_dir`` for ``role``:
        - ``"physics"``: kinematics, inertia, collision, actuators, frames; no visuals
          (unless ``proxy_visuals``: decimated, untextured visual meshes for a backend's own viewer);
        - ``"render"``: kinematic tree and visuals with materials; no collision, inertia or actuators;
        - ``None``: both (a backend playing both roles).

        Non-lossless quality caps require ``unienv-sim[export-quality]``.
        ``static`` identifies a fixed root for triangle-mesh collision reduction.
        """
        ...


def get_importer(fmt: str) -> Importer:
    """The registered importer for a file format (by extension or name)."""
    fmt = _format_key(fmt)
    registry = available_importers()
    if fmt not in registry:
        message = f"No asset importer registered for {fmt!r}"
        raise AssetError(message, (Diagnostic("error", "IMPORTER_NOT_FOUND", message,
                                              hint=f"Use one of: {', '.join(sorted(registry))}."),))
    return registry[fmt]


def _format_key(fmt: str) -> str:
    return fmt.strip().lower().lstrip(".")


def get_exporter(target: str) -> Exporter:
    """The registered exporter for a target (common file extensions are aliases)."""
    target = target.strip().lower().lstrip(".")
    target = {"xml": "mjcf", "urdf": "urdf+glb", "urdf-glb": "urdf+glb", "glb": "gltf", "json": "ir-json",
              "usda": "usd", "usdc": "usd", "usdz": "usd"}.get(target, target)
    exporters = available_exporters()
    if target not in exporters:
        message = f"No asset exporter registered for {target!r}"
        raise AssetError(message, (Diagnostic("error", "EXPORTER_NOT_FOUND", message,
                                              hint=f"Use one of: {', '.join(exporters)}."),))
    return exporters[target]


def available_importers() -> Mapping[str, Importer]:
    from .importers.gltf import GLTFImporter
    from .importers.mesh import MeshImporter
    from .importers.mjcf import MJCFImporter
    from .importers.usd import USDImporter
    from .importers.urdf import URDFImporter

    registry: dict[str, Importer] = {}

    def register(importer):
        if not isinstance(importer, Importer) or not importer.formats:
            raise TypeError("expected an Importer with at least one format")
        for alias in importer.formats:
            key = _format_key(alias)
            previous = registry.get(key)
            if previous is not None and type(previous) is not type(importer):
                raise ValueError(f"more than one importer handles {key!r}")
            registry[key] = importer

    for ep in sorted(installed_entries("unienv_sim.asset_importers", source=entry_points), key=lambda ep: (ep.name, ep.value)):
        try:
            factory = ep.load()
            register(factory() if callable(factory) else factory)
        except Exception as exc:
            raise AssetError("Unable to register asset importer", (
                Diagnostic("error", "IMPORTER_ENTRY_POINT_ERROR", f"{ep.name}: {exc}",
                           hint="Check the importer entry point, dependencies, and format aliases."),
            )) from exc
    for factory in (URDFImporter, MJCFImporter, USDImporter, GLTFImporter, MeshImporter):
        importer = factory()
        for fmt in importer.formats:
            registry.setdefault(fmt, importer)
    return dict(sorted(registry.items()))


def available_exporters() -> Mapping[str, Exporter]:
    from .exporters.gltf import GLTFExporter
    from .exporters.ir_json import IRJSONExporter
    from .exporters.mjcf import MJCFExporter
    from .exporters.urdf import URDFExporter
    from .exporters.usd import USDExporter

    exporters: dict[str, Exporter] = {}
    registrations: set[tuple[str, str]] = set()
    for ep in sorted(installed_entries("unienv_sim.asset_exporters"), key=lambda ep: (ep.name, ep.value)):
        # Editable and wheel metadata can both be on sys.path. Identical
        # entry points load the same object; distinct implementations still conflict.
        registration = (ep.name, ep.value)
        if registration in registrations:
            continue
        registrations.add(registration)
        try:
            factory = ep.load()
            exporter = factory() if callable(factory) else factory
            if not isinstance(exporter, Exporter) or exporter.target != ({"urdf-glb": "urdf+glb"}.get(ep.name, ep.name)):
                raise TypeError("expected an Exporter with target matching the entry point name")
            if exporter.target in exporters:
                raise ValueError(f"more than one exporter handles {exporter.target!r}")
            exporters[exporter.target] = exporter
        except Exception as exc:
            raise AssetError("Unable to register asset exporter", (
                Diagnostic("error", "EXPORTER_ENTRY_POINT_ERROR", f"{ep.name}: {exc}"),
            )) from exc
    for factory in (MJCFExporter, URDFExporter, USDExporter, GLTFExporter, IRJSONExporter):
        exporter = factory()
        exporters.setdefault(exporter.target, exporter)
    return dict(sorted(exporters.items()))
