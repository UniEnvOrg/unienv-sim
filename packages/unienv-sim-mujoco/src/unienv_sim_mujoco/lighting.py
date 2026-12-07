"""Shared MJCF light and cubemap bindings for MuJoCo and its Warp renderer."""
from functools import lru_cache

import numpy as np
from unienv_sim.scene.spec import DistantLight, SpotLight
from unienv_sim.world.light_texture import (
    cube_directions,
    linear_texture,
    sample_texture,
)
from unienv_sim.world.lighting import (
    candela,
    diffuse_gain,
    light_kind,
    radiance_gain,
    spot_exponent,
)

from .model import mj


def light_args(light):
    return dict(type={"distant": mj.mjtLightType.mjLIGHT_DIRECTIONAL, "point": mj.mjtLightType.mjLIGHT_POINT,
                      "spot": mj.mjtLightType.mjLIGHT_SPOT}[light_kind(light)], castshadow=light.cast_shadows,
                diffuse=(0., 0., 0.), specular=(0., 0., 0.), ambient=(0., 0., 0.), intensity=1.,
                attenuation=(0., 0., 1.) if not isinstance(light, DistantLight) else (1., 0., 0.),
                **(dict(cutoff=light.cone_angle, exponent=spot_exponent(light.cone_angle, light.cone_softness),
                        softness=light.cone_softness) if isinstance(light, SpotLight) else {}))


def unitless_rgb(light, ev):
    intensity = light.illuminance if isinstance(light, DistantLight) else candela(light)
    return np.asarray(light.color) * diffuse_gain(intensity, ev)


def ambient_rgb(dome, ev):
    return np.asarray(dome.color) * radiance_gain(dome.intensity, ev) if dome is not None else np.zeros(3)


def cube_rgb(path, layout, rotation, size, *, classic_axes):
    a = (np.arange(size) + .5) * (2 / size) - 1
    u, v = np.meshgrid(a, a)
    dirs = cube_directions(u, v).transpose(0, 2, 3, 1)
    if classic_axes:
        # Classic GL and MJWarp share a Y-up cubemap space (x,z,-y).
        dirs = dirs[..., (0, 2, 1)] * (1, -1, 1)
    return sample_texture(linear_texture(path, layout), dirs, rotation, layout)


@lru_cache(maxsize=32)
def _skybox(color, texture, layout, rotation, gain, size, classic_axes):
    if color is not None:
        rgb = np.broadcast_to(color, (6, size, size, 3))
    else:
        rgb = cube_rgb(texture, layout, rotation, size, classic_axes=classic_axes)
    rgb = rgb * gain
    rgb.flags.writeable = False
    return rgb


def skybox_radiance(background, ev, *, size, classic_axes):
    if background is None:
        return _skybox((0., 0., 0.), None, "latlong", 0., 1., size, classic_axes)
    return _skybox(background.color, background.texture, background.layout, background.rotation,
                   radiance_gain(background.intensity, ev), size, classic_axes)


@lru_cache(maxsize=32)
def _skybox_pixels(color, texture, layout, rotation, gain, size, classic_axes):
    rgb = _skybox(color, texture, layout, rotation, gain, size, classic_axes)
    encoded = np.rint(np.clip(rgb, 0., 1.) * 255.).astype(np.uint8)
    encoded.flags.writeable = False
    return encoded


def skybox_pixels(background, ev, *, size, classic_axes):
    if background is None:
        return _skybox_pixels((0., 0., 0.), None, "latlong", 0., 1., size, classic_axes)
    return _skybox_pixels(background.color, background.texture, background.layout, background.rotation,
                          radiance_gain(background.intensity, ev), size, classic_axes)
