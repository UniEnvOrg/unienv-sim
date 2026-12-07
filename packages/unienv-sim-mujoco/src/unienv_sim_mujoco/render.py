"""Classic GL camera and visual attachment path. No OpenGL context until the first render."""

from contextlib import ExitStack

import numpy as np

from unienv_sim.scene.spec import PointLight, SpotLight
from unienv_sim.world.light_texture import linear_to_srgb
from unienv_sim.world.lighting import direction, spot_exponent
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import compose_pose
from unienv_sim.viz.api import _numpy
from unienv_sim.world.segmentation import SEG_OUTPUTS

from ._scene import bind_backdrop_ids
from ._segmentation import bind_geom_ids, palettes
from .gpu import make_classic, validate_gpu
from .image_passes import classic_geometry, normals_from_depth
from .lighting import ambient_rgb, light_args, skybox_pixels, unitless_rgb
from .model import mj, native_id
from .visual_materials import explicit_rgba


_SRGB8 = np.rint(linear_to_srgb(np.arange(256) / 255.) * 255.).astype(np.uint8)
_GL_AXES = np.diag([1., -1., -1.])  # OpenCV right/down/forward -> GL right/up/back


def rotation(quat):
    mat = np.empty(9)
    mj.mju_quat2Mat(mat, quat)
    return mat.reshape(3, 3)


class ClassicGL:
    def _add_cameras_lights(self, scene, sample):
        self._gl = {}
        self._render_metadata = {}
        options = scene.physics.backends.get("mujoco", {}) if self._render_only else self.options
        self._gpu = validate_gpu(getattr(self, "render_options", {}).get("render_gpu", options.get("render_gpu")))
        self._filament = None
        self._vis_option = mj.MjvOption()
        self._vis_option.sitegroup[:] = 0
        self._vis_option.flags[mj.mjtVisFlag.mjVIS_FLEXFACE] = True
        self._vis_option.flags[mj.mjtVisFlag.mjVIS_FLEXEDGE] = True
        self._debug = {}
        self._cameras = {c.name: c for c in scene.cameras}
        self._rigs, self._light_names = {}, {}
        self._skybox_size = 256
        self._render_sample = dict(sample.values)
        if "render" not in self.roles:
            return
        for i, c in enumerate(scene.cameras):
            k = c.intrinsics
            if isinstance(k, str) or not np.all(np.isfinite((k.fx, k.fy, k.cx, k.cy, c.near, c.far))) or not (
                0 < c.near < c.far and min(k.fx, k.fy, *c.resolution) > 0
            ):
                raise ValueError(f"mujoco.gl: camera {c.name!r} needs valid explicit pinhole intrinsics and clipping planes")
            w, h = c.resolution
            self._spec.worldbody.add_camera(name=f"__camera{i}", resolution=(w, h), ipd=0,
                                            sensor_size=(w, h), focal_pixel=(k.fx, k.fy),
                                            principal_pixel=(w/2 - k.cx - .5, h/2 - k.cy - .5))
        if scene.cameras:
            self._spec.visual.global_.offwidth = max(c.resolution[0] for c in scene.cameras)
            self._spec.visual.global_.offheight = max(c.resolution[1] for c in scene.cameras)
        # The scene option controls all illumination, including the headlight. Physics
        # assets can contain authored lights; they are not part of the scene rig.
        self._spec.visual.headlight.active = 0
        for light in self._spec.lights:
            light.active = False
        for variant, plan in getattr(self, "_lighting_plans", {}).items():
            rigs = self._rigs[variant] = plan.batch(sample)
            bank = self._light_names[variant] = {}
            for rig in plan.batch(sample, uncapped=True) if plan.capabilities.max_lights is not None else rigs:
                for light in rig.lights:
                    if light.name not in bank:
                        name = bank[light.name] = f"__{variant}_light{len(bank)}"
                        args = light_args(light)
                        if variant == "gl" and args["type"] == mj.mjtLightType.mjLIGHT_POINT:
                            # Classic skips mjLIGHT_POINT. An OpenGL spotlight with a
                            # 180 degree cutoff is exactly an omnidirectional emitter.
                            args.update(type=mj.mjtLightType.mjLIGHT_SPOT, cutoff=90., exponent=0.)
                        self._spec.worldbody.add_light(name=name, **args)
            if variant == "gl":
                self._spec.worldbody.add_light(name="__unienv_ambient", type=mj.mjtLightType.mjLIGHT_DIRECTIONAL,
                                               castshadow=False, diffuse=(0., 0., 0.), specular=(0., 0., 0.))
                size = self._skybox_size
                skybox = self._spec.add_texture(name="__unienv_skybox", type=mj.mjtTexture.mjTEXTURE_SKYBOX,
                                                width=size, height=6*size, nchannel=3)
                skybox.data = bytes(18*size*size)

    def _bind_render(self):
        m = self._model
        self._camera_ids = {name: native_id(m, "camera", f"__camera{i}") for i, name in enumerate(self._cameras)}
        self._light_ids = {variant: {key: native_id(m, "light", val) for key, val in bank.items()}
                           for variant, bank in self._light_names.items()}
        if "gl" in self._rigs:
            self._ambient_id = native_id(m, "light", "__unienv_ambient")
            self._skybox_id = native_id(m, "texture", "__unienv_skybox")
            # The classic renderer uses the first skybox in the model.
            m.tex_type[(m.tex_type == mj.mjtTexture.mjTEXTURE_SKYBOX) & (np.arange(m.ntex) != self._skybox_id)] = (
                mj.mjtTexture.mjTEXTURE_CUBE)
        self._geom_labels = palettes(self, m.ngeom)
        bind_backdrop_ids(self, m, self._geom_labels)
        self._normal_geom_ids = np.arange(1, m.ngeom + m.nflex + 1, dtype=np.int32)
        self._visual_only = []
        self._material_geoms = {}
        self._material_colors = {}
        visual_by_key = {v.part.key: v for v in self._visuals}
        for part in self._parts.values():
            if not part.present:
                continue
            visual = visual_by_key.get(part.key)
            if visual:
                body_ids = []
                for link in part.ir.links:
                    source = visual.body_map.get(link.name, link.name)
                    name = visual.prefix + ("root" if source == visual.root_name else source)
                    if link.name.startswith("__mj_intermediate_"):
                        body_ids.append(mj.mj_name2id(m, mj.mjtObj.mjOBJ_BODY, name))
                    else:
                        body_ids.append(native_id(m, "body", name))
            else:
                body_ids = part.index.native_body_ids
            selected_geoms = []
            for i, (bid, link) in enumerate(zip(body_ids, part.ir.links)):
                gids = np.flatnonzero(m.geom_bodyid == bid)
                # Collision-only geoms (groups 3+) are not displayed. With a
                # role-specific visual model, the physics geoms stay hidden.
                visible = gids[m.geom_group[gids] < 3]
                selected_geoms.extend(visible)
                bind_geom_ids(self.segmentation, self._geom_labels, m, part, link.name, visible, visual)
                if visual:
                    self._visual_only.append((part, i, gids))
            self._material_geoms[part.key] = visual or part, np.asarray(selected_geoms, dtype=np.intp)
            if visual:
                visual.ids = (np.flatnonzero(np.isin(m.geom_bodyid, body_ids)), body_ids)
        for level, palette in self._geom_labels.items():
            self._geom_labels[level] = np.r_[palette, np.zeros(m.nflex, np.int32)]
            for name, flex in self._flexes.items():
                self._geom_labels[level][m.ngeom + flex.id] = self.segmentation.geom_id(level, name, "surface", "surface")
        self._geom_ids_with_background = {level: np.r_[np.int32(0), palette]
                                          for level, palette in self._geom_labels.items()}
        self._mounts = {}
        for name, camera in self._cameras.items():
            if camera.mount is None:
                continue
            entity, link = camera.mount
            parts = self._entity_parts(entity)
            entries = {}
            for part in parts:
                offset = next((fr for fr in part.ir.frames if fr.name == link), None)
                idx = tuple(l.name for l in part.ir.links).index(offset.link if offset is not None else link)
                entries[part.key] = idx, (None if offset is None else np.asarray((*offset.origin.position, *offset.origin.quat)))
            self._mounts[name] = (entity, entries)

    def update_scene(self, sample, mask=None):
        for name in self._cameras:
            if name in sample.values:
                self._render_sample[name]["pose"][sample.env_ids] = sample.values[name]["pose"]

    def update_render_lighting(self, sample):
        for variant in self._rigs:
            self._rigs[variant] = self.lighting(variant).batch(sample)

    def sync(self, state, mask=None):
        if not self._render_only:
            return
        ids = self._ids(mask)
        for name, fields in state.items():
            current = self._synced.setdefault(name, {})
            for key in (f.BODY_POSE, f.ACTIVE, f.SLOT_CHOICE, f.VERTEX_POS):
                if key in fields:
                    val = _numpy(fields[key])
                    if key not in current:
                        current[key] = np.zeros((self.batch_size, *val.shape[1:]), val.dtype)
                    current[key][ids] = val
        self._synced_rows[ids] = True

    def _part_poses(self, part, row, data):
        if self._render_only:
            return self._synced[part.entity][f.BODY_POSE][row]
        return part.values[f.BODY_POSE][row]

    def _hidden(self, part, row):
        if not part.slot:
            return False
        choices = (self._synced[part.slot][f.SLOT_CHOICE] if self._render_only else self._choices[part.slot])
        return choices[row] != part.choice

    def _update_visuals(self, row, data):
        m = self._model
        if self._render_only:
            for name, flex in self._flexes.items():
                data.qpos[flex.q] = self._synced[name][f.VERTEX_POS][row] - flex.origin
            if self._flexes:
                mj.mj_kinematics(m, data)
                mj.mj_comPos(m, data)
        if self._flexes:
            mj.mj_flex(m, data)
        for part, i, gids in self._visual_only:
            if len(gids) and not self._hidden(part, row):
                pose = self._part_poses(part, row, data)[i]
                mat = rotation(pose[3:])
                data.geom_xpos[gids] = m.geom_pos[gids] @ mat.T + pose[:3]
                for g in gids:
                    data.geom_xmat[g] = (mat @ rotation(m.geom_quat[g])).ravel()

    def _camera_pose(self, name, row, data):
        pose = self._render_sample[name]["pose"][row]
        if name in self._mounts:
            entity, entries = self._mounts[name]
            part = next((p for p in self._entity_parts(entity) if not self._hidden(p, row)), None)
            if part is None:
                # An explicitly named split-slot choice can be inactive.
                part = self._entity_parts(entity)[0]
            idx, offset = entries[part.key]
            parent = self._part_poses(part, row, data)[idx]
            pose = compose_pose(parent if offset is None else compose_pose(parent, offset), pose)
        return pose

    def _renderer(self, variant, camera):
        if variant == "filament":
            if self._filament is None:
                from .filament import Filament
                self._filament = Filament(self._model, self._vis_option, self._gpu, self.graphics_paths[variant][1], self._flexes.values())
                self._render_metadata[variant] = self._filament.metadata
            return self._filament
        w, h = camera.resolution
        api = self.graphics_paths[variant][0]
        key = None if api == "opengl-egl" else (w, h)
        if key not in self._gl:
            m = self._model
            renderer, metadata, surface = make_classic(
                m, w, h, max(10000, m.ngeom * 2 + 512), self._gpu, api, getattr(self, "_egl_surface", None))
            self._gl[key], self._render_metadata[variant], self._egl_surface = renderer, metadata, surface
            if key is not None:
                renderer._unienv_geoms = renderer.scene.geoms
        renderer = self._gl[key]
        if key is None:
            renderer.resize(w, h)
        return renderer

    def _parity_render_decisions(self, sample, variants):
        from unienv_sim.world._build_report import OUTPUT_RULES, output_id
        from unienv_sim.world.renderer import Renderer

        rows = Renderer._parity_render_decisions(self, sample, variants)
        for camera, routes in self._render_routes.items():
            for output, variant in routes:
                if output == "normals" and variant in variants:
                    subject = output_id(camera, output)
                    item = OUTPUT_RULES.decide("output.normals.depth", subject, subject=camera,
                        consumer=f"mujoco.{variant}", role="render")
                    rows.append({**item.to_metadata(), "outputs": [subject]})
        return rows

    def output_metadata(self, camera, output, renderer):
        self._renderer(renderer, self._cameras[camera])
        metadata = dict(self._render_metadata[renderer])
        if output == "normals":
            metadata.update(frame="camera", normals_kind="depth_geometric", invalid="nan", facing="camera")
        return metadata

    def _activate_lights(self, data, variant, row):
        model = self._model
        rig = self._rigs[variant][row]
        model.light_active[:] = False
        ids = self._light_ids[variant]
        for light in rig.lights:
            lid = ids[light.name]
            data.light_xpos[lid], data.light_xdir[lid] = light.pose.position, direction(light.pose)
            model.light_active[lid] = True
            if variant == "gl":
                model.light_diffuse[lid] = unitless_rgb(light, rig.exposure_ev100)
        if variant == "gl":
            model.light_active[self._ambient_id] = True
            model.light_ambient[self._ambient_id] = ambient_rgb(rig.dome, rig.exposure_ev100)
        return rig

    def _set_gl_skybox(self, renderer, rig):
        pixels = skybox_pixels(rig.background, rig.exposure_ev100, size=self._skybox_size, classic_axes=True)
        if getattr(renderer, "_unienv_sky", None) is not pixels:
            model, idx = self._model, self._skybox_id
            start = model.tex_adr[idx]
            model.tex_data[start:start+pixels.size] = pixels.ravel()
            if hasattr(renderer, "upload_texture"):
                renderer.upload_texture(model, idx)
            else:
                if renderer._gl_context is not None:
                    renderer._gl_context.make_current()
                mj.mjr_uploadTexture(model, renderer._mjr_context, idx)
            renderer._unienv_sky = pixels
        renderer.scene.flags[mj.mjtRndFlag.mjRND_SKYBOX] = True

    def _geometry_labels(self, seg, keys):
        # Normals always respect native geom boundaries, independent of the
        # segmentation level selected by the camera (including no seg output).
        if "normals" in keys:
            return self._normal_geom_ids
        return self._geom_labels[seg[4:]] if seg else self._normal_geom_ids

    def _geometry_output(self, key, seg, results, camera, keys):
        if key == "normals":
            return normals_from_depth(results["depth"], camera, results["seg"])
        if key == seg:
            ids = results["seg"]
            return self._geom_ids_with_background[key[4:]][ids] if "normals" in keys else ids
        return results[key]

    def render(self, requests, mask=None):
        rows = self._ids(mask)
        if not self._render_only:
            self._refresh(rows)
        if self._render_only and not self._synced_rows[rows].all():
            raise ValueError("mujoco.gl: sync selected environments before rendering")
        m = self._model
        result = {}
        groups = m.geom_group.copy()
        gl_edits = self._material_colors.get("gl", {})
        gl_color_ids = sorted({gid for edits in gl_edits.values() for gid in edits})
        original_rgba = m.geom_rgba[gl_color_ids].copy() if gl_color_ids else None
        clip = (m.vis.map.znear, m.vis.map.zfar)
        diffuse, ambient, active = m.light_diffuse.copy(), m.light_ambient.copy(), m.light_active.copy()
        egl_bound = False
        with ExitStack() as binding:
            try:
                for name, outputs in requests.items():
                    c = self._cameras[name]
                    w, h = c.resolution
                    frames = result[name] = {}
                    for key, variant in outputs.items():
                        if variant not in self.render_capabilities.renderers or key not in self.render_capabilities.outputs:
                            raise ValueError(f"mujoco.gl: unsupported request {variant}.{key}")
                        channels, dtype = (((), np.int32) if key in SEG_OUTPUTS else
                                           {"depth": ((), np.float32), "normals": ((3,), np.float32)}.get(key, ((3,), np.uint8)))
                        frames[key] = np.empty((len(rows), h, w, *channels), dtype)
                    if not len(rows) or not outputs:
                        continue
                    classic = {key for key, variant in outputs.items() if variant == "gl"}
                    filament = {key for key, variant in outputs.items() if variant == "filament"}
                    renderer = self._renderer("gl", c) if classic else None
                    if not egl_bound and classic and self._egl_surface is not None:
                        binding.enter_context(self._egl_surface.as_current())
                        egl_bound = True
                    if filament:
                        self._renderer("filament", c)
                    m.vis.map.znear, m.vis.map.zfar = c.near / m.stat.extent, c.far / m.stat.extent
                    for i, row in enumerate(rows):
                        d = self._render_data(row)
                        m.geom_group[:] = groups
                        for part in self._parts.values():
                            if part.present and not self._render_only and (part.has_separate_visuals or self._hidden(part, row)):
                                m.geom_group[part.gids] = 5
                        for visual in self._visuals:
                            if self._hidden(visual.part, row):
                                m.geom_group[visual.ids[0]] = 5
                        self._update_visuals(row, d)
                        pose = self._camera_pose(name, row, d)
                        cid = self._camera_ids[name]
                        d.cam_xpos[cid], d.cam_xmat[cid] = pose[:3], (rotation(pose[3:]) @ _GL_AXES).ravel()
                        if filament:
                            seg = next(iter(filament & SEG_OUTPUTS), None)
                            labels = self._geometry_labels(seg, filament)
                            native = filament - SEG_OUTPUTS - {"normals"}
                            if seg:
                                native.add("seg")
                            if "normals" in filament:
                                native |= {"depth", "seg"}
                            rig = self._activate_lights(d, "filament", row)
                            self._filament.prepare(m, d, self._light_ids["filament"], rig)
                            self._filament.set_base_colors(self._material_colors.get("filament", {}).get(row, {}))
                            results = self._filament.render(d, c, pose, cid, native, labels, self._append_debug, row)
                            for key in filament:
                                frames[key][i] = self._geometry_output(key, seg, results, c, filament)
                        if not classic:
                            continue
                        rig = self._activate_lights(d, "gl", row)
                        row_edits = gl_edits.get(row, {})
                        if row_edits:
                            m.geom_rgba[list(row_edits)] = list(row_edits.values())
                        try:
                            renderer.update_scene(d, camera=cid, scene_option=self._vis_option)
                        finally:
                            if row_edits:
                                m.geom_rgba[gl_color_ids] = original_rgba
                        # Classic mjv_updateScene in 4.0.1 doesn't propagate the
                        # deprecated attenuation/exponent fields from MjModel.
                        lights = {self._light_ids["gl"][light.name]: light for light in rig.lights}
                        for native in renderer.scene.lights[:renderer.scene.nlight]:
                            if native.id >= 0:
                                native.attenuation[:] = m.light_attenuation[native.id]
                                native.exponent = m.light_exponent[native.id]
                                light = lights.get(native.id)
                                if type(light) is PointLight:
                                    native.cutoff = 180.
                                elif isinstance(light, SpotLight):
                                    native.cutoff = light.cone_angle
                                    native.exponent = spot_exponent(light.cone_angle, light.cone_softness)
                        if classic & {"rgb", "rgb_debug"}:
                            self._set_gl_skybox(renderer, rig)
                        if "rgb" in classic:
                            renderer.render(out=frames["rgb"][i])
                            frames["rgb"][i] = _SRGB8[frames["rgb"][i]]
                        seg = next(iter(classic & SEG_OUTPUTS), None)
                        labels = self._geometry_labels(seg, classic)
                        native = classic & {"depth"}
                        if seg:
                            native.add("seg")
                        if "normals" in classic:
                            native |= {"depth", "seg"}
                        if native:
                            results = classic_geometry(renderer, native, m, labels)
                            for key in classic & ({"depth", "normals"} | SEG_OUTPUTS):
                                frames[key][i] = self._geometry_output(key, seg, results, c, classic)
                        if "rgb_debug" in classic:
                            self._append_debug(renderer.scene, row, renderer.geoms if hasattr(renderer, "geoms") else renderer._unienv_geoms)
                            renderer.render(out=frames["rgb_debug"][i])
                            frames["rgb_debug"][i] = _SRGB8[frames["rgb_debug"][i]]
            finally:
                m.geom_group[:] = groups
                m.light_diffuse[:], m.light_ambient[:], m.light_active[:] = diffuse, ambient, active
                m.vis.map.znear, m.vis.map.zfar = clip
        return result

    def _set_visual_base_color(self, variant, ids, gids, color):
        if variant not in self._rigs:
            raise ValueError(f"mujoco: variant {variant!r} is not built")
        edits = self._material_colors.setdefault(variant, {})
        for row, rgba in zip(ids, explicit_rgba(color)):
            edits.setdefault(int(row), {}).update(dict.fromkeys(gids, rgba))

    def draw_debug(self, primitives, mask=None):
        """Replace the pending native pass, respecting each drawing's global env mask."""
        self._debug = {row: tuple((p.kind, p.color, data) for p in primitives if (data := p.for_env(row)) is not None)
                       for row in self._ids(mask)}

    def _append_debug(self, scene, row, geoms):
        def geom(kind, size, pos, color):
            if scene.ngeom >= scene.maxgeom:
                raise ValueError("mujoco.gl: debug geometry exceeds mjvScene capacity")
            g = geoms[scene.ngeom]
            mj.mjv_initGeom(g, kind, np.asarray(size, float), np.asarray(pos, float), np.eye(3).ravel(),
                            np.asarray(color, np.float32))
            g.objid, g.segid = -1, -1
            g.category = mj.mjtCatBit.mjCAT_DECOR
            g.transparent = int(color[3] < 1)
            g.castshadow = False
            scene.ngeom += 1
            return g

        for kind, color, p in self._debug.get(row, ()):
            if color[3] == 0:
                continue
            if kind == "mesh":
                # mjvScene cannot add a new model mesh. Draw its unique edges.
                faces = p["faces"]
                edges = np.concatenate((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]))
                p = {"segments": p["vertices"][np.unique(np.sort(edges, axis=1), axis=0)]}
                kind = "lines"
            if kind in ("sphere", "points"):
                points = [p["center"]] if kind == "sphere" else p["positions"]
                for x in points:
                    geom(mj.mjtGeom.mjGEOM_SPHERE, [p.get("radius", p.get("size", .005))] * 3, x, color)
            elif kind in ("arrow", "lines", "frame"):
                shape = mj.mjtGeom.mjGEOM_CAPSULE if kind == "lines" else mj.mjtGeom.mjGEOM_ARROW
                if kind == "frame":
                    pose = np.asarray(p["pose"])
                    segments = [(pose[:3], pose[:3] + axis * p.get("scale", .1), col) for axis, col in
                                zip(rotation(pose[3:]).T, ((1, 0, 0, 1), (0, 1, 0, 1), (0, 0, 1, 1))) ]
                else:
                    segments = ([(p["start"], p["end"], color)] if kind == "arrow" else
                                [(a, b, color) for a, b in p["segments"]])
                for a, b, col in segments:
                    g = geom(shape, (0, 0, 0), a, col)
                    mj.mjv_connector(g, shape, p.get("width", .005), a, b)
                    if shape == mj.mjtGeom.mjGEOM_ARROW:
                        # mjv_connector stores a half-length but the arrow mesh spans +Z only.
                        g.size[2] *= 2
            elif kind == "text":
                g = geom(mj.mjtGeom.mjGEOM_LABEL, (0, 0, 0), p["position"], color)
                g.label = str(p["text"])[:80]
            else:
                raise ValueError(f"mujoco: unsupported debug primitive {kind!r}")

    def _close_gl(self, *, keep_egl=False):
        for renderer in getattr(self, "_gl", {}).values():
            renderer.close()
        if hasattr(self, "_gl"):
            self._gl.clear()
        self._filament = None
        if not keep_egl and getattr(self, "_egl_surface", None) is not None:
            self._egl_surface.free()
            self._egl_surface = None
