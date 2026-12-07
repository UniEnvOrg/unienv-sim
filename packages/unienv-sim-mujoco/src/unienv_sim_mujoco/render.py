"""Classic GL camera and visual attachment path. No OpenGL context until the first render."""

from dataclasses import dataclass

import numpy as np

from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import compose_pose

from .gpu import make_classic, validate_gpu
from .image_passes import classic_geometry, normals_from_depth
from .model import mj, native_id, native_spec


_GL_AXES = np.diag([1., -1., -1.])  # OpenCV right/down/forward -> GL right/up/back


def rotation(quat):
    mat = np.empty(9)
    mj.mju_quat2Mat(mat, quat)
    return mat.reshape(3, 3)


@dataclass
class Visual:
    part: object
    prefix: str
    root_name: str
    # (geom ids, canonical body ids), bound after compile
    ids: tuple = ()
    body_map: dict = None


def attach_visual(parent, path, part, handle):
    spec = native_spec(path)
    if spec.flexes or spec.skins:
        raise ValueError(f"mujoco.gl: flex/skin visuals are unsupported for {part.key!r}")
    prefix = part.prefix + "vis:"
    for attr in ("keys", "sensors", "actuators", "equalities", "tendons", "excludes", "pairs", "joints", "cameras", "lights", "sites"):
        for element in list(getattr(spec, attr)):
            spec.delete(element)
    for body in spec.bodies:
        body.mocap = False
    for geom in spec.geoms:
        geom.contype = geom.conaffinity = 0
    wrapper = parent.worldbody.add_body(name=prefix + "root")
    parent.attach(spec, prefix=prefix, frame=wrapper.add_frame())
    body_map = {canonical: source for source, canonical in handle.body_map.items()
                if spec.body(source) is not None and spec.body(canonical) is None}
    return Visual(part, prefix, spec.worldbody.name, body_map=body_map)


class ClassicGL:
    def _add_cameras_lights(self, scene, sample):
        self._gl = {}
        self._render_metadata = {}
        options = scene.physics.backends.get("mujoco", {}) if self._render_only else self.options
        self._gpu = validate_gpu(options.get("render_gpu"))
        self._filament = None
        self._vis_option = mj.MjvOption()
        self._vis_option.sitegroup[:] = 0
        self._debug = {}
        self._cameras = {c.name: c for c in scene.cameras}
        self._lights = []
        self._render_sample = dict(sample.values)
        if "render" not in self.roles:
            return
        self._environments, self._env_rows = [], [(None, 0.)] * self.batch_size
        if scene.cameras and scene.lighting.env_map is not None:
            from .ibl import add_environment
            self._environments, self._env_rows = add_environment(self._spec, sample)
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
        for i, light in enumerate(scene.lighting.lights):
            if light.kind == "area":
                raise ValueError("mujoco.gl: area lights are not supported")
            self._spec.worldbody.add_light(name=f"__light{i}", castshadow=light.cast_shadows, diffuse=light.color,
                                          type={"directional": mj.mjtLightType.mjLIGHT_DIRECTIONAL,
                                                "point": mj.mjtLightType.mjLIGHT_POINT,
                                                "spot": mj.mjtLightType.mjLIGHT_SPOT}[light.kind])
            self._lights.append(light)

    def _bind_render(self):
        m = self._model
        self._camera_ids = {name: native_id(m, "camera", f"__camera{i}") for i, name in enumerate(self._cameras)}
        self._light_ids = [native_id(m, "light", f"__light{i}") for i in range(len(self._lights))]
        self._env_ids = {name: native_id(m, "light", name) for name in self._environments}
        self._geom_labels = np.zeros(m.ngeom, np.int32)
        self._labels = {0: "background"}
        labels = {}
        self._visual_only = []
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
            for i, (bid, link) in enumerate(zip(body_ids, part.ir.links)):
                label = (part.entity if part.slot and len(part.ir.links) == 1 else f"{part.entity}/{link.name}")
                if label not in labels:
                    labels[label] = len(self._labels)
                    self._labels[labels[label]] = label
                gids = np.flatnonzero(m.geom_bodyid == bid)
                self._geom_labels[gids] = labels[label]
                if visual:
                    self._visual_only.append((part, i, gids))
            if visual:
                visual.ids = (np.flatnonzero(np.isin(m.geom_bodyid, body_ids)), body_ids)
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

    def segmentation_labels(self):
        return dict(self._labels)

    def update_scene(self, sample, mask=None):
        for name in self._cameras:
            if name in sample.values:
                self._render_sample[name]["pose"][sample.env_ids] = sample.values[name]["pose"]

    def sync(self, state, mask=None):
        if not self._render_only:
            return
        ids = self._ids(mask)
        for name, fields in state.items():
            current = self._synced.setdefault(name, {})
            for key in (f.BODY_POSE, f.ACTIVE, f.SLOT_CHOICE):
                if key in fields:
                    val = np.asarray(fields[key])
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
                self._filament = Filament(self._model, self._vis_option, self._gpu)
                self._render_metadata[variant] = self._filament.metadata
            return self._filament
        w, h = camera.resolution
        if (w, h) not in self._gl:
            m = self._model
            self._gl[w, h], self._render_metadata[variant] = make_classic(
                m, w, h, max(10000, m.ngeom * 2 + 512), self._gpu)
            self._gl[w, h]._unienv_geoms = self._gl[w, h].scene.geoms
        return self._gl[w, h]

    def output_metadata(self, camera, output, renderer):
        self._renderer(renderer, self._cameras[camera])
        metadata = dict(self._render_metadata[renderer])
        if output == "normals":
            metadata.update(frame="camera", normals_kind="depth_geometric", invalid="nan", facing="camera")
        return metadata

    def render(self, requests, mask=None):
        rows = self._ids(mask)
        if not self._render_only:
            self._refresh(rows)
        if self._render_only and not self._synced_rows[rows].all():
            raise ValueError("mujoco.gl: sync selected environments before rendering")
        m = self._model
        result = {}
        groups = m.geom_group.copy()
        clip = (m.vis.map.znear, m.vis.map.zfar)
        diffuse = m.light_diffuse.copy()
        try:
            for name, outputs in requests.items():
                c = self._cameras[name]
                w, h = c.resolution
                frames = result[name] = {}
                for key, variant in outputs.items():
                    if variant not in self.render_capabilities.renderers or key not in self.render_capabilities.outputs:
                        raise ValueError(f"mujoco.gl: unsupported request {variant}.{key}")
                    channels, dtype = {"depth": ((), np.float32), "seg": ((), np.int32), "normals": ((3,), np.float32)}.get(key, ((3,), np.uint8))
                    frames[key] = np.empty((len(rows), h, w, *channels), dtype)
                if not len(rows) or not outputs:
                    continue
                classic = {key for key, variant in outputs.items() if variant == "gl"}
                filament = {key for key, variant in outputs.items() if variant == "filament"}
                if self._env_ids and classic & {"rgb", "rgb_debug"}:
                    raise ValueError("mujoco.gl: environment lighting requires mujoco.filament RGB")
                renderer = self._renderer("gl", c) if classic else None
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
                    light_samples = self._render_sample.get("_lighting", {}).get("lights", {})
                    for j, (lid, light) in enumerate(zip(self._light_ids, self._lights)):
                        val = light_samples[str(j)]
                        light_pose = val["pose"][row]
                        d.light_xpos[lid], d.light_xdir[lid] = light_pose[:3], -rotation(light_pose[3:])[:, 2]
                        m.light_diffuse[lid] = np.asarray(light.color) * val["intensity"][row]
                    if filament:
                        native = filament - {"normals"}
                        if "normals" in filament:
                            native |= {"depth", "seg"}
                        env_name, intensity = self._env_rows[row]
                        self._filament.prepare(m, d, self._light_ids, m.light_diffuse[self._light_ids],
                                               self._env_ids.values(), self._env_ids.get(env_name), intensity)
                        results = self._filament.render(d, c, pose, cid, native, self._geom_labels, self._append_debug, row)
                        for key in filament:
                            frames[key][i] = (normals_from_depth(results["depth"], c, results["seg"])
                                              if key == "normals" else results[key])
                    if not classic:
                        continue
                    renderer.update_scene(d, camera=cid, scene_option=self._vis_option)
                    if "rgb" in classic:
                        renderer.render(out=frames["rgb"][i])
                    native = classic & {"depth", "seg"}
                    if "normals" in classic:
                        native |= {"depth", "seg"}
                    if native:
                        results = classic_geometry(renderer, native, m, self._geom_labels)
                        for key in classic & {"depth", "seg", "normals"}:
                            frames[key][i] = (normals_from_depth(results["depth"], c, results["seg"])
                                              if key == "normals" else results[key])
                    if "rgb_debug" in classic:
                        self._append_debug(renderer.scene, row, renderer._unienv_geoms)
                        renderer.render(out=frames["rgb_debug"][i])
        finally:
            m.geom_group[:] = groups
            m.light_diffuse[:] = diffuse
            m.vis.map.znear, m.vis.map.zfar = clip
            for renderer in self._gl.values():
                renderer.disable_depth_rendering()
                renderer.disable_segmentation_rendering()
        return result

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
            elif kind == "text":
                g = geom(mj.mjtGeom.mjGEOM_LABEL, (0, 0, 0), p["position"], color)
                g.label = str(p["text"])[:80]
            else:
                raise ValueError(f"mujoco: unsupported debug primitive {kind!r}")

    def _close_gl(self):
        for renderer in getattr(self, "_gl", {}).values():
            renderer.close()
        if hasattr(self, "_gl"):
            self._gl.clear()
        self._filament = None
