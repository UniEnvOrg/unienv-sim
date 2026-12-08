"""Madrona camera batches and their native rebuild lifecycle."""

from warnings import warn

import genesis as gs
from unienv_sim.scene.spec import DistantLight, SpotLight
from unienv_sim.world._runtime_writes import RuntimeWriteWarning
from unienv_sim.world.graphics import GraphicsUnavailable
from unienv_sim.world.lighting import adapt_light, candela, diffuse_gain, direction
from unienv_sim.world.segmentation import SEG_OUTPUTS

from .._upstream import bind_batch_geometry_reset
from ._pinhole import Pinhole
from .raster import LIVE_EGL_RASTERS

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
        world = self.cameras.world
        # Inspect only the chosen source option. A frozen rig does not bind the
        # special rebuild bridge or pay for it on scene or frame updates.
        plan = world.lighting(self.name)
        rig = plan.selection.value
        mutable = (any(light.runtime_control and adapt_light(light, plan.capabilities, lambda _: None) is not None
                       for light in rig.lights)
                   or (rig.dome is not None and rig.dome.runtime_control and rig.dome.texture is not None))
        if mutable:
            self._check_egl()
            self._reset_geometry = bind_batch_geometry_reset(scene.visualizer.batch_renderer)
            warn(f"Genesis Madrona runtime lighting rebuilds the renderer (~1.3–1.5 s per edit in the audit). "
                 f"gs-madrona 0.0.10 retained about {_MADRONA_RETENTION_MIB} MiB per rebuild on RTX 3080; "
                 "use static lighting or another renderer for frequent edits. See the backend’s Sharp bits.",
                 RuntimeWriteWarning, stacklevel=3)

    def _check_egl(self):
        # Existing worlds share an EGL display even if they use different scenes.
        if LIVE_EGL_RASTERS or self.cameras.world.graphics_paths.get("raster", (None,))[0] == "opengl-egl":
            raise GraphicsUnavailable("Genesis Madrona (batch) runtime lighting cannot rebuild while a Genesis EGL raster "
                                      "renderer is open in the same process (EGL_BAD_CONTEXT). Use static batch lighting "
                                      "or put Madrona and raster in separate simulator host processes.")

    def apply_lighting(self, scene, rig):
        # Another world may have opened a context after the build. This guard
        # uses only process-local metadata, and runs only on an opted-in rebuild.
        self._check_egl()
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
