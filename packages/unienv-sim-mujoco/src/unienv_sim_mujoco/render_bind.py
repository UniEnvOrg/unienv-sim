"""Compile the shared camera, mount, and geometry bindings."""

from collections.abc import Mapping, Sequence
from typing import Protocol

import numpy as np
from unienv_sim.scene.spec import CameraSpec, SceneSpec
from unienv_sim.world.segmentation import (
    SegmentationTable,
)

from .assembly import Visual
from .flex import Flex
from .model import Part, is_virtual_link, mj, native_id
from .segmentation import bind_geom_ids


class RenderHost(Protocol):
    """Scene/address data the renderer mixins borrow from their world."""

    scene: SceneSpec
    roles: frozenset[str]
    batch_size: int
    graphics_paths: Mapping[str, tuple[str, str]]
    segmentation: SegmentationTable
    _spec: mj.MjSpec
    _render_only: bool
    _parts: Mapping[str, Part]
    _visuals: Sequence[Visual]
    _flexes: Mapping[str, Flex]
    _static_backdrop: Visual | None
    _render_routes: Mapping[str, Sequence[tuple[str, str]]]
    _lighting_plans: Mapping
    _backdrop_geometry: Mapping

    def _entity_parts(self, entity: str) -> Sequence[Part]: ...


def validate_camera(camera: CameraSpec, backend: str) -> None:
    k = camera.intrinsics
    if isinstance(k, str) or not np.all(np.isfinite((k.fx, k.fy, k.cx, k.cy, camera.near, camera.far))) or not (
        0 < camera.near < camera.far and min(k.fx, k.fy, *camera.resolution) > 0
    ):
        raise ValueError(f"{backend}: camera {camera.name!r} needs valid explicit pinhole intrinsics and clipping planes")


def add_camera(spec: mj.MjSpec, index: int, camera: CameraSpec, backend: str) -> None:
    validate_camera(camera, backend)
    k = camera.intrinsics
    w, h = camera.resolution
    spec.worldbody.add_camera(name=f"__camera{index}", resolution=(w, h), ipd=0, sensor_size=(w, h),
                             focal_pixel=(k.fx, k.fy), principal_pixel=(w/2-k.cx-.5, h/2-k.cy-.5))


def bind_part_geoms(model, parts, visuals, segmentation, labels, *, raytrace: bool, render_only: bool):
    """Bind labels and material IDs; retain classic's full visual geom sets for poses."""
    visual_by_key = {v.part.key: v for v in visuals}
    transforms, materials = [], {}
    for part in parts:
        if not part.present:
            continue
        visual = visual_by_key.get(part.key)
        if visual is None:
            if raytrace:
                # Warp prepares the render model before binding the physics index.
                body_ids = []
                for link in part.ir.links:
                    try:
                        body_ids.append(part.body_id(model, link.name))
                    except ValueError:
                        if not is_virtual_link(link.name):
                            raise
                        body_ids.append(-1)
            else:
                body_ids = part.index.native_body_ids
        else:
            if raytrace and not render_only:
                # Unnamed geoms still carry an entity-scoped body name.
                for bid in range(model.nbody):
                    name = model.body(bid).name
                    if name.startswith(part.prefix) and not name.startswith(visual.prefix):
                        model.geom_group[model.geom_bodyid == bid] = 5
            body_ids = []
            for link in part.ir.links:
                name = visual.body_name(link.name)
                if raytrace or is_virtual_link(link.name):
                    body_ids.append(mj.mj_name2id(model, mj.mjtObj.mjOBJ_BODY, name))
                else:
                    body_ids.append(native_id(model, "body", name))
        selected = []
        for i, (bid, link) in enumerate(zip(body_ids, part.ir.links)):
            if raytrace and bid < 0:
                continue
            gids = np.flatnonzero(model.geom_bodyid == bid)
            groups = model.geom_group[gids]
            visible = gids[groups == 0 if raytrace else groups < 3]
            selected.extend(visible)
            bind_geom_ids(segmentation, labels, model, part, link.name, visible, visual)
            if visual is not None and (not raytrace or len(visible)):
                transforms.append((part, i, visible if raytrace else gids))
        materials[part.key] = visual or part, np.asarray(selected, dtype=np.intp)
        if visual is not None and not raytrace:
            visual.ids = (np.flatnonzero(np.isin(model.geom_bodyid, body_ids)), body_ids)
    return transforms, materials


def bind_mounts(cameras, entity_parts, pack_offset):
    mounts = {}
    for name, camera in cameras.items():
        if camera.mount is None:
            continue
        entity, link = camera.mount
        entries = []
        for part in entity_parts(entity):
            frame = next((fr for fr in part.ir.frames if fr.name == link), None)
            index = tuple(link.name for link in part.ir.links).index(frame.link if frame else link)
            offset = None if frame is None else pack_offset((*frame.origin.position, *frame.origin.quat))
            entries.append((part, index, offset))
        mounts[name] = entity, entries
    return mounts


def bind_backdrop_ids(renderer, model, labels):
    backdrop = renderer._static_backdrop
    if backdrop is None or not labels:
        return

    for link in backdrop.part.ir.links:
        name = backdrop.body_name(link.name)
        bid = mj.mj_name2id(model, mj.mjtObj.mjOBJ_BODY, name)
        if bid < 0 and not is_virtual_link(link.name):
            raise ValueError(f"Backdrop link {link.name!r} has no native body in {type(renderer).__name__}")
        gids = np.flatnonzero((model.geom_bodyid == bid) & (model.geom_group < 3))
        bind_geom_ids(renderer.segmentation, labels, model, backdrop.part, link.name, gids, backdrop)
