"""Nyx camera sensors, splats and live lighting."""

from functools import lru_cache
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MethodType

from weakref import proxy

import numpy as np
import torch

from unienv_sim.scene.spec import DistantLight, SpotLight
from unienv_sim.world.light_texture import generated_texture, linear_texture
from unienv_sim.world.lighting import candela

from ._pinhole import _light_dict


@lru_cache(maxsize=1)
def _profile_directory():
    return TemporaryDirectory(prefix="unienv-nyx-")


@lru_cache(maxsize=128)
def _nyx_profile(fov, ev):
    from gs_nyx import nyx_py_sdk as nps

    profile = nps.CameraProfileAsset()
    profile.set_fov_y(math.radians(fov))
    profile.colorManagement.toneMapper = nps.EToneMapper.Off
    # EV100 = log2(f_stop² / shutter_seconds) at ISO 100.
    profile.lens.aperture.apertureFStops = 4.
    profile.sensor.exposure.iso = 100.
    profile.sensor.exposure.shutterSpeed = 16. * 2.**(-ev)
    path = Path(_profile_directory().name) / f"{fov.hex()}_{float(ev).hex()}.json"
    nps.export_camera_profile_file(str(path), profile)
    return str(path)


def _nyx_light_converter(converter):
    from gs_nyx import nyx_py_sdk as nps

    def convert(self, settings):
        light = converter(self, settings)
        if settings["type"] in ("point", "spot"):
            # Use explicit on-axis candela. The SDK's Lumen conversion is not
            # a reliable normalization for the cone profile in this release.
            light.unit = nps.ELightUnit.Candela
            light.intensity = settings["axis_cd"]
        return light
    return convert


@lru_cache(maxsize=1)
def _nyx_white_texture():
    from PIL import Image

    path = Path(_profile_directory().name) / "white.png"
    Image.new("RGB", (16, 8), (255, 255, 255)).save(path)
    return str(path)


def _nyx_environment(dome):
    from gs_nyx import nyx_py_sdk as nps

    env = nps.EnvironmentMapAsset()
    if dome.texture is None:
        env.texture = _nyx_white_texture()
    elif Path(dome.texture).suffix.lower() == ".npy":
        env.texture = generated_texture(linear_texture(dome.texture, dome.layout))
    else:
        env.texture = str(Path(dome.texture).expanduser().resolve(strict=True))
    env.layout = nps.EEnvMapLayout.LongLat if dome.layout == "latlong" else nps.EEnvMapLayout.HorizontalCross
    env.multiplier = dome.intensity
    env.tint = nps.float3(*dome.color)
    env.rotation = math.degrees(dome.rotation)
    return env


def _splat_placements(scene, sample, backdrop=None):
    placements = []
    for spec in (*scene.splats, *((backdrop,) if backdrop is not None else ())):
        poses = (np.array([[*spec.pose.position, *spec.pose.quat]], dtype=float) if spec is backdrop
                 else np.array(sample.values[spec.name]["pose"], dtype=float, copy=True))
        if not np.isfinite(poses).all():
            raise ValueError(f"genesis.nyx splat {spec.name!r}: pose must be finite")
        quat = poses[:, 3:]
        norm = np.linalg.norm(quat, axis=-1, keepdims=True)
        if not (np.isfinite(norm) & (norm > 0)).all():
            raise ValueError(f"genesis.nyx splat {spec.name!r}: pose quaternion must be nonzero")
        quat /= norm
        if not (np.all(poses[:, :3] == poses[0, :3]) and
                np.all(np.all(quat == quat[0], axis=1) | np.all(quat == -quat[0], axis=1))):
            raise ValueError(f"genesis.nyx splat {spec.name!r}: a single build-time pose is shared by all environments; "
                             "per-environment placement is not supported")
        path = Path(spec.file).expanduser()
        if path.suffix.lower() not in {".ply", ".spz"}:
            raise ValueError(f"genesis.nyx splat {spec.name!r}: expected a 3DGS PLY or SPZ file, got {path}")
        if not path.is_file():
            raise ValueError(f"genesis.nyx splat {spec.name!r}: file not found: {path}")
        placements.append((str(path.resolve()), poses[0, :3], quat[0]))
    return placements


def _nyx_splats(placements):
    from gs_nyx import nyx_py_sdk as nps

    fields = []
    for path, position, (w, x, y, z) in placements:
        field = nps.LightFieldAsset()
        field.uuid = nps.generate_uuid()
        field.type = nps.ELightFieldType.GaussianField
        field.uri = path
        field.position = nps.float3_z_up_to_y_up_a(nps.float3(*position))
        rotation = nps.quaternion(x, y, z, w)
        # Nyx converts PLY vertices to its internal basis on import. SPZ v2
        # enters unchanged, so it also needs the local Z-up -> native rotation.
        if Path(path).suffix.lower() == ".spz":
            field.rotation = nps.quaternion_mul(nps.quaternion(-.5, -.5, -.5, .5), rotation)
        else:
            field.rotation = nps.quaternion_z_up_to_y_up_a(rotation)
        field.scale = nps.float3(1., 1., 1.)
        field.tint = nps.float3(1., 1., 1.)
        fields.append(field)
    return tuple(fields)

class Nyx:
    needs_calibration = True

    def __init__(self, cameras, scene, sample):
        self.cameras = proxy(cameras)
        self.native = {}
        self._transforms = {}
        self._geometry_dirty = True
        self._splat_placements = _splat_placements(scene, sample, getattr(cameras.world, "_backdrop_geometry", {}).get("splat"))

    @staticmethod
    def _nyx_lights(rig):
        settings = [_light_dict(light) for light in rig.lights]
        for light, native in zip(rig.lights, settings):
            if isinstance(light, SpotLight):
                native.update(inner_angle=light.cone_angle*(1-light.cone_softness), outer_angle=light.cone_angle)
            if not isinstance(light, DistantLight):
                native.update(range=1.e6, axis_cd=candela(light))
        return settings

    def add_camera(self, name, scene, opts):
        from gs_nyx_plugin.nyx_camera_options import NyxCameraOptions

        settings = {**self.cameras.world.options, **getattr(self.cameras.world, "render_options", {})}
        opts.update(spp=settings.get("nyx_spp", 4), denoise=settings.get("nyx_denoise", True))
        rig = self.cameras.rig("nyx")
        opts["camera_profile"] = _nyx_profile(opts.pop("fov"), rig.exposure_ev100)
        if not self.native:
            opts["lights"] = self._nyx_lights(rig)
            if rig.dome is not None:
                opts["env_maps"] = (_nyx_environment(rig.dome),)
            if self._splat_placements:
                # Importing NyxCameraOptions registers SDK startup with Genesis;
                # assigning a URI before that startup is unsafe in gs-nyx 0.1.9.
                opts["light_fields"] = _nyx_splats(self._splat_placements)
        cam = scene.add_sensor(NyxCameraOptions(**opts))
        cam._convert_light_dict_to_asset = MethodType(_nyx_light_converter(type(cam)._convert_light_dict_to_asset), cam)
        self.native[name] = cam

    def finalize(self):
        if not any(not b.mesh for b in self.cameras.world._soft.values()):
            return
        from .._soft import update_nyx_recon

        camera = next(iter(self.native.values()))
        renderer = camera._shared_metadata.renderer
        renderer._unienv_recon_warned = set()
        renderer._update_recon_slot = MethodType(update_nyx_recon, renderer)

    def apply_lighting(self, scene, rig):
        # gs-nyx 0.1.9 has no setter for a live light or environment asset.
        # Reuse the exporter and geometry, and reload only the renderer's scene.
        camera = next(iter(self.native.values()))
        meta = camera._shared_metadata
        exporter, renderer = meta.scene_exporter, meta.renderer
        lights = [camera._convert_light_dict_to_asset(light) for light in self._nyx_lights(rig)]
        envs = [_nyx_environment(rig.dome)] if rig.dome is not None else []
        asset = exporter._scene_asset
        asset.light_resize(len(lights))
        asset.env_map_resize(len(envs))
        exporter._lights, exporter._env_maps = lights, envs
        exporter._build_lights()
        exporter._build_env_maps()
        path = renderer._scene_file_path
        exporter.export_to_file(path)
        # Drop CUDA imports before freeing the scene buffers. Leave the SDK
        # and its device running, including when raster shares this world.
        torch.cuda.current_stream(self.cameras.world.device).synchronize()
        meta.image_cache.clear()
        renderer._release_interop_buffers()
        renderer.unload_scene()
        renderer._renderer.load_scene_from_file(path)
        renderer._allocate_scene_buffers(exporter._entity_uuid_pairs)
        for sensor in meta.sensors:
            meta.image_cache[sensor._idx] = renderer.camera_image(sensor._camera_idx)
        meta.last_render_timestep = -1

    def geometry_changed(self):
        self._geometry_dirty = True

    def invalidate_pose(self, name):
        # Nyx uploads the requested rows every draw (even unmounted cameras).
        pass

    def render(self, group, rows, data):
        cameras = self.cameras
        for name, _ in group:
            transform = cameras.transform(name, rows)
            if name not in self._transforms:
                self._transforms[name] = torch.eye(4, dtype=transform.dtype, device=transform.device).repeat(
                    cameras.world.batch_size, 1, 1)
            current = self._transforms[name]
            current[rows] = transform
            self.native[name]._apply_camera_transform(current)
        if self._geometry_dirty:
            # Writes can change poses without advancing the native render tick.
            cameras.world.native.visualizer.update_visual_states(force_render=True)
            self._geometry_dirty = False
        for name, _ in group:
            # A later lighting edit can release Nyx's CUDA interop storage.
            data[name]["rgb"] = cameras.pack(name, "rgb", "nyx", self.native[name].read().rgb[..., :3], rows).clone()
