"""Resolve a visual-only backdrop for each routed renderer variant."""
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np

from ..assets.convert import AssetError
from ..scene.alternatives import choose
from ..scene.dist import Dist, Fixed
from ..scene.parity import ParityRule, ParityRules
from ..scene.spec import CompositeBackdrop, HDRIBackdrop, MeshBackdrop, Pose, SplatBackdrop
from .lighting import uses_coupled_dome_background
from .segmentation import BACKDROP, SEG_OUTPUTS

BACKDROP_RULES = ParityRules("backdrop", (
    *(ParityRule(f"backdrop.{kind}", f"backdrop.{kind}", "exact", "place visual-only backdrop")
      for kind in ("none", "mesh", "splat", "hdri")),
    *(ParityRule(f"backdrop.{feature}.unsupported", f"backdrop.{feature}", "refused", "reject backdrop route")
      for feature in ("mesh", "hdri", "splat", "splat_segmentation", "splat_outputs", "pose", "kind", "resource")),
))


@dataclass(frozen=True)
class BackdropPlan:
    selection: object
    alternatives: object
    value: object
    handle: object = None

    @property
    def mesh(self):
        items = self.value.items if isinstance(self.value, CompositeBackdrop) else (self.value,)
        return next((i for i in items if isinstance(i, MeshBackdrop)), None)

    def to_metadata(self):
        metadata = self.selection.to_metadata()
        metadata.update(category="exact", kind=_kind(self.value),
                        fallback_items=[asdict(item) for item in self.selection.fallbacks],
                        considered=[{"option": opt.name if opt.name is not None else opt.priority,
                                     "priority": opt.priority,
                                     "category": "refused" if any(i.category == "refused" for i in issues) else "exact",
                                     "fallback_items": [asdict(item) for item in issues]}
                                    for index, issues in self.selection.considered
                                    for opt in (self.alternatives.options[index],)])
        if isinstance(self.value, CompositeBackdrop):
            metadata["items"] = [_kind(i) for i in self.value.items]
        return metadata


def _kind(value):
    if value is None:
        return "none"
    return {CompositeBackdrop: "composite", MeshBackdrop: "mesh", SplatBackdrop: "splat", HDRIBackdrop: "hdri"}[type(value)]


def _fixed(value):
    return value.value if isinstance(value, Fixed) else value


def _fixed_pose(value):
    value = _fixed(value)
    if isinstance(value, Pose):
        pos, quat = np.asarray(value.position), np.asarray(value.quat)
    else:
        flat = np.asarray(value, dtype=float)
        if flat.shape != (7,):
            raise ValueError("pose needs a Pose or seven coordinates")
        pos, quat = flat[:3], flat[3:]
    norm = np.linalg.norm(quat)
    if pos.shape != (3,) or quat.shape != (4,) or not np.isfinite(pos).all() or not np.isfinite(norm) or norm == 0:
        raise ValueError("pose needs finite xyz and a nonzero quaternion")
    return Pose(tuple(map(float, pos)), tuple(map(float, quat / norm)))


def resolve_backdrop(alternatives, caps, light_plan, *, backend, variant, keys, outputs, asset_for, visual_quality="lossless"):
    """Resolve lazily; unsupported alternatives never open their asset files."""
    consumer = f"{backend}.{variant}"
    results = {}

    def refuse(feature, why):
        return (BACKDROP_RULES.decide(f"backdrop.{feature}.unsupported", BACKDROP, detail=str(why),
                                      consumer=consumer, role="render"),)

    def evaluate(value):
        try:
            if isinstance(value, CompositeBackdrop):
                issues = tuple(issue for item in value.items for issue in evaluate(item))
                if not any(i.category == "refused" for i in issues):
                    items = tuple(results[id(item)][0] for item in value.items)
                    handle = next((results[id(i)][1] for i in value.items if isinstance(i, MeshBackdrop)), None)
                    results[id(value)] = CompositeBackdrop(items), handle
                return issues
            if value is None:
                results[id(value)] = None, None
            elif isinstance(value, MeshBackdrop):
                if not caps.backdrop_mesh:
                    return refuse("mesh", "static render-only mesh backdrops are not supported")
                if isinstance(_fixed(value.pose), Dist):
                    return refuse("pose", "per-environment mesh backdrop poses are not supported")
                pose = _fixed_pose(value.pose)
                handle = asset_for(value).handle(backend, "render", variant=variant,
                                                 **({"visual_quality": visual_quality} if visual_quality != "lossless" else {}))
                handle.prepare()
                if not any(link.visuals for link in handle.ir.links):
                    return refuse("mesh", "asset does not have renderable mesh geometry")
                results[id(value)] = replace(value, pose=pose), handle
            elif isinstance(value, SplatBackdrop):
                if caps.splat_outputs == frozenset() or Path(value.splat.file).suffix.lower() not in caps.backdrop_splats:
                    return refuse("splat", "renderer does not accept this kind of Gaussian splat file")
                if outputs & SEG_OUTPUTS and not caps.splat_segmentation:
                    return refuse("splat_segmentation", "segmentation with Gaussian splats is not supported")
                if caps.splat_outputs is not None and (missing := outputs - caps.splat_outputs):
                    return refuse("splat_outputs", f"Gaussian splats cannot draw {sorted(missing)} on this route")
                if isinstance(_fixed(value.splat.pose), Dist):
                    return refuse("pose", "per-environment splat backdrop poses are not supported")
                splat = replace(value.splat, name=BACKDROP, file=str(Path(value.splat.file).expanduser().resolve(strict=True)),
                                pose=_fixed_pose(value.splat.pose))
                results[id(value)] = SplatBackdrop(splat), None
            elif isinstance(value, HDRIBackdrop):
                if "texture" not in caps.lighting.background:
                    return refuse("hdri", "textured backgrounds are not supported")
                if uses_coupled_dome_background(light_plan.selection.value, caps.lighting):
                    return refuse("hdri", "the renderer couples the visible sky to dome illumination")
                bg = value.background
                if any(isinstance(_fixed(getattr(bg, field)), Dist) for field in ("texture", "rotation", "intensity")):
                    return refuse("hdri", "animated or per-environment backdrop parameters are not supported")
                bg = replace(bg, texture=str(Path(_fixed(bg.texture)).expanduser().resolve(strict=True)),
                             rotation=_fixed(bg.rotation), intensity=_fixed(bg.intensity))
                results[id(value)] = HDRIBackdrop(bg), None
            else:
                return refuse("kind", f"unknown option kind {type(value).__name__!r}")
        except (AssetError, OSError, TypeError, ValueError) as exc:
            return refuse("resource", exc)
        return (BACKDROP_RULES.decide(f"backdrop.{_kind(value)}", BACKDROP, consumer=consumer, role="render"),)

    selection = choose(alternatives, evaluate, consumer=consumer, override_keys=keys)
    return BackdropPlan(selection, alternatives, *results[id(selection.value)])


def instance_backdrop(plan):
    if plan is None or plan.value is None:
        return {}
    value = plan.value
    if isinstance(value, CompositeBackdrop):
        return {k: v for item in value.items for k, v in instance_backdrop(replace(plan, value=item)).items()}
    if isinstance(value, MeshBackdrop):
        return {"mesh_pose": value.pose}
    if isinstance(value, SplatBackdrop):
        return {"splat": value.splat}
    return {"background": value.background}
