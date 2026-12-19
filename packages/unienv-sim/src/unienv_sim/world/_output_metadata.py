"""Describe camera outputs and per-row renderer provenance."""
import warnings
from collections.abc import Mapping

import numpy as np

from .build_report import output_id
from .segmentation import SEG_OUTPUTS


class OutputMetadata:
    def output_metadata(self, camera: str, output: str, mask=None, *, include_runtime=True):
        """Describe the output, including which global rows its route renders."""
        route = self._routes[camera][output]
        routes = (route,) if route is not None else tuple(self._routes[camera][key] for key in ("rgb", "depth"))
        rows = self._metadata_rows(routes, mask)
        if route is None:
            overlay_mask = np.zeros(self.world.batch_size, dtype=bool)
            overlay_mask[rows] = True
            rgb = self.output_metadata(camera, "rgb", mask=overlay_mask, include_runtime=include_runtime)
            data = {k: v for k, v in rgb.items() if k in {"lighting", "lighting_dispositions", "backdrop", "visual_layer"} or k.startswith("render_")}
            data["renderer"] = "overlay"
        else:
            backend, variant = route
            instance = self.renderer_for_route(route)
            source = self._native_output(camera, output) if output in ("position", "range") else output
            api, device = getattr(instance, "graphics_paths", {}).get(variant, (None, None))
            data = {"render_api": api, "render_device": device, "render_gpu": None}
            cube = self._cubemaps.get((camera, route))
            metadata = getattr(instance, "output_metadata", None)
            if metadata and (cube is None or cube.faces):
                from ._cubemap import face_name

                name = camera if cube is None else face_name(camera, cube.faces[0])
                custom = dict(metadata(name, source, variant))
                for key in ("fallbacks", "fallback_items"):
                    if key in custom:
                        warnings.warn(f"Renderer {backend}.{variant} returned reserved {key!r} in output_metadata; "
                                      "publish typed items through render_adapter_decisions instead",
                                      stacklevel=2)
                        custom.pop(key)
                data.update(custom)
            data["renderer"] = f"{backend}.{variant}"
            data.update(self.lens_limits.get(camera, {}).get(data["renderer"], {}))
            if output == "position":
                unprojection = "range" if cube is not None else source
                data.update(frame="world", units="m", invalid="nan", computed=f"{unprojection}_unprojection")
            if output == "range":
                data.update(units="m", distance="euclidean")
            if self._depth_normals(camera, output):
                data.update(frame="camera", normals_kind="depth_geometric", invalid="nan", facing="camera")
            if plan := self._backdrops.get(backend, {}).get(variant):
                data["backdrop"] = plan.to_metadata()
                if plan.mesh is not None and plan.mesh.visual_layer is not None:
                    data["visual_layer"] = dict(plan.mesh.visual_layer)
                if "splat" in data["backdrop"].get("items", (data["backdrop"]["kind"],)):
                    data.setdefault("includes_splats", self.capabilities[backend].for_variant(variant).draws_splats(source))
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
            data.setdefault("includes_splats", self.capabilities[backend].for_variant(variant).draws_splats(source))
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
        rows = self.world.env_ids(mask)
        if any(self._uses_render_mask(route) for route in routes):
            rows = np.intersect1d(rows, self.world.env_ids(self.render_mask), assume_unique=True)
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
