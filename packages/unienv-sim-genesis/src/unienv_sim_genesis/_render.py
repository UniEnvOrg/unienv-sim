"""Camera and light bindings shared by the fused and stand-alone Genesis render roles."""
import logging
import math
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MethodType
from weakref import WeakSet

import genesis as gs
import numpy as np
import torch

from genesis.utils.geom import quat_to_R
from unienv_sim.scene.spec import DistantLight, SpotLight
from unienv_sim.world.graphics import GraphicsUnavailable
from unienv_sim.world.light_texture import generated_texture, linear_texture, linear_to_srgb
from unienv_sim.world.lighting import candela, diffuse_gain, direction, radiance_gain
from unienv_sim.state import fields as f
from unienv_sim.world.pipeline import _output_spec
from unienv_sim.world.segmentation import SEG_OUTPUTS

from ._segmentation import Segmentation
from .spec import BACKEND


_LOG = logging.getLogger(__name__)
# Madrona and offscreen raster share the EGL display in this process. A
# different SimWorld alone does not isolate them; a separate host process does.
_LIVE_EGL_RASTERS = WeakSet()
_MADRONA_REBUILD_WARN_AFTER = 8
_MADRONA_RETENTION_MIB = 96  # observed with gs-madrona 0.0.10 on an RTX 3080


def _light_dict(light):
    return dict(type="directional" if isinstance(light, DistantLight) else
                "spot" if isinstance(light, SpotLight) else "point", pos=tuple(light.pose.position),
                dir=tuple(direction(light.pose)), color=light.color,
                intensity=light.illuminance if isinstance(light, DistantLight) else light.power,
                shadow=light.cast_shadows)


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


def _clear_depth(near, far):
    # Genesis 1.4.6 linearizes the cleared depth-buffer sample (1) for
    # both raster paths using float32, so the result need not equal far.
    n, f = np.float32(near), np.float32(far)
    return np.float32(2.) * (n * f) / (f + n - (f - n))


def _geometric_normals(depth, rays):
    """Normals of the visible triangles, from one-sided optical-depth derivatives.

    Native normal passes shade interpolated vertex normals and quantize to
    RGB8. They disagree with the geometric surface even inside a cube face.
    Pick the nearer same-surface neighbor independently on each axis; do not
    cross a background or depth discontinuity at a silhouette.
    """
    h, w = depth.shape[-2:]
    if min(h, w) < 2:
        return torch.full((*depth.shape, 3), torch.nan, dtype=depth.dtype, device=depth.device)
    valid = torch.isfinite(depth)
    points = rays * depth.masked_fill(~valid, 0.)[..., None]

    def tangent(dim):
        prev, nex = depth.roll(1, dim), depth.roll(-1, dim)
        left, right = valid.roll(1, dim), valid.roll(-1, dim)
        left.select(dim, 0).fill_(False)
        right.select(dim, -1).fill_(False)
        # Exclude neighbors across a substantial jump; otherwise choose the
        # smaller depth difference to reduce mixing across triangle edges.
        tol = .08 * depth
        dp, dn = (prev - depth).abs(), (nex - depth).abs()
        left, right = left & (dp <= tol), right & (dn <= tol)
        use_right = right & (~left | (dn <= dp))
        pdim = dim - 1
        vec = torch.where(use_right[..., None], points.roll(-1, pdim) - points, points - points.roll(1, pdim))
        return vec, left | right

    dx, vx = tangent(-1)
    dy, vy = tangent(-2)
    n = torch.linalg.cross(dy, dx)
    length = torch.linalg.vector_norm(n, dim=-1)
    n = n / length.clamp_min(torch.finfo(depth.dtype).tiny)[..., None]
    return n.masked_fill(~(valid & vx & vy & (length > 0))[..., None], torch.nan)


class Cameras:
    def __init__(self, world, scene, sample):
        self.world = world
        self._nyx_transforms = {}
        self._geometry_dirty = True
        self._uploaded_poses = set()
        self._pixel_maps = {}
        self._normal_rays = {}
        cap = BACKEND.render.capabilities
        self.routes = {c.name: {(key, v) for key, v in getattr(world, "_render_routes", {}).get(c.name, ())
                                if key != "rgb_debug"} for c in scene.cameras}
        self.cameras = {c.name: c for c in scene.cameras if self.routes[c.name]}
        self.variants = {v for route in self.routes.values() for _, v in route}
        self.segmentation = Segmentation(world, self.routes)
        if any(world.device.type not in cap.variants.get(v, cap).output_devices for v in self.variants):
            raise ValueError(f"Genesis renderer variants {sorted(self.variants)} cannot run on {world.device}")
        self.rigs = {variant: world.lighting(variant).at(sample) for variant in self.variants}
        self._pending_rigs = {}
        self._batch_rebuilds = 0
        self.splat_placements = (_splat_placements(scene, sample, getattr(world, "_backdrop_geometry", {}).get("splat"))
                                 if "nyx" in self.variants else ())
        self.pose = {name: world._array(sample.values[name]["pose"]) for name in self.cameras}
        self._native = {}
        self.metadata = {}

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
    def _batch_lights(rig):
        for light in rig.lights:
            directional = isinstance(light, DistantLight)
            # Native attenuation is 1/(1+a*r²), approximating inverse square outside
            # a 1 cm source singularity.
            a = 1.e4
            gain = diffuse_gain(light.illuminance if directional else a*candela(light), rig.exposure_ev100)
            yield dict(pos=light.pose.position, dir=direction(light.pose), color=light.color, intensity=gain,
                       directional=directional, castshadow=light.cast_shadows,
                       cutoff=light.cone_angle if isinstance(light, SpotLight) else 180., attenuation=0. if directional else a)

    @staticmethod
    def _nyx_lights(rig):
        settings = [_light_dict(light) for light in rig.lights]
        for light, native in zip(rig.lights, settings):
            if isinstance(light, SpotLight):
                native.update(inner_angle=light.cone_angle*(1-light.cone_softness), outer_angle=light.cone_angle)
            if not isinstance(light, DistantLight):
                native.update(range=1.e6, axis_cd=candela(light))
        return settings

    @staticmethod
    def _raster_shadows(rig):
        # Upstream toggles all native directional light shadows together.
        distant = [l for l in rig.lights if isinstance(l, DistantLight)] if rig is not None else []
        return bool(distant) and len(distant) == len(rig.lights) and all(l.cast_shadows for l in distant)

    def scene_kwargs(self):
        rig = self.rigs.get("raster")
        vis = gs.options.VisOptions(split_envs=True, segmentation_level=self.segmentation.native_level,
                                    shadow=self._raster_shadows(rig), **self._raster_options(rig))
        renderer = gs.renderers.BatchRenderer(use_rasterizer=True) if "batch" in self.variants else gs.renderers.Rasterizer()
        return dict(vis_options=vis, renderer=renderer)

    def add(self, scene):
        if "batch" in self.rigs:
            for light in self._batch_lights(self.rigs["batch"]):
                scene.add_light(**light)
        camera_opts = {}
        for name, spec in self.cameras.items():
            intr = spec.intrinsics
            if isinstance(intr, str):
                raise ValueError(f"Genesis camera {name!r} requires explicit Intrinsics, not a preset")
            w, h = spec.resolution
            if (not np.isfinite([intr.fx, intr.fy, intr.cx, intr.cy, spec.near, spec.far]).all()
                    or min(intr.fx, intr.fy, spec.near) <= 0 or spec.far <= spec.near):
                raise ValueError(f"Invalid intrinsics or clipping planes for Genesis camera {name!r}")
            for variant in sorted({v for _, v in self.routes[name]}):
                centered = np.allclose((intr.fx, intr.cx, intr.cy), (intr.fy, w / 2, h / 2), rtol=0., atol=1e-8)
                if centered or variant == "raster":
                    camera_opts[name, variant] = w, h, intr.fy
                else:
                    # Native batch/Nyx expose only a centered square-pixel FOV. Render
                    # a wider centered pinhole, then select the rays for the calibrated
                    # image. Use nearest-neighbor for every pass to avoid blending IDs
                    # or depth at silhouettes; supersampling bounds the projection error.
                    focal = 2 * max(intr.fx, intr.fy)
                    ww = math.ceil(2 * focal * max(abs(intr.cx), abs(w - intr.cx)) / intr.fx)
                    hh = math.ceil(2 * focal * max(abs(intr.cy), abs(h - intr.cy)) / intr.fy)
                    if max(ww, hh) > 8192 or ww * hh > 32 * w * h:
                        raise ValueError(f"Genesis {variant} calibrated canvas for {name!r} would be {ww}x{hh}")
                    camera_opts[name, variant] = ww, hh, focal
        batch_size = tuple(max(c[i] for (n, v), c in camera_opts.items() if v == "batch") for i in range(2)) \
            if "batch" in self.variants else None
        nyx_lighting_set = False
        for (name, variant), (ww, hh, focal) in camera_opts.items():
            spec = self.cameras[name]
            if variant == "batch":
                ww, hh = batch_size
            if variant != "raster":
                self._calibrate(name, variant, ww, hh, focal)
            if ("normals", variant) in self.routes[name]:
                self._normal_rays[name, variant] = self._rays(name, variant, ww, hh, focal)
            opts = dict(res=(ww, hh), fov=math.degrees(2 * math.atan(hh / (2 * focal))), near=spec.near, far=spec.far)
            if variant == "nyx":
                from gs_nyx_plugin.nyx_camera_options import NyxCameraOptions

                settings = {**self.world.options, **getattr(self.world, "render_options", {})}
                opts.update(spp=settings.get("nyx_spp", 4), denoise=settings.get("nyx_denoise", True))
                rig = self.rigs["nyx"]
                opts["camera_profile"] = _nyx_profile(opts.pop("fov"), rig.exposure_ev100)
                if not nyx_lighting_set:
                    opts["lights"] = self._nyx_lights(rig)
                    if rig.dome is not None:
                        opts["env_maps"] = (_nyx_environment(rig.dome),)
                    if self.splat_placements:
                        # Importing NyxCameraOptions registers SDK startup with Genesis;
                        # assigning a URI before that startup is unsafe in gs-nyx 0.1.9.
                        opts["light_fields"] = _nyx_splats(self.splat_placements)
                    nyx_lighting_set = True  # the sensor manager shares lights and fields across cameras
                cam = scene.add_sensor(NyxCameraOptions(**opts))
                cam._convert_light_dict_to_asset = MethodType(_nyx_light_converter(type(cam)._convert_light_dict_to_asset), cam)
            else:
                cam = scene.add_camera(**opts, debug=variant == "raster" and "batch" in self.variants)
            self._native[name, variant] = cam

    def _calibrate(self, name, variant, ww, hh, focal):
        spec = self.cameras[name]
        w, h = spec.resolution
        k = spec.intrinsics
        if (ww, hh) == (w, h) and (k.fx, k.fy, k.cx, k.cy) == (focal, focal, w / 2, h / 2):
            return
        x = np.floor((np.arange(w) + .5 - k.cx) * focal / k.fx + ww / 2).astype(np.int64)
        y = np.floor((np.arange(h) + .5 - k.cy) * focal / k.fy + hh / 2).astype(np.int64)
        self._pixel_maps[name, variant] = (torch.as_tensor(y.clip(0, hh - 1), device=self.world.device),
                                          torch.as_tensor(x.clip(0, ww - 1), device=self.world.device))

    def _rays(self, name, variant, ww, hh, focal):
        spec = self.cameras[name]
        w, h = spec.resolution
        xc = torch.arange(w, dtype=torch.float32, device=self.world.device) + .5
        yc = torch.arange(h, dtype=torch.float32, device=self.world.device) + .5
        if variant == "raster":
            k = spec.intrinsics
            x, y = (xc - k.cx) / k.fx, (yc - k.cy) / k.fy
        else:
            pixels = self._pixel_maps.get((name, variant))
            if pixels is not None:
                iy, ix = pixels
                xc, yc = ix.to(torch.float32) + .5, iy.to(torch.float32) + .5
            x, y = (xc - ww / 2) / focal, (yc - hh / 2) / focal
        rx, ry = torch.broadcast_tensors(x[None, :], y[:, None])
        return torch.stack((rx, ry, torch.ones_like(rx)), dim=-1)

    def finalize(self, scene):
        from unienv_sim.world._gl_loader import gl_driver_metadata
        from unienv_sim.world.graphics import cuda_metadata

        for variant in self.variants - {"raster"}:
            self.metadata[variant] = cuda_metadata(self.world.graphics_paths[variant][0], self.world.device)
        if "raster" in self.variants:
            raster = scene.visualizer.rasterizer._renderer
            restore = raster.save_current_context()
            raster.make_current()
            try:
                self.metadata["raster"] = gl_driver_metadata(self.world.graphics_paths["raster"][0])
            finally:
                raster.make_uncurrent()
                if restore is not None:
                    restore()
            if self.world._soft and self.world.batch_size > 1:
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
        for (name, variant), camera in self._native.items():
            if variant == "raster":
                # Genesis exposes a vertical FOV only; its rasterizer itself accepts a calibrated
                # pinhole projection. Keep the stock pose/near/far and replace just the projection.
                from genesis.ext.pyrender import IntrinsicsCamera

                intr = self.cameras[name].intrinsics
                raster = scene.visualizer.rasterizer
                context = scene.visualizer.context
                context.remove_node(raster._camera_nodes[camera.uid])
                raster._camera_nodes[camera.uid] = context.add_node(
                    IntrinsicsCamera(intr.fx, intr.fy, intr.cx, intr.cy, camera.near, camera.far))
        if "nyx" in self.variants and any(not b.mesh for b in self.world._soft.values()):
            from ._soft import update_nyx_recon

            camera = next(cam for (_, variant), cam in self._native.items() if variant == "nyx")
            renderer = camera._shared_metadata.renderer
            renderer._unienv_recon_warned = set()
            renderer._update_recon_slot = MethodType(update_nyx_recon, renderer)
        self.segmentation.finalize(scene.visualizer)
        if self.metadata.get("raster", {}).get("render_api") == "opengl-egl":
            _LIVE_EGL_RASTERS.add(self)

    def release(self):
        _LIVE_EGL_RASTERS.discard(self)

    def geometry_changed(self):
        self._geometry_dirty = True

    def update(self, sample, rows):
        for name in self.cameras.keys() & sample.values.keys():
            self.pose[name][rows] = self.world._array(sample.values[name]["pose"])
            self._uploaded_poses.difference_update((name, variant) for variant in self.variants)

    def update_lighting(self, sample):
        # A renderer instance can serve multiple variants. Defer applying a
        # rig until that variant is actually requested; a raster read should
        # not pay for rebuilding idle Madrona or Nyx buffers.
        for variant, current in self.rigs.items():
            rig = self.world.lighting(variant).at(sample)
            if rig == current:
                self._pending_rigs.pop(variant, None)
            else:
                self._pending_rigs[variant] = rig

    def _apply_lighting(self, variant):
        if variant not in self._pending_rigs:
            return
        rig = self._pending_rigs[variant]
        if variant == "raster":
            self._update_raster(self.world.native, rig)
        elif variant == "batch":
            self._update_batch(self.world.native, rig)
        else:
            self._update_nyx(rig)
        self.rigs[variant] = rig
        del self._pending_rigs[variant]

    def _update_raster(self, scene, rig):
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

    def _update_batch(self, scene, rig):
        if _LIVE_EGL_RASTERS:
            raise GraphicsUnavailable("Genesis Madrona (batch) runtime lighting cannot rebuild while a Genesis EGL raster "
                                      "renderer is open in the same process (EGL_BAD_CONTEXT). Use static batch lighting "
                                      "or put Madrona and raster in separate simulator host processes.")
        # Madrona 0.0.10 takes lights only at initialization. Rebuild the
        # renderer's native buffers while keeping Genesis physics and cameras.
        renderer = scene.visualizer.batch_renderer
        renderer.destroy()
        for light in self._batch_lights(rig):
            renderer.add_light(**light)
        from ._madrona_cache import madrona_kernel_cache

        with madrona_kernel_cache(self.world.device):
            renderer.build()
        renderer.reset()
        self._batch_rebuilds += 1
        if self._batch_rebuilds == _MADRONA_REBUILD_WARN_AFTER:
            _LOG.warning("Genesis Madrona: %d runtime lighting rebuilds. gs-madrona 0.0.10 retained about %d MiB "
                         "of GPU memory per rebuild in our RTX 3080 probe; monitor process VRAM and restart the "
                         "renderer host before memory runs low.", self._batch_rebuilds, _MADRONA_RETENTION_MIB)

    def _update_nyx(self, rig):
        # gs-nyx 0.1.9 has no setter for a live light or environment asset.
        # Reuse the exporter and geometry, and reload only the renderer's scene.
        camera = next(cam for (_, variant), cam in self._native.items() if variant == "nyx")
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
        torch.cuda.current_stream(self.world.device).synchronize()
        meta.image_cache.clear()
        renderer._release_interop_buffers()
        renderer.unload_scene()
        renderer._renderer.load_scene_from_file(path)
        renderer._allocate_scene_buffers(exporter._entity_uuid_pairs)
        for sensor in meta.sensors:
            meta.image_cache[sensor._idx] = renderer.camera_image(sensor._camera_idx)
        meta.last_render_timestep = -1

    def _transform(self, name, rows):
        spec = self.cameras[name]
        pose = self.pose[name][rows]
        if spec.mount is not None:
            pose = self.world._mounted_camera(spec.mount, pose, rows)
        # The contract is OpenCV (right, down, forward); Genesis uses OpenGL.
        matrix = torch.zeros((len(rows), 4, 4), dtype=pose.dtype, device=pose.device)
        matrix[:, :3, :3] = quat_to_R(pose[:, 3:]) * pose.new_tensor((1., -1., -1.))
        matrix[:, :3, 3] = pose[:, :3]
        matrix[:, 3, 3] = 1
        return matrix

    def _pack(self, name, key, variant, image, rows, *, host_rows=None, mixed=False):
        shape, dtype = _output_spec(self.cameras[name], key, self.world.backend)
        packed_on_host = False
        if isinstance(image, np.ndarray):
            if image.ndim == len(shape):  # offscreen GL squeezes one rendered environment
                image = image[None]
            if host_rows is not None:
                # EGL already read back the batch. Do not upload unrelated
                # rows, including a potentially large decoded ID image.
                image = image[host_rows]
                packed_on_host = True
            image = np.ascontiguousarray(image)
        value = torch.as_tensor(image, device=self.world.device)
        if value.ndim == len(shape):
            value = value[None]
        if not packed_on_host and len(rows) != self.world.batch_size:
            value = value[rows]
        pixels = self._pixel_maps.get((name, variant))
        if pixels is not None:
            y, x = pixels
            value = value[:, y[:, None], x]
        if key == "depth":
            spec = self.cameras[name]
            clear = float(_clear_depth(spec.near, spec.far))
            value = value.masked_fill((value - clear).abs() <= abs(clear) * 2e-7, float("inf"))
        if key in SEG_OUTPUTS:
            value = self.segmentation.pack(variant, key[4:], value, mixed=mixed)
        return value.to(dtype)

    def render(self, requests, rows):
        data = {name: {} for name in requests}
        pending = {"raster": [], "batch": [], "nyx": []}
        for name, keys in requests.items():
            for key, variant in keys.items():
                if (key, variant) not in self.routes[name]:
                    raise ValueError(f"Genesis camera {name!r} did not enable {variant}.{key}")
                if not len(rows):
                    shape, dtype = _output_spec(self.cameras[name], key, self.world.backend)
                    data[name][key] = torch.empty((0, *shape), dtype=dtype, device=self.world.device)
            if len(rows):
                for variant in set(keys.values()):
                    pending[variant].append((name, {key for key, val in keys.items() if val == variant}))
        for variant, group in pending.items():
            if not group:
                continue
            self._apply_lighting(variant)
            host_rows = rows.cpu().numpy() if variant == "raster" and len(rows) != self.world.batch_size else None
            by_name = {name: self._native[name, variant] for name, _ in group}
            for name, camera in by_name.items():
                static = variant != "nyx" and self.cameras[name].mount is None
                if static and (name, variant) in self._uploaded_poses:
                    continue
                # Stage every row once, even on the first sparse request:
                # native sensors can render all rows/cameras in a single pass.
                upload_rows = self.world._rows(None) if static else rows
                transform = self._transform(name, upload_rows)
                if variant == "nyx":
                    if name not in self._nyx_transforms:
                        self._nyx_transforms[name] = torch.eye(4, dtype=transform.dtype, device=transform.device).repeat(
                            self.world.batch_size, 1, 1)
                    current = self._nyx_transforms[name]
                    current[upload_rows] = transform
                    camera._apply_camera_transform(current)
                else:
                    camera.set_pose(transform=transform.cpu().numpy(), envs_idx=None if static else rows.cpu().numpy())
                if static:
                    self._uploaded_poses.add((name, variant))
            if variant == "nyx" and self._geometry_dirty:
                # Portable writes may change poses without advancing the
                # simulation tick. Refresh the visual buffers before read().
                self.world.native.visualizer.update_visual_states(force_render=True)
                self._geometry_dirty = False
            # Madrona renders the whole camera batch once. Reuse the cached
            # passes, with per-camera palette mapping when levels differ.
            union = set().union(*(want for _, want in group)) if variant == "batch" else set()
            if "normals" in union:
                union.add("depth")
            batch_seg = union & SEG_OUTPUTS
            mixed = len(batch_seg) > 1
            batch_level = "mixed" if mixed else next((key[4:] for key in batch_seg), None)
            for i, (name, want) in enumerate(group):
                cam = by_name[name]
                if variant == "nyx":
                    # Never lend CUDA interop storage to callers: a lighting
                    # edit can release it on the very next render.
                    data[name]["rgb"] = self._pack(name, "rgb", variant, cam.read().rgb[..., :3], rows).clone()
                    continue
                seg = next(iter(want & SEG_OUTPUTS), None)
                passes = union if variant == "batch" and i == 0 else want
                level = batch_level if variant == "batch" else seg[4:] if seg else None
                with self.segmentation.use(variant, level):
                    rgb, depth, ids, _ = cam.render(rgb="rgb" in passes, depth=bool({"depth", "normals"} & passes),
                                                   segmentation=bool(passes & SEG_OUTPUTS),
                                                   force_render=i == 0 or variant != "batch")
                for key, image in (("rgb", rgb), ("depth", depth), (seg, ids)):
                    if key in want:
                        data[name][key] = self._pack(name, key, variant, image, rows, host_rows=host_rows, mixed=mixed)
                if "normals" in want:
                    packed = data[name].get("depth")
                    if packed is None:
                        packed = self._pack(name, "depth", variant, depth, rows, host_rows=host_rows)
                    data[name]["normals"] = _geometric_normals(packed, self._normal_rays[name, variant])
        return data
