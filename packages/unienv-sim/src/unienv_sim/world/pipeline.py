"""Resolve camera outputs, batch render calls, and sync split renderers only when needed."""

from __future__ import annotations

import logging
import warnings
from dataclasses import replace
from weakref import ref

from typing import Any, Mapping, Optional, Sequence

import numpy as np

from unienv_interface.backends import get_backend_from_tensor

from ..scene.alternatives import SelectionError
from ..scene.parity import FallbackItem
from ..state.fields import BODY_POSE, ROOT_POSE
from ..state.kinematics import mounted_camera_pose
from ..viz.api import _numpy
from ._build_report import OUTPUT_RULES, output_id
from ._render_control import RuntimeRenderControl
from .renderer import Renderer, RenderOutputs
from .segmentation import SEG_OUTPUTS, SegmentationTable, gather_ids, segmentation_sources
from .sim_world import SimWorld


class _PublishedImage:
    """Anchor a public NumPy view without holding a strong reference to it.

    NumPy may collapse a chain of views. A distinct array-interface owner
    ensures all normal views of the public array keep this lease alive, not
    just the underlying cache allocation. Unowned raw addresses are not views.
    """

    def __init__(self, array):
        self._array = array

    @property
    def __array_interface__(self):
        return self._array.__array_interface__


def _variant_caps(capabilities, route):
    backend, variant = route
    caps = capabilities[backend]
    return caps.variants.get(variant, caps)


def _routes(scene, capabilities, default, num_envs, *, fused=None, split_count=None, fused_device=None):
    """Validate the wiring using specs alone; no simulator import is needed."""
    routes = {}

    def refuse(rule, camera, output, consumer, message):
        item = OUTPUT_RULES.decide(rule, output_id(camera.name, output), subject=f"{camera.name}/{output}",
                                   detail=message, consumer=consumer, role="render")
        raise SelectionError(message, items=(item,))

    for camera in scene.cameras:
        routes[camera.name] = selected = {}
        for output, selector in camera.outputs.items():
            if output == "rgb_debug" and (selector == "overlay" or (
                selector is None and (default not in capabilities or not capabilities[default].debug_draw_separate_pass
                                      or output not in capabilities[default].outputs)
            )):
                selected[output] = None
                continue
            selector = selector or default
            if selector is None:
                refuse("output.instance.unsupported", camera, output, None,
                       f"Camera {camera.name!r} output {output!r} has no default renderer")
            # A full backend name takes precedence over a renderer inside a backend.
            backend, sep, variant = (selector, "", "") if selector in capabilities else selector.partition(".")
            if backend not in capabilities:
                refuse("output.instance.unsupported", camera, output, selector,
                       f"Camera {camera.name!r}: unknown renderer {selector!r}")
            caps = capabilities[backend]
            if not caps.renderers:
                refuse("output.instance.unsupported", camera, output, backend,
                       f"Backend {backend!r} declares no renderer variants")
            variant = variant if sep else caps.renderers[0]
            if variant not in caps.renderers:
                refuse("output.instance.unsupported", camera, output, selector,
                       f"Backend {backend!r} does not provide renderer {variant!r} for {camera.name!r}")
            caps = caps.variants.get(variant, caps)
            if backend == fused and fused_device is not None and fused_device not in caps.output_devices:
                refuse("output.device.unsupported", camera, output, f"{backend}.{variant}",
                       f"Renderer {backend}.{variant} cannot return fused output arrays on {fused_device!r} "
                       f"for {camera.name!r}; offers {caps.output_devices}")
            if output in SEG_OUTPUTS and scene.splats and not caps.rigid_segmentation_with_splats:
                consumer = f"{backend}.{variant}"
                refuse("output.splats.unsupported", camera, output, consumer,
                       f"Renderer {consumer}: camera {camera.name!r} requests segmentation "
                       "in a scene with Gaussian splats; this variant cannot label splats. "
                       "Select a separate rigid-only segmentation renderer or remove the output.")
            if output in SEG_OUTPUTS and segmentation_sources((output,), caps.seg_levels) is None:
                consumer = f"{backend}.{variant}"
                refuse("output.segmentation.unsupported", camera, output, consumer,
                       f"Renderer {consumer} does not support {output!r} for {camera.name!r}; "
                       f"seg_levels={sorted(caps.seg_levels)} (seg_class needs link or finer)")
            if output not in caps.outputs or (output == "rgb_debug" and not caps.debug_draw_separate_pass):
                refuse("output.unsupported", camera, output, f"{backend}.{variant}",
                       f"Renderer {backend}.{variant} does not support {output!r} for {camera.name!r}")
            count = num_envs if backend == fused or split_count is None else split_count
            if count > 1 and not caps.batched:
                refuse("output.batch.unsupported", camera, output, f"{backend}.{variant}",
                       f"Renderer {backend}.{variant} does not support batched camera environments")
            for entity in scene.deformables:
                if entity.representation == "particles" and not caps.particle_surfaces:
                    refuse("output.deformables.unsupported", camera, output, f"{backend}.{variant}",
                           f"Renderer {backend}.{variant}: particle surfaces needed by {entity.name!r} are unsupported")
                if entity.representation != "particles" and not caps.deformable_surfaces:
                    refuse("output.deformables.unsupported", camera, output, f"{backend}.{variant}",
                           f"Renderer {backend}.{variant}: deformable surfaces needed by {entity.name!r} are unsupported")
            selected[output] = backend, variant
        if scene.splats:
            rgb_route = selected.get("rgb")
            rgb_has_splats = rgb_route is not None and _variant_caps(capabilities, rgb_route).draws_splats("rgb")
            for output, route in selected.items():
                if route is None or _variant_caps(capabilities, route).draws_splats(output):
                    continue
                # An explicit geometry route can exclude splats even if that
                # variant could render RGB splats (e.g. Blender). Do not silently
                # use undefined geometry passes from the selected splat RGB route.
                backend, variant = route
                if rgb_has_splats and output in ({"depth", "normals"} | SEG_OUTPUTS):
                    if route != rgb_route:
                        continue
                    refuse("output.splats.unsupported", camera, output, f"{backend}.{variant}",
                           f"Renderer {backend}.{variant}: {output!r} is not available with Gaussian splats; "
                           "this output needs a separate rigid-only route")
                refuse("output.splats.unsupported", camera, output, f"{backend}.{variant}",
                       f"Renderer {backend}.{variant}: splats needed by {scene.splats[0].name!r}")
        if "rgb_debug" in selected and selected["rgb_debug"] is None:
            if not {"rgb", "depth"} <= selected.keys():
                refuse("output.overlay.unsupported", camera, "rgb_debug", "overlay",
                       f"Camera {camera.name!r}: rgb_debug overlay requires both rgb and depth outputs")
            if scene.splats and not _variant_caps(capabilities, selected["depth"]).draws_splats("depth"):
                refuse("output.splats.unsupported", camera, "rgb_debug", "overlay",
                       f"Camera {camera.name!r}: rgb_debug overlay needs depth that sees the splats")
            k = camera.intrinsics
            if (not np.isfinite([k.fx, k.fy, k.cx, k.cy, camera.near, camera.far]).all()
                    or min(k.fx, k.fy) <= 0 or not 0 < camera.near < camera.far):
                refuse("output.overlay.unsupported", camera, "rgb_debug", "overlay",
                       f"Camera {camera.name!r}: invalid intrinsics or clipping planes for overlay")
    return routes



def _output_spec(camera, output, xp):
    w, h = camera.resolution
    if output in {"rgb", "rgb_debug"}:
        return (h, w, 3), xp.uint8
    if output == "normals":
        return (h, w, 3), xp.float32
    if output == "depth":
        return (h, w), xp.float32
    if output in SEG_OUTPUTS:
        return (h, w), xp.int32
    raise ValueError(f"No array schema for camera output {output!r}")


_UNRENDERED = {"rgb": 0, "rgb_debug": 0, "depth": np.nan, "normals": np.nan, **dict.fromkeys(SEG_OUTPUTS, -1)}


def _owns_render_buffer(value):
    """Do not retain a view that pins other planes of a wire reply."""
    if not isinstance(value, np.ndarray) or not value.flags.c_contiguous:
        return False
    if value.flags.owndata:
        return True
    base = value.base
    # Stream framing allocates one owning uint8 array per attachment; WS
    # framing instead returns slices of one shared byte buffer.
    return isinstance(base, np.ndarray) and base.flags.owndata and base.nbytes == value.nbytes


class RenderPipeline(RuntimeRenderControl):
    def __init__(self, world: SimWorld, renderers: Mapping[str, Renderer], *, render_mask: Any = None,
                 default: Optional[str] = None, capabilities=None, assets=None, lighting=None, asset_variants=None,
                 routed_renderers=None, extra_render_assets=None, backdrops=None):
        """Renderers keyed by backend. Fused physics uses the world itself, without a sync."""
        self.world = world
        self.renderers = dict(renderers)
        self.render_mask = render_mask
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
        self._cache = {}
        self._published = {}
        self.check()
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
                    world.scene.lighting, caps.variants.get(variant, caps).lighting,
                    consumer=f"{name}.{variant}", override_keys=(f"{name}.{variant}", f"{name}:render", name, "*"),
                    num_envs=world.batch_size)
        self._lighting = lighting
        self._lighting_logged = False
        for name, renderer in self.renderers.items():
            instances = dict.fromkeys((renderer, *(r for (backend, _), r in self._routed_renderers.items() if backend == name)))
            for instance in instances:
                instance._lighting_plans = {variant: plan for variant, plan in self._lighting.get(name, {}).items()
                                            if self._renderer_for((name, variant)) is instance}
                instance.segmentation = self._segmentation
                instance._render_routes = {
                    cam: frozenset((self._native_output(cam, output), route[1])
                                   for output, route in outputs.items()
                                   if route is not None and route[0] == name and self._renderer_for(route) is instance)
                    for cam, outputs in self._routes.items()}
        self._configure_runtime_control()

    def _renderer_for(self, route):
        return self._routed_renderers.get(route, self.renderers[route[0]])

    def _split_renderers(self):
        for name, renderer in self.renderers.items():
            if renderer is not self.world:
                yield renderer, self._assets[name]
        yield from self._extra_render_assets.items()

    def render_fallback_report(self):
        """Applied output and renderer fallbacks, keyed by routed variant."""
        report = {}
        for item in self.world._parity.records():
            if item["role"] == "render" and item["category"] != "native":
                report.setdefault(item["consumer"], []).append(item)
        return report

    def lighting_report(self):
        """Capability-only selections for the renderer variants used by this world."""
        return {plan.selection.consumer: plan.selection
                for variants in self._lighting.values() for plan in variants.values()}

    def asset_report(self):
        """Renderer variant → entity → ranked source selection."""
        reports = {}
        for backend, variants in self._lighting.items():
            for variant in variants:
                instance = self._renderer_for((backend, variant))
                visual = self._asset_variants.get(backend, {}).get(variant)
                if visual is None:
                    visual = self.world.visual_assets if instance is self.world else self._assets.get(backend, ({}, {}))[1]
                reports[f"{backend}.{variant}"] = {entity: report for entity, handle in visual.items()
                                                   if (report := getattr(handle, "provenance", None)) is not None}
        return reports

    def backdrop_report(self):
        """Resolved backdrop and refused higher-priority choices by renderer variant."""
        return {f"{backend}.{variant}": plan.to_metadata()
                for backend, variants in self._backdrops.items() for variant, plan in variants.items()}

    def material_report(self):
        """Renderer variant → entity → geometry → material choice and fallback metadata."""
        return {f"{backend}.{variant}": {entity: handle.material_report for entity, handle in assets.items()
                                         if getattr(handle, "material_report", None)}
                for backend, variants in self._asset_variants.items() for variant, assets in variants.items()}

    def _warn_lighting(self):
        if not self._lighting_logged:
            logger = logging.getLogger(__name__)
            for selection in self.lighting_report().values():
                if any(item.counted for item in selection.fallbacks):
                    logger.warning("Lighting fallbacks: %s", selection.describe())
            self._lighting_logged = True

    def check(self) -> None:
        """Check output support and shared scene/camera requirements for mixed renderers."""
        fused = next((name for name, renderer in self.renderers.items() if renderer is self.world), None)
        device = getattr(self.world, "device", None)
        # Backends may resolve a default device in their constructor even when
        # make_world(device=...) was not specified. Validate the resolved one.
        output_device = getattr(device, "platform", str(device).partition(":")[0]) if device is not None else None
        self._routes = _routes(self.world.scene, self.capabilities, self.default, self.world.batch_size,
                               fused=fused, split_count=len(self.world._ids(self.render_mask)), fused_device=output_device)
        self._seg_sources = self._plan_segmentation()

    def _depth_normals(self, camera, output):
        return output == "normals" and _variant_caps(self.capabilities, self._routes[camera][output]).depth_normals

    def _native_output(self, camera, output):
        if self._depth_normals(camera, output):
            return "depth"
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
                levels = caps.variants.get(variant, caps).seg_levels
                sources.update(segmentation_sources(keys, levels))
        return plans

    def _record_asset_decisions(self):
        ledger = self.world._parity
        for consumer, rows in self.asset_report().items():
            for entity, report in rows.items():
                for item in report.selection.fallbacks:
                    ledger.add(replace(item, consumer=consumer, role="render"), scope=f"entity/{entity}")
        for consumer, rows in self.material_report().items():
            for entity, geoms in rows.items():
                for report in geoms.values():
                    for metadata in report["fallback_items"]:
                        item = FallbackItem(**metadata)
                        ledger.add(replace(item, consumer=consumer, role="render"), scope=f"entity/{entity}")

    def _record_output_decisions(self):
        ledger = self.world._parity
        ledger.discard_domain("lighting")
        grouped = {}
        for backend, variants in self._lighting.items():
            for variant in variants:
                instance = self._renderer_for((backend, variant))
                grouped.setdefault(instance, []).append(variant)
        for instance, variants in grouped.items():
            sample = self.world.sampled_scene(self.render_mask if instance is not self.world else None)
            if len(sample.env_ids):
                from .renderer import Renderer

                trace = getattr(instance, "_parity_render_decisions", None)
                entries = (trace(sample, variants) if trace else Renderer._parity_render_decisions(instance, sample, variants))
                for metadata in entries:
                    item = FallbackItem(**{key: value for key, value in metadata.items() if key != "outputs"})
                    ledger.add(item, outputs=metadata.get("outputs", ()))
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
                if self._depth_normals(camera, output):
                    item = OUTPUT_RULES.decide("output.normals.depth", subject, subject=camera, **args)
                    ledger.add(item, outputs=(subject,))
                if output in SEG_OUTPUTS and (source := self._seg_sources[camera][output]) != output:
                    ledger.add(OUTPUT_RULES.decide("output.segmentation.derive", subject, detail=f"{source} → {output}",
                                                   **args), outputs=(subject,))
                if (route is not None and self.world.scene.splats
                        and not _variant_caps(self.capabilities, route).draws_splats(output)):
                    for splat in self.world.scene.splats:
                        item = OUTPUT_RULES.decide("output.splats.rigid_only", f"splat/{splat.name}",
                                                   subject=splat.name, **args)
                        ledger.add(item, outputs=(subject,))

    def output_metadata(self, camera: str, output: str, mask=None, *, include_runtime=True):
        """Describe the output, including which global rows its route renders."""
        route = self._routes[camera][output]
        routes = (route,) if route is not None else tuple(self._routes[camera][key] for key in ("rgb", "depth"))
        rows = self._metadata_rows(routes, mask)
        if route is None:
            overlay_mask = np.zeros(self.world.batch_size, dtype=bool)
            overlay_mask[rows] = True
            rgb = self.output_metadata(camera, "rgb", mask=overlay_mask, include_runtime=include_runtime)
            data = {k: v for k, v in rgb.items() if k in {"lighting", "lighting_dispositions", "backdrop"} or k.startswith("render_")}
            data["renderer"] = "overlay"
        else:
            backend, variant = route
            instance = self._renderer_for(route)
            api, device = getattr(instance, "graphics_paths", {}).get(variant, (None, None))
            data = {"render_api": api, "render_device": device, "render_gpu": None}
            if metadata := getattr(instance, "output_metadata", None):
                custom = dict(metadata(camera, output, variant))
                for key in ("fallbacks", "fallback_items"):
                    if key in custom:
                        warnings.warn(f"Renderer {backend}.{variant} returned reserved {key!r} in output_metadata; "
                                      "publish typed items through _parity_render_decisions instead",
                                      stacklevel=2)
                        custom.pop(key)
                data.update(custom)
            data["renderer"] = f"{backend}.{variant}"
            if self._depth_normals(camera, output):
                data.update(frame="camera", normals_kind="depth_geometric", invalid="nan", facing="camera")
            if plan := self._backdrops.get(backend, {}).get(variant):
                data["backdrop"] = plan.to_metadata()
                if data["backdrop"]["kind"] == "splat":
                    data.setdefault("includes_splats", _variant_caps(self.capabilities, route).draws_splats(output))
            if output in {"rgb", "rgb_debug"}:
                plan = self._lighting[backend][variant]
                data.setdefault("lighting", plan.selection.to_metadata())
                if not include_runtime:
                    data.pop("lighting_dispositions", None)
                elif "lighting_dispositions" not in data:
                    dispositions = self._lighting_dispositions(plan, rows)
                    if dispositions is not None:
                        data["lighting_dispositions"] = dispositions
        asset_route = route if route is not None else self._routes[camera]["rgb"]
        assets = self.asset_report().get(".".join(asset_route))
        if assets:
            data["asset_sources"] = {entity: report.to_metadata() for entity, report in assets.items()}
        materials = self.material_report().get(".".join(asset_route))
        if materials:
            data["materials"] = materials
        data["render_env_ids"] = rows.tolist()
        if route is None and "includes_splats" in rgb:
            data["includes_splats"] = rgb["includes_splats"]
        if self.world.scene.splats and route is not None:
            data.setdefault("includes_splats", _variant_caps(self.capabilities, route).draws_splats(output))
        if self._backdrops and route is not None:
            data.setdefault("includes_splats", False)
        if output in SEG_OUTPUTS:
            data["segmentation_level"] = output[4:]
            if (source := self._seg_sources[camera][output]) != output:
                data["derived_from"] = source[4:]
            data["labels"] = self.segmentation_labels(camera, output[4:])
        consumers = tuple(".".join(key) for key in routes)
        data["fallbacks"] = self.world._parity.output_fallbacks(output_id(camera, output), consumers=consumers,
                                                                appearance=output in {"rgb", "rgb_debug"})
        if route is None:
            for dependency in ("rgb", "depth"):
                records = self.world._parity.output_fallbacks(output_id(camera, dependency))
                data["fallbacks"].extend(item for item in records if item not in data["fallbacks"])
        return data

    def _metadata_rows(self, routes, mask):
        rows = self.world._ids(mask)
        if any(self.renderers[backend] is not self.world for backend, _ in routes):
            rows = np.intersect1d(rows, self.world._ids(self.render_mask), assume_unique=True)
        return rows

    def _lighting_dispositions(self, plan, rows):
        # Routing metadata is available independently of a sampled rig. The
        # compiled flag alone does not guarantee the caller has a lighting sample
        # (e.g. a render-only client with external snapshots).
        if not self.world._compiled:
            return None
        key = str(plan.selection.index)
        values = self.world._scene_values.get("_lighting", {}).get("options", {}).get(key)
        if values is None:
            return None
        if not len(rows):
            return []
        from ..scene.sample import SceneSample

        def pack(tree):
            return {k: pack(v) if isinstance(v, Mapping) else v[rows] for k, v in tree.items()}

        return plan.dispositions(SceneSample("build", rows, {"_lighting": {"options": {key: pack(values)}}}))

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

    def _build(self, sample):
        self._runtime_dirty.clear()
        self._cache.clear()
        self._published.clear()
        self._pending.clear()
        for renderer, (physics, visual) in self._split_renderers():
            renderer.build(self.world.scene, sample, physics, visual, frozenset({"render"}))
            self.world._native_report.update(getattr(renderer, "_native_report", {}))

    def _update_scene(self, sample, mask):
        for renderer, (physics, visual) in self._split_renderers():
            if "_lighting" in sample.values and any(p.resamples for p in renderer._lighting_plans.values()):
                # Masked reload retains the other rows' draws. Rebuild this split
                # renderer from the retained batch (new HDR textures and a changed
                # set of lights can require new native resources), not the physics.
                renderer.build(self.world.scene, self.world.sampled_scene(), physics, visual, frozenset({"render"}))
                self.world._native_report.update(getattr(renderer, "_native_report", {}))
                self._runtime_dirty.pop(renderer, None)  # the retained batch already includes pending edits
            else:
                renderer.update_scene(sample, mask=mask)

    def restart_renderer(self, backend: str, variant: str | None = None) -> None:
        """Explicitly replace an owned split renderer; sync current state on the next render."""
        renderer = self.renderers[backend] if variant is None else self._renderer_for((backend, variant))
        for candidate, (physics, visual) in self._split_renderers():
            if candidate is renderer and hasattr(renderer, "restart_from_sample"):
                renderer.restart_from_sample(self.world.scene, self.world.sampled_scene(), physics, visual)
                self.world._native_report.update(getattr(renderer, "_native_report", {}))
                self._runtime_dirty.pop(renderer, None)
                self._cache.clear()
                self._published.clear()
                return
        raise ValueError(f"{backend!r}: restart_renderer requires an owned split renderer host")

    def _close(self):
        for renderer, _ in self._split_renderers():
            renderer.close()

    def _camera_poses(self, camera, ids):
        world = self.world
        pose = world._scene_values[camera.name]["pose"][ids]
        if camera.mount is None:
            return pose
        mask = np.zeros(world.batch_size, dtype=bool)
        mask[ids] = True
        state = world.state(mask=world.backend.asarray(mask, device=world.device))
        packed = {camera.mount[0]: {k: _numpy(v) for k, v in state[camera.mount[0]].items()}}
        bodies = _numpy(world.body_poses(camera.mount[0], state))
        return mounted_camera_pose(camera.mount, pose, packed, asset_ir=world.asset_ir,
                                   body_poses=lambda *_: bodies, slots=world._slots_by_name,
                                   split_slots=world.split_slots)

    def _render(self, outputs, mask):
        world = self.world
        ids = world._ids(mask)
        split_ids = np.intersect1d(ids, world._ids(self.render_mask), assume_unique=True)
        split_mask = None
        if len(split_ids) != world.batch_size:
            split_np = np.zeros(world.batch_size, dtype=bool)
            split_np[split_ids] = True
            split_mask = split_np  # renderer may live on another device/backend
        groups = {}
        result = {camera: {} for camera in outputs}
        selected = {}
        overlays = []
        debug = any("rgb_debug" in keys for keys in outputs.values())
        primitives = world.viz.primitives() if debug else ()
        for camera, keys in outputs.items():
            routes = self._routes[camera]
            if "rgb_debug" in keys and routes["rgb_debug"] is None:
                overlays.append(camera)
                keys = dict.fromkeys((*keys, "rgb", "depth"))
            for output in keys:
                if routes[output] is not None:
                    route = routes[output]
                    backend, variant = route
                    key = backend, self._renderer_for(route)
                    groups.setdefault(key, {}).setdefault(camera, {})[output] = variant
        snapshots = {}
        for (backend, renderer), requests in groups.items():
            separate = renderer is not world
            # Additional instances of a fused backend use the same env rows as
            # that backend. Only an explicitly split backend honors render_mask.
            split = self.renderers[backend] is not world
            call_mask = split_mask if split else mask
            rows = split_ids if split else ids
            if not len(rows):
                for camera, keys in requests.items():
                    for output in keys:
                        shape, dtype = _output_spec(self._cameras[camera], output, world.backend)
                        result[camera][output] = world.backend.zeros((0, *shape), dtype=dtype, device=world.device)
                        selected[camera, output] = rows
                continue
            native_debug = any("rgb_debug" in keys for keys in requests.values())
            sync_render = getattr(renderer, '_sync_render', None) if separate and not native_debug else None
            render_synced = getattr(renderer, '_render_synced', None) if separate and not native_debug else None
            dirty = bool(self._runtime_dirty.get(renderer))
            transaction = render_synced if dirty and render_synced is not None else None
            if transaction is None:
                self._flush_runtime(renderer)
            if separate:
                if split not in snapshots:
                    state = world.state(mask=call_mask)
                    snapshot = {entity: dict(fields) for entity, fields in state.items() if entity != "_native"}
                    for entity, fields in snapshot.items():
                        if entity not in world.split_slots and ROOT_POSE in fields and BODY_POSE not in fields:
                            fields[BODY_POSE] = world.body_poses(entity, state)
                    snapshots[split] = snapshot
                if transaction is None and sync_render is None:
                    renderer.sync(snapshots[split], mask=call_mask)
            if native_debug:
                # An empty snapshot also clears the native debug pass.
                renderer.draw_debug(primitives, mask=call_mask)
            # A class route can need the same internal geometric output name as
            # another variant. Keep the usual single backend call unless the
            # mapping cannot carry both variants' requests for the same key.
            batches = [{}]
            for camera, keys in requests.items():
                for out, variant in keys.items():
                    source = self._native_output(camera, out)
                    for batch in batches:
                        native = batch.setdefault(camera, {})
                        if native.get(source, variant) == variant:
                            native[source] = variant
                            break
                    else:
                        batches.append({camera: {source: variant}})
            frames = {}
            for i, batch in enumerate(batches):
                if i == 0 and transaction is not None:
                    lighting, cameras = self._runtime_updates(renderer)
                    rendered = transaction(snapshots[split], batch, mask=call_mask, lighting=lighting, cameras=cameras)
                    self._runtime_dirty.pop(renderer, None)
                elif i == 0 and sync_render is not None:
                    rendered = sync_render(snapshots[split], batch, mask=call_mask)
                else:
                    rendered = renderer.render(batch, mask=call_mask)
                for camera, images in rendered.items():
                    frames.update({(camera, source, batch[camera][source]): frame for source, frame in images.items()})
            for camera, keys in requests.items():
                for output in keys:
                    source = self._native_output(camera, output)
                    frame = frames[camera, source, keys[output]]
                    shape, _ = _output_spec(self._cameras[camera], output, world.backend)
                    if self._depth_normals(camera, output):
                        from .image_passes import normals_from_depth

                        frame = normals_from_depth(frame, self._cameras[camera])
                    if frame.shape != (len(rows), *shape):
                        raise ValueError(f"{backend}.{keys[output]} returned shape {frame.shape} for "
                                         f"{camera}.{output}; expected {(len(rows), *shape)}")
                    if source != output and output in SEG_OUTPUTS:
                        frame = self._derive_segmentation(source, output, frame)
                    result[camera][output] = frame
                    selected[camera, output] = rows
        if overlays:
            from ..viz.overlay import composite

            for name in overlays:
                frames = result[name]
                rgb_ids, depth_ids = selected[name, "rgb"], selected[name, "depth"]
                rows, rgb_rows, depth_rows = np.intersect1d(rgb_ids, depth_ids, assume_unique=True, return_indices=True)
                rgb = frames["rgb"] if len(rows) == len(rgb_ids) else frames["rgb"][rgb_rows]
                depth = frames["depth"] if len(rows) == len(depth_ids) else frames["depth"][depth_rows]
                poses = self._camera_poses(self._cameras[name], rows) if primitives and len(rows) else ()
                frames["rgb_debug"] = composite(self._cameras[name], poses, rgb, depth, primitives, rows)
                selected[name, "rgb_debug"] = rows
                for key in {"rgb", "depth"}.difference(outputs[name]):
                    del frames[key]
                    del selected[name, key]
        return result, selected

    def render(self, cameras: Sequence[str], mask: Any = None) -> RenderOutputs:
        """Render specified cameras in one call per backend; split outputs honor render_mask."""
        return self._render({camera: self._routes[camera] for camera in cameras}, mask)[0]

    def schedule(self, camera, outputs, mask=None):
        """Queue a camera node's due outputs for the next observation read."""
        ids = self.world._ids(mask)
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
                    npmask = np.zeros(self.world.batch_size, dtype=bool)
                    npmask[sorted(union)] = True
                    mask = xp.asarray(npmask, device=device)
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
                    _, dtype = _output_spec(self._cameras[cam], key, xp)
                    value = xp.asarray(value, dtype=dtype, device=device)
                    previous = cache = self._cache.get(item)
                    if len(rows) == self.world.batch_size:
                        route = self._routes[cam][key]
                        independent = route is not None and getattr(self._renderer_for(route), '_independent_render_outputs', False)
                        # Published NumPy images may later be reused in place.
                        adopt = independent and _owns_render_buffer(value) and value.flags.writeable
                        cache = value if adopt else xp.asarray(value, copy=True)
                    elif type(value) is np.ndarray:
                        if cache is None:
                            cache = np.full((self.world.batch_size, *value.shape[1:]), _UNRENDERED[key], dtype=value.dtype)
                        if len(rows):
                            lease = self._published.get(item)
                            if lease is not None and lease() is not None:
                                cache = cache.copy()
                            cache[rows] = value
                    else:
                        if cache is None:
                            fill = xp.asarray(_UNRENDERED[key], dtype=value.dtype, device=device)
                            shape = (self.world.batch_size, *value.shape[1:])
                            cache = xp.zeros(shape, dtype=value.dtype, device=device) + fill
                        elif len(rows):
                            cache = xp.asarray(cache, copy=True)
                        if len(rows):
                            dest = xp.asarray(rows, dtype=xp.default_index_dtype, device=device)
                            cache = xp.at(cache)[dest].set(value)
                    if cache is not previous:
                        self._published.pop(item, None)
                    self._cache[item] = cache
            self._pending = {}
        return {key: self._publish_image((camera, key)) for key in outputs}

    def _publish_image(self, item):
        value = self._cache[item]
        if type(value) is not np.ndarray:
            return value
        lease = self._published.get(item)
        owner = lease() if lease is not None else None
        if owner is None:
            owner = _PublishedImage(value)
            self._published[item] = ref(owner)
        return np.asarray(owner)
