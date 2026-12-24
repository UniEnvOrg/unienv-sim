"""Routing, calibration and portable camera outputs for both Genesis roles."""

from __future__ import annotations

import math

import genesis as gs
import numpy as np
import torch
from genesis.utils.geom import quat_to_R
from unienv_sim.scene.intrinsics import is_valid_pinhole_camera
from unienv_sim.scene.sample import SceneSample
from unienv_sim.world.camera_outputs import camera_output_space
from unienv_sim.world.renderer import RenderOutputs, RenderRequests
from unienv_sim.world.segmentation import SEG_OUTPUTS

from .._graphics import deformable_shading
from .._segmentation import Segmentation
from ..spec import BACKEND
from ._adapter import CameraAdapter
from ._pinhole import _clear_depth
from .batch import Batch
from .nyx import Nyx
from .raster import Raster

# Keep the native draw order: raster, then the batch, then Nyx.
_ADAPTERS: tuple[type[CameraAdapter], ...] = (Raster, Batch, Nyx)


def _canvas_size(size, center, scale):
    # The first and last pixel centres are at 0 and size-1, not at the edges.
    return round(2 * max(center, size - 1 - center) * scale) + 1


def _nearest(size, center, scale, canvas):
    pos = (np.arange(size) - center) * scale + (canvas - 1) / 2
    return np.rint(pos).astype(np.int64)


class Cameras:
    """Own the shared camera contract and dispatch draws in native renderer order."""

    def __init__(self, world, scene, sample):
        self.world = world
        self._axes = world._array((1., -1., -1.))
        self._pixel_maps = {}
        self.normal_rays = {}
        cap = BACKEND.render.capabilities
        self.routes = {c.name: set(world.render_plan.routes.get(c.name, ())) for c in scene.cameras}
        self.cameras = {c.name: c for c in scene.cameras if self.routes[c.name]}
        self.variants = {v for route in self.routes.values() for _, v in route}
        self.deformable_shading = deformable_shading(world.render_options)
        # The Nyx plugin's dynamic mesh exporter does not take the raster
        # Surface.smooth setting. Do not silently accept an unavailable mode.
        if self.deformable_shading == "flat" and scene.deformables and self.variants - {"raster"}:
            raise ValueError("genesis: flat deformable shading is only supported by raster; "
                             f"requested with {sorted(self.variants - {'raster'})}")
        self.segmentation = Segmentation(world, self.routes)
        if any(world.device.type not in cap.for_variant(v).output_devices for v in self.variants):
            raise ValueError(f"Genesis renderer variants {sorted(self.variants)} cannot run on {world.device}")
        self._rigs = {variant: self._resolve_rig(variant, sample) for variant in self.variants}
        self._pending_rigs = {}
        self._adapters = {cls.name: cls(self, scene, sample) for cls in _ADAPTERS if cls.name in self.variants}
        self._geometry_listeners = tuple(adapter.geometry_changed for adapter in self._adapters.values()
                                         if adapter.geometry_changed is not None)
        self.pose = {name: world._array(sample.values[name]["pose"]) for name in self.cameras}
        self.metadata = {}

    def scene_kwargs(self):
        vis = Raster.scene_options(self._rigs.get("raster"), self.segmentation.native_level)
        renderer = next((native for a in self._adapters.values() if (native := a.scene_renderer()) is not None), None)
        return dict(vis_options=vis, renderer=gs.renderers.Rasterizer() if renderer is None else renderer)

    def add(self, scene):
        for adapter in self._adapters.values():
            adapter.prepare_scene(scene)
        camera_opts = self._canvas_options()
        for variant, adapter in self._adapters.items():
            canvases = {name: opts for (name, v), opts in camera_opts.items() if v == variant}
            adapter.fit_canvases(canvases)
            camera_opts.update({(name, variant): opts for name, opts in canvases.items()})
        for (name, variant), (ww, hh, focal) in camera_opts.items():
            spec = self.cameras[name]
            adapter = self._adapters[variant]
            if adapter.needs_calibration:
                self._calibrate(name, variant, ww, hh, focal)
            if ("normals", variant) in self.routes[name]:
                self.normal_rays[name, variant] = self._rays(name, variant, ww, hh, focal)
            opts = dict(res=(ww, hh), fov=math.degrees(2 * math.atan(hh / (2 * focal))), near=spec.near, far=spec.far)
            adapter.add_camera(name, scene, opts)

    def _canvas_options(self):
        camera_opts = {}
        for name, spec in self.cameras.items():
            intr = spec.intrinsics
            if isinstance(intr, str):
                raise ValueError(f"Genesis camera {name!r} requires explicit Intrinsics, not a preset")
            w, h = spec.resolution
            if not is_valid_pinhole_camera(spec):
                raise ValueError(f"Invalid intrinsics or clipping planes for Genesis camera {name!r}")
            for variant in sorted({v for _, v in self.routes[name]}):
                if not self._adapters[variant].needs_calibration:
                    camera_opts[name, variant] = w, h, intr.fy
                    continue
                # Symmetric square-pixel FOV. An integer or half-integer axis
                # needs only an exact crop. Otherwise supersample, choosing
                # the same nearest ray across RGB, depth and ID boundaries.
                exact = intr.fx == intr.fy and all(2*c == round(2*c) for c in (intr.cx, intr.cy))
                # A non-integral stride avoids a line of identical rounding
                # ties at quarter-pixel offsets (even round-to-even is biased).
                focal = intr.fy if exact else 2.03 * max(intr.fx, intr.fy)
                ww = _canvas_size(w, intr.cx, focal / intr.fx)
                hh = _canvas_size(h, intr.cy, focal / intr.fy)
                if max(ww, hh) > 8192 or ww * hh > 32 * w * h:
                    raise ValueError(f"Genesis {variant} calibrated canvas for {name!r} would be {ww}x{hh}")
                camera_opts[name, variant] = ww, hh, focal
        return camera_opts

    def _calibrate(self, name, variant, ww, hh, focal):
        spec = self.cameras[name]
        w, h = spec.resolution
        k = spec.intrinsics
        if focal == k.fy:
            if (ww, hh) != (w, h):
                x, y = int((ww - 1) / 2 - k.cx), int((hh - 1) / 2 - k.cy)
                self._pixel_maps[name, variant] = slice(y, y+h), slice(x, x+w)
            return
        x = _nearest(w, k.cx, focal / k.fx, ww)
        y = _nearest(h, k.cy, focal / k.fy, hh)
        self._pixel_maps[name, variant] = (torch.as_tensor(y, device=self.world.device),
                                          torch.as_tensor(x, device=self.world.device))

    def _rays(self, name, variant, ww, hh, focal):
        spec = self.cameras[name]
        if self.resampled(name, variant):
            iy, ix = self._pixel_maps[name, variant]
            x = (ix.to(torch.float32) - (ww - 1) / 2) / focal
            y = (iy.to(torch.float32) - (hh - 1) / 2) / focal
        else:
            w, h = spec.resolution
            k = spec.intrinsics
            x = (torch.arange(w, device=self.world.device, dtype=torch.float32) - k.cx) / k.fx
            y = (torch.arange(h, device=self.world.device, dtype=torch.float32) - k.cy) / k.fy
        rx, ry = torch.broadcast_tensors(x[None, :], y[:, None])
        return torch.stack((rx, ry, torch.ones_like(rx)), dim=-1)

    def finalize(self, scene: gs.Scene) -> None:
        """Bind native resources after ``Scene.build`` in either render role."""
        for variant, adapter in self._adapters.items():
            self.metadata[variant] = adapter.graphics_metadata(scene)
            adapter.finalize(scene)
        self.segmentation.finalize(scene.visualizer)
        for variant, adapter in self._adapters.items():
            adapter.register(self.metadata[variant])

    def release(self) -> None:
        for adapter in self._adapters.values():
            adapter.release()

    def _resolve_rig(self, variant, sample):
        plan = self.world.lighting(variant)
        return plan.batch(sample) if variant == "nyx" else plan.at(sample)

    def rig(self, variant):
        return self._rigs[variant]

    @property
    def rebuild_count(self):
        return sum(adapter.rebuild_count for adapter in self._adapters.values())

    def resampled(self, name: str, variant: str) -> bool:
        pixels = self._pixel_maps.get((name, variant))
        return pixels is not None and not isinstance(pixels[0], slice)

    def far(self, name: str) -> float:
        return self.cameras[name].far

    def geometry_changed(self):
        for invalidate in self._geometry_listeners:
            invalidate()

    def update(self, sample: SceneSample, rows: torch.Tensor) -> None:
        for name in self.cameras.keys() & sample.values.keys():
            self.pose[name][rows] = self.world._array(sample.values[name]["pose"])
            for adapter in self._adapters.values():
                adapter.invalidate_pose(name)
        if "nyx" in self._adapters:
            self._adapters["nyx"].update_optics(sample)

    def update_lighting(self, sample):
        # A renderer instance can serve multiple variants. Defer applying a
        # rig until that variant is actually requested; a raster read should
        # not pay for rebuilding idle Madrona or Nyx buffers.
        for variant, current in self._rigs.items():
            rig = self._resolve_rig(variant, sample)
            if rig == current:
                self._pending_rigs.pop(variant, None)
            else:
                self._pending_rigs[variant] = rig

    def _apply_lighting(self, variant):
        if variant in self._pending_rigs:
            rig = self._pending_rigs[variant]
            self._adapters[variant].apply_lighting(self.world.native, rig)
            self._rigs[variant] = rig
            del self._pending_rigs[variant]

    def transform(self, name: str, rows: torch.Tensor) -> torch.Tensor:
        spec = self.cameras[name]
        pose = self.pose[name] if rows is self.world._rows(None) else self.pose[name][rows]
        if spec.mount is not None:
            pose = self.world._mounted_camera(spec.mount, pose, rows)
        # The contract is OpenCV (right, down, forward); Genesis uses OpenGL.
        matrix = torch.zeros((len(rows), 4, 4), dtype=pose.dtype, device=pose.device)
        matrix[:, :3, :3] = quat_to_R(pose[:, 3:]) * self._axes
        matrix[:, :3, 3] = pose[:, :3]
        matrix[:, 3, 3] = 1
        return matrix

    def pack(self, name, key, variant, image, rows, *, host_rows=None, mixed=False):
        shape, dtype = camera_output_space(self.cameras[name], key, self.world.backend)
        packed_on_host = False
        if isinstance(image, np.ndarray):
            if image.ndim == len(shape):  # offscreen GL squeezes one rendered environment
                image = image[None]
            if host_rows is not None:
                # EGL already read back the batch. Do not upload unrelated
                # rows, including a potentially large decoded ID image.
                image = image[host_rows]
                packed_on_host = True
            image = np.ascontiguousarray(image)
        value = self.world.backend.asarray(image, device=self.world.device)
        if value.ndim == len(shape):
            value = value[None]
        if not packed_on_host and len(rows) != self.world.batch_size:
            value = value[rows]
        pixels = self._pixel_maps.get((name, variant))
        if pixels is not None:
            y, x = pixels
            value = value[:, y, x] if isinstance(y, slice) else value[:, y[:, None], x]
        if key == "depth":
            spec = self.cameras[name]
            clear = float(_clear_depth(spec.near, spec.far))
            value = value.masked_fill((value - clear).abs() <= abs(clear) * 2e-7, float("inf"))
        if key in SEG_OUTPUTS:
            value = self.segmentation.pack(variant, key[4:], value, mixed=mixed)
        return value.to(dtype)

    def render(self, requests: RenderRequests, rows: torch.Tensor) -> RenderOutputs:
        data = {name: {} for name in requests}
        pending = {variant: [] for variant in self._adapters}
        for name, keys in requests.items():
            for key, variant in keys.items():
                if (key, variant) not in self.routes[name]:
                    raise ValueError(f"Genesis camera {name!r} did not enable {variant}.{key}")
                if not len(rows):
                    shape, dtype = camera_output_space(self.cameras[name], key, self.world.backend)
                    data[name][key] = torch.empty((0, *shape), dtype=dtype, device=self.world.device)
            if len(rows):
                for variant in set(keys.values()):
                    pending[variant].append((name, {key for key, val in keys.items() if val == variant}))
        for variant, group in pending.items():
            if not group:
                continue
            self._apply_lighting(variant)
            self._adapters[variant].render(group, rows, data)
        return data
