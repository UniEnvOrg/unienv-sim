from .ir import (
    Box, Sphere, Capsule, Cylinder, Ellipsoid, Plane, Mesh, TriangleMesh, Geometry, PBRMaterial, VisualGeom, ContactParams,
    CollisionGeom, Inertial, SourceLocation, Link, JointLimits, JointType, Joint, Frame, Actuator, FixedSumDrive, JointCoupling,
    LoopClosure, EqualitySolverParameters, Tendon, SpatialTendonDrive, SpatialTendonWrap, CollisionFilter, Provenance, AssetIR,
)
from .convert import (Role, LossEntry, LossReport, Severity, Diagnostic, NativeDiagnostic, AssetError, ImportResult, ExportResult,
                      Importer, Exporter, get_importer, get_exporter)
from ._usd_preimport import prepare_usd_import as prepare_usd_import
from .asset import Asset, AssetHandle, Assets, ConsistencyReport
from .actuators import ActuatorDiscovery, ActuatorField
from .source_selection import AssetSelection
from .overrides import (MaterialOverride, LinkOverride, GeomOverride, JointOverride, ActuatorOverride,
                        AssetOverrides, apply_overrides)
from typing import TYPE_CHECKING as _TYPE_CHECKING

from .._lazy import resolve as _resolve

if _TYPE_CHECKING:
    from .export import SceneTarget, export_scene

from .validate import validate_ir

from .repair import repair_inertia

from .runtime_overrides import OverridePath, OVERRIDE_PATHS

from .deformables import RestGeometry, rest_geometry, initial_deformable_state
from .mesh_options import MeshImport
from .manifest import AssetManifest, read_manifest

_exports = {name: f".export:{name}" for name in ("SceneTarget", "export_scene")}
__all__ = (*[name for name in globals() if not name.startswith("_")], *_exports)


def __getattr__(name):
    return _resolve(globals(), _exports, name)


def __dir__():
    return sorted(set(globals()) | _exports.keys())
