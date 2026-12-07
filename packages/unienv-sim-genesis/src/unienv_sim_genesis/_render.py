"""Camera and light bindings shared by the fused and stand-alone Genesis render roles."""
import math

import genesis as gs
import numpy as np
import torch

from genesis.utils.geom import quat_to_R
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import compose_pose
from unienv_sim.world.pipeline import _output_spec

from .spec import BACKEND


def _uniform(values, key):
    data = values[key]
    if not np.all(data == data[0]):
        raise ValueError(f"Genesis requires the same light {key} in every environment")
    return data[0]


class Cameras:
    def __init__(self, world, scene, sample):
        self.world = world
        self._nyx_transforms = {}
        self._pixel_maps = {}
        cap = BACKEND.render.capabilities
        self.routes = {c.name: {key: (selector.partition('.')[2] or cap.renderers[0]) if selector else cap.renderers[0]
                                for key, selector in c.outputs.items()
                                if key != "rgb_debug" and self._is_ours(selector)} for c in scene.cameras}
        self.cameras = {c.name: c for c in scene.cameras if self.routes[c.name]}
        self.variants = {v for route in self.routes.values() for v in route.values()}
        if any(world.device.type not in cap.variants.get(v, cap).devices for v in self.variants):
            raise ValueError(f"Genesis renderer variants {sorted(self.variants)} cannot run on {world.device}")
        lighting = sample.values.get("_lighting", {})
        self.env_map = None
        if self.variants and scene.lighting.env_map is not None:
            rgb_renderers = {route["rgb"] for route in self.routes.values() if "rgb" in route}
            if rgb_renderers - {"nyx"}:
                raise ValueError("Genesis environment-map lighting requires Nyx for RGB")
            self.env_map = (_uniform(lighting, "env_map"), float(_uniform(lighting, "env_map_intensity")),
                            float(_uniform(lighting, "env_map_rotation")))
        self.lights = []
        for i, light in enumerate(scene.lighting.lights if self.variants else ()):
            if light.kind not in ("directional", "point"):
                raise ValueError(f"Genesis cameras do not support {light.kind!r} lights")
            v = lighting["lights"][str(i)]
            pose = _uniform(v, "pose")
            self.lights.append(dict(kind=light.kind, pos=tuple(pose[:3]), dir=tuple(-quat_to_R(pose[3:])[:, 2]),
                                    color=tuple(_uniform(v, "color")), intensity=float(_uniform(v, "intensity")),
                                    castshadow=light.cast_shadows))
        self.pose = {name: world._array(sample.values[name]["pose"]) for name in self.cameras}
        self._native = {}
        self._label_map = {0: "background"}
        self._native_links = {}
        self._lookups = {}

    def _is_ours(self, selector):
        if selector is not None:
            return selector == "genesis" or selector.startswith("genesis.")
        pipeline = self.world.render_pipeline
        return pipeline is None or pipeline.default == "genesis"

    def scene_kwargs(self):
        vis = dict(split_envs=True, segmentation_level="link")
        if self.lights:
            vis["lights"] = [dict(type=l["kind"], color=l["color"], intensity=l["intensity"],
                                  **({"dir": l["dir"]} if l["kind"] == "directional" else {"pos": l["pos"]}))
                             for l in self.lights]
        if "batch" in self.variants:
            # Cameras with debug=True still use Genesis's raster path in a batch scene.
            renderer = gs.renderers.BatchRenderer(use_rasterizer=True)
        else:
            renderer = gs.renderers.Rasterizer()
        return dict(vis_options=gs.options.VisOptions(**vis), renderer=renderer)

    def add(self, scene):
        defaults = dict(kind="directional", pos=(0., 0., 5.), dir=(-1., -1., -1.),
                        color=(1., 1., 1.), intensity=3., castshadow=True)
        if "batch" in self.variants:
            for light in self.lights or [defaults]:
                scene.add_light(**{k: v for k, v in light.items() if k != "kind"},
                                directional=light["kind"] == "directional")
        camera_opts = {}
        for name, spec in self.cameras.items():
            intr = spec.intrinsics
            if isinstance(intr, str):
                raise ValueError(f"Genesis camera {name!r} requires explicit Intrinsics, not a preset")
            w, h = spec.resolution
            if (not np.isfinite([intr.fx, intr.fy, intr.cx, intr.cy, spec.near, spec.far]).all()
                    or min(intr.fx, intr.fy, spec.near) <= 0 or spec.far <= spec.near):
                raise ValueError(f"Invalid intrinsics or clipping planes for Genesis camera {name!r}")
            for variant in sorted(set(self.routes[name].values())):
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
            opts = dict(res=(ww, hh), fov=math.degrees(2 * math.atan(hh / (2 * focal))), near=spec.near, far=spec.far)
            if variant == "nyx":
                from gs_nyx_plugin.nyx_camera_options import NyxCameraOptions

                opts.update(spp=self.world.options.get("nyx_spp", 4), denoise=self.world.options.get("nyx_denoise", True))
                if not nyx_lighting_set:
                    lights = self.lights if self.env_map else (self.lights or [defaults])
                    opts["lights"] = [dict(type=l["kind"], pos=l["pos"], dir=l["dir"],
                                           color=l["color"], intensity=l["intensity"], range=10.) for l in lights]
                    if self.env_map is not None:
                        from gs_nyx import nyx_py_sdk as nps

                        path, intensity, rotation = self.env_map
                        env_map = nps.EnvironmentMapAsset()
                        env_map.texture = str(path)
                        env_map.layout = nps.EEnvMapLayout.LongLat
                        env_map.multiplier = intensity
                        env_map.rotation = math.degrees(rotation)
                        opts["env_maps"] = (env_map,)
                    nyx_lighting_set = True  # the sensor manager shares lights across all its cameras
                cam = scene.add_sensor(NyxCameraOptions(**opts))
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

    def label(self, native, link, name):
        if name not in self._label_map.values():
            self._label_map[len(self._label_map)] = name
        self._native_links[native.idx, link.idx] = next(i for i, label in self._label_map.items() if label == name)

    def finalize(self, scene):
        if "raster" in self.variants:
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
        for variant in self.variants - {"nyx"}:
            colors = (scene.visualizer.context.seg_color_map if variant == "raster" else
                      scene.visualizer.batch_renderer._geom_retriever.seg_color_map)
            # Genesis returns a compact color index, not the native global link index.
            lookup = np.zeros(max(colors.idxc_map, default=-1) + 2, dtype=np.int32)
            for code, native_key in colors.idxc_map.items():
                lookup[code + 1] = self._native_links.get(native_key, 0)
            self._lookups[variant] = torch.as_tensor(lookup, device=self.world.device)

    def labels(self):
        return self._label_map.copy()

    def update(self, sample, rows):
        for name in self.cameras.keys() & sample.values.keys():
            self.pose[name][rows] = self.world._array(sample.values[name]["pose"])
        if self.lights and "_lighting" in sample.values:
            for i, old in enumerate(self.lights):
                update = sample.values["_lighting"]["lights"][str(i)]
                pose = _uniform(update, "pose")
                if (not np.allclose(pose[:3], old["pos"]) or not np.allclose(-quat_to_R(pose[3:])[:, 2], old["dir"])
                        or not np.allclose(_uniform(update, "color"), old["color"])
                        or not np.allclose(_uniform(update, "intensity"), old["intensity"])):
                    raise ValueError("Genesis light settings cannot be changed without a full reload")

    def _transform(self, name, rows):
        spec = self.cameras[name]
        pose = self.pose[name][rows]
        if spec.mount is not None:
            entity, link = spec.mount
            base = self.world._mount_pose(entity, link, rows)
            pose = compose_pose(base, pose, self.world.backend)
        # The contract is OpenCV (right, down, forward); Genesis uses OpenGL.
        matrix = torch.zeros((len(rows), 4, 4), dtype=pose.dtype, device=pose.device)
        matrix[:, :3, :3] = quat_to_R(pose[:, 3:]) * pose.new_tensor((1., -1., -1.))
        matrix[:, :3, 3] = pose[:, :3]
        matrix[:, 3, 3] = 1
        return matrix

    def _pack(self, name, key, variant, image, rows):
        shape, dtype = _output_spec(self.cameras[name], key, self.world.backend)
        if isinstance(image, np.ndarray):
            image = np.ascontiguousarray(image)
        value = torch.as_tensor(image, device=self.world.device)
        if value.ndim == len(shape):  # offscreen GL squeezes one rendered environment
            value = value[None]
        value = value[rows]
        pixels = self._pixel_maps.get((name, variant))
        if pixels is not None:
            y, x = pixels
            value = value[:, y[:, None], x]
        if key == "seg":
            lookup = self._lookups[variant]
            codes = value.to(torch.long) + 1
            value = lookup[torch.where((codes >= 0) & (codes < len(lookup)), codes, 0)]
        return value.to(dtype)

    def render(self, requests, rows):
        data = {name: {} for name in requests}
        pending = {"raster": [], "batch": [], "nyx": []}
        for name, keys in requests.items():
            for key, variant in keys.items():
                if self.routes[name].get(key) != variant:
                    raise ValueError(f"Genesis camera {name!r} did not enable {variant}.{key}")
                if not len(rows):
                    shape, dtype = _output_spec(self.cameras[name], key, self.world.backend)
                    data[name][key] = torch.empty((0, *shape), dtype=dtype, device=self.world.device)
            if len(rows):
                for variant in set(keys.values()):
                    pending[variant].append((name, {key for key, val in keys.items() if val == variant}))
        for variant, group in pending.items():
            by_name = {name: self._native[name, variant] for name, _ in group}
            for name, camera in by_name.items():
                transform = self._transform(name, rows)
                if variant == "nyx":
                    if name not in self._nyx_transforms:
                        self._nyx_transforms[name] = torch.eye(4, dtype=transform.dtype, device=transform.device).repeat(
                            self.world.batch_size, 1, 1)
                    current = self._nyx_transforms[name]
                    current[rows] = transform
                    camera._apply_camera_transform(current)
                else:
                    camera.set_pose(transform=transform.cpu().numpy(), envs_idx=rows.cpu().numpy())
            union = set().union(*(want for _, want in group))
            for i, (name, want) in enumerate(group):
                cam = by_name[name]
                if variant == "nyx":
                    data[name]["rgb"] = self._pack(name, "rgb", variant, cam.read().rgb[..., :3], rows)
                else:
                    # Madrona renders the whole camera batch once. Other camera reads in
                    # this tick reuse Genesis's cached batch (including all needed passes).
                    passes = union if variant == "batch" and i == 0 else want
                    rgb, depth, seg, _ = cam.render(rgb="rgb" in passes, depth="depth" in passes,
                                                    segmentation="seg" in passes, force_render=i == 0 or variant != "batch")
                    for key, image in (("rgb", rgb), ("depth", depth), ("seg", seg)):
                        if key in want:
                            data[name][key] = self._pack(name, key, variant, image, rows)
        return data
