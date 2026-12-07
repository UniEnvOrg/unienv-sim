"""Scene-linear RGB composition and Blender's display transform."""
import numpy as np
from unienv_sim.world.light_texture import (
    linear_texture,
    linear_to_srgb,
    sample_texture,
)
from unienv_sim.world.lighting import radiance_gain


def _rays(camera):
    k = camera.intrinsics
    w, h = camera.resolution
    y, x = np.ogrid[:h, :w]
    X, Y = np.broadcast_arrays((x-k.cx)/k.fx, (y-k.cy)/k.fy)
    return np.stack((X, Y, np.ones_like(X)), axis=-1).astype(np.float32)


def _rgb(self, channels, camera, rotation, rig, out, variant):
    rgb = np.stack([channels[f'rgb.{c}'].pixels for c in 'RGB'], axis=-1)
    b = rig.background
    if b is not None:
        alpha = channels['rgb.A'].pixels
        intensity = radiance_gain(b.intensity, rig.exposure_ev100)
        if b.texture is None:
            color = np.asarray(b.color, dtype=np.float32)
        else:
            rays = _rays(camera) @ rotation.T
            color = sample_texture(linear_texture(b.texture, b.layout), rays, b.rotation, b.layout)
        rgb += (1 - alpha[..., None]) * (intensity * color)
    if self.render_plan.requested_options.get(variant, {}).get('view'):
        # Multilayer OpenEXR is scene-linear regardless of Blender's view
        # settings. Apply them with Blender's own OCIO transform after
        # compositing the portable background, then return display RGB.
        self._display_rgb(rgb, camera.resolution, out)
    else:
        out[:] = np.rint(linear_to_srgb(np.clip(rgb, 0., 1.)) * 255.)


def _display_rgb(self, linear, resolution, out):
    from PIL import Image

    bpy, scene = self._bpy, self._scene
    width, height = resolution
    if self._view_image is None:
        self._view_image = bpy.data.images.new('UniEnv View Transform', width, height, alpha=True, float_buffer=True)
        self._owned.append(self._view_image)
    elif tuple(self._view_image.size) != resolution:
        self._view_image.scale(width, height)
    if self._view_rgba is None or self._view_rgba.shape[:2] != (height, width):
        # One scratch image per renderer, not one per camera or batch row.
        self._view_rgba = np.ones((height, width, 4), dtype=np.float32)
    image = self._view_image
    settings = scene.render.image_settings
    old_format, old_depth, old_mode = settings.file_format, settings.color_depth, settings.color_mode
    path = self._scratch / 'view-transform.png'
    try:
        self._view_rgba[..., :3] = linear[::-1]
        image.pixels.foreach_set(self._view_rgba.ravel())
        settings.file_format, settings.color_depth, settings.color_mode = 'PNG', '8', 'RGB'
        image.save_render(str(path), scene=scene)
        with Image.open(path) as rendered:
            out[:] = np.asarray(rendered.convert('RGB'))
    finally:
        settings.file_format, settings.color_depth, settings.color_mode = old_format, old_depth, old_mode
        path.unlink(missing_ok=True)
