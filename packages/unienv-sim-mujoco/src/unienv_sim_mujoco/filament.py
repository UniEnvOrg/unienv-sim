"""MuJoCo's Filament renderer using headless Vulkan (lazy, optional GPU context)."""

from collections import OrderedDict
import struct

import numpy as np

from unienv_sim.scene.spec import DistantLight, SpotLight
from unienv_sim.world.light_texture import linear_to_srgb
from unienv_sim.world.lighting import candela, radiance_gain

from .ibl import image_model
from .lighting import skybox_radiance
from .gpu import filament_context
from .model import mj


# With post-processing disabled, the wheel uses a fixed camera exposure
# and returns linear RGB8. Undo that fixed gain, then present sRGB like the
# other variants. The native light setter takes lux for distant lights and
# on-axis candela for local lights (confirmed with an inverse-square probe).
_FIXED_CAMERA_GAIN = 8.
_FILAMENT_DIRECT = 10625.
_FILAMENT_IBL = 10625.
_DEFAULT_SKY_INTENSITY = 5000.
_SRGB8 = np.rint(linear_to_srgb(np.minimum(1., np.arange(256)*_FIXED_CAMERA_GAIN/255.))*255.).astype(np.uint8)



def _sky_ktx(rgb, gain):
    """A linear RGBA16F cubemap, keeping HDR sky texels until camera exposure."""
    _, size, _, _ = rgb.shape
    rgba = np.ones((*rgb.shape[:-1], 4), dtype="<f2")
    rgba[..., :3] = np.minimum(rgb * gain, np.finfo(np.float16).max)
    # KTX1 little-endian; GL_HALF_FLOAT, GL_RGBA, GL_RGBA16F; one level, six faces.
    header = bytes.fromhex("ab4b5458203131bb0d0a1a0a") + struct.pack(
        "<13I", 0x04030201, 0x140B, 2, 0x1908, 0x881A, 0x1908, size, size, 0, 0, 6, 1, 0)
    return header + struct.pack("<I", rgba[0].nbytes) + rgba.tobytes()

class Filament:
    def __init__(self, model, option, gpu, device):
        from mujoco import mjrf

        self.api = mjrf
        self.context, self.metadata = filament_context(gpu, device)
        self.resources = mjrf.ModelResources(self.context, model)
        self.scene = self.context.create_scene(mjrf.SceneParams())
        self.scene.configure_from_model(model)
        self.lights = mjrf.ModelLights(self.scene, self.resources)
        self.renderables = mjrf.ModelRenderables(self.scene, self.resources)
        self.renderables.set_options(option)
        self.option = option
        self.debug_scene = mj.MjvScene(model, maxgeom=512)
        self.debug_geoms = self.debug_scene.geoms
        self.shadows = bool(np.any(model.light_castshadow))
        self.targets = {}
        self.groups = model.geom_group.copy()
        self._hidden = set()
        self._sky = OrderedDict()
        self._ibl = OrderedDict()
        self._active_ibl = None
        self.context.set_clear_color(np.zeros(3, dtype=np.float32))

    def _target(self, w, h, output):
        api = self.api
        key = (w, h, output)
        depth = output == "depth"
        if key not in self.targets:
            fmt = api.PixelFormat.PIXEL_FORMAT_R32F if depth else api.PixelFormat.PIXEL_FORMAT_RGB8
            buffer = np.empty((h, w), np.float32) if depth else np.empty((h, w, 3), np.uint8)
            target = self.context.create_render_target(api.RenderTargetConfig(width=w, height=h, color_format=fmt))
            read = api.ReadRequest(target=target)
            read.set_buffer(buffer)
            self.targets[key] = target, read, buffer
        return self.targets[key]

    def _image_light(self, dome, ev):
        key = (dome.texture, dome.layout, dome.rotation, dome.color) if dome else None
        entry = self._ibl.pop(key, None)
        if entry is None:
            model, scale = image_model(key)
            resources = self.api.ModelResources(self.context, model)
            lights = self.api.ModelLights(self.scene, resources)
            light = lights.get_light(0)
            self.scene.remove_light(light)
            entry = (model, resources, lights, light, scale)
        self._ibl[key] = entry
        _, _, _, light, scale = entry
        if self._active_ibl is not light:
            if self._active_ibl is not None:
                self.scene.remove_light(self._active_ibl)
            self.scene.add_light(light)
            self._active_ibl = light
        if len(self._ibl) > 16:
            self._ibl.popitem(last=False)
        # Keep sky intensity defined when there is no emitting dome.
        nits = dome.intensity * scale if dome else 0.
        ibl = radiance_gain(nits, ev) * _FILAMENT_IBL if nits else _DEFAULT_SKY_INTENSITY
        light.set_intensity(ibl)
        return ibl

    def prepare(self, model, data, light_ids, rig):
        self.lights.update(data)
        self.shadows = any(light.cast_shadows for light in rig.lights)
        for lid in range(model.nlight):
            native = self.lights.get_light(lid)
            if native is not None:
                native.set_active(False)
        dome = rig.dome if rig.dome is not None and rig.dome.intensity else None
        ibl = self._image_light(dome, rig.exposure_ev100)
        self.has_background = rig.background is not None
        if self.has_background:
            pixels = skybox_radiance(rig.background, rig.exposure_ev100, size=256, classic_axes=True)
            # Filament uses the same intensity for IBL and the native skybox;
            # pre-divide the independent sky radiance by that factor.
            gain = _DEFAULT_SKY_INTENSITY / ibl
            token = (id(pixels), gain)
            entry = self._sky.pop(token, None)
            if entry is None:
                api = self.api
                texture = self.context.create_texture(api.TextureConfig(width=pixels.shape[2], height=pixels.shape[1],
                    format=api.PixelFormat.PIXEL_FORMAT_KTX, color_space=api.ColorSpace.COLORSPACE_LINEAR,
                    sampler_type=api.SamplerType.TEXTURE_SKYBOX))
                data_upload = api.TextureData()
                data_upload.set_image(_sky_ktx(pixels, gain))
                texture.upload(data_upload)
                entry = pixels, texture
            self._sky[token] = entry
            self.scene.set_skybox(entry[1])
            if len(self._sky) > 16:
                self._sky.popitem(last=False)
        self.renderables.update(data)
        hidden = set(np.flatnonzero((model.geom_group == 5) & (self.groups < 3)).tolist())
        for gid in self._hidden ^ hidden:
            renderable = self.renderables.get_renderable(mj.mjtObj.mjOBJ_GEOM, gid)
            if gid in hidden:
                self.scene.remove_renderable(renderable)
            else:
                self.scene.add_renderable(renderable)
        self._hidden = hidden
        for light in rig.lights:
            native = self.lights.get_light(light_ids[light.name])
            native.set_color(light.color)
            strength = light.illuminance if isinstance(light, DistantLight) else candela(light)
            native.set_intensity(radiance_gain(strength, rig.exposure_ev100) * _FILAMENT_DIRECT)
            if isinstance(light, SpotLight):
                native.set_cutoff(light.cone_angle)
                native.set_softness(light.cone_softness)
            native.set_active(True)

    def render(self, data, spec, pose, camera_id, keys, labels, append_debug, row):
        api = self.api
        w, h = spec.resolution
        n, z = spec.near, spec.far
        k = spec.intrinsics
        native = data.cam_xmat[camera_id].reshape(3, 3).astype(np.float32)
        camera = api.Camera(pos=pose[:3].astype(np.float32), forward=-native[:, 2], up=native[:, 1],
                            frustum_near=n, frustum_far=z, frustum_width=n*w/(2*k.fx),
                            frustum_center=n*(w/2-k.cx-.5)/k.fx,
                            frustum_top=n*(k.cy+.5)/k.fy, frustum_bottom=n*(k.cy+.5-h)/k.fy)
        viewport = api.Rect(0, 0, w, h)
        modes = {"depth": api.DrawMode.DRAW_MODE_DEPTH, "seg": api.DrawMode.DRAW_MODE_SEGMENTATION_BY_ID}
        results = {}

        def request(key, target, rect):
            return api.RenderRequest(scene=self.scene, camera=camera, viewport=rect, target=target,
                draw_mode=modes.get(key, api.DrawMode.DRAW_MODE_DEFAULT), post_processing=False,
                skybox=self.has_background and key in {"rgb", "rgb_debug"}, headlight=False, shadows=self.shadows, reflections=False)

        def decode(key, buffer):
            if key == "depth":
                # Filament writes reverse-Z depth into the R32F color target.
                depth = (n * z / (n + buffer.astype(np.float64) * (z - n))).astype(np.float32)
                depth[buffer == 0.] = np.inf
                return depth
            if key == "seg":
                px = buffer.astype(np.int32)
                ids = px[..., 0] | px[..., 1] << 8 | px[..., 2] << 16
                seg = np.zeros(ids.shape, np.int32)
                geometry = (ids > 0) & (ids <= len(labels))
                seg[geometry] = labels[ids[geometry] - 1]
                return seg
            return _SRGB8[buffer]

        def draw(outputs):
            # The wheel allows one read per frame. Tile the two RGB8 views
            # into one target; metric depth still needs a separate R32F read.
            if {"rgb", "seg"} <= outputs:
                atlas, read, pixels = self._target(w, 2 * h, "rgb_seg_atlas")
                self.context.wait_for_frame(self.context.render([
                    request("rgb", atlas, viewport), request("seg", atlas, api.Rect(0, h, w, h)),
                ], [read]))
                results["seg"], results["rgb"] = decode("seg", pixels[:h]), decode("rgb", pixels[h:])
                outputs = outputs - {"rgb", "seg"}
            for key in sorted(outputs):
                target, read, buffer = self._target(w, h, key)
                self.context.wait_for_frame(self.context.render([request(key, target, viewport)], [read]))
                results[key] = decode(key, buffer)

        if keys - {"rgb_debug"}:
            draw(keys - {"rgb_debug"})
        if "rgb_debug" not in keys:
            return results
        debug = self.debug_scene
        overlays = []
        try:
            debug.ngeom = 0
            append_debug(debug, row, self.debug_geoms)
            for g in self.debug_geoms[:debug.ngeom]:
                if g.type == int(mj.mjtGeom.mjGEOM_LABEL):
                    raise ValueError("mujoco.filament: text debug primitives are only supported by mujoco.gl")
                r = self.context.create_renderable(api.RenderableParams(cast_shadow=False, receive_shadow=True))
                r.set_geom_mesh(mj.mjtGeom(g.type), 16, 16, 1)
                r.set_pose(g.pos, g.mat.ravel())
                r.set_size(g.size)
                r.set_material(api.Material(color=g.rgba, roughness=.85, emissive=.2))
                self.scene.add_renderable(r)
                overlays.append(r)
            draw({"rgb_debug"})
        finally:
            for r in overlays:
                self.scene.remove_renderable(r)
        return results
