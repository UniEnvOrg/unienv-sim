"""Nyx camera sensors, splats and live lighting."""

import math
from functools import lru_cache
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from uuid import uuid4
from warnings import warn

import numpy as np
import torch
from unienv_sim.scene.sample import camera_optics_from_row
from unienv_sim.scene.spec import CameraOptics, DistantLight, SpotLight
from unienv_sim.world._runtime_writes import RuntimeWriteWarning
from unienv_sim.world.light_texture import (
    _exr_module,
    linear_to_srgb,
    sample_texture,
    texture_artifact,
)
from unienv_sim.world.lighting import candela

from .._graphics import nyx_vendor
from .._native_options import nyx_settings
from .._upstream import (
    bind_nyx_dome_replacement,
    bind_nyx_pose,
    install_nyx_recon,
    nyx_render_device,
    nyx_sdk,
)
from ._adapter import CameraAdapter
from ._pinhole import _light_dict


@lru_cache(maxsize=1)
def _profile_directory():
    return TemporaryDirectory(prefix="unienv-nyx-")


def _exposure(optics, scene_ev):
    ev = scene_ev if optics.exposure_ev100 is None else optics.exposure_ev100
    aperture = optics.f_stop or 4.
    # EV100 = log2(f_stop² / shutter_seconds) at ISO 100.
    return aperture, aperture**2 * 2.**(-ev)


@lru_cache(maxsize=128)
def _nyx_profile(fov, ev, optics, far, focal_mm):
    from gs_nyx import nyx_py_sdk as nps

    profile = nps.CameraProfileAsset()
    profile.colorManagement.toneMapper = nps.EToneMapper.Off
    profile.sensor.exposure.iso = 100.
    profile.lens.optical.focusBreathing = 0.
    aperture, shutter = _exposure(optics, ev)
    profile.lens.aperture.apertureFStops = aperture
    profile.sensor.exposure.shutterSpeed = shutter
    # Unit multipliers preserve the lens circle of confusion. They are
    # build-only, so disable blur by focusing the entire clipping interval.
    profile.lens.aperture.nearBokehRadiusMultiplier = 1.
    profile.lens.aperture.farBokehRadiusMultiplier = 1.
    profile.lens.focus.focusManualDistance = optics.focus_distance or far
    profile.lens.focus.focusDepth = 0. if optics.focus_distance else 2 * far
    # A larger canvas must not shorten the physical lens and reduce blur.
    profile.sensor.sensorHeight = 2 * focal_mm * math.tan(math.radians(fov) / 2)
    profile.set_fov_y(math.radians(fov))
    path = Path(_profile_directory().name) / f"{uuid4().hex}.json"
    nps.export_camera_profile_file(str(path), profile)
    return str(path)


@lru_cache(maxsize=1)
def _nyx_white_texture():
    from PIL import Image

    path = Path(_profile_directory().name) / "white.png"
    Image.new("RGB", (16, 8), (255, 255, 255)).save(path)
    return str(path)


def _latlong_from_cross(image):
    # Match the angular sampling density of a cube face at its centre. Work
    # in strips so even a large cross does not need a full direction grid.
    size = image.shape[1] // 4
    h = math.ceil(math.pi * size / 2)
    w = 2 * h
    longitude = -2 * np.pi * ((np.arange(w) + .5) / w - .5)
    x, y = np.cos(longitude), np.sin(longitude)
    rgb = np.empty((h, w, 3), dtype=np.float32)
    for start in range(0, h, 32):
        latitude = np.pi * ((np.arange(start, min(start + 32, h)) + .5) / h)
        s = np.sin(latitude)[:, None]
        directions = np.stack((s * x, s * y, np.broadcast_to(np.cos(latitude)[:, None], (len(s), w))), axis=-1)
        rgb[start:start + len(s)] = sample_texture(image, directions, layout="cubemap")
    return rgb


def _nyx_dome_texture(texture, layout):
    texture = Path(texture).expanduser().resolve(strict=True)
    hdr = texture.suffix.lower() in {".exr", ".hdr", ".npy"}

    def write(path, rgb):
        rgb = rgb[:, ::-1] if layout == "latlong" else _latlong_from_cross(rgb)
        if hdr:
            _exr_module().File({}, {"RGB": np.ascontiguousarray(rgb)}).write(str(path))
        else:
            from PIL import Image

            Image.fromarray(np.rint(linear_to_srgb(rgb) * 255).astype(np.uint8)).save(path)

    return str(texture_artifact(texture, layout, recipe="genesis-nyx-dome-v2",
                                suffix=".exr" if hdr else ".png", write=write))


def _nyx_environment(dome, texture):
    from gs_nyx import nyx_py_sdk as nps

    env = nps.EnvironmentMapAsset()
    env.texture = texture
    env.layout = nps.EEnvMapLayout.LongLat
    env.multiplier = dome.intensity
    env.tint = nps.float3(*dome.color)
    # Nyx samples clockwise longitude. Reflect the texture once and negate
    # the SDK yaw to keep the portable positive rotation about world +Z.
    env.rotation = -math.degrees(dome.rotation)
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

class Nyx(CameraAdapter):
    name = "nyx"
    needs_calibration = True

    def __init__(self, cameras, scene, sample):
        super().__init__(cameras, scene, sample)
        # A split renderer can rebuild from retained runtime overrides.
        self._optics = {name: camera_optics_from_row(sample.values[name]["optics"][0])
                        for name in cameras.cameras if "optics" in sample.values[name]}
        self._transforms = {}
        self._set_pose = {}
        self._replace_dome = None
        self._lighting = None
        self._dome_textures = {}
        self._splat_placements = _splat_placements(scene, sample, cameras.world.render_plan.backdrop_geometry.get("splat"))

    # UPSTREAM(render.nyx.light_units)
    @staticmethod
    def _nyx_lights(rig):
        settings = [_light_dict(light) for light in rig.lights]
        for light, native in zip(rig.lights, settings):
            if isinstance(light, SpotLight):
                native.update(inner_angle=light.cone_angle*(1-light.cone_softness), outer_angle=light.cone_angle)
            if not isinstance(light, DistantLight):
                native.update(range=1.e6, intensity=candela(light))
        return settings

    def _texture(self, dome):
        if dome.texture is None:
            return _nyx_white_texture()
        key = dome.texture, dome.layout
        if key not in self._dome_textures:
            baked = Path(_nyx_dome_texture(*key))
            # Keep one URI per source alive even if the derived cache evicts it.
            path = Path(self.cameras.world._files.name) / f"dome-{len(self._dome_textures)}{baked.suffix}"
            self._dome_textures[key] = str(copyfile(baked, path))
        return self._dome_textures[key]

    def _env_maps(self, rigs):
        first = rigs[0].dome
        if first is None:
            return ()
        # The SDK uses the final map for all remaining environments.
        if all(rig.dome == first for rig in rigs):
            rigs = rigs[:1]
        return tuple(_nyx_environment(rig.dome, self._texture(rig.dome)) for rig in rigs)

    def add_camera(self, name, scene, opts):
        from gs_nyx import nyx_py_sdk as nps
        from gs_nyx_plugin.nyx_camera_options import NyxCameraOptions

        settings = nyx_settings(self.cameras.world)
        opts.update(spp=settings.get("nyx_spp", 4), denoise=settings.get("nyx_denoise", True),
                    anti_aliasing=nps.EAntiAliasing.SMAA)
        rigs = self.cameras.rig("nyx")
        rig = rigs[0]
        spec = self.cameras.cameras[name]
        self._optics.setdefault(name, spec.optics or CameraOptics())
        focal_mm = 24 * spec.intrinsics.fy / spec.resolution[1]
        opts["camera_profile"] = _nyx_profile(opts.pop("fov"), rig.exposure_ev100, self._optics[name], spec.far, focal_mm)
        if not self.native:
            vendor = nyx_vendor(settings.get("gpu_vendor"))
            opts["gpu_vendor"] = {"amd": nps.EGPUVendor.AMD, "nvidia": nps.EGPUVendor.Nvidia}.get(vendor)
            opts["lights"] = self._nyx_lights(rig)
            self._lighting = rigs
            opts["env_maps"] = self._env_maps(rigs)
            if self._splat_placements:
                # Importing NyxCameraOptions registers SDK startup with Genesis;
                # assigning a URI before that startup is unsafe before the SDK starts.
                opts["light_fields"] = _nyx_splats(self._splat_placements)
        cam = scene.add_sensor(NyxCameraOptions(**opts))
        self._set_pose[name] = bind_nyx_pose(cam)
        self.native[name] = cam

    def graphics_metadata(self, scene):
        device = nyx_render_device(next(iter(self.native.values())))
        api, family = self.cameras.world.graphics_paths[self.name]
        from ..spec import NYX

        verified = any(g.api == api and family in g.verified for g in NYX.graphics)
        return {"render_api": api, "render_device": family, "render_gpu": device.index,
                "render_hardware": torch.cuda.get_device_name(device), "render_path_verified": verified,
                "render_vendor": "AMD" if family == "amd:hip" else "NVIDIA"}

    def finalize(self, scene):
        camera = next(iter(self.native.values()))
        self._forget_frames = scene.sim.checkpoint_systems[type(camera).__name__].forget_frames
        dome = self._lighting[0].dome
        if dome is not None and dome.runtime_control:
            self._replace_dome = bind_nyx_dome_replacement(camera, scene)
            warn("Genesis Nyx runtime dome edits replace the SDK scene before the next capture; "
                 "light edits use the native setter instead. See the backend’s Sharp bits.",
                 RuntimeWriteWarning, stacklevel=3)
        if any(not b.mesh for b in self.cameras.world._soft.values()):
            install_nyx_recon(camera)

    def update_optics(self, sample):
        changes = {}
        for name in self.native.keys() & sample.values.keys():
            rows = sample.values[name].get("optics")
            if rows is not None and len(rows):
                optics = camera_optics_from_row(rows[0])
                if self._optics[name] != optics:
                    changes[name] = optics
        if not changes:
            return

        from gs_nyx import nyx_py_sdk as nps

        sdk, asset = nyx_sdk(next(iter(self.native.values())))
        prop = nps.ECameraProfileProperty
        # Scene export preserves sensor insertion order. One sync updates the
        # edited profiles for every environment, without changing any poses.
        for index, name in enumerate(self.native):
            if name not in changes:
                continue
            optics = changes[name]
            camera = asset.get_camera(index)
            override = nps.CameraProfileOverride()
            override.properties = prop.ShutterSpeed | prop.ApertureFStops | prop.FocusDistance | prop.FocusDepth
            override.apertureFStops, override.shutterSpeed = _exposure(optics, self._lighting[0].exposure_ev100)
            far = self.cameras.far(name)
            override.focusManualDistance = optics.focus_distance or far
            override.focusDepth = 0. if optics.focus_distance else 2 * far
            camera.profileOverride = override
            asset.set_camera(index, camera)
        if not sdk.sync_cameras(asset):
            raise RuntimeError("Genesis Nyx: SDK could not sync camera optics")
        self._optics.update(changes)

    def apply_lighting(self, scene, rigs):
        camera = next(iter(self.native.values()))
        # The portable Nyx rig has fixed light slots. set_light updates the
        # shared SceneAsset and invalidates every camera using the public API.
        if self._lighting[0].lights != rigs[0].lights:
            for i, settings in enumerate(self._nyx_lights(rigs[0])):
                camera.set_light(i, settings)
        if any(old.dome != new.dome for old, new in zip(self._lighting, rigs, strict=True)):
            self._replace_dome(self._env_maps(rigs))
        self._lighting = rigs

    def render(self, group, rows, data):
        cameras = self.cameras
        for name, _ in group:
            transform = cameras.transform(name, rows)
            if name not in self._transforms:
                self._transforms[name] = torch.eye(4, dtype=transform.dtype, device=transform.device).repeat(
                    cameras.world.batch_size, 1, 1)
            current = self._transforms[name]
            current[rows] = transform
            self._set_pose[name](current)
        # The batched pose hook bypasses invalidation. Refresh once after all
        # writes: the first read renders the entire array, even on the same tick.
        self._forget_frames()
        for name, _ in group:
            # Sensor.read returns an owned copy, independent of Vulkan storage.
            data[name]["rgb"] = cameras.pack(name, "rgb", "nyx", self.native[name].read().rgb[..., :3], rows)
