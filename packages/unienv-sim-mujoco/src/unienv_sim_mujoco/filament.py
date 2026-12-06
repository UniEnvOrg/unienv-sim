"""MuJoCo's Filament renderer using headless Vulkan (lazy, optional GPU context)."""

from functools import lru_cache

import numpy as np

from .model import mj


@lru_cache(maxsize=1)
def _context():
    # Destroying the Vulkan Filament engine can terminate the driver's shared
    # EGL display on NVIDIA, even though unrelated GL worlds are still alive.
    # Keep one process-lifetime context, with per-model scenes/targets.
    from mujoco import mjrf

    try:
        return mjrf.Context(mjrf.ContextConfig(graphics_api=mjrf.GraphicsApi.GRAPHICS_API_VULKAN))
    except RuntimeError as exc:
        raise RuntimeError("mujoco.filament requires a working headless Vulkan driver") from exc


class Filament:
    def __init__(self, model, option):
        from mujoco import mjrf

        self.api = mjrf
        self.context = _context()
        self.resources = mjrf.ModelResources(self.context, model)
        self.scene = self.context.create_scene(mjrf.SceneParams())
        self.scene.configure_from_model(model)
        self.lights = mjrf.ModelLights(self.scene, self.resources)
        self.renderables = mjrf.ModelRenderables(self.scene, self.resources)
        self.renderables.set_options(option)
        self.option = option
        self.debug_scene = mj.MjvScene(model, maxgeom=512)
        self.targets = {}
        self.groups = model.geom_group.copy()
        self._hidden = set()

    def _target(self, w, h, depth):
        api = self.api
        key = (w, h, depth)
        if key not in self.targets:
            fmt = api.PixelFormat.PIXEL_FORMAT_R32F if depth else api.PixelFormat.PIXEL_FORMAT_RGB8
            buffer = np.empty((h, w), np.float32) if depth else np.empty((h, w, 3), np.uint8)
            target = self.context.create_render_target(api.RenderTargetConfig(width=w, height=h, color_format=fmt))
            read = api.ReadRequest(target=target)
            read.set_buffer(buffer)
            self.targets[key] = target, read, buffer
        return self.targets[key]

    def prepare(self, model, data, light_ids, diffuse):
        self.lights.update(data)
        self.renderables.update(data)
        hidden = set(np.flatnonzero((model.geom_group == 5) & (self.groups < 3)).tolist())
        for gid in self._hidden ^ hidden:
            renderable = self.renderables.get_renderable(mj.mjtObj.mjOBJ_GEOM, gid)
            if gid in hidden:
                self.scene.remove_renderable(renderable)
            else:
                self.scene.add_renderable(renderable)
        self._hidden = hidden
        for lid, rgb in zip(light_ids, diffuse):
            # The classic renderer uses normalized RGB; scale the Filament
            # light's authored photometric intensity separately from its color.
            light = self.lights.get_light(lid)
            intensity = float(np.max(rgb))
            light.set_color(rgb / intensity if intensity else rgb)
            light.set_intensity(float(model.light_intensity[lid]) * intensity)

    def render(self, data, spec, pose, camera_id, key, labels, append_debug, row):
        api = self.api
        w, h = spec.resolution
        n, z = spec.near, spec.far
        k = spec.intrinsics
        native = data.cam_xmat[camera_id].reshape(3, 3).astype(np.float32)
        camera = api.Camera(pos=pose[:3].astype(np.float32), forward=-native[:, 2], up=native[:, 1],
                            frustum_near=n, frustum_far=z, frustum_width=n*w/(2*k.fx),
                            frustum_center=n*(w/2-k.cx-.5)/k.fx,
                            frustum_top=n*(k.cy+.5)/k.fy, frustum_bottom=n*(k.cy+.5-h)/k.fy)
        target, read, buffer = self._target(w, h, key == "depth")
        mode = {"depth": api.DrawMode.DRAW_MODE_DEPTH, "seg": api.DrawMode.DRAW_MODE_SEGMENTATION_BY_ID}.get(
            key, api.DrawMode.DRAW_MODE_DEFAULT)
        viewport = api.Rect(0, 0, w, h)
        request = api.RenderRequest(scene=self.scene, camera=camera, viewport=viewport, target=target, draw_mode=mode,
                                     post_processing=False, skybox=False, headlight=True, headlight_intensity=1.)
        debug = self.debug_scene
        overlays = []
        try:
            if key == "rgb_debug":
                debug.ngeom = 0
                append_debug(debug, row)
                for g in debug.geoms[:debug.ngeom]:
                    if g.type == int(mj.mjtGeom.mjGEOM_LABEL):
                        raise ValueError("mujoco.filament: text debug primitives are only supported by mujoco.gl")
                    r = self.context.create_renderable(api.RenderableParams(cast_shadow=False, receive_shadow=True))
                    r.set_geom_mesh(mj.mjtGeom(g.type), 16, 16, 1)
                    r.set_pose(g.pos, g.mat.ravel())
                    r.set_size(g.size)
                    r.set_material(api.Material(color=g.rgba, roughness=.85, emissive=.2))
                    self.scene.add_renderable(r)
                    overlays.append(r)
            self.context.wait_for_frame(self.context.render([request], [read]))
            if key == "depth":
                # Filament writes reverse-Z normalized depth into the R32F color target.
                depth = (n * z / (n + buffer.astype(np.float64) * (z - n))).astype(np.float32)
                depth[buffer == 0.] = np.inf
                return depth
            if key == "seg":
                rgb = buffer.astype(np.int32)
                ids = rgb[..., 0] | rgb[..., 1] << 8 | rgb[..., 2] << 16
                result = np.zeros(ids.shape, np.int32)
                geometry = (ids > 0) & (ids <= len(labels))
                result[geometry] = labels[ids[geometry] - 1]
                return result
            return buffer
        finally:
            for r in overlays:
                self.scene.remove_renderable(r)
