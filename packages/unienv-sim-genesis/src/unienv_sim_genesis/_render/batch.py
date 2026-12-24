"""Madrona camera batches and their native rebuild lifecycle."""

from warnings import warn

import genesis as gs
from unienv_sim.scene.spec import DistantLight, SpotLight
from unienv_sim.world._runtime_writes import RuntimeWriteWarning
from unienv_sim.world.lighting import _image_fields, _varying_fields, adapt_light, candela, diffuse_gain, direction, varying_light_fields
from unienv_sim.world.segmentation import SEG_OUTPUTS

from .._upstream import bind_batch_geometry_reset
from ._pinhole import Pinhole
from .raster import LIVE_EGL_RASTERS, LIVE_MUTABLE_BATCH, refuse_mutable_batch_with_egl

_MADRONA_RETENTION_MIB = 96  # observed with gs-madrona 0.0.10 on an RTX 3080


class Batch(Pinhole):
    name = "batch"
    needs_calibration = True

    def scene_renderer(self):
        return gs.renderers.BatchRenderer(use_rasterizer=True)

    def fit_canvases(self, canvases):
        # One native size for all cameras. Exact crops need matching parity:
        # the native axis lies on a pixel for odd sizes, between pixels for
        # even sizes. Mixed cases share an odd canvas; double the sampling
        # rate only for cameras that would otherwise miss by half a pixel.
        exact = {n: (w % 2, h % 2) for n, (w, h, f) in canvases.items()
                 if f == self.cameras.cameras[n].intrinsics.fy}
        if len(set(exact.values())) > 1:
            for name, parity in exact.items():
                if parity != (1, 1):
                    w, h, focal = canvases[name]
                    canvases[name] = 2*w - 1, 2*h - 1, 2*focal
            parity = (1, 1)
        else:
            parity = next(iter(exact.values()), None)
        ww = max(w for w, _, _ in canvases.values())
        hh = max(h for _, h, _ in canvases.values())
        if parity:
            ww += (ww - parity[0]) % 2
            hh += (hh - parity[1]) % 2
        if max(ww, hh) > 8192:
            raise ValueError(f"Genesis batch shared canvas would be {ww}x{hh}")
        for name, (_, _, focal) in canvases.items():
            canvases[name] = ww, hh, focal

    @staticmethod
    def _batch_lights(rig):
        for light in rig.lights:
            directional = isinstance(light, DistantLight)
            # Native attenuation is 1/(1+a*r²), approximating inverse square outside
            # a 1 cm source singularity.
            a = 1.e4
            gain = diffuse_gain(light.illuminance if directional else a*candela(light), rig.exposure_ev100)
            yield dict(pos=light.pose.position, dir=direction(light.pose), color=light.color, intensity=gain,
                       directional=directional, castshadow=light.cast_shadows,
                       cutoff=light.cone_angle if isinstance(light, SpotLight) else 180., attenuation=0. if directional else a)

    def prepare_scene(self, scene):
        if self._mutable_lighting():
            self._check_egl()
        for light in self._batch_lights(self.cameras.rig(self.name)):
            scene.add_light(**light)

    def add_camera(self, name, scene, options):
        self.native[name] = scene.add_camera(**options, debug=False)

    def _mutable_lighting(self):
        world = self.cameras.world
        # Inspect only the chosen source option. A frozen rig does not bind the
        # special rebuild bridge or pay for it on scene or frame updates.
        plan = world.lighting(self.name)
        rig = plan.selection.value
        direct = any((light.runtime_control or varying_light_fields(light))
                     and adapt_light(light, plan.capabilities, lambda _: None) is not None for light in rig.lights)
        dome = rig.dome
        return direct or (dome is not None and dome.texture is not None
                          and bool(dome.runtime_control or _varying_fields(dome, _image_fields(dome))))

    def finalize(self, scene):
        if self._mutable_lighting():
            self._check_egl()
            self._reset_geometry = bind_batch_geometry_reset(scene.visualizer.batch_renderer)
            warn(f"Genesis Madrona runtime lighting rebuilds the renderer (~1.3–1.5 s per edit in the audit). "
                 f"gs-madrona 0.0.10 retained about {_MADRONA_RETENTION_MIB} MiB per rebuild on RTX 3080; "
                 "use static lighting or another renderer for frequent edits. See the backend’s Sharp bits.",
                 RuntimeWriteWarning, stacklevel=3)

    def _check_egl(self):
        # Existing worlds share an EGL display even if they use different scenes.
        if LIVE_EGL_RASTERS or self.cameras.world.graphics_paths.get("raster", (None,))[0] == "opengl-egl":
            refuse_mutable_batch_with_egl()

    def register(self, metadata):
        if self._mutable_lighting():
            self._check_egl()
            LIVE_MUTABLE_BATCH.add(self)

    def release(self):
        LIVE_MUTABLE_BATCH.discard(self)

    def apply_lighting(self, scene, rig):
        # Madrona 0.0.10 takes lights only at initialization. Rebuild the
        # renderer's native buffers while keeping Genesis physics and cameras.
        renderer = scene.visualizer.batch_renderer
        self._reset_geometry()
        renderer.destroy()
        for light in self._batch_lights(rig):
            renderer.add_light(**light)
        from .._madrona_cache import madrona_kernel_cache

        with madrona_kernel_cache(self.cameras.world.device):
            renderer.build()
        renderer.reset()
        self.rebuild_count += 1

    def render(self, group, rows, data):
        self.upload(group, rows)
        # Madrona renders the whole camera batch once. Reuse the cached
        # passes, with per-camera palette mapping when levels differ.
        union = set().union(*(want for _, want in group))
        if "normals" in union:
            union.add("depth")
        batch_seg = union & SEG_OUTPUTS
        mixed = len(batch_seg) > 1
        level = "mixed" if mixed else next((key[4:] for key in batch_seg), None)
        for i, (name, want) in enumerate(group):
            seg = next(iter(want & SEG_OUTPUTS), None)
            self.capture(name, want, union if i == 0 else want, seg, level, rows, data[name], force=i == 0, mixed=mixed)
