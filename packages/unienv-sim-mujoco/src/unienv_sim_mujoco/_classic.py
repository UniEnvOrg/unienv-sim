"""Classic GL drawing using MuJoCo's public GL and visualization interfaces."""

from .model import mj


class ClassicRenderer:
    """One model's scene and framebuffer on a public MuJoCo GL context."""

    def __init__(self, model, max_geom, surface, *, owns_surface=False):
        self.model = model
        self.surface = surface
        self._owns_surface = owns_surface
        self.sky_pixels = None
        self.stain_masks = {}
        self.scene = mj.MjvScene(model, maxgeom=max_geom)
        self.geoms = self.scene.geoms
        self._camera = mj.MjvCamera()
        self._camera.type = mj.mjtCamera.mjCAMERA_FIXED
        self.rect = mj.MjrRect(0, 0, 0, 0)
        with surface.as_current():
            self.context = mj.MjrContext(model, mj.mjtFontScale.mjFONTSCALE_150)
            mj.mjr_setBuffer(mj.mjtFramebuffer.mjFB_OFFSCREEN, self.context)
            self.context.readDepthMap = mj.mjtDepthMap.mjDEPTH_ZEROFAR

    def resize(self, width, height):
        if width > self.context.offWidth or height > self.context.offHeight:
            raise ValueError("mujoco.gl: viewport exceeds the compiled offscreen framebuffer")
        self.rect.width, self.rect.height = width, height

    def update_scene(self, data, *, camera, scene_option):
        self._camera.fixedcamid = camera
        mj.mjv_updateScene(self.model, data, scene_option, None, self._camera, mj.mjtCatBit.mjCAT_ALL, self.scene)

    def render(self, *, out):
        # ClassicGL holds this renderer's GL context for the render batch.
        mj.mjr_render(self.rect, self.scene, self.context)
        mj.mjr_readPixels(out, None, self.rect, self.context)
        out[:] = out[::-1]
        return out

    def upload_texture(self, model, index):
        mj.mjr_uploadTexture(model, self.context, index)

    def close(self):
        if self.context is not None:
            with self.surface.as_current():
                self.context.free()
            self.context = None
            if self._owns_surface:
                self.surface.free()
