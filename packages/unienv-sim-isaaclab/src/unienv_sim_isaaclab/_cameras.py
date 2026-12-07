"""Isaac Lab tiled cameras with calibrated projection and portable labels."""
import ast
import math

import numpy as np

import torch
from pxr import Gf, Sdf, UsdLux

from unienv_sim.assets.exporters.usd import transform
from unienv_sim import DiskLight, DistantLight, PointLight, RectLight, SpotLight
from unienv_sim.state.kinematics import _rotate, compose_pose
from unienv_sim.world.light_texture import linear_to_srgb
from unienv_sim.world.lighting import candela, diffuse_gain, direction, radiance_gain

from ._binding import xyzw

OUTPUTS = {"rgb": "rgb", "depth": "distance_to_image_plane", "seg": "semantic_segmentation", "normals": "normals"}


def author_lights(stage, rig):
    """Shared native Kit rig. Scene EV sets the gain relative to the default EV9."""
    exposure = 2 ** (9 - rig.exposure_ev100)
    if rig.dome is not None:
        dome_cfg = rig.dome
        dome = UsdLux.DomeLight.Define(stage, "/World/UniEnvDome")
        dome.CreateIntensityAttr(float(dome_cfg.intensity) * exposure)
        dome.CreateColorAttr(Gf.Vec3f(*dome_cfg.color))
        if dome_cfg.texture is not None:
            dome.CreateTextureFileAttr(Sdf.AssetPath(str(dome_cfg.texture)))
            dome.CreateTextureFormatAttr("latlong" if dome_cfg.layout == "latlong" else "cross")
            dome.AddRotateZOp().Set(math.degrees(float(dome_cfg.rotation)))
    for i, spec in enumerate(rig.lights):
        path = f"/World/UniEnvLight{i}"
        if isinstance(spec, DistantLight):
            light = UsdLux.DistantLight.Define(stage, path)
            light.CreateAngleAttr(spec.angle)
            # Kit's native scene-camera exposure differs from the contract's
            # linear Lambertian calibration at EV9 (see the grey-card probe).
            intensity = .45 * spec.illuminance
        elif isinstance(spec, RectLight):
            light = UsdLux.RectLight.Define(stage, path)
            light.CreateWidthAttr(spec.size[0]); light.CreateHeightAttr(spec.size[1])
            intensity = candela(spec) / math.prod(spec.size)
        elif isinstance(spec, DiskLight):
            light = UsdLux.DiskLight.Define(stage, path)
            light.CreateRadiusAttr(spec.radius)
            intensity = candela(spec) / (math.pi * spec.radius ** 2)
        elif isinstance(spec, PointLight):
            light = UsdLux.SphereLight.Define(stage, path)
            # A small finite emitter works in RTX's tiled camera pipeline with
            # both shaped and unshaped lights; TreatAsPoint uses a different
            # normalization and does not light the calibration card correctly.
            radius = max(.01, spec.radius)
            light.CreateRadiusAttr(radius)
            intensity = candela(spec) / (math.pi * radius ** 2)
            if isinstance(spec, SpotLight):
                shaping = UsdLux.ShapingAPI.Apply(light.GetPrim())
                shaping.CreateShapingConeAngleAttr(spec.cone_angle)
                shaping.CreateShapingConeSoftnessAttr(spec.cone_softness)
        else:
            raise TypeError(f"Unexpected resolved light {type(spec).__name__}")
        light.CreateIntensityAttr(float(intensity) * exposure)
        light.CreateColorAttr(Gf.Vec3f(*spec.color))
        UsdLux.ShadowAPI.Apply(light.GetPrim()).CreateShadowEnableAttr(spec.cast_shadows)
        transform(light, spec.pose)


def _srgb_to_linear(x):
    return torch.where(x <= .04045, x / 12.92, ((x + .055) / 1.055).pow(2.4))


def _encode(x):
    x = x.clamp(0., 1.)
    return (255 * torch.where(x <= .0031308, 12.92 * x, 1.055 * x.pow(1 / 2.4) - .055)).round().to(torch.uint8)


def camera_config(spec, path, outputs, kit):
    from isaaclab.sensors.camera import CameraCfg
    from isaaclab.sim import PinholeCameraCfg, OpenCvPinholeDistortionCfg

    if kit:
        from isaaclab_physx.renderers import IsaacRtxRendererCfg
        from isaaclab_physx.renderers.isaac_rtx_renderer_cfg import IsaacRtxRendererGlobalSettingsCfg

        renderer = IsaacRtxRendererCfg(colorize_semantic_segmentation=True,
                                       global_settings=IsaacRtxRendererGlobalSettingsCfg(ambient_light_intensity=0.))
    else:
        from isaaclab_newton.renderers import NewtonWarpRendererCfg

        renderer = NewtonWarpRendererCfg(colorize_semantic_segmentation=True, create_default_light=False,
                                         enable_ambient_lighting=False)
    if isinstance(spec.intrinsics, str):
        raise ValueError(f"Camera {spec.name!r} requires explicit Intrinsics")
    w, h = spec.resolution
    k = spec.intrinsics
    # The ordinary USD pinhole path forces centred square pixels. Use the native
    # OpenCV lens model with zero distortion for arbitrary calibrated intrinsics.
    lens = OpenCvPinholeDistortionCfg(fx=k.fx, fy=k.fy, cx=k.cx, cy=k.cy, image_size=(w, h),
                                     apply_lens_distortion=False)
    types = [OUTPUTS[key] for key in outputs]
    if not kit and "rgb" in outputs:
        types = [key for key in types if key != "rgb"]
        types.append("albedo")
        if "normals" not in outputs:
            types.append("normals")
    if {"normals", "rgb"} & set(outputs) and "depth" not in outputs:
        types.append(OUTPUTS["depth"])
    return CameraCfg(prim_path=path, width=w, height=h, data_types=types, renderer_cfg=renderer,
                          update_period=0, spawn=PinholeCameraCfg(clipping_range=(spec.near, spec.far),
                                                                  distortion=lens))


def _packed(image):
    x = image.to(torch.int64)
    return x[..., 0] | (x[..., 1] << 8) | (x[..., 2] << 16) | (x[..., 3] << 24)


class Cameras:
    def __init__(self, owner, scene, sample, prefix):
        self.world = owner
        self.cameras = {}
        self.configs = []
        self.poses = {}
        self.labels = {0: "background"}
        self.tokens = {}
        self.seg_luts = {}
        self._frame_cache = None
        self._rig = owner.lighting(owner.render_capabilities.renderers[0]).at(sample) if owner._lighting_plans else None
        for i, spec in enumerate(scene.cameras):
            outputs = [key for key, selector in spec.outputs.items() if key in OUTPUTS
                       and (selector is None or selector.split(".")[0] == owner.backend_name)]
            if not outputs:
                continue
            self.configs.append((spec, camera_config(spec, f"{prefix}/Camera{i}", outputs, owner.kit)))
            self.poses[spec.name] = owner._array(sample.values[spec.name]["pose"]).clone()

    def labels_for(self, entity, ir):
        out = {}
        for b in ir.links:
            label = entity if len(ir.links) == 1 else f"{entity}/{b.name}"
            token = f"unienv_label_{len(self.labels)}"
            self.tokens[token] = len(self.labels)
            self.labels[len(self.labels)] = label
            out[b.name] = token
        return out

    def author_lights(self):
        if self.world.kit and self._rig is not None:
            author_lights(self.world._sim.stage, self._rig)

    def invalidate(self):
        self._frame_cache = None

    def instantiate(self):
        from isaaclab.utils import instantiate

        self.cameras = {spec.name: instantiate(cfg) for spec, cfg in self.configs}

    def update(self, sample, rows):
        self.invalidate()
        for name, pose in self.poses.items():
            if name in sample.values:
                pose[rows] = self.world._array(sample.values[name]["pose"])

    def _seg(self, name, image, info):
        entries = info.get("idToLabels", {})
        # Kit serializes RGBA keys as strings. Warp returns tuples.
        cached = self.seg_luts.get(name)
        if cached is None or cached[0] != entries:
            keyvals = []
            for value, semantics in entries.items():
                value = ast.literal_eval(value) if isinstance(value, str) else value
                if isinstance(value, tuple):
                    value = sum(int(c) << (8 * i) for i, c in enumerate(value))
                label = semantics.get("class", "") if isinstance(semantics, dict) else ""
                keyvals.append((value, self.tokens.get(label, 0)))
            keyvals = sorted(keyvals) or [(0, 0)]
            keys = torch.tensor([k for k, _ in keyvals], dtype=torch.int64, device=image.device)
            ids = torch.tensor([v for _, v in keyvals], dtype=torch.int32, device=image.device)
            cached = self.seg_luts[name] = (dict(entries), keys, ids)
        _, keys, ids = cached
        pixels = _packed(image) if image.shape[-1] == 4 else image[..., 0].to(torch.int64)
        indices = torch.searchsorted(keys, pixels).clamp(max=len(keys)-1)
        return torch.where(keys[indices] == pixels, ids[indices], 0)

    def render(self, requests, rows):
        w = self.world
        # RTX accumulates samples on consecutive native renders; drawing a core
        # debug overlay must not change the sensor frame at the same state.
        if self._frame_cache is not None:
            old_requests, old_rows, frames = self._frame_cache
            if requests == old_requests and torch.equal(rows, old_rows):
                return frames
        chosen = {spec.name: spec for spec, _ in self.configs if spec.name in requests}
        rotations = {}
        if len(rows):
            for name, spec in chosen.items():
                pose = self.poses[name][rows]
                if spec.mount:
                    pose = compose_pose(w._mount_pose(*spec.mount, rows), pose, w.backend)
                rotations[name] = pose[:, 3:]
                self.cameras[name].set_world_poses(pose[:, :3] + w._origins[rows], xyzw(pose[:, 3:]),
                                                  env_ids=rows, convention="ros")
            if w.kit:
                w._sim.forward()
            w._sim.render()
        result = {}
        for name, spec in chosen.items():
            camera = self.cameras[name]
            cam = result[name] = {}
            if not len(rows):
                width, height = spec.resolution
                for key in requests[name]:
                    shape = (0, height, width, 3) if key in ("rgb", "normals") else (0, height, width)
                    dtype = {"rgb": torch.uint8, "seg": torch.int32}.get(key, torch.float32)
                    cam[key] = torch.empty(shape, dtype=dtype, device=w.device)
                continue
            camera.update(w._sim.get_physics_dt(), force_recompute=True)
            data = camera.data
            for key in requests[name]:
                native = OUTPUTS[key]
                if key == "rgb":
                    depth = data.output[OUTPUTS["depth"]].torch[rows, :, :, 0]
                    valid = torch.isfinite(depth) & (depth >= spec.near) & (depth <= spec.far)
                    image = self._color(data, rows, valid)
                else:
                    image = data.output[native].torch[rows]
                if key == "seg":
                    image = self._seg(name, image, data.info[native] or {})
                if key == "normals" and not w.kit:
                    inverse = rotations[name].clone()
                    inverse[:, 1:] *= -1
                    image = _rotate(inverse[:, None, None], image, w.backend)
                if key in {"depth", "normals"}:
                    depth = data.output[OUTPUTS["depth"]].torch[rows, :, :, 0]
                    valid = torch.isfinite(depth) & (depth >= spec.near) & (depth <= spec.far)
                    image = torch.where(valid, depth, torch.inf) if key == "depth" else torch.where(valid[..., None], image, torch.nan)
                cam[key] = image
        self._frame_cache = (requests, rows, result)
        return result

    def _color(self, data, rows, valid):
        w, rig = self.world, self._rig
        if w.kit:
            rgb = data.output["rgb"].torch[rows]
        else:
            # Warp returns native albedo and geometric normals. Its packaged
            # RGB light has a unit-strength white lobe with no exposure control.
            # Apply calibrated Lambertian direct lighting in linear RGB instead.
            albedo = _srgb_to_linear(data.output["albedo"].torch[rows, ..., :3].float() / 255)
            normals = data.output["normals"].torch[rows]
            gain = torch.zeros_like(normals)
            for light in rig.lights:
                towards = w._array(-direction(light.pose))
                cosine = (normals * towards).sum(-1, keepdim=True).clamp_min(0)
                gain += cosine * w._array(light.color) * diffuse_gain(light.illuminance, rig.exposure_ev100)
            if rig.dome is not None:
                gain += w._array(rig.dome.color) * radiance_gain(rig.dome.intensity, rig.exposure_ev100)
            rgb = torch.where(valid[..., None], _encode(albedo * gain), 0)
        if rig is not None and rig.background is not None and rig.background.color is not None:
            background = rig.background
            color = np.rint(255 * linear_to_srgb(np.asarray(background.color) *
                           radiance_gain(background.intensity, rig.exposure_ev100)).clip(0, 1))
            rgb = torch.where(valid[..., None], rgb, w._array(color, torch.uint8))
        return rgb
