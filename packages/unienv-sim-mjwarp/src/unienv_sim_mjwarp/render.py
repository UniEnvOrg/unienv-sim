"""MJWarp ray tracing for fused physics and externally supplied link poses."""
from __future__ import annotations

from collections.abc import Callable
from copy import copy
from functools import partial
from dataclasses import dataclass

import numpy as np
import torch
import warp as wp
from unienv_interface.backends.pytorch import PyTorchComputeBackend
from unienv_sim.errors import unsupported
from unienv_sim.world.build_report import OUTPUT_RULES
from unienv_sim.scene.sample import SceneSample
from unienv_sim.scene.spec import SpotLight
from unienv_sim.state import fields as f
from unienv_sim.state.fields import StateDict
from unienv_sim.state.kinematics import rotate, compose_pose
from unienv_sim.world.light_texture import srgb_to_linear
from unienv_sim.world.lighting import direction, spot_exponent
from unienv_sim.world.renderer import RenderOutputs, RenderRequests
from unienv_sim.world.segmentation import SEG_OUTPUTS
from unienv_sim_mujoco.lighting import (
    ambient_rgb,
    light_args,
    skybox_pixels,
    unitless_rgb,
)
from unienv_sim_mujoco.model import mj, native_id
from unienv_sim_mujoco.render_bind import (
    add_camera,
    bind_backdrop_ids,
    bind_mounts,
    bind_part_geoms,
)
from unienv_sim_mujoco.segmentation import palettes
from unienv_sim_mujoco.visual_materials import VisualMaterials as _VisualMaterials
from unienv_sim_mujoco.visual_materials import explicit_rgba

from ._upstream import mjw
from .kernels import pack_camera
from .splats import splat_groups

_RENDER_DATA = ("geom_xpos", "geom_xquat", "cam_xpos", "cam_xmat", "light_xpos", "light_xdir", "flexvert_xpos")
_BATCH_LIGHTS = ("light_diffuse", "light_specular", "light_ambient", "light_active", "light_cutoff", "light_exponent")
_RENDER_MODEL = ("geom_rgba", *_BATCH_LIGHTS)
_LINEAR8 = np.rint(255 * srgb_to_linear(np.arange(256) / 255.)).astype(np.uint8)


def _ray_texture_model(model):
    # MJWarp 4.1 uploads raw bytes regardless of tex_colorspace. Decode
    # color once per new context, never on the shared physics/GL model.
    role = mj.mjtTextureRole
    ids = np.unique(model.mat_texid[:, [int(role.mjTEXROLE_RGB), int(role.mjTEXROLE_RGBA)]])
    ids = ids[ids >= 0]
    ids = ids[model.tex_colorspace[ids] == int(mj.mjtColorSpace.mjCOLORSPACE_SRGB)]
    if not len(ids):
        return model
    result = copy(model)
    for idx in ids:
        start = int(result.tex_adr[idx])
        channels = int(result.tex_nchannel[idx])
        end = start + int(result.tex_width[idx]) * int(result.tex_height[idx]) * channels
        pixels = result.tex_data[start:end].reshape(-1, channels)
        pixels[:, :3] = _LINEAR8[pixels[:, :3]]
        result.tex_colorspace[idx] = int(mj.mjtColorSpace.mjCOLORSPACE_LINEAR)
    return result


def _matrix(q):
    eye = torch.eye(3, device=q.device, dtype=q.dtype)
    return rotate(q[..., None, :], eye, PyTorchComputeBackend).transpose(-1, -2)


@dataclass
class RayBatch:
    launch: Callable[[], None]
    context: object
    packed: dict


def _optix_error(reason):
    return unsupported(OUTPUT_RULES, "output.instance.unsupported", "mjwarp.optix",
                       f"mjwarp.optix unavailable: {reason}", role="render", consumer="mjwarp.optix")


class RayRenderer:
    """Warp ray tracing from the solver or from externally synchronized poses."""
    def _dispose_render(self):
        self._synced = {}
        self._render_transform_rows = {}
        self._transform_graphs = {}
        self._render_native_exposed = False
        self._synced_rows = None
        self._camera_pose_samples = {}
        self._camera_matrices = {}
        self._splats = {}
        self._splat_poses = {}
        self._splat_fallbacks = []
        self._render_geoms = []
        self._render_data = None
        self._render_views = {}
        self._empty_rows = self._empty_labels = self._empty_outputs = self._geom_labels = None

    def _check_splat_segmentation(self, camera):
        if self.scene.splats or self.render_plan.backdrop_geometry.get("splat"):
            raise ValueError(f"mjwarp.raytrace: camera {camera!r} requests segmentation in a scene with Gaussian "
                             "splats, but MuJoCo Warp 4.0.1 returns only rigid geom IDs. Remove the segmentation output "
                             "or render a scene without splats.")

    def _build_render(self, sample):
        self._ray_variants = {v for routes in self.render_plan.routes.values() for _, v in routes}
        if "optix" in self._ray_variants:
            try:
                import warp_optix
                warp_optix.get_context(self._wp_device)
            except Exception as exc:
                raise _optix_error(f"install unienv-sim-mjwarp[optix] and use an OptiX-capable GPU ({exc})") from exc
            if self.scene.splats or self.render_plan.backdrop_geometry.get("splat"):
                raise _optix_error("MuJoCo Warp 4.1 cannot render Gaussian splats with OptiX")
        self._cameras = self.render_cameras(self.scene)
        sample = self.render_sample(sample)
        for name, routes in self.render_plan.routes.items():
            if any(key in SEG_OUTPUTS for key, _ in routes):
                self._check_splat_segmentation(name)
        for i, c in enumerate(self._cameras.values()):
            add_camera(self._spec, i, c, "mjwarp")
        self._spec.visual.headlight.active = 0
        for light in self._spec.lights:
            light.active = False
        # Both variants use the same MuJoCo light rig and material buffers.
        self._rig_variant = next(iter(self.render_plan.lighting), None)
        plan = self.render_plan.lighting.get(self._rig_variant)
        self._rigs = plan.batch(sample) if plan is not None else ()
        self._light_names = {}
        self._shadows = False
        for rig in self._rigs:
            for light in rig.lights:
                self._shadows |= light.cast_shadows
                if light.name not in self._light_names:
                    name = self._light_names[light.name] = f"__light{len(self._light_names)}"
                    self._spec.worldbody.add_light(name=name, **light_args(light))
        self._spec.worldbody.add_light(name="__unienv_ambient", type=mj.mjtLightType.mjLIGHT_DIRECTIONAL,
                                      diffuse=(0., 0., 0.), specular=(0., 0., 0.), castshadow=False)
        if self._rigs and self._rigs[0].background is not None:
            rig = self._rigs[0]
            size = 256
            texture = skybox_pixels(rig.background, rig.exposure_ev100, size=size, classic_axes=True)
            skybox = self._spec.add_texture(name="__scene_skybox", type=mj.mjtTexture.mjTEXTURE_SKYBOX,
                                            width=size, height=6*size, nchannel=3)
            skybox.data = texture.tobytes()
        backdrop = self.render_plan.backdrop_geometry.get("splat")
        self._splats, self._splat_ids, self._splat_poses, self._splat_fallbacks = splat_groups(self.scene, sample, backdrop)
        self._render_sample = sample

    def _prepare_render_model(self):
        m = self._host
        self._camera_ids = {name: native_id(m, "camera", f"__camera{i}") for i, name in enumerate(self._cameras)}
        self._light_ids = {key: native_id(m, "light", value) for key, value in self._light_names.items()}
        self._ambient_light_id = native_id(m, "light", "__unienv_ambient")
        sky = self._skybox_id = mj.mj_name2id(m, mj.mjtObj.mjOBJ_TEXTURE, "__scene_skybox")
        m.tex_type[(m.tex_type == mj.mjtTexture.mjTEXTURE_SKYBOX) & (np.arange(m.ntex) != sky)] = (
            mj.mjtTexture.mjTEXTURE_CUBE)
        # Normalize groups for the ray tracer: Menagerie uses 0-2 for display, 3+
        # for collision. Do not render proxy geoms in role-specific physics files.
        m.geom_group[:] = np.where(np.isin(m.geom_group, (0, 1, 2)), 0, 5)
        self._geom_labels_host = palettes(self, m.ngeom)
        bind_backdrop_ids(self, m, self._geom_labels_host)
        # Combined native shapes get their labels and material directly from
        # the choice table. Only independent render trees need visibility writes.
        parts = [p for p in self._parts.values() if p.slot not in self._variants or p.has_separate_visuals]
        self._host_render_geoms, self._material_geoms = bind_part_geoms(
            m, parts, self._visuals, self.segmentation, self._geom_labels_host,
            raytrace=True, render_only=self._render_only)
        for key, (_, gids) in self._material_geoms.items():
            self._parts[key].draw_gids = gids.copy()
        for p in parts:
            if not p.present or not p.slot:
                continue
            gids = p.draw_gids
            outside = np.flatnonzero(m.geom_group == 0)
            outside = outside[~np.isin(outside, gids)]
            mats = m.geom_matid[gids]
            if np.isin(mats[mats >= 0], m.geom_matid[outside]).any():
                raise ValueError(f"mjwarp: slot {p.key!r} cannot share a visible material with other entities")
        # MJWarp only reads the RGB slot. Keep the color of an RGBA base layer
        # when it is the only one authored, without claiming texture alpha support.
        rgb, rgba = mj.mjtTextureRole.mjTEXROLE_RGB, mj.mjtTextureRole.mjTEXROLE_RGBA
        use_rgba = (m.mat_texid[:, rgb] < 0) & (m.mat_texid[:, rgba] >= 0)
        m.mat_texid[use_rgba, rgb] = m.mat_texid[use_rgba, rgba]
        self._has_skybox = bool(np.any(m.tex_type == mj.mjtTexture.mjTEXTURE_SKYBOX))

    def _bind_render(self):
        from ._native_slots import owner_table

        m = self._host
        self._geom_labels = {}
        for level, ids in self._geom_labels_host.items():
            table = np.r_[ids, np.zeros(m.nflex, np.int32)]
            for name, flex in self._flexes.items():
                table[m.ngeom + flex.id] = self.segmentation.geom_id(level, name, "surface", "surface")
            self._geom_labels[level] = owner_table(self, table, lambda s: s.labels[level])
        self._empty_labels = wp.empty((0, 0), dtype=int)
        self._empty_rows = wp.empty(0, dtype=int)
        self._empty_outputs = {k: wp.empty((0, 0, 0), dtype=dtype) for k, dtype in
                               (("rgb", wp.vec3ub), ("depth", float), ("seg", int))}
        for p in self._parts.values():
            if p.key in self._material_geoms:
                gids = p.draw_gids
                p.draw_unmat = self._tensor(gids[m.geom_matid[gids] < 0], torch.long)
                mids = np.unique(m.geom_matid[gids])
                p.draw_mat = self._tensor(mids[mids >= 0], torch.long)
                p.geom_alpha = self._tensor(m.geom_rgba[gids[m.geom_matid[gids] < 0], 3])
                p.mat_alpha = self._tensor(m.mat_rgba[mids[mids >= 0], 3])
        self._render_data = copy(self._data)
        if m.nflex:
            self._render_data.flexvert_xpos = wp.empty_like(self._data.flexvert_xpos)
        self._render_views = {k: wp.to_torch(getattr(self._render_data, k)) for k in _RENDER_DATA
                              if getattr(self._render_data, k).size}
        for k in (*_RENDER_MODEL, "mat_rgba"):
            a = getattr(self._model, k)
            if a.size:
                self._render_views[k] = wp.to_torch(a)
        self._render_geoms = [(p, i, self._tensor(gids, torch.long), self._tensor(np.c_[m.geom_pos[gids], m.geom_quat[gids]], torch.float32))
                              for p, i, gids in self._host_render_geoms]
        self._mounts = bind_mounts(self._cameras, self._entity_parts, lambda offset: self._tensor(offset, torch.float32))
        self._synced_rows = np.zeros(self.batch_size, bool)
        sample = self._render_sample
        self._camera_pose_samples = {name: self._tensor(sample.values[name]["pose"], torch.float32) for name in self._cameras}
        self._bind_light_values()
        self._axes = self._tensor([1., -1., -1.], torch.float32)
        self._camera_matrices = {name: _matrix(pose[:, 3:]) * self._axes
                                 for name, pose in self._camera_pose_samples.items() if name not in self._mounts}

    def _bind_light_values(self):
        m = self._host
        n, count = self.batch_size, m.nlight
        vals = {key: np.zeros((n, count, 3), np.float32)
                for key in ("light_xpos", "light_xdir", "light_diffuse", "light_specular", "light_ambient")}
        vals["light_active"] = np.zeros((n, count), bool)
        vals["light_cutoff"] = np.zeros((n, count), np.float32)
        vals["light_exponent"] = np.zeros((n, count), np.float32)
        if self._rigs:
            # Share scalar work for static rigs and issue one upload per field,
            # rather than one small Torch copy per light per environment.
            rows = (slice(None),) if all(r is self._rigs[0] for r in self._rigs) else range(n)
            for row in rows:
                rig = self._rigs[0 if isinstance(row, slice) else row]
                for light in rig.lights:
                    lid = self._light_ids[light.name]
                    vals["light_active"][row, lid] = True
                    vals["light_xpos"][row, lid] = light.pose.position
                    vals["light_xdir"][row, lid] = direction(light.pose)
                    vals["light_diffuse"][row, lid] = vals["light_specular"][row, lid] = unitless_rgb(light, rig.exposure_ev100)
                    if isinstance(light, SpotLight):
                        vals["light_cutoff"][row, lid] = light.cone_angle
                        vals["light_exponent"][row, lid] = spot_exponent(light.cone_angle, light.cone_softness)
                if rig.dome is not None:
                    lid = self._ambient_light_id
                    vals["light_active"][row, lid] = True
                    vals["light_ambient"][row, lid] = ambient_rgb(rig.dome, rig.exposure_ev100)
        self._light_values = {key: self._tensor(value) for key, value in vals.items()}

    def _set_visibility(self, p, rows):
        if "render" not in self.roles or not p.slot or p.key not in self._material_geoms:
            return
        active = self._active(p, rows)[:, None]
        for key, idx, alpha in (("geom_rgba", p.draw_unmat, p.geom_alpha), ("mat_rgba", p.draw_mat, p.mat_alpha)):
            if len(idx):
                self._put(self._render_views[key][..., 3], rows, idx, torch.where(active, alpha, 0.))

    def update_scene(self, sample: SceneSample, mask: torch.Tensor | np.ndarray | None = None) -> None:
        sample = self.render_sample(sample)
        self._transform_graphs.clear()
        self._invalidate_render_transforms()
        ids = sample.env_ids
        for name, old in self._splat_poses.items():
            if name in sample.values and np.any(sample.values[name]["pose"] != old[ids]):
                raise ValueError("mjwarp: splat pose changes require a full reload")
        rows = self._tensor(ids, torch.long)
        for name, tensor in self._camera_pose_samples.items():
            if "pose" in sample.values.get(name, {}):
                value = self._tensor(sample.values[name]["pose"], torch.float32)
                tensor[rows] = value
                if name in self._camera_matrices:
                    self._camera_matrices[name][rows] = _matrix(value[:, 3:]) * self._axes

    def update_render_lighting(self, sample):
        rigs = self.lighting(self._rig_variant).batch(sample)
        first = rigs[0]
        if first.background != self._rigs[0].background:
            # The sky is a shared texture embedded in captured ray contexts.
            # Retire those contexts, not the physics model/graphs.
            idx = self._skybox_id
            if idx < 0:
                raise RuntimeError("mjwarp: a runtime edit cannot add a skybox")
            texture = skybox_pixels(first.background, first.exposure_ev100, size=256, classic_axes=True)
            start = self._host.tex_adr[idx]
            self._host.tex_data[start:start+texture.size] = texture.ravel()
            torch.cuda.current_stream(self.device).synchronize()
            self._contexts.clear()
        self._transform_graphs.clear()
        self._rigs = rigs
        self._bind_light_values()
        self._invalidate_render_transforms()

    def sync(self, state: StateDict, mask: torch.Tensor | np.ndarray | None = None) -> None:
        if not self._render_only:
            return
        ids = self.env_ids(mask)
        rows = slice(None) if mask is None else self._tensor(ids, torch.long)
        for name, fields in state.items():
            current = self._synced.setdefault(name, {})
            for key in (f.BODY_POSE, f.SLOT_CHOICE, f.ACTIVE):
                if key in fields:
                    value = self._tensor(fields[key])
                    if key not in current:
                        current[key] = value.new_zeros((self.batch_size, *value.shape[1:]))
                    current[key][rows] = value
        for name, flex in self._flexes.items():
            verts = self._tensor(state[name][f.VERTEX_POS], torch.float32)
            dest = self._render_views["flexvert_xpos"]
            if tuple(verts.shape) != (len(ids), len(flex.origin), 3):
                raise ValueError(f"mjwarp: invalid canonical vertex shape for {name!r}")
            dest[rows, flex.vertices] = verts
        self._invalidate_render_transforms()
        self._synced_rows[ids] = True
        for p in self._parts.values():
            self._set_visibility(p, rows)

    def _active(self, p, rows):
        if self._render_only:
            return self._synced[p.slot][f.SLOT_CHOICE][rows] == p.choice
        return p.active[rows]

    def _part_poses(self, p, rows):
        return self._synced[p.entity][f.BODY_POSE][rows] if self._render_only else self._body(p, rows)

    def _invalidate_render_transforms(self):
        self._render_transform_rows.clear()

    def _ensure_render_transforms(self, signature, ids, rows, dense):
        cameras = tuple(name for name, _ in signature)
        if self._render_native_exposed:
            self._update_transforms(cameras, rows)
            return
        coverage = self._render_transform_rows
        if all(name in coverage and coverage[name][ids].all() for name in cameras):
            return
        if dense and not self._slots and not self._flexes and (
                self._render_only or all(p.present and not p.virtual for p in self._parts.values())):
            # Geometry bindings are fixed until reload. Sync and physics write
            # poses in place; camera and light edits retire these graphs.
            poses = ([v[f.BODY_POSE] for v in self._synced.values() if f.BODY_POSE in v]
                     if self._render_only else [self._poses])
            inputs = (*poses, *(self._camera_pose_samples[name] for name in cameras), *self._light_values.values())
            key = signature, tuple(value.data_ptr() for value in inputs)
            # Bound warm-up entries too, even when input buffers keep changing.
            if len(self._transform_graphs) >= 16 and key not in self._transform_graphs:
                self._transform_graphs.clear()
            self._torch_graph(self._transform_graphs, key, lambda: self._update_transforms(cameras, rows))
        else:
            self._update_transforms(cameras, rows)
        for name in cameras:
            if name not in coverage:
                coverage[name] = np.zeros(self.batch_size, dtype=bool)
            coverage[name][ids] = True

    def _update_transforms(self, requests, rows):
        out = self._render_views
        if not self._render_only:
            # Physics advances qpos after computing the solver's flex kinematics.
            # Render the integrated positions (same canonical mapping as state()).
            for flex in self._flexes.values():
                q = self._data_view("qpos")[rows][:, flex.q_flat].reshape(-1, *flex.origin.shape)
                out["flexvert_xpos"][rows, flex.vertices] = q + flex.origin_gpu
        for p, index, gids, local in self._render_geoms:
            pose = compose_pose(self._part_poses(p, rows)[:, index, None, :], local, self.backend)
            self._put(out["geom_xpos"], rows, gids, pose[..., :3])
            self._put(out["geom_xquat"], rows, gids, pose[..., 3:])
        for name in requests:
            pose = self._camera_pose_samples[name][rows]
            if name in self._mounts:
                entity, entries = self._mounts[name]
                mounts = []
                for p, idx, local in entries:
                    if not p.present:
                        continue
                    parent = self._part_poses(p, rows)[:, idx]
                    parent = parent if local is None else compose_pose(parent, local, self.backend)
                    mounts.append((p, parent))
                parent = mounts[0][1]
                for p, candidate in mounts[1:]:
                    parent = torch.where(self._active(p, rows)[:, None], candidate, parent)
                pose = compose_pose(parent, pose, self.backend)
                matrix = _matrix(pose[:, 3:]) * self._axes
            else:
                matrix = self._camera_matrices[name][rows]
            cid = self._camera_ids[name]
            out["cam_xpos"][rows, cid] = pose[:, :3]
            out["cam_xmat"][rows, cid] = matrix
        for field, values in self._light_values.items():
            out[field][rows] = values[rows]

    def _batch(self, count, signature, full, backend):
        key = backend, count, signature, full
        hit = self._contexts.pop(key, None)
        if hit is not None:
            self._contexts[key] = hit
            return hit
        cameras = [self._cameras[name] for name, _ in signature]
        m, d = self._model, self._render_data
        packed = {}
        if not full:
            m, d = copy(m), copy(d)
            d.nworld = count
            for native, fields in ((d, _RENDER_DATA), (m, (*_RENDER_MODEL, "mat_rgba"))):
                for field in fields:
                    a = getattr(native, field)
                    if a.size and (native is d or a.shape[0] > 1):
                        new = wp.empty((count, *a.shape[1:]), dtype=a.dtype)
                        setattr(native, field, new)
                        packed[field] = wp.to_torch(new)
        params = dict(self._splats)
        if params:
            params["splat_group_id"] = self._splat_ids
        # The public 4.1 context reads model-wide clipping at construction.
        # Each existing clip group gets its own context; restore the host
        # visual options before any other group or consumer uses the model.
        host = _ray_texture_model(self._host)
        clip = host.vis.map
        saved = clip.znear, clip.zfar
        saved_extent = extent = host.stat.extent
        if backend == "optix":
            # MJWarp packs worlds into origin-centred cells scaled by stat.extent.
            # A split host compiles the visuals at the origin, before pose sync.
            # Include the sampled workspace, not just the largest local mesh.
            for values in self._render_sample.values.values():
                for field in ("pose", "base_pose"):
                    if field in values:
                        extent = max(extent, float(np.abs(values[field][..., :3]).max()))
        try:
            host.stat.extent = extent
            clip.znear, clip.zfar = cameras[0].near / extent, cameras[0].far / extent
            # BVH/texture creation requires a Warp-owned stream (not Torch stream 0).
            with wp.ScopedStream(self._capture_stream, sync_enter=False):
                rc = mjw.create_render_context(host, nworld=count, backend=backend,
                    cam_active=[self._camera_ids[c.name] for c in cameras], enabled_geom_groups=[0],
                    render_rgb=["rgb" in keys for _, keys in signature], render_depth=[True]*len(cameras),
                    render_seg=[bool(SEG_OUTPUTS.intersection(keys)) for _, keys in signature], render_skybox=self._has_skybox,
                    # Smooths shell extrusion, not the geometric normal returned at a ray hit.
                    flex_render_smooth=True, use_shadows=self._shadows, **params)
        finally:
            host.stat.extent = saved_extent
            clip.znear, clip.zfar = saved
        wp.synchronize_stream(self._capture_stream)

        # Upstream can warn and silently switch to Warp (device, model, instance limit).
        if backend == "optix" and rc.backend != "optix":
            raise _optix_error("MuJoCo Warp rejected this model or device; refusing Warp fallback")

        def trace():
            if rc.bvh_ngeom or rc.bvh_nflexgeom:
                mjw.refit_bvh(m, d, rc)
            mjw.render(m, d, rc)

        if backend == "optix":
            launch = trace  # OptiX refits and launches are not CUDA-graph capturable.
        else:
            launch = partial(self._launch, self._capture(trace))

        hit = RayBatch(launch, rc, packed)
        if len(self._contexts) >= 4:
            # Retired contexts must remain alive until in-flight rays finish.
            torch.cuda.current_stream(self.device).synchronize()
            self._contexts.pop(next(iter(self._contexts)))
            self._transform_graphs.clear()
        self._contexts[key] = hit
        return hit

    def output_metadata(self, camera: str, output: str, renderer: str) -> dict:
        from unienv_sim.plugins.torch_cuda import cuda_metadata

        return cuda_metadata("optix" if renderer == "optix" else "warp", self.device)

    def _set_visual_base_color(self, variant, ids, gids, color):
        if variant not in self._ray_variants:
            raise ValueError(f"mjwarp: unknown material renderer {variant!r}")
        rows = self._tensor(ids, torch.long)
        self._transform_graphs.clear()
        cols = self._tensor(gids, torch.long)
        self._put(self._render_views["geom_rgba"], rows, cols, self._tensor(explicit_rgba(color))[:, None, :])

    def render_adapter_decisions(self, sample, variants):
        from unienv_sim.world.build_report import output_id
        from unienv_sim.world.renderer import Renderer

        rows = Renderer.render_adapter_decisions(self, sample, variants)
        affected = [output_id(camera, output) for camera, routes in self.render_plan.routes.items()
                    for output, variant in routes if variant in variants and output in {"rgb", "rgb_debug"}]
        if affected:
            rows.extend({**item, "outputs": affected} for item in self._splat_fallbacks)
        return rows

    def render(self, requests: RenderRequests, mask: torch.Tensor | np.ndarray | None = None) -> RenderOutputs:
        for name, outputs in requests.items():
            if SEG_OUTPUTS.intersection(outputs):
                self._check_splat_segmentation(name)
        ids = self.env_ids(mask)
        n = len(ids)
        if self._render_only and not self._synced_rows[ids].all():
            raise ValueError("mjwarp: sync selected rows before rendering")
        result = {name: {} for name in requests}
        # Stable camera ordering also determines upstream output offsets.
        for name, outputs in requests.items():
            c = self._cameras[name]
            w, h = c.resolution
            for key, variant in outputs.items():
                if variant not in self._ray_variants or key not in self.render_capabilities.outputs or key == "normals":
                    raise ValueError(f"mjwarp: unsupported camera output {variant}.{key}")
                if not n:
                    shape, dtype = ((h, w), torch.int32) if key in SEG_OUTPUTS else {
                        "rgb": ((h, w, 3), torch.uint8), "depth": ((h, w), torch.float32)}[key]
                    result[name][key] = torch.empty((0, *shape), device=self.device, dtype=dtype)
        signature = tuple((name, tuple(sorted(requests[name]))) for name in self._cameras if requests.get(name))
        if not n or not signature:
            return result
        full = n == self.batch_size or bool(self._splats)
        rows = slice(None) if n == self.batch_size else self._upload_rows(ids)
        with self._cuda():
            self._ensure_render_transforms(signature, ids, rows, mask is None)
            ranges = {}
            for name, keys in signature:
                c = self._cameras[name]
                by_backend = {}
                for key in keys:
                    backend = "optix" if requests[name][key] == "optix" else "warp"
                    by_backend.setdefault(backend, []).append(key)
                for backend, subset in by_backend.items():
                    ranges.setdefault((backend, c.near, c.far), []).append((name, tuple(subset)))
            for (backend, _, _), group in ranges.items():
                self._render_group(backend, tuple(group), full, rows, n, result)
        return result

    def _render_group(self, backend, signature, full, rows, n, result):
        # OptiX translates each world to a different floating-point cell.
        # Preserve row IDs even for masks so hit tests and depth are unchanged.
        # As with OptiX, keep native dataid/matid/geometry tables indexed by
        # global row; the final pack selects the requested cameras' rows.
        full = full or backend == "optix" or bool(self._variants)
        # Power-of-two capacities amortize BVH creation and graph capture over
        # nearby mask sizes, while tracing fewer than 2x their actual rays.
        capacity = self.batch_size if full else min(self.batch_size, 1 << (n - 1).bit_length())
        # If the bucket already traces the whole batch, use the full graph
        # and gather the selected pixels rather than duplicating its buffers.
        full = capacity == self.batch_size
        batch = self._batch(capacity, signature, full, backend)
        if not full:
            if capacity != n:
                rows = torch.cat((rows, rows[-1:].expand(capacity - n)))
            for field, out in batch.packed.items():
                torch.index_select(self._render_views[field], 0, rows, out=out)
        batch.launch()
        rc = batch.context
        dr, rr, sr = 0, 0, 0
        selected = wp.from_torch(rows.to(torch.int32)) if full and not isinstance(rows, slice) else self._empty_rows
        for name, keys in signature:
            c = self._cameras[name]
            w, h = c.resolution
            outputs = dict(self._empty_outputs)
            seg = next(iter(SEG_OUTPUTS.intersection(keys)), None)
            for key in keys:
                native = "seg" if key == seg else key
                shape, torch_type, warp_type = {
                    "rgb": ((n, h, w, 3), torch.uint8, wp.vec3ub),
                    "depth": ((n, h, w), torch.float32, wp.float32),
                    "seg": ((n, h, w), torch.int32, wp.int32),
                }[native]
                output = result[name][key] = torch.empty(shape, dtype=torch_type, device=self.device)
                outputs[native] = wp.from_torch(output, dtype=warp_type)
            wp.launch(pack_camera, (n, h, w), [rc.rgb_data, rc.depth_data, rc.seg_data, selected,
                self._geom_labels[seg[4:]] if seg else self._empty_labels, self._host.ngeom, int(mjw.ObjType.FLEX),
                w, c.far, rr, dr, sr,
                outputs["rgb"], outputs["depth"], outputs["seg"]])
            dr += w*h
            rr += w*h if "rgb" in keys else 0
            sr += w*h if seg else 0


class VisualMaterials(_VisualMaterials):
    backend_name = "mjwarp"
