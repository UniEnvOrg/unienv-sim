"""Madrona camera batches and their native rebuild lifecycle."""

import logging

import genesis as gs

from unienv_sim.scene.spec import DistantLight, SpotLight
from unienv_sim.world.graphics import GraphicsUnavailable
from unienv_sim.world.lighting import candela, diffuse_gain, direction
from unienv_sim.world.segmentation import SEG_OUTPUTS

from .._upstream import bind_batch_geometry_reset
from ._pinhole import Pinhole
from .raster import LIVE_EGL_RASTERS

_LOG = logging.getLogger(__name__)
_MADRONA_REBUILD_WARN_AFTER = 8
_MADRONA_RETENTION_MIB = 96  # observed with gs-madrona 0.0.10 on an RTX 3080


class Batch(Pinhole):
    name = "batch"
    needs_calibration = True

    def scene_renderer(self):
        return gs.renderers.BatchRenderer(use_rasterizer=True)

    def fit_canvases(self, canvases):
        # The batch must share one canvas size even when cameras have different FOVs.
        ww = max(w for w, _, _ in canvases.values())
        hh = max(h for _, h, _ in canvases.values())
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
        for light in self._batch_lights(self.cameras.rig(self.name)):
            scene.add_light(**light)

    def add_camera(self, name, scene, options):
        self.native[name] = scene.add_camera(**options, debug=False)

    def finalize(self, scene):
        self._reset_geometry = bind_batch_geometry_reset(scene.visualizer.batch_renderer)

    def apply_lighting(self, scene, rig):
        if LIVE_EGL_RASTERS:
            raise GraphicsUnavailable("Genesis Madrona (batch) runtime lighting cannot rebuild while a Genesis EGL raster "
                                      "renderer is open in the same process (EGL_BAD_CONTEXT). Use static batch lighting "
                                      "or put Madrona and raster in separate simulator host processes.")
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
        if self.rebuild_count == _MADRONA_REBUILD_WARN_AFTER:
            _LOG.warning("Genesis Madrona: %d runtime lighting rebuilds. gs-madrona 0.0.10 retained about %d MiB "
                         "of GPU memory per rebuild in our RTX 3080 probe; monitor process VRAM and restart the "
                         "renderer host before memory runs low.", self.rebuild_count, _MADRONA_RETENTION_MIB)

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
