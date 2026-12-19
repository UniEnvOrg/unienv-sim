"""Resolve camera outputs, batch render calls, and sync split renderers only when needed."""

from __future__ import annotations

import warnings
from dataclasses import replace
from typing import Any, Mapping, Optional, Sequence

import numpy as np
from unienv_interface.backends import get_backend_from_tensor

from ..scene.parity import FallbackItem
from ..scene.sample import mask_ids
from ..scene.spec import CameraSpec
from ..state.arrays import to_numpy
from ..state.fields import BODY_POSE, ROOT_POSE
from ..state.kinematics import mounted_camera_pose
from .build_report import OUTPUT_RULES, output_id
from ._image_cache import _DenseImageCache, _UNRENDERED
from ._image_cache import _owns_render_buffer as _owns_render_buffer
from ._output_metadata import OutputMetadata
from .plans import _configure_render, _lighting_decisions, _renderer_lighting, _renderer_native_report, hidden_camera_assets
from ._render_control import RuntimeRenderControl
from ._routes import geometry_source, needs_cubemap, plan_routes
from ._cubemap import Cubemap, face_name
from .camera_outputs import camera_output_space
from .graphics import device_kind
from .renderer import Renderer, RenderOutputs
from .segmentation import (
    SEG_OUTPUTS,
    SegmentationTable,
    gather_ids,
    segmentation_sources,
)
from .sim_world import SimWorld


class RenderPipeline(RuntimeRenderControl, OutputMetadata):
    def __init__(self, world: SimWorld, renderers: Mapping[str, Renderer], *, render_mask: Any = None,
                 default: Optional[str] = None, capabilities=None, assets=None, lighting=None, asset_variants=None,
                 routed_renderers=None, extra_render_assets=None, backdrops=None):
        """Renderers keyed by backend. Fused physics uses the world itself, without a sync."""
        self.world = world
        self.renderers = dict(renderers)
        # Route row selection lives on the host. Transfer a configured device
        # mask once at build, not during every render.
        self.render_mask = None if render_mask is None else to_numpy(render_mask).copy()
        if self.render_mask is not None:
            mask_ids(self.render_mask, world.batch_size)
        self.default = default if default is not None else next(iter(renderers), None)
        self.capabilities = (capabilities if capabilities is not None else
                             {name: getattr(r, "render_capabilities", r.capabilities) for name, r in renderers.items()})
        self._assets = assets or {}
        self._asset_variants = asset_variants or {}
        self._routed_renderers = routed_renderers or {}
        self._extra_render_assets = extra_render_assets or {}
        self._backdrops = backdrops or {}
        self._cameras = {camera.name: camera for camera in world.scene.cameras}
        self._pending = {}
        self._images = _DenseImageCache()
        self.check()
        self._limited_cameras = {}
        self._cubemaps = {}
        self.lens_limits = {}
        self._configure_lenses()
        self._segmentation = (SegmentationTable(world.scene, world.physics_assets,
                                                (assets for variants in self._asset_variants.values()
                                                 for assets in variants.values()),
                                                backdrops=tuple(plan.handle for variants in self._backdrops.values()
                                                                for plan in variants.values() if plan.handle is not None))
                              if any(self._seg_sources.values()) else None)
        self._seg_lookups = {}
        if lighting is None:
            from .lighting import resolve

            lighting = {}
            variants = {r for outputs in self._routes.values() for r in outputs.values() if r is not None}
            for name, variant in sorted(variants):
                caps = self.capabilities[name]
                lighting.setdefault(name, {})[variant] = resolve(
                    world.scene.lighting, caps.for_variant(variant).lighting,
                    consumer=f"{name}.{variant}", override_keys=(f"{name}.{variant}", f"{name}:render", name, "*"),
                    num_envs=world.batch_size)
        self._lighting = lighting
        if hidden := hidden_camera_assets(world.scene):
            for name in self.renderers:
                for variant in sorted(self.routed_variants(name) - {"ovrtx"}):
                    warnings.warn(f"{name}.{variant}: render_visibility='hidden_from_camera' requires OVRTX; "
                                  f"leaving {sorted(hidden)} visible", stacklevel=2)
        for name, renderer in self.renderers.items():
            instances = dict.fromkeys((renderer, *(r for (backend, _), r in self._routed_renderers.items() if backend == name)))
            for instance in instances:
                plans = {variant: plan for variant, plan in self._lighting.get(name, {}).items()
                         if self.renderer_for_route((name, variant)) is instance}
                routes = {
                    cam: frozenset((self._native_output(cam, output), route[1])
                                   for output, route in outputs.items()
                                   if route is not None and route[0] == name and self.renderer_for_route(route) is instance)
                    for cam, outputs in self._routes.items()}
                faces = {cam: cube.faces for (cam, route), cube in self._cubemaps.items()
                         if self.renderer_for_route(route) is instance}
                _configure_render(instance, lighting=plans, segmentation=self._segmentation, routes=routes,
                                  camera_faces=faces)
        routes = {route for outputs in self._routes.values() for route in outputs.values() if route is not None}
        self._render_only = frozenset(self.renderer_for_route(route) for route in routes
                                      if self.capabilities[route[0]].for_variant(route[1]).render_only)
        # Ranked-source copies of a fused route keep its full-batch semantics.
        self._masked_renderers = self._render_only | frozenset(self.renderer_for_route(route) for route in routes
                                                               if self.renderers[route[0]] is not world)
        self._configure_runtime_control()

    def routed_variants(self, backend_name: str) -> frozenset[str]:
        """Return this backend's variants actually selected by camera routes."""
        return frozenset(route[1] for outputs in self._routes.values() for route in outputs.values()
                         if route is not None and route[0] == backend_name)

    def renderer_for_route(self, route: tuple[str, str]) -> Renderer:
        """Return the renderer instance for a (backend name, variant) route."""
        return self._routed_renderers.get(route, self.renderers[route[0]])

    def _uses_render_mask(self, route):
        return self.renderer_for_route(route) in self._masked_renderers

    def _split_renderers(self):
        for name, renderer in self.renderers.items():
            if renderer is not self.world:
                yield renderer, self._assets[name]
        yield from self._extra_render_assets.items()

    def render_fallback_report(self):
        """Applied output and renderer fallbacks, keyed by routed variant."""
        return self.world._parity.fallbacks_by_consumer("render")

    def lighting_report(self):
        """Capability-only selections for the renderer variants used by this world."""
        return {plan.selection.consumer: plan.selection
                for variants in self._lighting.values() for plan in variants.values()}

    def _routed_visual_assets(self):
        for backend, variants in self._lighting.items():
            for variant in variants:
                instance = self.renderer_for_route((backend, variant))
                visual = self._asset_variants.get(backend, {}).get(variant)
                if visual is None:
                    visual = self.world.visual_assets if instance is self.world else self._assets.get(backend, ({}, {}))[1]
                yield f"{backend}.{variant}", visual

    def asset_report(self):
        """Renderer variant → entity → ranked source selection."""
        return {consumer: {entity: report for entity, handle in visual.items()
                           if (report := getattr(handle, "provenance", None)) is not None}
                for consumer, visual in self._routed_visual_assets()}

    def backdrop_report(self):
        """Resolved backdrop and refused higher-priority choices by renderer variant."""
        return {f"{backend}.{variant}": plan.to_metadata()
                for backend, variants in self._backdrops.items() for variant, plan in variants.items()}

    def material_report(self):
        """Renderer variant → entity → geometry → material choice and fallback metadata."""
        return {f"{backend}.{variant}": {entity: report for entity, handle in assets.items()
                                         if (report := getattr(handle, "material_report", None))}
                for backend, variants in self._asset_variants.items() for variant, assets in variants.items()}

    def check(self) -> None:
        """Check output support and shared scene/camera requirements for mixed renderers."""
        fused = next((name for name, renderer in self.renderers.items() if renderer is self.world), None)
        device = getattr(self.world, "device", None)
        # Backends may resolve a default device in their constructor even when
        # make_world(device=...) was not specified. Validate the resolved one.
        output_device = device_kind(device) if device is not None else None
        self._routes = plan_routes(self.world.scene, self.capabilities, self.default, self.world.batch_size,
                               fused=fused, split_count=len(self.world.env_ids(self.render_mask)), fused_device=output_device)
        self._seg_sources = self._plan_segmentation()

    def _configure_lenses(self):
        from ..cameras.lens import _calibration
        from ..plugins.registry import load_symbol

        tables = {}
        for name, routes in self._routes.items():
            spec = self._cameras[name]
            if spec.distortion.model != "equidistant":
                continue
            for backend, variant in sorted(set(routes.values())):
                caps = self.capabilities[backend].for_variant(variant)
                consumer = f"{backend}.{variant}"
                limits = self.lens_limits.setdefault(name, {})
                if needs_cubemap(spec, caps):
                    key = _calibration(spec.resolution, spec.intrinsics, spec.distortion), spec.oversample
                    if key not in tables:
                        tables[key] = Cubemap(spec)
                    cube = self._cubemaps[name, (backend, variant)] = tables[key]
                    limits[consumer] = {
                        "lens_route": "cubemap", "backend_lens_path": "cubemap", "cubemap_faces": len(cube.faces),
                        "cubemap_face_size": cube.edge, "clipped_pixels": 0, "clipped_fraction": 0.}
                    continue
                limits[consumer] = {"lens_route": "native"}
                if caps.lens_profile is None:
                    continue
                effective, metadata = load_symbol(caps.lens_profile)(spec, variant)
                self._limited_cameras[name, (backend, variant)] = effective
                limits[consumer].update(metadata)
                if warning := metadata.get("backend_lens_warning"):
                    warnings.warn(f"{consumer}: camera {name!r}, {warning}", stacklevel=3)
                if metadata["clipped_pixels"]:
                    warnings.warn(f"{consumer}: camera {name!r}, {metadata['backend_lens_rule']} removes "
                                  f"{metadata['clipped_pixels']} authored-valid pixels "
                                  f"({metadata['clipped_fraction']:.3%})", stacklevel=3)

    def output_camera(self, camera, output):
        """Camera calibration with this route's lens domain applied."""
        return self._limited_cameras.get((camera, self._routes[camera][output]), self._cameras[camera])

    def _depth_normals(self, camera, output):
        if output != "normals":
            return False
        backend, variant = self._routes[camera][output]
        return self.capabilities[backend].for_variant(variant).depth_normals

    def _native_output(self, camera, output):
        if output in ("position", "range", "normals"):
            backend, variant = self._routes[camera][output]
            caps = self.capabilities[backend].for_variant(variant)
            return geometry_source(self._cameras[camera], output, caps)
        return self._seg_sources[camera].get(output, output)

    def _plan_segmentation(self):
        # One geometric output per camera AND producing renderer. Different explicitly
        # selected routes must still run on their own devices and honor their own masks.
        plans = {}
        for camera, outputs in self._routes.items():
            groups = {}
            for out in outputs.keys() & SEG_OUTPUTS:
                groups.setdefault(outputs[out], []).append(out)
            plans[camera] = sources = {}
            for (backend, variant), keys in groups.items():
                caps = self.capabilities[backend]
                levels = caps.for_variant(variant).seg_levels
                sources.update(segmentation_sources(keys, levels))
        return plans

    def _record_asset_decisions(self):
        ledger = self.world._parity
        for consumer, assets in self._routed_visual_assets():
            for entity, handle in assets.items():
                if (report := getattr(handle, "provenance", None)) is not None:
                    ledger.add_asset(entity, (report,), consumer=consumer)
        for backend, variants in self._asset_variants.items():
            for variant, assets in variants.items():
                consumer = f"{backend}.{variant}"
                for entity, handle in assets.items():
                    for item in handle.material_decisions():
                        ledger.add(replace(item, consumer=consumer, role="render"), scope=f"entity/{entity}")

    def _record_output_decisions(self):
        ledger = self.world._parity
        ledger.discard_domain("lighting")
        grouped = {}
        for backend, variants in self._lighting.items():
            for variant in variants:
                instance = self.renderer_for_route((backend, variant))
                grouped.setdefault(instance, []).append(variant)
        for instance, variants in grouped.items():
            sample = self.world.sampled_scene(self.render_mask if instance is not self.world else None)
            if len(sample.env_ids):

                trace = getattr(instance, "render_adapter_decisions", None)
                entries = (trace(sample, variants) if trace else _lighting_decisions(instance, sample, variants))
                for metadata in entries:
                    payload = dict(metadata)
                    outputs = set(payload.pop("outputs", ()))
                    native_outputs = set(payload.pop("native_outputs", ()))
                    item = FallbackItem(**payload)
                    if native_outputs:
                        # A logical output inherits decisions from its actual
                        # native source, on the same renderer variant.
                        outputs.update(output_id(camera, output)
                                       for camera, routes in self._routes.items()
                                       for output, route in routes.items()
                                       if route is not None and ".".join(route) == item.consumer
                                       and output_id(camera, self._native_output(camera, output)) in native_outputs)
                        if not outputs:
                            continue
                    ledger.add(item, outputs=outputs)
        for variants in self._backdrops.values():
            for plan in variants.values():
                for item in plan.selection.fallbacks:
                    ledger.add(item)
        for camera, outputs in self._routes.items():
            for output, route in outputs.items():
                subject = output_id(camera, output)
                consumer = "overlay" if route is None else ".".join(route)
                args = dict(consumer=consumer, role="render")
                if route is None:
                    ledger.add(OUTPUT_RULES.decide("output.debug.overlay", subject, **args), outputs=(subject,))
                if (camera, route) in self._cubemaps:
                    item = OUTPUT_RULES.decide("output.camera.cubemap", subject, subject=camera, **args)
                    ledger.add(item, outputs=(subject,))
                if self._depth_normals(camera, output):
                    item = OUTPUT_RULES.decide("output.normals.depth", subject, subject=camera, **args)
                    ledger.add(item, outputs=(subject,))
                if output in SEG_OUTPUTS and (source := self._seg_sources[camera][output]) != output:
                    ledger.add(OUTPUT_RULES.decide("output.segmentation.derive", subject, detail=f"{source} → {output}",
                                                   **args), outputs=(subject,))
                if (route is not None and self.world.scene.splats
                        and not self.capabilities[route[0]].for_variant(route[1]).draws_splats(
                            self._native_output(camera, output) if output in ("position", "range") else output)):
                    for splat in self.world.scene.splats:
                        item = OUTPUT_RULES.decide("output.splats.rigid_only", f"splat/{splat.name}",
                                                   subject=splat.name, **args)
                        ledger.add(item, outputs=(subject,))

    def segmentation_labels(self, camera: str, level: str) -> Mapping[int, str]:
        """Return a copy of the core ID-to-label table for a requested level after build."""
        if camera not in self._routes:
            raise KeyError(f"Unknown camera {camera!r}")
        if f"seg_{level}" not in self._seg_sources[camera]:
            raise ValueError(f"Camera {camera!r} does not request segmentation level {level!r}")
        if not self.world._compiled:
            raise RuntimeError("Segmentation labels are available after the world is built")
        return dict(self._segmentation.labels[level])

    def _derive_segmentation(self, source, output, image):
        xp = get_backend_from_tensor(image)
        device = None if isinstance(image, np.ndarray) else image.device
        levels = source[4:], output[4:]
        key = xp, device, levels
        table = self._seg_lookups.get(key)
        if table is None:
            table = self._seg_lookups[key] = xp.asarray(self._segmentation.lookups[levels], device=device)
        return gather_ids(table, image)

    def _ordered_split_builds(self):
        # Nyx teardown invalidates sibling Genesis EGL contexts in the same
        # process. Rebuild the dedicated render copy before those siblings.
        return sorted(self._split_renderers(), key=lambda item: item[0] not in self._render_only)

    def _build(self, sample):
        self._runtime_dirty.clear()
        self._images.clear()
        self._pending.clear()
        for renderer, (physics, visual) in self._ordered_split_builds():
            renderer.build(self.world.scene, sample, physics, visual, frozenset({"render"}))
            self.world.native_inputs.report.update(_renderer_native_report(renderer))

    def _update_scene(self, sample, mask):
        builds = self._ordered_split_builds()
        rebuild = {renderer for renderer, _ in builds if "_lighting" in sample.values
                   and any(p.resamples for p in _renderer_lighting(renderer).values())}
        # Recreate split siblings even when their own lighting is static. The
        # physics scene is not in this list and is never rebuilt here.
        backends = {renderer.backend_name for renderer in rebuild & self._render_only}
        if backends:
            rebuild.update(renderer for renderer, _ in builds if renderer.backend_name in backends)
        retained = self.world.sampled_scene() if rebuild else None
        for renderer, (physics, visual) in builds:
            if renderer in rebuild:
                # Masked reload retains the other rows' draws. Rebuild from
                # the full retained sample, not just the reloaded rows.
                renderer.build(self.world.scene, retained, physics, visual, frozenset({"render"}))
                self.world.native_inputs.report.update(_renderer_native_report(renderer))
                self._runtime_dirty[renderer] = set(self.world._stain_masks)
            else:
                renderer.update_scene(sample, mask=mask)

    def restart_renderer(self, backend: str, variant: str | None = None) -> None:
        """Explicitly replace an owned split renderer; sync current state on the next render."""
        renderer = self.renderers[backend] if variant is None else self.renderer_for_route((backend, variant))
        for candidate, (physics, visual) in self._split_renderers():
            if candidate is renderer and hasattr(renderer, "restart_from_sample"):
                renderer.restart_from_sample(self.world.scene, self.world.sampled_scene(), physics, visual)
                self.world.native_inputs.report.update(_renderer_native_report(renderer))
                self._runtime_dirty[renderer] = set(self.world._stain_masks)
                self._images.clear()
                return
        raise ValueError(f"{backend!r}: restart_renderer requires an owned split renderer host")

    def _close(self):
        for renderer, _ in self._split_renderers():
            renderer.close()

    def camera_world_poses(self, camera: CameraSpec, ids: np.ndarray) -> np.ndarray:
        """Return sampled, mount-resolved xyz/wxyz camera poses for global row IDs."""
        world = self.world
        pose = world._scene_values[camera.name]["pose"][ids]
        if camera.mount is None:
            return pose
        mask = np.zeros(world.batch_size, dtype=bool)
        mask[ids] = True
        state = world.state(mask=mask)
        packed = {camera.mount[0]: {k: to_numpy(v) for k, v in state[camera.mount[0]].items()}}
        bodies = to_numpy(world.body_poses(camera.mount[0], state))
        return mounted_camera_pose(camera.mount, pose, packed, asset_ir=world.asset_ir,
                                   body_poses=lambda *_: bodies, slots=world.slot_specs,
                                   split_slots=world.split_slots)

    def _render(self, outputs, mask):
        world = self.world
        ids = world.env_ids(mask)

        def host_mask(rows):
            if len(rows) == world.batch_size:
                return None
            selected = np.zeros(world.batch_size, dtype=bool)
            selected[rows] = True
            return selected

        fused_mask = mask if mask is None or isinstance(mask, np.ndarray) else host_mask(ids)
        if self.render_mask is None:
            split_ids, split_mask = ids, fused_mask
        else:
            split_ids = ids[self.render_mask[ids]]
            split_mask = fused_mask if len(split_ids) == len(ids) else host_mask(split_ids)
        result = {camera: {} for camera in outputs}
        selected = {}
        debug = any("rgb_debug" in keys for keys in outputs.values())
        primitives = world.viz.primitives() if debug else ()
        groups, overlays = self._group_requests(outputs)
        snapshots = {}
        for (backend, renderer), requests in groups.items():
            split = renderer in self._masked_renderers
            self._run_group(backend, renderer, requests, split, split_mask if split else fused_mask,
                            split_ids if split else ids, snapshots, primitives, result, selected)
        if overlays:
            self._composite_overlays(overlays, outputs, primitives, result, selected)
        return result, selected

    def _group_requests(self, outputs):
        groups = {}
        overlays = []
        for camera, keys in outputs.items():
            routes = self._routes[camera]
            if "rgb_debug" in keys and routes["rgb_debug"] is None:
                overlays.append(camera)
                keys = dict.fromkeys((*keys, "rgb", "depth"))
            for output in keys:
                if routes[output] is not None:
                    route = routes[output]
                    backend, variant = route
                    key = backend, self.renderer_for_route(route)
                    groups.setdefault(key, {}).setdefault(camera, {})[output] = variant
        return groups, overlays

    def _active_requests(self, backend, requests, rows, result, selected):
        """Skip empty draws, including lenses for which no face is reachable."""
        world = self.world
        active = {}
        for camera, keys in requests.items():
            for output, variant in keys.items():
                cube = self._cubemaps.get((camera, (backend, variant)))
                if len(rows) and (cube is None or cube.faces):
                    active.setdefault(camera, {})[output] = variant
                else:
                    shape, dtype = camera_output_space(self._cameras[camera], output, world.backend)
                    result[camera][output] = world.backend.full((len(rows), *shape), _UNRENDERED[output],
                                                               dtype=dtype, device=world.device)
                    selected[camera, output] = rows
        return active

    def _native_batches(self, backend, requests):
        # A class route can need the same internal geometric output name as
        # another variant. Keep the usual single backend call unless the
        # mapping cannot carry both variants' requests for the same key.
        batches = [{}]
        for camera, keys in requests.items():
            for out, variant in keys.items():
                source = self._native_output(camera, out)
                sources = (source,)
                if (camera, (backend, variant)) in self._cubemaps and (source in SEG_OUTPUTS or source == "normals"):
                    sources = (source, "depth")  # one radial clip mask for all geometry
                for batch in batches:
                    native = batch.setdefault(camera, {})
                    if all(native.get(s, variant) == variant for s in sources):
                        native.update(dict.fromkeys(sources, variant))
                        break
                else:
                    batches.append({camera: dict.fromkeys(sources, variant)})
        return batches

    def _expand_faces(self, backend, logical):
        """Keep native passes in the same batched draw as the internal faces."""
        if not self._cubemaps:
            return logical, {}
        batch, remaps = {}, {}
        for camera, outputs in logical.items():
            for source, variant in outputs.items():
                cube = self._cubemaps.get((camera, (backend, variant)))
                if cube is None:
                    batch.setdefault(camera, {})[source] = variant
                else:
                    remaps[camera, variant] = cube
                    for face in cube.faces:
                        batch.setdefault(face_name(camera, face), {})[source] = variant
        return batch, remaps

    def _run_group(self, backend, renderer, requests, split, call_mask, rows, snapshots, primitives, result, selected):
        world = self.world
        separate = renderer is not world
        if self._cubemaps or not len(rows):
            requests = self._active_requests(backend, requests, rows, result, selected)
            if not requests:
                return
        native_debug = any("rgb_debug" in keys for keys in requests.values())
        sync_and_draw = separate and not native_debug
        if not sync_and_draw:
            self._flush_runtime(renderer)
        if separate:
            if split not in snapshots:
                state = world.state(mask=call_mask)
                snapshot = {entity: dict(fields) for entity, fields in state.items() if entity != "_native"}
                for entity, fields in snapshot.items():
                    if entity not in world.split_slots and ROOT_POSE in fields and BODY_POSE not in fields:
                        fields[BODY_POSE] = world.body_poses(entity, state)
                snapshots[split] = snapshot
            if native_debug:
                renderer.sync(snapshots[split], mask=call_mask)
        if native_debug:
            # An empty snapshot also clears the native debug pass.
            renderer.draw_debug(primitives, mask=call_mask)
        frames = {}
        for i, logical in enumerate(self._native_batches(backend, requests)):
            batch, remaps = self._expand_faces(backend, logical)
            if i == 0 and sync_and_draw:
                lighting, cameras = self._runtime_updates(renderer)
                # Local renderers can implement the original sync/render
                # protocol without inheriting the template method.
                render_synced = getattr(renderer, "render_synced", None)
                if render_synced is None:
                    rendered = Renderer.render_synced(renderer, snapshots[split], batch, mask=call_mask,
                                                      lighting=lighting, cameras=cameras)
                else:
                    rendered = render_synced(snapshots[split], batch, mask=call_mask,
                                             lighting=lighting, cameras=cameras)
                self._runtime_dirty.pop(renderer, None)
            else:
                rendered = renderer.render(batch, mask=call_mask)
            for camera, images in rendered.items():
                if camera in logical:
                    frames.update({(camera, source, batch[camera][source]): frame for source, frame in images.items()})
            for (camera, variant), cube in remaps.items():
                sources = [s for s, v in logical[camera].items() if v == variant]
                images = [{s: rendered[face_name(camera, face)][s] for s in sources} for face in cube.faces]
                for source, frame in cube.remap(self._cameras[camera], images).items():
                    frames[camera, source, variant] = frame
        for camera, keys in requests.items():
            for output, variant in keys.items():
                source = self._native_output(camera, output)
                if source == "depth" and output != "depth" and (camera, (backend, variant)) in self._cubemaps:
                    source = "range"  # logical fisheye geometry consumes remapped range
                frame = frames[camera, source, variant]
                spec = self.output_camera(camera, output)
                shape, _ = camera_output_space(spec, output, world.backend)
                if output == "range" and source == "depth":
                    from .image_passes import range_from_depth

                    frame = range_from_depth(frame, spec)
                elif self._depth_normals(camera, output):
                    from .image_passes import normals_from_depth

                    frame = normals_from_depth(frame, spec)
                elif output == "position":
                    from .image_passes import position_from_depth

                    frame = position_from_depth(frame, spec, self.camera_world_poses(spec, rows))
                if frame.shape != (len(rows), *shape):
                    raise ValueError(f"{backend}.{variant} returned shape {frame.shape} for "
                                     f"{camera}.{output}; expected {(len(rows), *shape)}")
                if source != output and output in SEG_OUTPUTS:
                    frame = self._derive_segmentation(source, output, frame)
                if not spec.distortion.is_default:
                    from .image_passes import mask_lens

                    frame = mask_lens(frame, spec, output)
                result[camera][output] = frame
                selected[camera, output] = rows

    def _composite_overlays(self, overlays, outputs, primitives, result, selected):
        from ..viz.overlay import composite

        for name in overlays:
            frames = result[name]
            rgb_ids, depth_ids = selected[name, "rgb"], selected[name, "depth"]
            rows, rgb_rows, depth_rows = np.intersect1d(rgb_ids, depth_ids, assume_unique=True, return_indices=True)
            rgb = frames["rgb"] if len(rows) == len(rgb_ids) else frames["rgb"][rgb_rows]
            depth = frames["depth"] if len(rows) == len(depth_ids) else frames["depth"][depth_rows]
            poses = self.camera_world_poses(self._cameras[name], rows) if primitives and len(rows) else ()
            frames["rgb_debug"] = composite(self._cameras[name], poses, rgb, depth, primitives, rows)
            if not self._cameras[name].distortion.is_default:
                from .image_passes import mask_lens

                frames["rgb_debug"] = mask_lens(frames["rgb_debug"], self._cameras[name], "rgb_debug")
            selected[name, "rgb_debug"] = rows
            for key in {"rgb", "depth"}.difference(outputs[name]):
                del frames[key]
                del selected[name, key]

    def render_with_rows(self, outputs, mask=None):
        """Draw explicit camera outputs and return images plus their global row indices."""
        return self._render(outputs, mask)

    def visual_asset_sets(self):
        """Iterate built visual asset handles by the routed consumer."""
        consumers = tuple(f"{backend}.{variant}" for backend, variants in self._asset_variants.items() for variant in variants)
        yield from ((f"{backend}.{variant}", assets) for backend, variants in self._asset_variants.items()
                    for variant, assets in variants.items())
        for backend, (_, visual) in self._assets.items():
            if not any(key.startswith(f"{backend}.") for key in consumers):
                yield backend, visual

    def asset_manifests(self, describe):
        """Build a per-consumer visual manifest using a caller's handle serializer."""
        return {consumer: {entity: describe(handle) for entity, handle in assets.items()}
                for consumer, assets in self.visual_asset_sets()}

    def render(self, cameras: Sequence[str], mask: Any = None) -> RenderOutputs:
        """Render specified cameras in one call per backend; split outputs honor render_mask."""
        return self._render({camera: self._routes[camera] for camera in cameras}, mask)[0]

    def schedule(self, camera, outputs, mask=None):
        """Queue a camera node's due outputs for the next observation read."""
        ids = self.world.env_ids(mask)
        for output in outputs:
            self._pending.setdefault((camera, output), set()).update(ids)

    def observation(self, camera, outputs):
        """Flush all due cameras together, then return dense observations for WorldEnv."""
        if self._pending:
            xp, device = self.world.backend, self.world.device
            cameras = {}
            for (cam, key), wanted in self._pending.items():
                keys, union = cameras.setdefault(cam, ([], set()))
                keys.append(key)
                union.update(wanted)
            groups = {}
            for cam, (keys, union) in cameras.items():
                # One draw can produce all of a camera's passes. Union its
                # requested rows, but don't draw unrelated cameras on them.
                groups.setdefault(frozenset(union), {})[cam] = keys
            for union, requests in groups.items():
                mask = None
                if len(union) != self.world.batch_size:
                    # _render resolves global row IDs on the host.
                    mask = np.zeros(self.world.batch_size, dtype=bool)
                    mask[sorted(union)] = True
                frames, selected = self._render(requests, mask)
                for item in ((cam, key) for cam, keys in requests.items() for key in keys):
                    cam, key = item
                    wanted = self._pending[item]
                    value = frames[cam][key]
                    rows = selected[item]
                    if len(wanted) != len(union):
                        take = np.array([i for i, row in enumerate(rows) if row in wanted], dtype=np.int64)
                        rows = rows[take]
                        source = get_backend_from_tensor(value)
                        source_device = None if isinstance(value, np.ndarray) else value.device
                        value = value[source.asarray(take, dtype=source.default_index_dtype, device=source_device)]
                    if not xp.is_backendarray(value):
                        # xbarray performs device-aware conversion (DLPack when possible).
                        value = xp.from_other_backend(get_backend_from_tensor(value), value)
                    _, dtype = camera_output_space(self._cameras[cam], key, xp)
                    value = xp.asarray(value, dtype=dtype, device=device)
                    route = self._routes[cam][key] if len(rows) == self.world.batch_size else None
                    independent = route is not None and getattr(self.renderer_for_route(route), 'independent_render_outputs', False)
                    self._images.store(item, rows, value, batch_size=self.world.batch_size,
                                       xp=xp, device=device, independent=independent)
            self._pending = {}
        return {key: self._images.publish((camera, key)) for key in outputs}
