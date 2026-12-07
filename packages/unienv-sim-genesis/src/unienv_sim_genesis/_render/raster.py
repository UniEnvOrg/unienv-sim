"""Genesis offscreen raster adapter."""

from weakref import WeakSet

import genesis as gs
import numpy as np
import trimesh

from unienv_sim.viz._geometry import surfaces

from unienv_sim.scene.spec import DistantLight
from unienv_sim.world.light_texture import linear_to_srgb
from unienv_sim.world.lighting import candela, radiance_gain
from unienv_sim.world.segmentation import SEG_OUTPUTS

from .._upstream import (fix_raster_materials, patch_raster_env_active, raster_metadata,
                         set_raster_intrinsics, set_raster_lights)
from ._pinhole import Pinhole, _light_dict

# A different world alone does not isolate the shared native EGL display.
LIVE_EGL_RASTERS = WeakSet()


class Raster(Pinhole):
    name = "raster"

    @staticmethod
    def _raster_options(rig):
        vis = dict(lights=[], ambient_light=(0., 0., 0.), background_color=(0., 0., 0.))
        if rig is None:
            return vis
        ev = rig.exposure_ev100
        for light in rig.lights:
            spec = _light_dict(light)
            # pyrender's BRDF supplies 1/pi and inverse-square attenuation.
            lux_cd = light.illuminance if isinstance(light, DistantLight) else candela(light)
            # Genesis validates chromaticity in [0,1], so fold HDR tint into intensity.
            factor = max(1., *spec["color"])
            color = tuple(np.asarray(spec["color"]) / factor)
            vis["lights"].append(dict(type=spec["type"], color=color, intensity=radiance_gain(factor*lux_cd, ev),
                                      **({"dir": spec["dir"]} if isinstance(light, DistantLight) else {"pos": spec["pos"]})))
        if rig.dome is not None:
            vis["ambient_light"] = tuple(np.clip(np.asarray(rig.dome.color) * radiance_gain(rig.dome.intensity, ev), 0., 1.))
        if rig.background is not None:
            linear = np.asarray(rig.background.color) * radiance_gain(rig.background.intensity, ev)
            vis["background_color"] = tuple(np.minimum(linear_to_srgb(linear), 1.))
        return vis

    @staticmethod
    def _raster_shadows(rig):
        # Upstream toggles all native directional light shadows together.
        distant = [l for l in rig.lights if isinstance(l, DistantLight)] if rig is not None else []
        return bool(distant) and len(distant) == len(rig.lights) and all(l.cast_shadows for l in distant)

    @classmethod
    def scene_options(cls, rig, segmentation_level):
        return gs.options.VisOptions(split_envs=True, segmentation_level=segmentation_level,
                                     shadow=cls._raster_shadows(rig), **cls._raster_options(rig))

    def __init__(self, cameras, scene, sample):
        super().__init__(cameras, scene, sample)
        self.debug_cameras = {}

    def add_camera(self, name, scene, options):
        self.native[name] = scene.add_camera(**options, debug="batch" in self.cameras.variants)
        if ("rgb_debug", self.name) in self.cameras.routes[name]:
            self.debug_cameras[name] = scene.add_camera(**options, debug=True)

    def graphics_metadata(self, scene):
        return raster_metadata(scene, self.cameras.world.graphics_paths[self.name][0])

    def finalize(self, scene):
        world = self.cameras.world
        if world._soft and world.batch_size > 1:
            patch_raster_env_active(scene)
        fix_raster_materials(scene)
        for group in (self.native, self.debug_cameras):
            for name, camera in group.items():
                set_raster_intrinsics(scene, camera, self.cameras.cameras[name].intrinsics)

    def register(self, metadata):
        if metadata.get("render_api") == "opengl-egl":
            LIVE_EGL_RASTERS.add(self)

    def release(self):
        LIVE_EGL_RASTERS.discard(self)

    def apply_lighting(self, scene, rig):
        opts = gs.options.VisOptions(**self._raster_options(rig))
        set_raster_lights(scene, opts, self._raster_shadows(rig))

    def render(self, group, rows, data):
        # EGL already read all rows onto the host. Select there so sparse
        # requests don't upload an entire image batch back to the device.
        host_rows = rows.cpu().numpy() if len(rows) != self.cameras.world.batch_size else None
        self.upload(group, rows)
        for name, want in group:
            if "rgb_debug" in want:
                data[name]["rgb_debug"] = self._render_debug(name, rows)
                want = want - {"rgb_debug"}
            if not want:
                continue
            seg = next(iter(want & SEG_OUTPUTS), None)
            self.capture(name, want, want, seg, seg[4:] if seg else None, rows, data[name], force=True, host_rows=host_rows)

    def _render_debug(self, name, rows):
        cameras = self.cameras
        scene = cameras.world.native
        cam = self.debug_cameras[name]
        ids = rows.cpu().numpy()
        cam.set_pose(transform=cameras.transform(name, rows).cpu().numpy(), envs_idx=ids)
        primitives = getattr(cameras, "debug_primitives", ())
        draw_rows = getattr(cameras, "debug_rows", ())
        # Marker meshes are scene-global. Render each distinct row with only
        # its primitives present; never clear a caller's native debug objects.
        clean = None
        frames = []
        for row in ids:
            nodes = []
            try:
                if row in draw_rows:
                    for primitive in primitives:
                        data = primitive.for_env(row)
                        if data is None:
                            continue
                        data = {k: v[None] if isinstance(v, np.ndarray) else v for k, v in data.items()}
                        for triangles, color in surfaces(primitive.kind, data, primitive.color):
                            verts = triangles.reshape(-1, 3)
                            if not len(verts):
                                continue
                            faces = np.arange(len(verts)).reshape(-1, 3)
                            mesh = trimesh.Trimesh(verts, faces, process=False,
                                                   face_colors=np.round(np.asarray(color) * 255).astype(np.uint8))
                            nodes.append(scene.draw_debug_mesh(mesh))
                if nodes:
                    native = cam.render(rgb=True, force_render=True)[0]
                else:
                    if clean is None:
                        clean = self.native[name].render(rgb=True, force_render=True)[0]
                    native = clean
                frames.append((native if native.ndim == 3 else native[row]).copy())
            finally:
                for node in nodes:
                    scene.clear_debug_object(node)
        return cameras.pack(name, "rgb_debug", self.name, np.stack(frames), rows,
                            host_rows=np.arange(len(rows)))
