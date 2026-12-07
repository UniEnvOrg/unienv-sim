"""MuJoCo's Filament renderer using headless Vulkan (lazy, optional GPU context)."""

import numpy as np

from .gpu import filament_context
from .model import mj


class Filament:
    def __init__(self, model, option, gpu):
        from mujoco import mjrf

        self.api = mjrf
        self.context, self.metadata = filament_context(gpu)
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
        self.environment_active = False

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

    def prepare(self, model, data, light_ids, diffuse, env_ids, env_id, intensity):
        self.lights.update(data)
        # Disable non-selected image lights before setting the active one;
        # a scene's indirect light is a single Filament slot.
        self.environment_active = env_id is not None
        for lid in env_ids:
            if lid != env_id:
                self.lights.get_light(lid).set_active(False)
        if self.environment_active:
            env = self.lights.get_light(env_id)
            env.set_active(True)
            env.set_intensity(max(1e-6, 10000. * intensity))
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
                draw_mode=modes.get(key, api.DrawMode.DRAW_MODE_DEFAULT), post_processing=False, skybox=False,
                headlight=not self.environment_active, headlight_intensity=1., shadows=self.shadows, reflections=False)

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
            return buffer

        def draw(outputs):
            # The wheel allows one read per frame. Tile the two RGB8 views
            # into one target; metric depth still needs a separate R32F read.
            if {"rgb", "seg"} <= outputs:
                atlas, read, pixels = self._target(w, 2 * h, "rgb_seg_atlas")
                self.context.wait_for_frame(self.context.render([
                    request("rgb", atlas, viewport), request("seg", atlas, api.Rect(0, h, w, h)),
                ], [read]))
                results["seg"], results["rgb"] = decode("seg", pixels[:h]), pixels[h:]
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
