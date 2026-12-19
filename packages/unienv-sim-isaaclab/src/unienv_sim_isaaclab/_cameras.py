"""Isaac Lab tiled cameras with calibrated projection and portable labels."""
import ast
import math
import warnings
from dataclasses import replace

import numpy as np

import torch
from pxr import Gf, Sdf, UsdGeom, UsdLux, UsdShade

from unienv_sim import DiskLight, DistantLight, PointLight, RectLight, SpotLight
from unienv_sim.scene.lighting_math import saturation_luminance
from unienv_sim.state.kinematics import rotate, compose_pose
from unienv_sim.world.light_texture import linear_to_srgb
from unienv_sim.world.lighting import candela, diffuse_gain, direction, radiance_gain
from unienv_sim.world.plans import hidden_camera_assets
from unienv_sim.world.segmentation import GEOMETRIC_LEVELS, NativeUsdLabels

from ._binding import xyzw
from ._lens import ftheta_coefficients
from ._lighting import dome_strategy, ovrtx_light_partitions
from ._usd import set_pose

_SEG = "semantic_segmentation"
_OUTPUTS = {"rgb": "rgb", "depth": "distance_to_image_plane", "range": "distance_to_camera", "normals": "normals"}
_OUTPUTS.update({f"seg_{level}": _SEG for level in GEOMETRIC_LEVELS})


def _label_type(level):
    return f"unienv_{level}"


# Native RTX camera defaults: 20 ms exposure, f/5, ISO 100, zero EV offset,
# responsivity 1.10267091. UsdGeomCamera::ComputeLinearExposureScale is
# responsivity * time * (ISO/100) * 2**offset / fStop**2.
# https://nvidia-omniverse.github.io/ovrtx/0.7.0/sensors/cameras/usd_camera_attributes.html#exposure
_RTX_CAMERA_LINEAR_EXPOSURE = 1.10267091 * .02 / 5.**2


def _rtx_light_gain(ev100):
    """Map native light units through the camera's fixed response to the scene EV."""
    return 1. / (_RTX_CAMERA_LINEAR_EXPOSURE * saturation_luminance(ev100))


def _usdlux_2505(light):
    # Programmatic UsdLux lights otherwise use RTX's legacy 24.11 semantics.
    light.GetPrim().CreateAttribute("omni:rtx:usdluxVersion", Sdf.ValueTypeNames.Int).Set(2505)


def author_dome(stage, rig, dome_texture):
    if rig.dome is None:
        stage.RemovePrim("/World/UniEnvDome")
    else:
        dome_cfg = rig.dome
        dome = UsdLux.DomeLight.Define(stage, "/World/UniEnvDome")
        dome.CreateIntensityAttr(float(dome_cfg.intensity) * _rtx_light_gain(rig.exposure_ev100))
        dome.CreateColorAttr(Gf.Vec3f(*dome_cfg.color))
        if dome_cfg.texture is None:
            dome.GetTextureFileAttr().Clear()
        else:
            dome.CreateTextureFileAttr(Sdf.AssetPath(dome_texture or str(dome_cfg.texture)))
            dome.CreateTextureFormatAttr("latlong" if dome_cfg.layout == "latlong" else "cross")
            authored = UsdGeom.Xformable(dome.GetPrim())
            rotation = authored.GetRotateZOp() or authored.AddRotateZOp()
            rotation.Set(math.degrees(float(dome_cfg.rotation)))


def _direct_light_path(row):
    from ._visual_mirror import ENV

    return "/World/UniEnvLights" if row is None else ENV.format(row) + "/UniEnvLights"


def kit_direct_lights(rigs):
    """Share equal distant lights; local emitters must follow each clone origin."""
    first = rigs[0]
    if len(rigs) == 1:
        return {0: first}
    candidates = {light.name: light for light in first.lights if isinstance(light, DistantLight)}
    for rig in rigs[1:]:
        if rig.exposure_ev100 != first.exposure_ev100:
            candidates.clear()
            break
        current = {light.name: light for light in rig.lights}
        candidates = {name: light for name, light in candidates.items() if current.get(name) == light}
    authored = {None: replace(first, lights=tuple(candidates.values()))} if candidates else {}
    for row, rig in enumerate(rigs):
        lights = tuple(light for light in rig.lights if light.name not in candidates)
        if lights:
            authored[row] = replace(rig, lights=lights)
    return authored


def author_direct_lights(stage, rig, row, *, partitioned, ovrtx=False, origin=None):
    from ._ovrtx import light_root
    from ._upstream import partition_light

    exposure = _rtx_light_gain(rig.exposure_ev100)
    root_path = light_root(row if partitioned else None) if ovrtx else _direct_light_path(row)
    root = UsdGeom.Scope.Define(stage, root_path)
    previous = {child.GetPath() for child in root.GetPrim().GetChildren()}
    for spec in rig.lights:
        # Stable per-source names prevent a generated fallback light becoming
        # a different native light if another light's intensity crosses zero.
        path = f"{root_path}/light_{spec.name.encode().hex()}"
        previous.discard(Sdf.Path(path))
        if isinstance(spec, DistantLight):
            light = UsdLux.DistantLight.Define(stage, path)
            light.CreateAngleAttr(spec.angle)
            # With UsdLux 25.05 normalization, intensity is on-axis lux.
            _usdlux_2505(light)
            light.CreateNormalizeAttr(True)
            intensity = spec.illuminance
        elif isinstance(spec, RectLight):
            light = UsdLux.RectLight.Define(stage, path)
            light.CreateWidthAttr(spec.size[0])
            light.CreateHeightAttr(spec.size[1])
            intensity = candela(spec) / math.prod(spec.size)
        elif isinstance(spec, DiskLight):
            light = UsdLux.DiskLight.Define(stage, path)
            light.CreateRadiusAttr(spec.radius)
            intensity = candela(spec) / (math.pi * spec.radius ** 2)
        elif isinstance(spec, PointLight):
            light = UsdLux.SphereLight.Define(stage, path)
            # Keep a small finite emitter for ideal point sources; the RTX
            # tiled camera does not consistently light the card with TreatAsPoint.
            radius = max(.01, spec.radius)
            light.CreateRadiusAttr(radius)
            # A uniformly luminous sphere has projected area pi*r^2; the
            # on-axis candela equals luminance times that area. For a spot,
            # candela() already divides flux by the cone's effective steradians.
            intensity = candela(spec) / (math.pi * radius ** 2)
            if isinstance(spec, SpotLight):
                # Legacy cone softness attenuates even on axis; the 25.05
                # mapping preserves peak radiance for our candela conversion.
                _usdlux_2505(light)
                shaping = UsdLux.ShapingAPI.Apply(light.GetPrim())
                shaping.CreateShapingConeAngleAttr(spec.cone_angle)
                shaping.CreateShapingConeSoftnessAttr(spec.cone_softness)
        else:
            raise TypeError(f"Unexpected resolved light {type(spec).__name__}")
        light.CreateIntensityAttr(float(intensity) * exposure)
        light.CreateColorAttr(Gf.Vec3f(*spec.color))
        UsdLux.ShadowAPI.Apply(light.GetPrim()).CreateShadowEnableAttr(spec.cast_shadows)
        if partitioned:
            partition_light(light.GetPrim(), row)
            if ovrtx:
                # OVRTX 0.7 documents this primvar for lights. Lab's plain
                # selector above is also essential: primvar alone leaks.
                pv = UsdGeom.PrimvarsAPI(light.GetPrim()).CreatePrimvar("omni:scenePartition", Sdf.ValueTypeNames.Token)
                pv.Set(f"env_{row}")
        position = spec.pose.position if origin is None else origin + spec.pose.position
        set_pose(light.GetPrim(), (*position, *spec.pose.quat))
    for path in previous:
        stage.RemovePrim(path)


def _srgb_to_linear(x):
    return torch.where(x <= .04045, x / 12.92, ((x + .055) / 1.055).pow(2.4))


def _encode(x):
    x = x.clamp(0., 1.)
    return (255 * torch.where(x <= .0031308, 12.92 * x, 1.055 * x.pow(1 / 2.4) - .055)).round().to(torch.uint8)


def camera_config(spec, path, outputs, variant, seg_level, *, splats=False, options=None, denoise_rgb=False, dome_mode=0, background_color=None, backend="isaaclab-newton"):
    from isaaclab.sensors.camera import CameraCfg
    from isaaclab.sim import PinholeCameraCfg, OpenCvPinholeDistortionCfg

    predicate = f"{_label_type(seg_level)}:*" if seg_level is not None else "*:*"
    if splats:
        predicate = f"{predicate};unienv_splat:*" if seg_level else "unienv_splat:*"
    if variant == "rtx":
        from isaaclab_physx.renderers import IsaacRtxRendererCfg
        from isaaclab_physx.renderers.isaac_rtx_renderer_cfg import IsaacRtxRendererGlobalSettingsCfg

        # DLAA denoises at native resolution. RGB capture clears temporal
        # history before accumulating subframes at the requested state.
        # A linear tone curve preserves light ratios before sRGB.
        renderer = IsaacRtxRendererCfg(
            colorize_semantic_segmentation=True, semantic_filter=predicate, enable_scene_partitioning=True,
            global_settings=IsaacRtxRendererGlobalSettingsCfg(
                ambient_light_intensity=0., antialiasing_mode="DLAA" if denoise_rgb else "Off", subpixel_mode=0,
                dome_light_upper_lower_strategy=dome_mode,
                carb_settings={"/rtx/post/tonemap/op": 1,  # Linear (Off)
                               "/rtx/post/tonemap/enableSrgbToGamma": True},
            ),
        )
    elif variant == "ovrtx":
        from ._ovrtx import renderer_cfg

        renderer = renderer_cfg(options or {}, backend)
    else:
        # Lab Camera registers renderer_cfg via sim_ctx.get_or_create_backend.
        # Newton's calibrated RGB path shades albedo without shadow visibility.
        if variant == "optix":
            from isaaclab_newton.renderers import NewtonOptixRendererCfg as RendererCfg
        else:
            from isaaclab_newton.renderers import NewtonWarpRendererCfg as RendererCfg

        renderer = RendererCfg(colorize_semantic_segmentation=False, semantic_filter=predicate,
                               create_default_light=False, enable_ambient_lighting=False, enable_shadows=False)
    if isinstance(spec.intrinsics, str):
        raise ValueError(f"Camera {spec.name!r} requires explicit Intrinsics")
    w, h = spec.resolution
    k = spec.intrinsics
    # The ordinary USD pinhole path forces centred square pixels. Use the native
    # OpenCV lens model with zero distortion for arbitrary calibrated intrinsics.
    fisheye = spec.distortion.model == "equidistant"
    if fisheye and ftheta_coefficients(spec, variant)[0] is not None:
        lens = None  # Author the USD schema on the spawned prototype before cloning.
    elif fisheye:
        from isaaclab.sim import OpenCvFisheyeDistortionCfg
        from unienv_sim.cameras.lens import angular_limit

        # Native rays sample at pixel + 0.5. Author all four coefficients:
        # RTX's USD schema otherwise has a nonzero k1 default.
        k1, k2, k3, k4 = spec.distortion.coefficients
        lens = OpenCvFisheyeDistortionCfg(fx=k.fx, fy=k.fy, cx=k.cx + .5, cy=k.cy + .5, image_size=(w, h),
                                         k1=k1, k2=k2, k3=k3, k4=k4, apply_lens_distortion=True,
                                         max_fov=2 * angular_limit(spec.distortion))
    else:
        lens = OpenCvPinholeDistortionCfg(fx=k.fx, fy=k.fy, cx=k.cx, cy=k.cy, image_size=(w, h),
                                         apply_lens_distortion=False)
    types = [_OUTPUTS[key] for key in outputs]
    if denoise_rgb and "rgb" not in outputs:
        # Lab 3.0.0 otherwise disables colour for *all* render products when
        # it sees one depth/label-only camera. Keep RGB allocated natively;
        # only the requested outputs are exposed by the portable camera.
        types.append("rgb")
    if variant == "ovrtx" and "rgb" in outputs:
        types[types.index("rgb")] = "rgb_hdr"
    if variant in {"warp", "optix"} and "rgb" in outputs:
        if splats and _SEG not in types:
            types.append(_SEG)  # Identify Gaussian hits via the public label image.
        if not splats:
            types.remove("rgb")
        types.append("albedo")
        if "normals" not in outputs:
            types.append("normals")
    # Segmentation-only cameras need the same clip mask as depth and range.
    if fisheye and "range" not in outputs:
        types.append(_OUTPUTS["range"])
    # OVRTX's distance-to-camera AOV alone can report finite background.
    if (not fisheye or variant == "ovrtx") and "depth" not in outputs:
        types.append(_OUTPUTS["depth"])
    return CameraCfg(prim_path=path, width=w, height=h, data_types=types, renderer_cfg=renderer,
                          background_color=background_color,
                          update_period=0, spawn=PinholeCameraCfg(clipping_range=(spec.near, spec.far),
                                                                  distortion=lens))


def _author_ftheta(prim, spec, coefficients):
    """RTX's public USD f-theta model maps image radius in pixels to radians."""
    from unienv_sim.cameras.lens import angular_limit

    k = spec.intrinsics
    w, h = spec.resolution
    prim.AddAppliedSchema("OmniLensDistortionFthetaAPI")
    prim.CreateAttribute("omni:lensdistortion:model", Sdf.ValueTypeNames.Token).Set("ftheta")
    prefix = "omni:lensdistortion:ftheta:"
    prim.CreateAttribute(prefix + "opticalCenter", Sdf.ValueTypeNames.Float2).Set(Gf.Vec2f(k.cx + .5, k.cy + .5))
    values = {"nominalWidth": w, "nominalHeight": h, "maxFov": 2 * math.degrees(angular_limit(spec.distortion))}
    values.update({f"k{i}": value for i, value in enumerate(coefficients)})
    for key, value in values.items():
        prim.CreateAttribute(prefix + key, Sdf.ValueTypeNames.Float).Set(float(value))


def _packed(image):
    # Both renderers return contiguous byte RGBA in colourized mode. A view
    # avoids materializing four int64 channels and running three shift kernels.
    return image.contiguous().view(torch.int32)[..., 0]


class CameraPass:
    def __init__(self, owner, scene, sample, prefix, variant):
        self.hidden_from_camera = hidden_camera_assets(scene) if variant == "ovrtx" else frozenset()
        self.variant = variant
        self.is_rtx = variant in {"rtx", "ovrtx"}
        self.ovrtx_async = bool(owner.render_plan.requested_options.get("ovrtx", {}).get("ovrtx", {}).get("async_rendering", False))
        self.world = owner
        self.cameras = {}
        self._fitted = set()
        self.configs = []
        self.poses = {}
        self._dirty_poses = set()
        self._pose_changes = set()
        self._has_capture = False
        self.ovrtx_renderer = None
        self.seg_luts = {}
        self._frame_cache = None
        self._rig = None
        self._kit_rigs = ()
        self._authored_dome = None
        self._authored_direct = {}
        self._authored_ovrtx_rigs = ()
        self._ovrtx_origins = None
        self._set_rig(sample)
        routes = {name: {key for key, renderer in outputs if renderer == variant and key in _OUTPUTS}
                  for name, outputs in owner.render_plan.routes.items()}
        has_rgb = any("rgb" in keys for keys in routes.values())
        self._dome_texture = None
        if self.is_rtx and has_rgb and self._rig is not None:
            from ._dome_texture import prepare_rtx_dome_texture

            self._dome_texture = prepare_rtx_dome_texture(self._rig.dome)
        self.splats = bool(variant == "warp" and scene.splats and has_rgb)
        # Lab applies one RTX configuration to all tiled cameras in a process.
        # DLAA shifts subpixel crossings. Disable it for fisheye-only captures;
        # do not change the shared pinhole settings for a mixed rig.
        denoise_rgb = variant == "rtx" and has_rgb and any(
            c.distortion.model == "none" and "rgb" in routes.get(c.name, ()) for c in scene.cameras)
        dome_mode = dome_strategy(owner.render_options) if variant == "rtx" else 0
        self.levels = {key[4:] for outputs in routes.values() for key in outputs if key.startswith("seg_")}
        # Isaac Sim 6.2's tiled semantic filter is process-global. Use one
        # filter for every RTX camera, then derive any coarser device images.
        self.rtx_level = next((level for level in reversed(GEOMETRIC_LEVELS) if level in self.levels), None)
        if self.is_rtx:
            self.levels = {self.rtx_level} if self.rtx_level is not None else set()
        background_color = None
        if variant == "ovrtx" and self._rig is not None:
            bg = self._rig.background
            if bg is not None:
                background_color = tuple(np.clip(np.asarray(bg.color) *
                                                 radiance_gain(bg.intensity, self._rig.exposure_ev100), 0., 1.))
            elif self._rig.dome is not None and not self._rig.dome.visible:
                background_color = (0., 0., 0.)
        for i, spec in enumerate(scene.cameras):
            outputs = sorted(routes.get(spec.name, ()))
            if not outputs:
                continue
            level = self.rtx_level if self.is_rtx else next((k[4:] for k in outputs if k.startswith("seg_")), None)
            cfg = camera_config(spec, f"{prefix}/Camera_{variant}_{i}", outputs, variant, level, splats=self.splats,
                                options=owner.render_plan.requested_options.get(variant, {}).get(variant),
                                denoise_rgb=denoise_rgb, dome_mode=dome_mode, background_color=background_color, backend=owner.backend_name)
            self.configs.append((spec, cfg))
            self.poses[spec.name] = owner._array(sample.values[spec.name]["pose"]).clone()
            self._dirty_poses.add(spec.name)

    def label_visual(self, asset, prim, link, visual):
        from isaaclab.sim.utils.semantics import add_labels

        if asset in self.hidden_from_camera:
            # Must exist before detached-stage export, on the referenced visual Gprim.
            # USD visibility would also remove the object from depth and segmentation.
            UsdGeom.PrimvarsAPI(prim).CreatePrimvar(
                "hideForCamera", Sdf.ValueTypeNames.Bool, UsdGeom.Tokens.constant).Set(True)
        for level in sorted(self.levels):
            ident = self.world.segmentation.geom_id(level, asset, link, visual)
            if ident:
                add_labels(prim, [f"id_{ident}"], _label_type(level))

    def author_lights(self):
        if not self.is_rtx or not self._kit_rigs or not self.configs:
            return
        stage = self.world._sim.stage
        dome_key = self._rig.dome, self._rig.exposure_ev100
        if self._authored_dome != dome_key:
            author_dome(stage, self._rig, self._dome_texture)
            self._authored_dome = dome_key
        if self.variant == "ovrtx":
            partitioned = len(self._kit_rigs) > 1 and ovrtx_light_partitions()
            rigs = self._kit_rigs if partitioned else (self._rig,)
            if partitioned and self._ovrtx_origins is None:
                # Lights are outside Lab's replicated subtree, so they need
                # the same world offsets as the cloned cameras and meshes.
                self._ovrtx_origins = self.world._origins.cpu().numpy()
            for row, rig in enumerate(rigs):
                previous = self._authored_direct.get(row)
                if previous is None or (rig.lights, rig.exposure_ev100) != (previous.lights, previous.exposure_ev100):
                    author_direct_lights(stage, rig, row, partitioned=partitioned, ovrtx=True,
                                         origin=self._ovrtx_origins[row] if partitioned else None)
                self._authored_direct[row] = rig
            if self._authored_ovrtx_rigs and self._authored_ovrtx_rigs != rigs:
                from ._ovrtx import update_lights

                update_lights(self.world.native, self.ovrtx_renderer, rigs,
                              reset=self._has_capture and not self.ovrtx_async)
            self._authored_ovrtx_rigs = rigs
            return
        direct = kit_direct_lights(self._kit_rigs)
        for row in self._authored_direct.keys() - direct.keys():
            stage.RemovePrim(_direct_light_path(row))
        for row, rig in direct.items():
            current = self._authored_direct.get(row)
            if current is None or (rig.lights, rig.exposure_ev100) != (current.lights, current.exposure_ev100):
                author_direct_lights(stage, rig, row, partitioned=(row is not None and len(self._kit_rigs) > 1))
        self._authored_direct = direct

    def _set_rig(self, sample):
        w = self.world
        if not w.render_plan.lighting:
            return
        plan = w.lighting(self.variant)
        if self.is_rtx:
            self._kit_rigs = plan.batch(sample)
            self._rig = self._kit_rigs[0] if self._kit_rigs else None
            if self.variant == "ovrtx" and any(rig.dome != self._rig.dome for rig in self._kit_rigs[1:]):
                # Restored per-episode values can differ even for a fixed template.
                from unienv_sim.errors import unsupported
                from ._parity import RENDER_RULES

                raise unsupported(RENDER_RULES, "output.isaac.ovrtx_shared_lighting", "dome",
                                  "OVRTX requires the same dome across all clones.", role="render")
            return
        rigs = plan.batch(sample)
        count = len(rigs)
        # Materialize per-row light inputs on build or runtime edits, not once
        # per camera frame. Ray tracing and shading stay batched on the device.
        directions, direct_colors, ambient, backgrounds = [], [], [], []
        light_count = max(len(rig.lights) for rig in rigs)
        for rig in rigs:
            extra = [(0., 0., 0.)] * (light_count - len(rig.lights))
            directions.append([tuple(-direction(light.pose)) for light in rig.lights] + extra)
            direct_colors.append([np.asarray(light.color) * diffuse_gain(light.illuminance, rig.exposure_ev100)
                                  for light in rig.lights] + extra)
            sky = rig.dome
            ambient.append(np.asarray(sky.color) * radiance_gain(sky.intensity, rig.exposure_ev100)
                           if sky is not None else (0., 0., 0.))
            bg = rig.background
            backgrounds.append(np.asarray(bg.color) * radiance_gain(bg.intensity, rig.exposure_ev100)
                               if bg is not None and bg.color is not None else (0., 0., 0.))
        self._warp_directions = w._array(np.asarray(directions).reshape(count, light_count, 3))
        self._warp_direct = w._array(np.asarray(direct_colors).reshape(count, light_count, 3))
        self._warp_ambient = w._array(np.asarray(ambient))
        self._warp_background = _encode(w._array(np.asarray(backgrounds)))

    def update_lighting(self, sample):
        self._set_rig(sample)
        self.author_lights()
        self.invalidate()

    def invalidate(self):
        self._frame_cache = None

    def instantiate(self):
        from isaaclab.utils import instantiate

        for spec, cfg in self.configs:
            self.cameras[spec.name] = instantiate(cfg)
            if spec.distortion.model == "equidistant":
                coeff, error = ftheta_coefficients(spec, self.variant)
                if coeff is not None:
                    if error is not None:
                        self._fitted.add(spec.name)
                    path = self.world.numbered_path(cfg.prim_path, 0)
                    _author_ftheta(self.world._sim.stage.GetPrimAtPath(path), spec, coeff)

    def update(self, sample, rows):
        self.invalidate()
        for name, pose in self.poses.items():
            if name in sample.values:
                # Treat a supplied pose as an edit. Do not read the old CUDA
                # pose back (or synchronize a tensor comparison) to deduplicate it.
                if self.variant == "ovrtx" and not self.ovrtx_async:
                    self._pose_changes.add(name)
                pose[rows] = self.world._array(sample.values[name]["pose"])
                self._dirty_poses.add(name)

    def _seg(self, name, level, image, info):
        xp = self.world.backend
        entries = info.get("idToLabels", {})
        source = self.rtx_level if self.is_rtx else level
        table = self.world.segmentation
        cached = self.seg_luts.get((name, level))
        if cached is None or cached[0] != entries:
            keyvals = []
            for value, semantics in entries.items():
                value = ast.literal_eval(value) if isinstance(value, str) else value
                if isinstance(value, tuple):
                    # Signed i32 view of RGBA matches the pixel buffer.
                    value = int.from_bytes(bytes(value), "little", signed=True)
                label = semantics.get(_label_type(source), "") if isinstance(semantics, dict) else ""
                ident = int(label[3:]) if label.startswith("id_") and label[3:].isdigit() else 0
                if ident not in table.labels[source]:
                    ident = 0
                if source != level:
                    ident = table.lookups[source, level][ident]
                keyvals.append((value, ident))
            keyvals = sorted(keyvals) or [(0, 0)]
            keys = xp.asarray([k for k, _ in keyvals], dtype=xp.int32, device=image.device)
            ids = xp.asarray([v for _, v in keyvals], dtype=xp.int32, device=image.device)
            cached = self.seg_luts[name, level] = (dict(entries), keys, ids)
        _, keys, ids = cached
        pixels = _packed(image) if image.shape[-1] == 4 else image[..., 0]
        indices = xp.clip(xp.searchsorted(keys, pixels), max=len(keys) - 1)
        return xp.where(keys[indices] == pixels, ids[indices], 0)

    def render(self, requests, rows):
        w = self.world
        # Drawing a core debug overlay must not change the sampled sensor
        # frame at the same state.
        if self._frame_cache is not None:
            old_requests, old_rows, frames = self._frame_cache
            # Reuse the packed selection itself for OVRTX; do not compare
            # different CUDA masks on the device to test for a cache hit.
            same_rows = rows is old_rows or (self.variant != "ovrtx" and torch.equal(rows, old_rows))
            if same_rows and all(
                name in old_requests and all(old_requests[name].get(key) == variant for key, variant in outputs.items())
                for name, outputs in requests.items()
            ):
                return {name: {key: frames[name][key] for key in outputs} for name, outputs in requests.items()}
        chosen = {spec.name: spec for spec, _ in self.configs if spec.name in requests}
        select = slice(None) if rows is w._all_rows else rows
        subframes = w.uses_kit and any("rgb" in outputs for outputs in requests.values())
        rotations = self._draw(chosen, select, rows, denoise_rgb=subframes)
        if self.variant == "ovrtx" and len(rows):
            from isaaclab.sensors import Camera

            # Prepare every requested product before Lab starts the shared
            # render. Updating cameras one at a time also accumulates history
            # on products whose poses have not been refreshed yet.
            Camera.update_batch([self.cameras[name] for name in chosen], w._sim.get_physics_dt())
            self._has_capture = True
        result = {name: self._gather(name, spec, requests[name], rows, select, rotations.get(name))
                  for name, spec in chosen.items()}
        self._frame_cache = (requests, rows, result)
        return result

    def _draw(self, chosen, select, rows, *, denoise_rgb):
        w = self.world
        rotations = {}
        if len(rows):
            if self._pose_changes.intersection(chosen):
                if self._has_capture:
                    self.ovrtx_renderer.reset()
                self._pose_changes.difference_update(chosen)
            for name, spec in chosen.items():
                pose = self.poses[name][select]
                if spec.mount:
                    pose = compose_pose(w._mount_pose(*spec.mount, rows), pose, w.backend)
                    self.cameras[name].set_world_poses(pose[:, :3] + w._origins[select], xyzw(pose[:, 3:]),
                                                      env_ids=rows, convention="ros")
                elif name in self._dirty_poses:
                    # A camera's native work is batched, even for masked output.
                    # Flush all packed poses once on edits, not on physics ticks.
                    full = self.poses[name]
                    self.cameras[name].set_world_poses(full[:, :3] + w._origins, xyzw(full[:, 3:]), convention="ros")
                    self._dirty_poses.discard(name)
                rotations[name] = pose[:, 3:]
            if w.uses_kit:
                w._mirror.sync_fixtures()
                if w._deformables:
                    from ._deformables import write_render_meshes

                    write_render_meshes(w, w.state(mask=None), w._rows(None))
                w._sim.forward()
            if denoise_rgb:
                from ._upstream import capture_kit_rgb

                capture_kit_rgb(w._sim)
            else:
                w._sim.render()
        return rotations

    def _gather(self, name, spec, outputs, rows, select, rotation):
        w, camera = self.world, self.cameras[name]
        cam = {}
        if not len(rows):
            width, height = spec.resolution
            for key in outputs:
                shape = (0, height, width, 3) if key in ("rgb", "normals") else (0, height, width)
                dtype = torch.int32 if key.startswith("seg_") else torch.uint8 if key == "rgb" else torch.float32
                cam[key] = torch.empty(shape, dtype=dtype, device=w.device)
            return cam
        if self.variant != "ovrtx":
            camera.update(w._sim.get_physics_dt(), force_recompute=True)
        data = camera.data
        gaussian_hit = None
        if self.splats and "rgb" in outputs:
            # Lab 3.1 no longer preserves the raw shape index after semantic
            # remapping. Both releases expose the semantic image and its labels.
            labels = data.info[_SEG]["idToLabels"]
            splat_id = next(int(i) for i, tags in labels.items()
                            if isinstance(tags, dict) and tags.get("unienv_splat") == "gaussian")
            gaussian_hit = data.output[_SEG].torch[select, ..., 0] == splat_id
        fisheye = spec.distortion.model == "equidistant"
        if not fisheye or self.variant == "ovrtx":
            depth = data.output[_OUTPUTS["depth"]].torch[select, :, :, 0]
        if fisheye or "range" in outputs:
            distance = data.output[_OUTPUTS["range"]].torch[select, :, :, 0]
            # RTX measures from the near point on each ray, even off axis.
            if self.is_rtx:
                distance = distance + spec.near
        # Match core unprojection: pinhole planes clip optical Z, fisheye
        # clips ray distance. RTX semantics alone can include sub-near hits.
        clip = distance if fisheye else depth
        valid = torch.isfinite(clip) & (clip >= spec.near) & (clip < spec.far)
        if fisheye and self.variant == "ovrtx":
            valid = valid & torch.isfinite(depth) & (depth > 0)
        for key in outputs:
            native = _OUTPUTS[key]
            if key == "rgb":
                image = self._color(data, rows, valid)
                if gaussian_hit is not None:
                    native_rgb = data.output["rgb"].torch[select, ..., :3]
                    image = torch.where((gaussian_hit & valid)[..., None], native_rgb, image)
            else:
                image = data.output[native].torch[rows]
            if key.startswith("seg_"):
                image = self._seg(name, key[4:], image, data.info[native] or {})
                image = torch.where(valid, image, 0)
            if key == "normals" and not self.is_rtx:
                inverse = rotation.clone()
                inverse[:, 1:] *= -1
                image = rotate(inverse[:, None, None], image, w.backend)
            if key == "range":
                image = torch.where(valid, distance, torch.inf)
            elif key == "depth":
                if name in self._fitted:
                    # Fitted rays differ slightly from the calibrated KB4 rays.
                    # Keep Z consistent with range and the published pixel rays.
                    from unienv_sim.cameras.lens import rays

                    dirs, _ = rays(spec.resolution, spec.intrinsics, spec.distortion, torch, device=distance.device)
                    image = torch.where(valid, distance * dirs[..., 2], torch.inf)
                else:
                    image = torch.where(valid, image[..., 0] if fisheye else depth, torch.inf)
            elif key == "normals":
                image = torch.where(valid[..., None], image, torch.nan)
            cam[key] = image
        return cam

    def _color(self, data, rows, valid):
        w, rig = self.world, self._rig
        if self.variant == "ovrtx":
            return _encode(data.output["rgb_hdr"].torch[rows])
        elif self.is_rtx:
            rgb = data.output["rgb"].torch[rows]
        else:
            # Warp returns native albedo and geometric normals. Its packaged
            # RGB light has a unit-strength white lobe with no exposure control.
            # Apply calibrated Lambertian direct lighting in linear RGB instead.
            albedo = _srgb_to_linear(data.output["albedo"].torch[rows, ..., :3].float() / 255)
            normals = data.output["normals"].torch[rows]
            gain = self._warp_ambient[rows, None, None, :]
            if self._warp_directions.shape[1]:
                cosine = torch.einsum("nhwc,nlc->nhwl", normals, self._warp_directions[rows]).clamp_min(0.)
                gain = gain + torch.einsum("nhwl,nlc->nhwc", cosine, self._warp_direct[rows])
            return torch.where(valid[..., None], _encode(albedo * gain), self._warp_background[rows, None, None, :])
        if rig is not None and rig.background is not None and rig.background.color is not None:
            background = rig.background
            color = np.rint(255 * linear_to_srgb(np.asarray(background.color) *
                           radiance_gain(background.intensity, rig.exposure_ev100)).clip(0, 1))
            rgb = torch.where(valid[..., None], rgb, w._array(color, torch.uint8))
        return rgb


class Cameras:
    """Share a simulation and USD stage across independently routed camera passes."""

    def __init__(self, world, scene, sample, prefix):
        variants = sorted({variant for outputs in world.render_plan.routes.values() for _, variant in outputs})
        self.passes = {v: CameraPass(world, scene, sample, prefix, v) for v in variants}
        need_visual = any("visual" in draw.levels for draw in self.passes.values())
        self.usd_labels = NativeUsdLabels(world.segmentation if need_visual else None)
        self._unmapped = set()
        self.configs = [entry for draw in self.passes.values() for entry in draw.configs]
        self.splats = any(draw.splats for draw in self.passes.values())
        self.ovrtx_async = "ovrtx" in self.passes and self.passes["ovrtx"].ovrtx_async

    @property
    def cameras(self):
        return {name: camera for draw in self.passes.values() for name, camera in draw.cameras.items()}

    def label_visual(self, asset, prim, link, visual):
        table = self.usd_labels.table
        # OVRTX ignores labels on GeomSubsets. Leave canonical exports alone:
        # they have separate, already named prims for each material.
        if table is not None:
            resolved = visual if table.geom_id("visual", asset, link, visual) else None
            if prim.IsA(UsdGeom.Mesh) and (not resolved or UsdShade.MaterialBindingAPI(prim).GetMaterialBindSubsets()):
                names = (name for a, l, name in table.visuals if a == asset and l == link)
                resolved = self.usd_labels.resolve(asset, link, visual, names)
            if resolved is None and asset not in self._unmapped:
                self._unmapped.add(asset)
                warnings.warn(f"No canonical visual for USD prim {asset}/{link}/{visual}; "
                              "unmapped visuals will be background in seg_visual", stacklevel=2)
            visual = resolved or visual
        for draw in self.passes.values():
            draw.label_visual(asset, prim, link, visual)

    def instantiate(self):
        for draw in self.passes.values():
            draw.instantiate()

    def author_lights(self):
        for draw in self.passes.values():
            draw.author_lights()

    def update_lighting(self, sample):
        for draw in self.passes.values():
            draw.update_lighting(sample)

    def update(self, sample, rows):
        for draw in self.passes.values():
            draw.update(sample, rows)

    def reset(self):
        # OVRTX queues complete tiled products. Lab drains them and primes
        # the next capture, including when only one world row was reset.
        if self.ovrtx_async:
            for camera in self.passes["ovrtx"].cameras.values():
                camera.reset()
        self.invalidate()

    def invalidate(self):
        for draw in self.passes.values():
            draw.invalidate()

    def render(self, requests, rows):
        result = {name: {} for name in requests}
        for variant, draw in self.passes.items():
            chosen = {name: {key: v for key, v in outputs.items() if v == variant} for name, outputs in requests.items()}
            chosen = {name: outputs for name, outputs in chosen.items() if outputs}
            if not chosen:
                continue
            for name, images in draw.render(chosen, rows).items():
                result[name].update(images)
        return result
