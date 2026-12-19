"""Native Blender rendering with a shared scene and masked, packed pose updates."""
from __future__ import annotations

from dataclasses import replace
import os
from collections import defaultdict
from collections.abc import Mapping
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import current_thread, main_thread
from typing import NamedTuple

import numpy as np
from unienv_sim import Intrinsics, rest_geometry
from unienv_sim.viz.layout import env_layout
from unienv_sim.assets.asset import Assets
from unienv_sim.assets.deformables import surface_mesh
from unienv_sim.scene.sample import SceneSample, mask_ids
from unienv_sim.scene.spec import SceneSpec
from unienv_sim.state import fields as f
from unienv_sim.state.fields import StateDict
from unienv_sim.state.kinematics import (
    body_poses_from_joints,
    compose_pose,
    link_pose_map,
)
from unienv_sim.state.layout import slot_entity
from unienv_sim.state.arrays import to_numpy
from unienv_sim.world import Renderer
from unienv_sim.world.native_elements import apply_native, bind_native
from unienv_sim.world.lighting import light_kind
from unienv_sim.world.renderer import RenderOutputs, RenderRequests
from unienv_sim.world.segmentation import BACKDROP, NativeUsdLabels
from unienv_sim.world import Role

from . import _native_options
from ._color import _display_rgb, _rgb
from ._bake import OverviewSink, PlacedRow
from ._frame_sink import LIVE
from ._import import apply_gltf_occlusion, import_splat, mesh_parts
from ._mesh_cache import CACHE as _MESH_CACHE
from ._passes import _ENGINE, _passes, add_rgb_compositor, decode_frame
from .lighting import environment_sun_threshold, load_environment, make_world_nodes, set_environment_shadows, set_light, set_rna
from .particles import make_particle_surface
from .spec import BACKEND, LIGHTING_RULES, MATERIAL_RULES, SURFACE_RULES

_LIGHT_KIND = {'distant': 'SUN', 'point': 'POINT', 'spot': 'SPOT', 'rect': 'AREA', 'disk': 'AREA'}
_DATA = ('objects', 'collections', 'meshes', 'materials', 'textures', 'images', 'lights', 'cameras',
         'worlds', 'node_groups', 'scenes', 'texts', 'armatures', 'curves', 'actions', 'pointclouds', 'libraries')


def _positive_int(name, default):
    n = int(os.environ.get(name, default))
    if n < 1:
        raise ValueError(f'{name} must be positive')
    return n


class _Asset(NamedTuple):
    slot: str
    choice: int | None
    links: tuple
    nodes: list


class _Deformable(NamedTuple):
    object: object
    rest: object
    radius: float


class _ParticleFallback(NamedTuple):
    name: str
    liquid: bool
    radius: float


class BlenderRenderer(Renderer):
    _passes = _passes
    _rgb = _rgb
    _display_rgb = _display_rgb
    add_rgb_compositor = add_rgb_compositor
    capabilities = BACKEND.render.capabilities
    independent_render_outputs = True
    data_collections = _DATA
    render_sync_fields = (f.BODY_POSE, f.ROOT_POSE, f.JOINT_POS, f.SLOT_CHOICE, f.VERTEX_POS,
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
        self._cycles_samples = _positive_int('UNIENVCYCLES_SAMPLES', 8)
        self._eevee_samples = _positive_int('UNIENVEEVEE_SAMPLES', 16)
        self._threads = _positive_int('UNIENVTHREADS', min(8, os.cpu_count() or 1))
        self._tmp = self._scene = None
        self._owned = []
        self._paths = {}
        self._material_fallbacks = []
        self._view_image = self._view_rgba = None
        self._splats = {}
        self._scratch = self._tree = self._sample = self._splat_backdrop = self._previous_rig = self._pass_key = None
        self._rig_cache, self._images, self._light_objects = {}, {}, {}
        self._sun_peaks = {}
        self._ir, self._cameras, self._slots = {}, {}, {}
        self._poses, self._sync_rows, self._fk = {}, {}, {}
        self._assets, self._deformables, self._particles = {}, {}, {}
        self._particle_fallbacks = []
        self._ids_by_object, self._luts = {}, {}
        self._usd_labels = None
        self._rgb_compositors = defaultdict(list)
        # Core supplies routing inputs after construction; keep direct instances valid.
        self.configure(replace(self.render_plan, routes=None))
        self._native_view_defaults, self._native_view_variant = {}, None

    @property
    def native(self):
        return self._scene

    def _snapshot(self):
        return {name: {block.as_pointer() for block in getattr(self._bpy.data, name)} for name in _DATA}

    @contextmanager
    def native_changes(self):
        before = self._snapshot()
        try:
            yield
        finally:
            owned = {block.as_pointer() for block in self._owned}
            self._owned.extend(block for name, ids in before.items() for block in getattr(self._bpy.data, name)
                               if block.as_pointer() not in ids and block.as_pointer() not in owned)

    def close(self) -> None:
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

    def build(self, scene: SceneSpec, sample: SceneSample, physics_assets: Assets,
              visual_assets: Assets, roles: frozenset[Role]) -> None:
        self.close()
        before = self._snapshot()
        built = False
        try:
            self._build(scene, sample, physics_assets, visual_assets)
            self.publish_native_objects(bind_native(self, apply_native(self)))
            built = True
        finally:
            self._owned = [block for name, ids in before.items() for block in getattr(self._bpy.data, name)
                           if block.as_pointer() not in ids]
            if not built:
                self.close()

    def _build(self, scene, sample, physics_assets, visual_assets):
        self._build_scene_settings()
        self._init_scene_state(scene, sample, physics_assets)
        self._build_deformables(scene, visual_assets)
        self._build_assets(visual_assets)
        self._build_splats(scene)

    def _build_scene_settings(self):
        bpy = self._bpy
        scratch = '/dev/shm' if os.access('/dev/shm', os.W_OK) else None
        self._tmp = TemporaryDirectory(prefix='unienv-blender-', dir=scratch)
        self._scratch = Path(self._tmp.name)
        s = self._scene = bpy.data.scenes.new('UniEnv')
        s.render.resolution_percentage = 100
        s.render.threads_mode = 'FIXED'
        s.render.threads = self._threads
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
        if 'eevee' in self.render_plan.lighting:
            # bpy fixes the graphics API at process startup. Report the actual
            # backend after the first frame, not the mutable UI preference.
            self._paths['eevee'] = dict(render_api='eevee', render_device=self.graphics_paths['eevee'][1], render_gpu=None)
        if 'cycles' in self.render_plan.lighting:
            s.render.engine = _ENGINE['cycles']
            self._cycles()
            s.cycles.samples = self._cycles_samples
            s.cycles.use_denoising = True
            s.cycles.denoiser = 'OPENIMAGEDENOISE'
        s.eevee.taa_render_samples = self._eevee_samples
        _native_options.apply(self, s)

    def _init_scene_state(self, scene, sample, physics_assets):
        self._rig_cache, self._images, self._light_objects = {}, {}, {}
        self._sun_peaks = {}
        self._previous_rig = None
        self._ir = {key: h.ir for key, h in physics_assets.items()}
        self._cameras = {c.name: c for c in scene.cameras}
        self._slots = {slot.name: slot for slot in scene.slots}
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
            if self.render_plan.routes is None or camera.name in self.render_plan.routes:
                self._set_camera(camera, sample.values[camera.name]['pose'][0])
        self._validate_lights(sample)
        self._overview = self.render_plan.options.get('overview')
        if self._overview is not None:
            if (not isinstance(self._overview, Mapping) or self._overview.keys() - {'camera', 'layout', 'spacing', 'max_envs'}
                    or self._overview.get('camera') not in self._cameras):
                raise ValueError('blender overview needs a named camera and optional layout, spacing, max_envs')
            designated = self._cameras[self._overview['camera']]
            if designated.mount is not None:
                raise ValueError('blender overview camera cannot have a link mount')
            if designated.outputs.keys() - {'rgb', 'depth'}:
                raise ValueError('blender overview camera supports rgb and depth only')
        self._pass_key = None
        self._rgb_compositors = defaultdict(list)
        self._tree = self._bpy.data.node_groups.new('UniEnv Passes', 'CompositorNodeTree')
        effect = self._scene.compositor_effects.new('UniEnv Passes')
        effect.node_group = self._tree
        effect.enable_for_render = True

    def _build_deformables(self, scene, visual_assets):
        bpy = self._bpy
        shading = self.render_options.get('deformable_shading', 'smooth')
        if shading not in ('smooth', 'flat'):
            raise ValueError('blender: deformable_shading must be smooth or flat')
        smooth = shading == 'smooth'
        for spec in scene.deformables:
            rest = rest_geometry(visual_assets[spec.name].ir, spec.representation)
            radius = spec.material.radius or .005
            mesh = bpy.data.meshes.new('UniEnv Deformable')
            particle = spec.representation == 'particles'
            if not particle:
                vertices, faces = surface_mesh(rest, rest.vertices, radius)
                # The mesh retains its indexed topology. Blender recomputes
                # normals after deformation; UV/texture seams don't mark sharp edges.
                mesh.from_pydata(vertices.tolist(), [], faces.tolist(), shade_flat=not smooth)
                mesh.update()
            obj = bpy.data.objects.new(f'UniEnvVisual{len(self._ids_by_object):08d}', mesh)
            self._scene.collection.objects.link(obj)
            material = bpy.data.materials.new('UniEnv Deformable Material')
            material.diffuse_color = spec.color
            material.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = spec.color
            mesh.materials.append(material)
            self._ids_by_object[obj.name] = {level: self.segmentation.geom_id(level, spec.name, 'surface', 'surface')
                                            if self.segmentation is not None else 0 for level in ('entity', 'link', 'visual')}
            if particle:
                liquid = spec.particle_kind == 'liquid'
                self._particles[spec.name] = make_particle_surface(bpy, obj, material, spec.max_particles, radius, liquid,
                                                                   smooth=smooth)
                self._particle_fallbacks.append(_ParticleFallback(spec.name, liquid, radius))
            else:
                self._deformables[spec.name] = _Deformable(obj, rest, radius)

    def _build_assets(self, visual_assets):
        self._usd_labels = NativeUsdLabels(self.segmentation)
        fingerprints = {}
        for key, h in visual_assets.items():
            if key == BACKDROP:
                self._ir[key] = h.ir
            slot, _, choice = key.partition('/')
            selected, target = h.has_selection, h.selected_target
            if target is None:
                path = h.source_path
                target = 'usd' if path and path.suffix.lower() in {'.usd', '.usda', '.usdc', '.usdz'} else 'gltf'
            ir = h.ir if selected else self._ir[key]
            if not any(link.visuals for link in ir.links):
                continue
            poses = link_pose_map(ir)
            nodes = {link.name: [] for link in ir.links}
            visual_names = {link.name: {geom.name for geom in link.visuals} for link in ir.links}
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
            parts = mesh_parts(self, key, ir, path, target, h, authored, visual_names, fingerprint, _MESH_CACHE)
            has_ao = {(link.name, geom.name) for link in ir.links for geom in link.visuals
                      if geom.material is not None and geom.material.occlusion_texture is not None}
            asset_nodes = []
            for obj, original, link, visual in parts:
                if link not in nodes or visual not in visual_names[link]:
                    raise ValueError(f'{key}: visual {obj.name!r} has no canonical Blender mapping. '
                                     'Name its link ancestor and visual node after the canonical asset (or supply body_map), '
                                     'or use the UniEnv Sim exporter.')
                ao = ([apply_gltf_occlusion(slot.material) for slot in obj.material_slots if slot.material is not None]
                      if authored and target == 'gltf' else [])
                subject = f'entity/{key}/{link}/{visual}'
                if any(ao):
                    self._material_fallbacks.append(('material.blender.gltf_ao', subject))
                elif (link, visual) in has_ao:
                    self._material_fallbacks.append(('material.blender.ao', subject))
                obj.parent = None
                obj.name = f'UniEnvVisual{len(self._ids_by_object):08d}'
                self._ids_by_object[obj.name] = {level: self.segmentation.geom_id(level, key, link, visual)
                                                if self.segmentation is not None else 0
                                                for level in ('entity', 'link', 'visual')}
                # Mesh coordinates remain in their original object-space; move
                # the canonical link frame around the imported default pose.
                local = self._matrix(to_numpy(poses[link])).inverted() @ original
                node = (obj, local)
                nodes[link].append(node)
                asset_nodes.append(node)
            if not asset_nodes:
                raise RuntimeError(f'{key}: Blender imported no meshes from {path}')
            if key == BACKDROP:
                pose = self.render_plan.backdrop_geometry["mesh_pose"]
                for link in poses:
                    root = compose_pose(to_numpy(pose), to_numpy(poses[link]))
                    for obj, local in nodes[link]:
                        obj.matrix_world = self._matrix(root) @ local
                continue  # no canonical physics state or per-frame sync
            choice_id = next((i for i, c in enumerate(self._slots[slot].choices) if c.name == choice), None) if choice else None
            self._assets[key] = _Asset(slot, choice_id, tuple(nodes.get(link.name, ()) for link in self._ir[key].links), asset_nodes)

    def _build_splats(self, scene):
        for spec in scene.splats:
            self._splats[spec.name] = import_splat(self, spec)
        self._splat_backdrop = self.render_plan.backdrop_geometry.get('splat')
        if self._splat_backdrop is not None:
            self._splats[BACKDROP] = import_splat(self, self._splat_backdrop)

    def _place_splats(self, env, visible, sink=LIVE):
        for name, objects in self._splats.items():
            if visible:
                pose = self._splat_backdrop.pose if name == BACKDROP else self._sample.values[name]['pose'][env]
                transform = self._matrix(to_numpy(pose) if name == BACKDROP else pose)
            for obj, rest in objects:
                sink.visibility(obj, visible)
                if visible:
                    sink.transform(obj, transform @ rest)

    def update_scene(self, sample: SceneSample, mask: np.ndarray | None = None) -> None:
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
            for plan in self.render_plan.lighting.values():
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
        self._sample.values['_lighting'] = sample.values['_lighting']
        self._rig_cache.clear()

    def sync(self, state: StateDict, mask: np.ndarray | None = None) -> None:
        self._sync_rows = {env: i for i, env in enumerate(mask_ids(mask, self.batch_size))}
        # Only canonical pose/selection fields are used; never materialize joint
        # targets, twists, images, or other native state on the Blender host.
        self._poses = {name: {k: to_numpy(v) for k, v in data.items()
                              if k in self.render_sync_fields}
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

    def _place(self, env, row, sink=LIVE):
        for name, surface in self._particles.items():
            values = self._poses[name]
            sink.particles(surface, values[f.PARTICLE_POS][row], values[f.PARTICLE_ACTIVE][row])
        for name, (obj, rest, radius) in self._deformables.items():
            vertices, _ = surface_mesh(rest, self._poses[name][f.VERTEX_POS][row], radius)
            sink.surface(obj, vertices)
        for key, (entity, choice, links, meshes) in self._assets.items():
            active = choice is None or int(self._poses[entity][f.SLOT_CHOICE][row]) == choice
            for obj, _ in meshes:
                sink.visibility(obj, active)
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
                        sink.transform(obj, m @ local)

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
        return compose_pose(compose_pose(parent, to_numpy(frame.origin)) if frame else parent, pose)

    def _set_camera(self, camera, pose, *, obj=None, sink=LIVE):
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
        obj = s.camera if obj is None else obj
        native = obj.data
        # Blender enforces a 1 mm lens minimum; only the lens/sensor ratio
        # affects projection. Keep the original sensor for ordinary cameras.
        sensor_width = max(36., w / k.fx)
        set_rna(native, label, sensor_fit='HORIZONTAL', sensor_width=sensor_width,
                lens=max(1., k.fx * sensor_width / w),
                shift_x=(w*.5 - k.cx - .5) / w, shift_y=(k.cy + .5 - h*.5) * pixel / w,
                clip_start=camera.near, clip_end=camera.far)
        # Blender looks down -Z with Y up; OpenCV looks down +Z with Y down.
        cv = self._matrix(pose)
        sink.transform(obj, cv @ self._Matrix.Diagonal((1., -1., -1., 1.)))
        return np.asarray(cv.to_3x3(), dtype=np.float32)

    def _environment(self, file, layout):
        key = (file, layout)
        if key not in self._images:
            image = load_environment(self._bpy, file, layout)
            self._images[key] = image
            self._owned.append(image)
        return self._images[key]

    def _apply_rig(self, variant, row, *, sink=LIVE, world=True, light_objects=None):
        plan = self.lighting(variant)
        key = variant, row
        if key not in self._rig_cache:
            self._rig_cache[key] = plan.at(self._sample, row)
        rig = self._rig_cache[key]
        signature = variant, repr(rig)
        if world and self._previous_rig != signature:
            s = self._scene
            make_world_nodes(s.world, rig, self._environment)
            authored = plan.selection.value.dome
            threshold = None
            if (variant == 'eevee' and rig.dome is not None and rig.dome.texture is not None
                    and authored is not None and authored.cast_shadows is True):
                texture_key = rig.dome.texture, rig.dome.layout
                if texture_key not in self._sun_peaks:
                    self._sun_peaks[texture_key] = environment_sun_threshold(*texture_key)
                threshold = self._sun_peaks[texture_key]
            set_environment_shadows(s, variant, rig.dome, authored,
                                    self.render_plan.requested_options.get(variant, {}).get('eevee', {}),
                                    threshold=threshold, exposure=rig.exposure_ev100)
        if sink is not LIVE or self._previous_rig != signature:
            bank = self._light_objects if light_objects is None else light_objects
            active = set()
            for light in rig.lights:
                kind = _LIGHT_KIND[light_kind(light)]
                name = light.name, kind
                obj = bank.get(name)
                if obj is None:
                    native = self._bpy.data.lights.new(light.name, kind)
                    obj = bank[name] = self._bpy.data.objects.new(light.name, native)
                    self._scene.collection.objects.link(obj)
                    self._owned.extend((obj, native))
                    if sink is not LIVE:
                        sink.bind_light(obj, light.name)
                sink.visibility(obj, True)
                sink.light(obj, light, rig.exposure_ev100)
                sink.transform(obj, self._matrix(to_numpy(light.pose)))
                active.add(name)
            for name in bank.keys() - active:
                sink.visibility(bank[name], False)
            if sink is LIVE:
                self._previous_rig = signature
        return rig

    def _frame(self, camera, variant, outputs, env, row, buffers, i, *, pose=None):
        if pose is None:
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
        decode_frame(self, file, camera, variant, outputs, buffers, i, rotation, rig)
        file.unlink()

    def _overview_frame(self, camera, variant, keys, ids, images, splats):
        # Only this route duplicates objects; ordinary frame placement and masks
        # retain the existing one-row-at-a-time behavior.
        selected = np.isin(np.arange(self.batch_size), ids)
        options = {k: v for k, v in self._overview.items() if k != 'camera'}
        if isinstance(options.get('layout'), Mapping):
            options['layout'] = {int(k): v for k, v in options['layout'].items()}
        offsets = env_layout(selected, **options)
        first = next(iter(offsets))
        bpy, scene = self._bpy, self._scene
        before = self._snapshot()
        visibility = {}
        try:
            group = bpy.data.collections.new('UniEnv Overview')
            scene.collection.children.link(group)
            for env, offset in offsets.items():
                row = PlacedRow(self, env, offset, group)
                row.bindings()
                for obj in row.objects:
                    if obj not in visibility:
                        visibility[obj] = obj.hide_render
                        obj.hide_render = True
                sink = OverviewSink(row)
                self._place(env, self._sync_rows[env], sink)
                self._place_splats(env, splats, sink)
            samples = np.asarray(list(offsets.values()))
            low, high = samples.min(axis=0), samples.max(axis=0)
            pose = self._camera_pose(camera, first, self._sync_rows[first]).copy()
            pose[:3] += (low + high) / 2
            # Keep the authored rotation and back up on its optical axis by
            # enough to fit the offset bounding sphere at the tighter FOV.
            k = camera.intrinsics
            w, h = camera.resolution
            radius = float(np.linalg.norm(high - low) / 2.)
            tangent = min(w / (2 * k.fx), h / (2 * k.fy))
            back = self._matrix(pose).to_3x3().col[2]
            pose[:3] -= np.asarray(back) * radius * np.hypot(1., 1. / tangent)
            self._frame(camera, variant, keys, first, self._sync_rows[first], images, 0, pose=pose)
            for key in keys:
                images[key][1:] = images[key][0]
        finally:
            for obj, hidden in visibility.items():
                obj.hide_render = hidden
            bpy.data.batch_remove(ids=[block for name, existing in before.items() for block in getattr(bpy.data, name)
                                       if block.as_pointer() not in existing and block not in self._owned])

    def render(self, requests: RenderRequests, mask: np.ndarray | None = None) -> RenderOutputs:
        ids = mask_ids(mask, self.batch_size)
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
                caps = self.capabilities.for_variant(variant)
                splats = bool(self._splats and any(caps.draws_splats(key) for key in keys))
                if splats and not all(caps.draws_splats(key) for key in keys):
                    raise ValueError(f'Blender {variant}: splat outputs and rigid-only geometry require separate routes')
                if len(ids) and self._overview is not None and name == self._overview['camera']:
                    self._overview_frame(camera, variant, keys, ids, images, splats)
                    continue
                for i, env in enumerate(ids):
                    row = self._sync_rows[env]
                    self._place(env, row)
                    self._place_splats(env, splats)
                    self._frame(camera, variant, keys, env, row, images, i)
        return result

    def render_adapter_decisions(self, sample, variants):
        rows = super().render_adapter_decisions(sample, variants)
        for variant in variants:
            args = dict(consumer=f"blender.{variant}", role="render")
            for name, liquid, radius in self._particle_fallbacks:
                rule = "output.blender.particles.liquid" if liquid else "output.blender.particles.discrete"
                rows.append(SURFACE_RULES.decide(rule, f"deformable/{name}", subject=name,
                    detail=f"Geometry Nodes; particle radius {radius:g} m; not a solver surface", **args).to_metadata())
            for rule, subject in dict.fromkeys(self._material_fallbacks):
                rows.append(MATERIAL_RULES.decide(rule, subject, **args).to_metadata())
            plan = self.lighting(variant)
            for rig in plan.batch(sample):
                for light in rig.lights:
                    if light_kind(light) == 'spot':
                        rows.append(LIGHTING_RULES.decide("lighting.blender.spot", f"light/{light.name}",
                            subject=light.name, detail="Blender spot falloff differs from the canonical profile", **args).to_metadata())
                if rig.dome is not None and rig.dome.texture is not None and rig.dome.layout == 'cubemap':
                    rows.append(LIGHTING_RULES.decide("lighting.blender.cubemap", "dome", **args).to_metadata())
            authored = plan.selection.value.dome
            if variant == 'cycles' and authored is not None and authored.texture is None and authored.cast_shadows is False:
                rows.append(LIGHTING_RULES.decide("lighting.blender.uniform_shadows", "dome",
                        detail="Cycles World always sees geometric occlusion", **args).to_metadata())
        return rows

    def output_metadata(self, camera: str, output: str, renderer: str) -> dict:
        result = dict(self._paths.get(renderer, {'render_api': renderer}),
                      render_bpy=self._bpy.app.version_string,
                      render_bpy_build=self._bpy.app.build_hash.decode(errors='replace'))
        if output == 'seg_visual' and self._usd_labels and self._usd_labels.merges:
            result['merged_visual_ids'] = dict(self._usd_labels.merges)
        if output == 'depth':
            result.update(geometry='visual', units='m', invalid='inf')
        if output == 'normals':
            result.update(frame='camera_opencv', invalid='nan')
        return result
