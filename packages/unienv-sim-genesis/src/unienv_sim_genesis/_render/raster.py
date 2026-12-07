"""Genesis offscreen raster adapter."""

from types import MethodType
from weakref import WeakSet

import genesis as gs
import numpy as np

from unienv_sim.scene.spec import DistantLight
from unienv_sim.world._gl_loader import gl_driver_metadata
from unienv_sim.world.light_texture import linear_to_srgb
from unienv_sim.world.lighting import candela, radiance_gain
from unienv_sim.world.segmentation import SEG_OUTPUTS

from ._pinhole import Pinhole, _light_dict

# A different world alone does not isolate the shared native EGL display.
LIVE_EGL_RASTERS = WeakSet()


class Raster(Pinhole):
    name = "raster"
    needs_calibration = False

    def __init__(self, cameras):
        super().__init__(cameras)
        self.native = {}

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

    def add_camera(self, name, scene, options):
        self.native[name] = scene.add_camera(**options, debug="batch" in self.cameras.variants)

    def finalize(self, scene):
        world = self.cameras.world
        raster = scene.visualizer.rasterizer._renderer
        restore = raster.save_current_context()
        raster.make_current()
        try:
            metadata = gl_driver_metadata(world.graphics_paths["raster"][0])
        finally:
            raster.make_uncurrent()
            if restore is not None:
                restore()
        if world._soft and world.batch_size > 1:
            # 1.4.6 sizes env_active by the largest instanced primitive.
            # An all-soft scene has one uninstanced primitive per env and
            # would index a one-column array at env 1. Repair per scene.
            jit = scene.visualizer.context.jit
            original = jit.set_primitive

            def set_primitive(jit, *args):
                original(*args)
                width = len(jit.envs_offset) - jit.env_active.shape[1]
                if width > 0:
                    jit.env_active = np.pad(jit.env_active, ((0, 0), (0, width)), constant_values=True)

            jit.set_primitive = MethodType(set_primitive, jit)
        # Genesis's shader decodes both base color factors and texture
        # texels as sRGB; factors supplied by URDF/glTF are already linear.
        materials = {p.material for mesh in scene.visualizer.context._scene.meshes for p in mesh.primitives}
        for material in materials:
            factor = getattr(material, "baseColorFactor", None)
            if factor is not None:
                factor = np.asarray(factor).copy()
                factor[:3] = linear_to_srgb(factor[:3])
                material.baseColorFactor = factor
        # Genesis 1.4.6's offscreen JIT reads this spelling only when an
        # occlusion map is bound. Install the alias on our scene materials,
        # not on Genesis's shared class or its global renderer state.
        for node in scene.visualizer.context._scene.mesh_nodes:
            for primitive in node.mesh.primitives:
                material = primitive.material
                if material.occlusionTexture is not None and not hasattr(material, "occlusiontexture"):
                    material.occlusiontexture = material.occlusionTexture
        # Keep native pose and clipping planes; replace only the projection.
        from genesis.ext.pyrender import IntrinsicsCamera

        for name, camera in self.native.items():
            intr = self.cameras.cameras[name].intrinsics
            raster = scene.visualizer.rasterizer
            context = scene.visualizer.context
            context.remove_node(raster._camera_nodes[camera.uid])
            raster._camera_nodes[camera.uid] = context.add_node(
                IntrinsicsCamera(intr.fx, intr.fy, intr.cx, intr.cy, camera.near, camera.far))
        return metadata

    def apply_lighting(self, scene, rig):
        context = scene.visualizer.context
        graph = context._scene
        opts = gs.options.VisOptions(**self._raster_options(rig))
        for node in tuple(graph.light_nodes):
            graph.remove_node(node)
        for light in opts.lights:
            context.add_light(light)
        context.shadow = self._raster_shadows(rig)
        graph.ambient_light = opts.ambient_light
        graph.bg_color = opts.background_color
        graph.bump_revision()

    def render(self, group, rows, data):
        # EGL already read all rows onto the host. Select there so sparse
        # requests don't upload an entire image batch back to the device.
        host_rows = rows.cpu().numpy() if len(rows) != self.cameras.world.batch_size else None
        self.upload(group, rows)
        for name, want in group:
            seg = next(iter(want & SEG_OUTPUTS), None)
            self.capture(name, want, want, seg[4:] if seg else None, rows, data[name], force=True, host_rows=host_rows)
