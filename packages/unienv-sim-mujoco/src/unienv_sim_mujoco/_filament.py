"""MuJoCo's Filament renderer using headless Vulkan (lazy, optional GPU context)."""

import struct
from math import radians, tan
from collections import OrderedDict

import numpy as np
from unienv_sim.assets.deformables import surface_mesh
from unienv_sim.scene.spec import DistantLight, SpotLight
from unienv_sim.world.light_texture import linear_to_srgb
from unienv_sim.world.lighting import candela, radiance_gain

from ._ibl import cosine_panel, image_light, image_model
from .gpu import filament_context
from .lighting import skybox_radiance
from .model import mj

# Calibrate direct/IBL intensities to the native camera and linear albedo at
# full RGB8 range. The sky has its own calibration. The old 8x gain *after*
# readback amplified linear quantization to ~32 levels between black and white.
_FILAMENT_DIRECT = 40000.
_FILAMENT_IBL = 40000.
_DEFAULT_SKY_INTENSITY = 40000.
_SRGB8 = np.rint(linear_to_srgb(np.arange(256) / 255.) * 255.).astype(np.uint8)


def _sky_ktx(rgb, gain):
    """A linear RGBA16F cubemap, keeping HDR sky texels until camera exposure."""
    _, size, _, _ = rgb.shape
    rgba = np.ones((*rgb.shape[:-1], 4), dtype="<f2")
    rgba[..., :3] = np.minimum(rgb * gain, np.finfo(np.float16).max)
    # KTX1 little-endian; GL_HALF_FLOAT, GL_RGBA, GL_RGBA16F; one level, six faces.
    header = bytes.fromhex("ab4b5458203131bb0d0a1a0a") + struct.pack(
        "<13I", 0x04030201, 0x140B, 2, 0x1908, 0x881A, 0x1908, size, size, 0, 0, 6, 1, 0)
    return header + struct.pack("<I", rgba[0].nbytes) + rgba.tobytes()


def _flex_attributes(vertices, faces, two_sided, smooth):
    tri = vertices[faces].astype(np.float32)
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    if smooth:
        # One area-weighted normal per simulation vertex; UV seams never
        # enter the topology. Rebuild from current positions, not rest pose.
        vn = np.column_stack([np.bincount(faces.ravel(), np.repeat(value, 3), minlength=len(vertices))
                              for value in normal.T]).astype(np.float32)
        vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-20)
        normals = vn[faces]
    else:
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-20)
        normals = np.broadcast_to(normal[:, None], tri.shape)
    if two_sided:
        tri = np.concatenate((tri, tri[:, ::-1]))
        normals = np.concatenate((normals, -normals[:, ::-1]))
    count = 3 * len(tri)
    return tri.tobytes() + normals.tobytes() + np.zeros((count, 2), np.float32).tobytes(), count


class Filament:
    def __init__(self, model, option, gpu, device, flexes=(), *, smooth=False):
        from mujoco import mjrf

        self.api = mjrf
        self.context, self.metadata = filament_context(self, gpu, device)
        self.resources = mjrf.ModelResources(self.context, model)
        self.scene = self.context.create_scene(mjrf.SceneParams())
        self._ao_option = model.numeric("filament.ao.enabled").data
        self._ao = bool(self._ao_option[0])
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
        self._material_defaults = {}
        self._material_overridden = set()
        self._sky = OrderedDict()
        self._ibl = OrderedDict()
        self._active_ibl = None
        self.context.set_clear_color(np.zeros(3, dtype=np.float32))
        self._flex = []
        self._flex_added = set()
        for flex in flexes:
            if flex.spec.color[3] == 0:
                continue
            radius = model.flex_radius[flex.id]
            _, f = surface_mesh(flex.rest, flex.origin, radius)
            # Separate fronts and backs so opposite normals on thin cloth
            # never cancel. Smooth mode still needs adapter-generated normals.
            two_sided = flex.spec.representation == "cloth"
            n = f.size * (2 if two_sided else 1)
            api = self.api
            attrs = [api.VertexAttribute(usage=getattr(api.VertexAttributeUsage, "VERTEX_ATTRIBUTE_USAGE_"+usage),
                                         type=api.VertexAttributeType.VERTEX_ATTRIBUTE_TYPE_FLOAT3)
                     for usage in ("POSITION", "NORMAL")]
            attrs.append(api.VertexAttribute(usage=api.VertexAttributeUsage.VERTEX_ATTRIBUTE_USAGE_UV,
                                             type=api.VertexAttributeType.VERTEX_ATTRIBUTE_TYPE_FLOAT2))
            config = api.MeshConfig(max_vertices=n, max_indices=n, attributes=attrs, interleaved=False,
                                    index_type=api.IndexType.INDEX_TYPE_U32,
                                    primitive_type=api.MeshPrimitiveType.MESH_PRIMITIVE_TYPE_TRIANGLES)
            mesh = self.context.create_mesh(config)
            drawable = self.context.create_renderable(api.RenderableParams(cast_shadow=True, receive_shadow=True))
            drawable.set_material(api.Material(color=np.asarray(flex.spec.color, np.float32),
                                    metallic=0., roughness=.8, segmentation_id=model.ngeom + flex.id + 1))
            self._flex.append((flex, radius, f, two_sided, smooth, config, mesh, drawable))

    def _update_flex(self, data):
        for flex, radius, faces, two_sided, smooth, config, mesh, drawable in self._flex:
            vertices, _ = surface_mesh(flex.rest, data.flexvert_xpos[flex.vertices], radius)
            packed, count = _flex_attributes(vertices, faces, two_sided, smooth)
            upload = self.api.MeshData(compute_bounds=True)
            upload.set_vertices(config, packed)
            upload.set_indices(config, np.arange(count, dtype=np.uint32).tobytes())
            mesh.upload(upload)
            drawable.set_mesh(mesh, 0, count)
            if flex.id not in self._flex_added:
                self.scene.add_renderable(drawable)
                self._flex_added.add(flex.id)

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

    def _image_light(self, key, nits, ev):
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
        ibl = radiance_gain(nits * scale, ev) * _FILAMENT_IBL if nits else _DEFAULT_SKY_INTENSITY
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
        key, nits = image_light(model, data, self.option.geomgroup, rig.lights, dome)
        # Apply contact occlusion to indirect light unless explicitly disabled.
        occlusion = bool(key and key.bounce) if dome is None or dome.cast_shadows is None else dome.cast_shadows
        if occlusion != self._ao:
            self._ao_option[0] = occlusion
            self.scene.configure_from_model(model)
            self._ao = occlusion
        ibl = self._image_light(key, nits, rig.exposure_ev100)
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
        self._update_flex(data)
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
            native.set_cast_shadow(light.cast_shadows)
            if isinstance(light, DistantLight):
                # PCSS accepts a bulb radius, not an angular diameter. Use
                # the angular half-width projected onto a unit-distance plane.
                native.set_bulb_radius(tan(radians(light.angle) / 2))
            else:
                native.set_bulb_radius(light.radius)
            if isinstance(light, SpotLight):
                native.set_cutoff(light.cone_angle)
                # Filament uses a squared inner/outer ramp. A 90° cosine
                # panel (the rect/disk fallback) otherwise becomes cos²,
                # losing almost half the wall illuminance at 60°.
                softness = light.cone_softness
                if cosine_panel(light):
                    softness = .5
                native.set_softness(softness)
            native.set_active(True)

    def set_base_colors(self, colors):
        for gid in self._material_overridden | colors.keys():
            geom = self.renderables.get_renderable(mj.mjtObj.mjOBJ_GEOM, gid)
            if gid not in self._material_defaults:
                self._material_defaults[gid] = geom.get_material()
            if gid in colors:
                material = geom.get_material()
                material.color = colors[gid]
                geom.set_material(material)
            else:
                geom.set_material(self._material_defaults[gid])
        self._material_overridden = set(colors)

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
