"""Native Blender rendering with a shared scene and masked, packed pose updates."""
from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import current_thread, main_thread
import os
import re

import numpy as np

from unienv_sim import Intrinsics, rest_geometry
from unienv_sim.assets.deformables import surface_mesh
from unienv_sim.scene.parity import ParityRule, ParityRules
from unienv_sim.scene.sample import _mask_ids
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose, link_pose_map
from unienv_sim.world.segmentation import BACKDROP
from unienv_sim.state.layout import slot_entity
from unienv_sim.viz.api import _numpy
from unienv_sim.world import Renderer
from unienv_sim.world._native_elements import apply_native, bind_native
from unienv_sim.world.light_texture import linear_texture, linear_to_srgb, sample_texture
from unienv_sim.world.lighting import light_kind, radiance_gain

from . import _native_options
from ._mesh_cache import CACHE as _MESH_CACHE, Part as _MeshPart
from .cryptomatte import object_hash
from .lighting import load_environment, make_world_nodes, set_light, set_rna
from .particles import make_particle_surface
from .spec import BACKEND

_BLENDER_LIGHTING_RULES = ParityRules("lighting", (
    ParityRule("lighting.blender.spot", "light.spot_profile", "approximated", "match on-axis intensity"),
    ParityRule("lighting.blender.uniform_shadows", "dome.uniform_shadows", "approximated", "preserve geometric occlusion"),
    ParityRule("lighting.blender.cubemap", "dome.cubemap", "baked", "resample to lat-long"),
))
_BLENDER_MATERIAL_RULES = ParityRules("material", (
    ParityRule("material.blender.ao", "material.occlusion_texture", "dropped", "omit unshaded AO map"),
))

_BLENDER_SURFACE_RULES = ParityRules("output", (
    ParityRule("output.blender.particles.liquid", "render.particle_surface", "approximated", "voxel isosurface"),
    ParityRule("output.blender.particles.discrete", "render.particle_surface", "approximated", "icospheres at active slots"),
))

_ENGINE = {'cycles': 'CYCLES', 'eevee': 'BLENDER_EEVEE'}
_LIGHT_KIND = {'distant': 'SUN', 'point': 'POINT', 'spot': 'SPOT', 'rect': 'AREA', 'disk': 'AREA'}
_DATA = ('objects', 'collections', 'meshes', 'materials', 'textures', 'images', 'lights', 'cameras',
         'worlds', 'node_groups', 'scenes', 'armatures', 'curves', 'actions', 'pointclouds', 'libraries')


def _positive_int(name, default):
    n = int(os.environ.get(name, default))
    if n < 1:
        raise ValueError(f'{name} must be positive')
    return n


class BlenderRenderer(Renderer):
    capabilities = BACKEND.render.capabilities
    _independent_render_outputs = True
    _remote_sync_fields = (f.BODY_POSE, f.ROOT_POSE, f.JOINT_POS, f.SLOT_CHOICE, f.VERTEX_POS,
                           f.PARTICLE_POS, f.PARTICLE_ACTIVE)

    def __init__(self, *, num_envs, device=None):
        super().__init__(num_envs=num_envs, device=device)
        if current_thread() is not main_thread():
            raise RuntimeError('Blender must run on the main thread; use the Blender host process')
        try:
            import bpy
            import OpenEXR
        except (ImportError, OSError) as exc:
            raise RuntimeError('Install unienv-sim-blender[sim] in a Python 3.13 host and select it with render_host') from exc
        from mathutils import Matrix, Quaternion

        self._bpy, self._exr = bpy, OpenEXR
        self._Matrix, self._Quaternion = Matrix, Quaternion
        # RGB sampling is independent of the exact geometry passes.
        self._cycles_samples = _positive_int('UNIENV_BLENDER_CYCLES_SAMPLES', 8)
        self._eevee_samples = _positive_int('UNIENV_BLENDER_EEVEE_SAMPLES', 16)
        self._threads = _positive_int('UNIENV_BLENDER_THREADS', min(8, os.cpu_count() or 1))
        self._tmp = self._scene = None
        self._owned = []
        self._paths = {}
        self._material_fallbacks = []
        self._view_image = self._view_rgba = None
        self._splats = {}
        self._native_plan, self._native_report, self._native_objects = (), {}, {}

    @property
    def native(self):
        return self._scene

    def _snapshot(self):
        return {name: {block.as_pointer() for block in getattr(self._bpy.data, name)} for name in _DATA}

    @contextmanager
    def _own_native_changes(self):
        before = self._snapshot()
        try:
            yield
        finally:
            self._owned.extend(block for name, ids in before.items() for block in getattr(self._bpy.data, name)
                               if block.as_pointer() not in ids)

    def close(self):
        self._view_image = self._view_rgba = None
        if self._owned:
            self._scene = None
            self._bpy.data.batch_remove(ids=self._owned)
            self._owned.clear()
        if self._tmp is not None:
            self._tmp.cleanup()
            self._tmp = None

    def _matrix(self, pose):
        mat = self._Quaternion(pose[3:]).to_matrix().to_4x4()
        mat.translation = pose[:3]
        return mat

    def _cycles(self):
        from ._graphics import cycles_devices

        api, family = self.graphics_paths['cycles']
        self._paths['cycles'] = dict(render_api=api, render_device=family, render_gpu=None)
        if family == 'cpu':
            self._scene.cycles.device = 'CPU'
            return
        prefs, available = cycles_devices(self._bpy, family)
        if not available:
            raise RuntimeError(f'Cycles {family} disappeared after graphics setup')
        for device in prefs.devices:
            device.use = device == available[0]
        self._scene.cycles.device = 'GPU'
        self._paths['cycles'].update(render_gpu=0, render_hardware=available[0].name)

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self.close()
        before = self._snapshot()
        built = False
        try:
            self._build(scene, sample, physics_assets, visual_assets)
            self._native_objects = bind_native(self, apply_native(self))
            built = True
        finally:
            self._owned = [block for name, ids in before.items() for block in getattr(self._bpy.data, name)
                           if block.as_pointer() not in ids]
            if not built:
                self.close()

    def _build(self, scene, sample, physics_assets, visual_assets):
        bpy = self._bpy
        scratch = '/dev/shm' if os.access('/dev/shm', os.W_OK) else None
        self._tmp = TemporaryDirectory(prefix='unienv-blender-', dir=scratch)
        self._scratch = Path(self._tmp.name)
        s = self._scene = bpy.data.scenes.new('UniEnv')
        s.render.resolution_percentage = 100
        s.render.threads_mode = 'FIXED'
        s.render.threads = self._threads
        s.render.use_persistent_data = True
        s.render.film_transparent = True
        s.view_settings.view_transform = 'Standard'
        s.view_settings.look = 'None'
        s.view_settings.exposure = 0.
        s.view_settings.gamma = 1.
        s.world = bpy.data.worlds.new('UniEnv World')
        camera = bpy.data.cameras.new('UniEnv Camera')
        s.camera = bpy.data.objects.new('UniEnv Camera', camera)
        s.collection.objects.link(s.camera)
        self._paths = {}
        if 'eevee' in self._lighting_plans:
            # bpy fixes the graphics API at process startup. Report the actual
            # backend after the first frame, not the mutable UI preference.
            self._paths['eevee'] = dict(render_api='eevee', render_device=self.graphics_paths['eevee'][1], render_gpu=None)
        if 'cycles' in self._lighting_plans:
            s.render.engine = _ENGINE['cycles']
            self._cycles()
            s.cycles.samples = self._cycles_samples
            s.cycles.use_denoising = True
            s.cycles.denoiser = 'OPENIMAGEDENOISE'
        s.eevee.taa_render_samples = self._eevee_samples
        _native_options.apply(self, s)
        self._rig_cache, self._images, self._light_objects = {}, {}, {}
        self._previous_rig = None
        self._ir = {key: h.ir for key, h in physics_assets.items()}
        self._cameras = {c.name: c for c in scene.cameras}
        self._slots = {s.name: s for s in scene.slots}
        self._poses = {}
        self._assets = {}
        self._deformables = {}
        self._particles = {}
        self._particle_fallbacks = []
        self._splats = {}
        self._ids_by_object = {}
        self._luts = {}
        self._material_fallbacks = []
        self._sample = sample
        for camera in scene.cameras:
            if camera.name in getattr(self, "_render_routes", self._cameras):
                self._set_camera(camera, sample.values[camera.name]['pose'][0])
        self._validate_lights(sample)
        self._pass_key = None
        self._rgb_compositors = defaultdict(list)
        self._tree = bpy.data.node_groups.new('UniEnv Passes', 'CompositorNodeTree')
        s.compositing_node_group = self._tree
        for spec in scene.deformables:
            rest = rest_geometry(visual_assets[spec.name].ir, spec.representation)
            radius = spec.material.radius or .005
            mesh = bpy.data.meshes.new('UniEnv Deformable')
            particle = spec.representation == 'particles'
            if not particle:
                vertices, faces = surface_mesh(rest, rest.vertices, radius)
                mesh.from_pydata(vertices.tolist(), [], faces.tolist())
                mesh.update()
            obj = bpy.data.objects.new(f'UniEnvVisual{len(self._ids_by_object):08d}', mesh)
            s.collection.objects.link(obj)
            material = bpy.data.materials.new('UniEnv Deformable Material')
            material.diffuse_color = spec.color
            material.use_nodes = True
            material.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = spec.color
            mesh.materials.append(material)
            self._ids_by_object[obj.name] = {level: self.segmentation.geom_id(level, spec.name, 'surface', 'surface')
                                            if self.segmentation is not None else 0 for level in ('entity', 'link', 'visual')}
            if particle:
                liquid = spec.particle_kind == 'liquid'
                self._particles[spec.name] = make_particle_surface(bpy, obj, material, spec.max_particles, radius, liquid)
                self._particle_fallbacks.append((spec.name, liquid, radius))
            else:
                self._deformables[spec.name] = mesh, rest, radius
        fingerprints = {}
        for key, h in visual_assets.items():
            if key == BACKDROP:
                self._ir[key] = h.ir
            slot, _, choice = key.partition('/')
            ir = h.ir if getattr(h, "selection", None) is not None or getattr(h, "provenance", None) is not None else self._ir[key]
            if not any(link.visuals for link in ir.links):
                continue
            for link in ir.links:
                for geom in link.visuals:
                    if geom.material is not None and geom.material.occlusion_texture is not None:
                        self._material_fallbacks.append(f'entity/{key}/{link.name}/{geom.name}')
            poses = link_pose_map(ir)
            nodes = {link.name: [] for link in ir.links}
            visual_names = {link.name: {geom.name for geom in link.visuals} for link in ir.links}
            target = getattr(h, "target", None) or getattr(getattr(h, "provenance", None), "target", None)
            if target is None:
                target = "usd" if h.source_path and h.source_path.suffix.lower() in {".usd", ".usda", ".usdc", ".usdz"} else "gltf"
            path = h.file(target)
            authored = h.source_path is not None and path.resolve() == h.source_path.resolve()
            # Only conversions produced by our static GLB exporter. Authored
            # glTF and USD can depend on files outside the document and have
            # object-level settings we cannot reconstruct from a mesh library.
            fingerprint = None
            if target == 'gltf' and path.suffix == '.glb' and not authored:
                if path not in fingerprints:
                    fingerprints[path] = _MESH_CACHE.key(path)
                fingerprint = fingerprints[path]
            parts = self._mesh_parts(key, ir, path, target, h, authored, visual_names, fingerprint)
            asset_nodes = []
            for obj, original, link, visual in parts:
                if link not in nodes or visual not in visual_names[link]:
                    raise ValueError(f'{key}: visual {obj.name!r} has no canonical Blender mapping. '
                                     'Name its link ancestor and visual node after the canonical asset (or supply body_map), '
                                     'or use the UniEnv Sim exporter.')
                obj.parent = None
                obj.name = f'UniEnvVisual{len(self._ids_by_object):08d}'
                self._ids_by_object[obj.name] = {level: self.segmentation.geom_id(level, key, link, visual)
                                                if self.segmentation is not None else 0
                                                for level in ('entity', 'link', 'visual')}
                # Mesh coordinates remain in their original object-space; move
                # the canonical link frame around the imported default pose.
                local = self._matrix(_numpy(poses[link])).inverted() @ original
                node = (obj, local)
                nodes[link].append(node)
                asset_nodes.append(node)
            if not asset_nodes:
                raise RuntimeError(f'{key}: Blender imported no meshes from {path}')
            if key == BACKDROP:
                pose = self._backdrop_geometry["mesh_pose"]
                for link in poses:
                    root = compose_pose(_numpy(pose), _numpy(poses[link]))
                    for obj, local in nodes[link]:
                        obj.matrix_world = self._matrix(root) @ local
                continue  # no canonical physics state or per-frame sync
            choice_id = next((i for i, c in enumerate(self._slots[slot].choices) if c.name == choice), None) if choice else None
            self._assets[key] = (slot, choice_id, tuple(nodes.get(link.name, ()) for link in self._ir[key].links), asset_nodes)
        for spec in scene.splats:
            self._splats[spec.name] = self._import_splat(spec)
        self._splat_backdrop = getattr(self, '_backdrop_geometry', {}).get('splat')
        if self._splat_backdrop is not None:
            self._splats[BACKDROP] = self._import_splat(self._splat_backdrop)

    def _mesh_parts(self, key, ir, path, target, handle, authored, visual_names, fingerprint):
        bpy, scene = self._bpy, self._scene
        if fingerprint is not None and (hit := _MESH_CACHE.restore(bpy, fingerprint)) is not None:
            meshes, parts = hit
            result = []
            for part in parts:
                obj = bpy.data.objects.new('UniEnv Mesh', meshes[part.mesh])
                obj.rotation_mode = 'QUATERNION'
                scene.collection.objects.link(obj)
                obj['unienv_link'], obj['unienv_visual'] = part.link, part.visual
                original = self._Matrix(part.matrix)
                obj.matrix_world = original
                result.append((obj, original, part.link, part.visual))
            return result
        before = {o.as_pointer() for o in scene.objects}
        usd = target == 'usd'
        with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
            if usd:
                status = bpy.ops.wm.usd_import(filepath=str(path), import_cameras=False, import_lights=False,
                                               import_curves=False, import_skeletons=False, import_proxy=False,
                                               import_guide=False, merge_parent_xform=False, set_frame_range=False)
            else:
                status = bpy.ops.import_scene.gltf(filepath=str(path), import_pack_images=True)
            if 'FINISHED' not in status:
                raise RuntimeError(f'{key}: Blender did not import {path}')
            scene.view_layers[0].update()
        consistency = getattr(handle, 'consistency', None)
        checked = getattr(handle, 'consistency_passed', False) or (consistency is not None and consistency.ok)
        result = []
        for obj in scene.objects:
            if obj.as_pointer() in before:
                continue
            if obj.type == 'LIGHT':
                # A render-role asset may not override the scene's lighting plan.
                obj.hide_render = True
            if obj.type != 'MESH':
                continue
            link, visual = self._usd_labels(obj, ir) if usd else (obj.get('unienv_link'), obj.get('unienv_visual'))
            if link is None and visual is None and authored:
                link, visual = self._authored_labels(obj, visual_names, handle.body_map, checked)
            result.append((obj, obj.matrix_world.copy(), link, visual))
        if (fingerprint is not None and result
                and all(link in visual_names and visual in visual_names[link] for _, _, link, visual in result)):
            _MESH_CACHE.remember(bpy, fingerprint, (_MeshPart(obj.data.name, tuple(map(tuple, matrix)), link, visual)
                                  for obj, matrix, link, visual in result), (obj.data for obj, *_ in result))
        return result

    def _import_splat(self, spec):
        bpy, scene = self._bpy, self._scene
        path = Path(spec.file).expanduser()
        before = {obj.as_pointer() for obj in scene.objects}
        with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
            if path.suffix.lower() == '.ply':
                status = bpy.ops.wm.ply_import(filepath=str(path), forward_axis='Y', up_axis='Z')
            elif path.suffix.lower() == '.spz':
                status = bpy.ops.wm.spz_import(filepath=str(path))
            else:
                raise ValueError(f'{spec.name}: Blender splats require a 3DGS .ply or .spz file')
            scene.view_layers[0].update()
        imported = [obj for obj in scene.objects if obj.as_pointer() not in before]
        if ('FINISHED' not in status or not imported or
                any(obj.type != 'POINTCLOUD' or obj.data.type != 'GAUSSIAN_SPLAT' for obj in imported)):
            raise ValueError(f'{spec.name}: {path} did not import as native Blender Gaussian splats')
        return [(obj, obj.matrix_world.copy()) for obj in imported]

    def _place_splats(self, env, visible):
        for name, objects in self._splats.items():
            if visible:
                pose = self._splat_backdrop.pose if name == BACKDROP else self._sample.values[name]['pose'][env]
                transform = self._matrix(_numpy(pose) if name == BACKDROP else pose)
            for obj, rest in objects:
                obj.hide_render = not visible
                if visible:
                    obj.matrix_world = transform @ rest

    @staticmethod
    def _usd_labels(obj, ir):
        # Render-role USD exports use L<link>_name/V<visual>_<part>_name.
        # Numeric canonical indexes survive Blender's shortening and suffixing.
        link = re.match(r'L(\d+)_', obj.parent.name) if obj.parent else None
        vis = re.match(r'V(\d+)_\d+_', obj.name)
        if link and vis:
            try:
                link_ir = ir.links[int(link.group(1))]
                return link_ir.name, link_ir.visuals[int(vis.group(1))].name
            except IndexError:
                pass
        return None, None

    @staticmethod
    def _authored_labels(obj, visuals, aliases, checked):
        def names(node):
            # Blender resolves data-block name collisions across assets with a .NNN suffix.
            return (node.name, re.sub(r'\.\d{3,}$', '', node.name))

        ancestor = obj
        link = None
        while ancestor is not None and link is None:
            link = next((aliases.get(name, name) for name in names(ancestor)
                         if aliases.get(name, name) in visuals), None)
            ancestor = ancestor.parent
        if link is None and checked and len(visuals) == 1:
            # The stock glTF importer represents a named, checked rigid scene as
            # one link; any number of mesh parts can implement its one visual.
            link = next(iter(visuals))
        if link is None:
            return None, None
        matches = visuals[link]
        visual = next((name for name in names(obj) if name in matches), None)
        if visual is None and len(matches) == 1:
            visual = next(iter(matches))
        return link, visual

    def update_scene(self, sample, mask=None):
        # Mostly camera poses; lighting changing topology goes through build.
        def merge(full, update):
            for key, value in update.items():
                if isinstance(value, dict):
                    merge(full.setdefault(key, {}), value)
                elif key in full:
                    full[key][sample.env_ids] = value
        merge(self._sample.values, sample.values)

    def _validate_lights(self, sample):
        # Native setter limits differ by type and can be runtime/build-dependent.
        # Keep only one scratch ID per type (no graphics context or render).
        checked, scratch = set(), {}
        try:
            for plan in self._lighting_plans.values():
                for rig in plan.batch(sample):
                    for light in rig.lights:
                        key = repr(light), rig.exposure_ev100
                        if key in checked:
                            continue
                        kind = _LIGHT_KIND[light_kind(light)]
                        if kind not in scratch:
                            scratch[kind] = self._bpy.data.lights.new('UniEnv validation', kind)
                        set_light(scratch[kind], light, rig.exposure_ev100)
                        checked.add(key)
        finally:
            for light in scratch.values():
                self._bpy.data.lights.remove(light)

    def update_render_lighting(self, sample):
        self._validate_lights(sample)
        self._sample.values['_lighting'] = sample.values['_lighting']
        self._rig_cache.clear()

    def sync(self, state, mask=None):
        self._sync_rows = {env: i for i, env in enumerate(_mask_ids(mask, self.batch_size))}
        # Only canonical pose/selection fields are used; never materialize joint
        # targets, twists, images, or other native state on the Blender host.
        self._poses = {name: {k: _numpy(v) for k, v in data.items()
                              if k in self._remote_sync_fields}
                       for name, data in state.items()}
        self._fk = {}

    def _body(self, key, entity, row):
        if key not in self._fk:
            values = self._poses[entity]
            body = values.get(f.BODY_POSE)
            if body is None:
                body = body_poses_from_joints(self._ir[key], values[f.ROOT_POSE], values.get(f.JOINT_POS))
            self._fk[key] = body
        return self._fk[key][row]

    def _place(self, env, row):
        for name, surface in self._particles.items():
            values = self._poses[name]
            surface.place(values[f.PARTICLE_POS][row], values[f.PARTICLE_ACTIVE][row])
        for name, (mesh, rest, radius) in self._deformables.items():
            vertices, _ = surface_mesh(rest, self._poses[name][f.VERTEX_POS][row], radius)
            mesh.vertices.foreach_set('co', np.ascontiguousarray(vertices, dtype=np.float32).ravel())
            mesh.update()
        for key, (entity, choice, links, meshes) in self._assets.items():
            active = choice is None or int(self._poses[entity][f.SLOT_CHOICE][row]) == choice
            for obj, _ in meshes:
                if obj.hide_render == active:
                    obj.hide_render = not active
            if not active:
                continue
            member = slot_entity(entity, key.split('/')[1]) if choice is not None else entity
            body = self._body(key, member if member in self._poses else entity, row)
            values = self._sample.values[entity]
            if choice is not None:
                values = values.get('choices', {}).get(key.split('/')[1], {})
            scale = values.get('scale')
            xform = None
            if scale is not None:
                factors = np.broadcast_to(scale[env], (3,))
                if not np.all(factors == 1):
                    xform = self._Matrix.Diagonal((*factors, 1.))
            for pose, objects in zip(body, links):
                if objects:
                    m = self._matrix(pose)
                    if xform is not None:
                        m @= xform
                    for obj, local in objects:
                        obj.matrix_world = m @ local

    def _camera_pose(self, camera, env, row):
        pose = self._sample.values[camera.name]['pose'][env]
        if camera.mount is None:
            return pose
        entity, name = camera.mount
        key = entity
        if entity in self._slots:
            choice = self._slots[entity].choices[int(self._poses[entity][f.SLOT_CHOICE][row])]
            key = f'{entity}/{choice.name}'
            member = slot_entity(entity, choice.name)
            if member in self._poses:
                entity = member
        ir = self._ir[key]
        frame = next((x for x in ir.frames if x.name == name), None)
        link = frame.link if frame else name
        idx = next(i for i, link_ir in enumerate(ir.links) if link_ir.name == link)
        parent = self._body(key, entity, row)[idx]
        return compose_pose(compose_pose(parent, _numpy(frame.origin)) if frame else parent, pose)

    def _set_camera(self, camera, pose):
        s = self._scene
        w, h = camera.resolution
        k = camera.intrinsics
        if not isinstance(k, Intrinsics) or not np.isfinite((k.fx, k.fy, k.cx, k.cy)).all() or min(k.fx, k.fy) <= 0:
            raise ValueError(f'{camera.name}: Blender needs finite calibrated intrinsics')
        if not 0 < camera.near < camera.far:
            raise ValueError(f'{camera.name}: invalid clipping planes')
        pixel = k.fx / k.fy
        label = f'Camera {camera.name!r}'
        set_rna(s.render, label, resolution_x=w, resolution_y=h,
                pixel_aspect_x=max(1., 1./pixel), pixel_aspect_y=max(1., pixel))
        native = s.camera.data
        set_rna(native, label, sensor_fit='HORIZONTAL', lens=k.fx * native.sensor_width / w,
                shift_x=(w*.5 - k.cx - .5) / w, shift_y=(k.cy + .5 - h*.5) * pixel / w,
                clip_start=camera.near, clip_end=camera.far)
        # Blender looks down -Z with Y up; OpenCV looks down +Z with Y down.
        cv = self._matrix(pose)
        s.camera.matrix_world = cv @ self._Matrix.Diagonal((1., -1., -1., 1.))
        return np.asarray(cv.to_3x3(), dtype=np.float32)

    def _environment(self, file, layout):
        key = (file, layout)
        if key not in self._images:
            image = load_environment(self._bpy, file, layout)
            self._images[key] = image
            self._owned.append(image)
        return self._images[key]

    def _apply_rig(self, variant, row):
        plan = self.lighting(variant)
        key = variant, row
        if key not in self._rig_cache:
            self._rig_cache[key] = plan.at(self._sample, row)
        rig = self._rig_cache[key]
        signature = repr(rig)
        if self._previous_rig != signature:
            bpy, s = self._bpy, self._scene
            make_world_nodes(s.world, rig, self._environment)
            active = set()
            for light in rig.lights:
                kind = _LIGHT_KIND[light_kind(light)]
                name = light.name, kind
                obj = self._light_objects.get(name)
                if obj is None:
                    native = bpy.data.lights.new(light.name, kind)
                    obj = self._light_objects[name] = bpy.data.objects.new(light.name, native)
                    s.collection.objects.link(obj)
                    self._owned.extend((obj, native))
                obj.hide_render = False
                set_light(obj.data, light, rig.exposure_ev100)
                obj.matrix_world = self._matrix(_numpy(light.pose))
                active.add(name)
            for name in self._light_objects.keys() - active:
                self._light_objects[name].hide_render = True
            self._previous_rig = signature
        return rig

    def add_rgb_compositor(self, variant, name, stops):
        # Persistent subgroups are isolated from the per-pass routing tree.
        group = self._bpy.data.node_groups.new(name, 'CompositorNodeTree')
        group.interface.new_socket(name='Image', in_out='INPUT', socket_type='NodeSocketColor')
        group.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
        start = group.nodes.new('NodeGroupInput')
        end = group.nodes.new('NodeGroupOutput')
        exposure = group.nodes.new('CompositorNodeExposure')
        set_rna(exposure.inputs['Exposure'], name, default_value=stops)
        group.links.new(start.outputs['Image'], exposure.inputs['Image'])
        group.links.new(exposure.outputs['Image'], end.inputs['Image'])
        self._rgb_compositors[variant].append(group)
        return group

    def _passes(self, variant, outputs):
        s = self._scene
        _native_options.bind_view(self, s, variant)
        if s.render.engine != _ENGINE[variant]:
            s.render.engine = _ENGINE[variant]
        key = variant, frozenset(outputs)
        if self._pass_key == key:
            return
        q = s.view_layers[0]
        seg = any(k.startswith('seg_') for k in outputs)
        q.use_pass_z = 'depth' in outputs
        q.use_pass_normal = 'normals' in outputs
        q.use_pass_cryptomatte_object = seg
        q.pass_cryptomatte_depth = 2
        tree = self._tree
        tree.nodes.clear()
        r = tree.nodes.new('CompositorNodeRLayers')
        r.scene, r.layer = s, q.name
        q.update_render_passes()
        out = tree.nodes.new('CompositorNodeOutputFile')
        out.format.file_format = 'OPEN_EXR_MULTILAYER'
        out.format.color_depth = '32'
        out.format.exr_codec = 'NONE'
        out.directory = str(self._scratch)
        out.file_name = 'frame'
        out.save_as_render = False
        out.file_output_items.clear()
        passes = [('rgb', 'Image', 'RGBA'), ('depth', 'Depth', 'FLOAT'), ('normals', 'Normal', 'VECTOR')]
        for output, name, typ in passes + ([('seg', 'CryptoObject00', 'RGBA')] if seg else []):
            if output in outputs or output == 'seg':
                out.file_output_items.new(socket_type=typ, name=output)
                socket = r.outputs[name]
                if output == 'rgb':
                    for subgroup in self._rgb_compositors[variant]:
                        node = tree.nodes.new('CompositorNodeGroup')
                        node.node_tree = subgroup
                        tree.links.new(socket, node.inputs['Image'])
                        socket = node.outputs['Image']
                tree.links.new(socket, out.inputs[-2])
        self._pass_key = key

    @staticmethod
    def _rays(camera):
        k = camera.intrinsics
        w, h = camera.resolution
        y, x = np.ogrid[:h, :w]
        X, Y = np.broadcast_arrays((x-k.cx)/k.fx, (y-k.cy)/k.fy)
        return np.stack((X, Y, np.ones_like(X)), axis=-1).astype(np.float32)

    def _rgb(self, channels, camera, rotation, rig, out, variant):
        rgb = np.stack([channels[f'rgb.{c}'].pixels for c in 'RGB'], axis=-1)
        b = rig.background
        if b is not None:
            alpha = channels['rgb.A'].pixels
            intensity = radiance_gain(b.intensity, rig.exposure_ev100)
            if b.texture is None:
                color = np.asarray(b.color, dtype=np.float32)
            else:
                rays = self._rays(camera) @ rotation.T
                color = sample_texture(linear_texture(b.texture, b.layout), rays, b.rotation, b.layout)
            rgb += (1 - alpha[..., None]) * (intensity * color)
        if getattr(self, '_requested_render_options', {}).get(variant, {}).get('view'):
            # Multilayer OpenEXR is scene-linear regardless of Blender's view
            # settings. Apply them with Blender's own OCIO transform after
            # compositing the portable background, then return display RGB.
            self._display_rgb(rgb, camera.resolution, out)
        else:
            out[:] = np.rint(linear_to_srgb(np.clip(rgb, 0., 1.)) * 255.)

    def _display_rgb(self, linear, resolution, out):
        from PIL import Image

        bpy, scene = self._bpy, self._scene
        width, height = resolution
        if self._view_image is None:
            self._view_image = bpy.data.images.new('UniEnv View Transform', width, height, alpha=True, float_buffer=True)
            self._owned.append(self._view_image)
        elif tuple(self._view_image.size) != resolution:
            self._view_image.scale(width, height)
        if self._view_rgba is None or self._view_rgba.shape[:2] != (height, width):
            # One scratch image per renderer, not one per camera or batch row.
            self._view_rgba = np.ones((height, width, 4), dtype=np.float32)
        image = self._view_image
        settings = scene.render.image_settings
        old_format, old_depth, old_mode = settings.file_format, settings.color_depth, settings.color_mode
        path = self._scratch / 'view-transform.png'
        try:
            self._view_rgba[..., :3] = linear[::-1]
            image.pixels.foreach_set(self._view_rgba.ravel())
            settings.file_format, settings.color_depth, settings.color_mode = 'PNG', '8', 'RGB'
            image.save_render(str(path), scene=scene)
            with Image.open(path) as rendered:
                out[:] = np.asarray(rendered.convert('RGB'))
        finally:
            settings.file_format, settings.color_depth, settings.color_mode = old_format, old_depth, old_mode
            path.unlink(missing_ok=True)

    def _segmentation(self, part, output, dest):
        raw = part.channels['seg.r'].pixels.view(np.uint32)
        if output not in self._luts:
            level = output[4:]
            mapping = {0: 0}
            for name, values in self._ids_by_object.items():
                key = object_hash(name)
                if level == 'class':
                    label = self.segmentation.lookups['link', 'class'][values['link']] if self.segmentation is not None else 0
                else:
                    label = values[level]
                if key in mapping and mapping[key] != label:
                    raise RuntimeError(f'Cryptomatte object hash collision for {name!r}')
                mapping[key] = label
            keys = np.asarray(sorted(mapping), dtype=np.uint32)
            self._luts[output] = keys, np.array([mapping[k] for k in keys], dtype=np.int32)
        keys, lookup = self._luts[output]
        idx = keys.searchsorted(raw).clip(0, len(keys)-1)
        coverage = part.channels['seg.g'].pixels
        dest[:] = np.where((keys[idx] == raw) & (coverage >= .5), lookup[idx], 0)

    def _frame(self, camera, variant, outputs, env, row, buffers, i):
        pose = self._camera_pose(camera, env, row)
        rotation = self._set_camera(camera, pose)
        self._passes(variant, outputs)
        rig = self._apply_rig(variant, env)
        file = self._scratch / 'frame.exr'
        file.unlink(missing_ok=True)
        if 'FINISHED' not in self._bpy.ops.render.render(scene=self._scene.name):
            raise RuntimeError(f'Blender {variant} render failed for {camera.name!r}, env {env}')
        if variant == 'eevee' and 'render_hardware' not in self._paths[variant]:
            import gpu

            api = gpu.platform.backend_type_get().lower()
            kind = gpu.platform.device_type_get().lower()
            actual = f'gpu:{api}'
            selected = self.graphics_paths[variant][1]
            if actual != selected or kind == 'software':
                raise RuntimeError(f'EEVEE requested {selected}, but drew on {kind}/{api}: {gpu.platform.renderer_get()}')
            self._paths[variant].update(render_hardware=gpu.platform.renderer_get(), render_vendor=gpu.platform.vendor_get())
        with self._exr.File(str(file), separate_channels=True) as ex:
            for part in ex.parts:
                name = part.header['name']
                channels = part.channels
                if name == 'rgb':
                    self._rgb(channels, camera, rotation, rig, buffers['rgb'][i], variant)
                elif name == 'depth':
                    z = channels['depth.V'].pixels
                    buffers['depth'][i] = np.where((z >= camera.near) & (z <= camera.far), z, np.inf)
                elif name == 'normals':
                    n = np.stack([channels[f'normals.{c}'].pixels for c in 'XYZ'], axis=-1)
                    n = n @ rotation
                    n[~np.any(n, axis=-1)] = np.nan
                    buffers['normals'][i] = n
                elif name == 'seg':
                    for output in outputs:
                        if output.startswith('seg_'):
                            self._segmentation(part, output, buffers[output][i])
        file.unlink()

    def render(self, requests, mask=None):
        ids = _mask_ids(mask, self.batch_size)
        result = {}
        for name, outputs in requests.items():
            camera = self._cameras[name]
            w, h = camera.resolution
            variants = defaultdict(list)
            images = result[name] = {}
            for output, variant in outputs.items():
                variants[variant].append(output)
                channels, dtype = {'rgb': ((3,), np.uint8), 'normals': ((3,), np.float32),
                                   'depth': ((), np.float32)}.get(output, ((), np.int32))
                images[output] = np.empty((len(ids), h, w, *channels), dtype=dtype)
            for variant, keys in variants.items():
                if self._splats and 'rgb' in keys and len(keys) != 1:
                    raise ValueError(f'Blender {variant}: splat RGB and rigid-only geometry require separate routes')
                for i, env in enumerate(ids):
                    row = self._sync_rows[env]
                    self._place(env, row)
                    self._place_splats(env, 'rgb' in keys)
                    self._frame(camera, variant, keys, env, row, images, i)
        return result

    def _parity_render_decisions(self, sample, variants):
        rows = super()._parity_render_decisions(sample, variants)
        for variant in variants:
            args = dict(consumer=f"blender.{variant}", role="render")
            for name, liquid, radius in self._particle_fallbacks:
                rule = "output.blender.particles.liquid" if liquid else "output.blender.particles.discrete"
                rows.append(_BLENDER_SURFACE_RULES.decide(rule, f"deformable/{name}", subject=name,
                    detail=f"Geometry Nodes; particle radius {radius:g} m; not a solver surface", **args).to_metadata())
            for subject in self._material_fallbacks:
                rows.append(_BLENDER_MATERIAL_RULES.decide("material.blender.ao", subject, **args).to_metadata())
            plan = self.lighting(variant)
            for rig in plan.batch(sample):
                for light in rig.lights:
                    if light_kind(light) == 'spot':
                        rows.append(_BLENDER_LIGHTING_RULES.decide("lighting.blender.spot", f"light/{light.name}",
                            subject=light.name, detail="Blender spot falloff differs from the canonical profile", **args).to_metadata())
                if rig.dome is not None and rig.dome.texture is not None and rig.dome.layout == 'cubemap':
                    rows.append(_BLENDER_LIGHTING_RULES.decide("lighting.blender.cubemap", "dome", **args).to_metadata())
            authored = plan.selection.value.dome
            if variant == 'cycles' and authored is not None and authored.texture is None and authored.cast_shadows is False:
                rows.append(_BLENDER_LIGHTING_RULES.decide("lighting.blender.uniform_shadows", "dome",
                        detail="Cycles World always sees geometric occlusion", **args).to_metadata())
        return rows

    def output_metadata(self, camera, output, renderer):
        result = dict(self._paths.get(renderer, {'render_api': renderer}),
                      render_bpy=self._bpy.app.version_string,
                      render_bpy_build=self._bpy.app.build_hash.decode(errors='replace'))
        if output == 'depth':
            result.update(geometry='visual', units='m', invalid='inf')
        if output == 'normals':
            result.update(frame='camera_opencv', invalid='nan')
        return result
