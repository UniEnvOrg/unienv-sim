"""unienv-sim: one scene, state, action and visualization contract across simulators, on UniEnv.

See docs/design/index.md in the repository for the design.
"""

from typing import TYPE_CHECKING as _TYPE_CHECKING

from ._lazy import install as _install

__version__ = "0.0.1"

if _TYPE_CHECKING:
    from .assets import (
        Asset,
        AssetError,
        AssetHandle,
        AssetIR,
        Assets,
        AssetSelection,
        Diagnostic,
        MeshImport,
        RestGeometry,
        rest_geometry,
    )
    from .errors import IKUnavailableError, NativeStateMismatch, UnienvSimError, UnsupportedError
    from .nodes.native import HostNode, NativeNode, NodeVariants
    from .remote import HostConfig
    from .scene import *  # noqa: F401,F403
    from .world import (
        ContactPairs,
        ContactPairsReading,
        EntityIndex,
        Graphics,
        IndexMaps,
        LightingCapabilities,
        PhysicsCapabilities,
        RenderCapabilities,
        Renderer,
        RenderPipeline,
        SimWorld,
        make_env,
        make_world,
    )

_exports = {
    name: f"{module}:{name}"
    for module, names in {
        ".scene": """Dist Fixed Uniform Normal Choice Value ResampleOn PlanarPose Pose AssetSource RobotSpec ObjectSpec
            ObjectSlot DeformableRepresentation ParticleKind Rod ClothGrid VolumeGrid ParticleBlock
            DeformableSource DeformableMaterial Attachment DeformableSpec CameraOutput SegmentationLevel
            Intrinsics Distortion ContactPairsSpec CameraOptics CameraSpec Light DistantLight PointLight SpotLight RectLight DiskLight AnyLight Gradient
            Background DomeLight Lighting SplatSpec Backdrop SplatBackdrop MeshBackdrop CompositeBackdrop HDRIBackdrop PhysicsSpec
            RenderSpec SceneSpec SceneSample SceneSampler Alternative Alternatives FallbackItem Selection
            SelectionError as_alternatives choose check_override_keys register_intrinsics_preset NativeElement
            NativeBuildContext AfterCompile SceneContributions SceneOpenError""",
        ".errors": "IKUnavailableError NativeStateMismatch UnienvSimError UnsupportedError",
        ".scene.parity": "ParityCategory ParityRefusal ParityRule ParityRules",
        ".world": """SimWorld Renderer RenderPipeline PhysicsCapabilities RenderCapabilities Graphics
            LightingCapabilities ContactPairs ContactPairsReading EntityIndex IndexMaps make_world make_env""",
        ".assets": "Asset AssetHandle Assets AssetIR AssetSelection AssetError Diagnostic MeshImport RestGeometry rest_geometry",
        ".remote": "HostConfig",
        ".nodes.native": "HostNode NativeNode NodeVariants",
    }.items()
    for name in names.split()
}
# Public submodule access also works after a bare import, without loading them.
_exports.update({name: f".{name}" for name in "scene state assets viz plugins remote world recording nodes".split()})
_exports.update({name: f".scene.{name}" for name in "dist alternatives native spec sample intrinsics contributions".split()})
__all__ = tuple(_exports)

_install(globals(), _exports)
