"""Export canonical episode frames to an ordinary editable Blender scene."""

from collections.abc import Mapping
from contextlib import ExitStack
import os
from dataclasses import dataclass
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from unienv_sim import CameraSpec, Intrinsics, Pose
from unienv_sim.recording.render import EpisodeRenderer
from unienv_sim.viz.layout import env_layout

from ._bake import BakeSink, PlacedRow
from ._point_cache import restore_point_caches
from .renderer import BlenderRenderer

_MANIFEST = 'UniEnv Recording'
_FALLBACK_CAMERA = 'unienv_overview'




@dataclass(frozen=True)
class BlendExport:
    path: Path
    envs: tuple[int, ...]
    frames: int
    seconds: float
    blend_bytes: int
    cache_bytes: int

    @property
    def seconds_per_env_frame(self):
        return self.seconds / (len(self.envs) * self.frames)

    @property
    def bytes_per_env_frame(self):
        return self.blend_bytes / (len(self.envs) * self.frames)


def _rows(episode_or_batch, envs):
    if isinstance(episode_or_batch, Mapping):
        batch = dict(episode_or_batch)
    elif hasattr(episode_or_batch, 'scene'):
        batch = {episode_or_batch.metadata['env_index']: episode_or_batch}
    else:
        batch = {}
        for row in episode_or_batch:
            index = row.metadata['env_index']
            if index in batch:
                raise ValueError(f'More than one episode for env {index}; supply one aligned segment per env')
            batch[index] = row
    if not batch or any(not isinstance(i, (int, np.integer)) or isinstance(i, (bool, np.bool_)) or i < 0 for i in batch):
        raise ValueError('Blender export needs episode rows labeled with nonnegative integer env IDs')
    requested = tuple(batch if envs is None else envs)
    if not requested or len(set(requested)) != len(requested) or any(i not in batch for i in requested):
        raise ValueError('envs must select distinct available episode rows')
    if any(not isinstance(i, (int, np.integer)) or isinstance(i, (bool, np.bool_)) for i in requested):
        raise ValueError('envs must contain integer environment IDs')
    ids = tuple(sorted(map(int, requested)))
    rows = tuple(batch[i] for i in ids)
    first = rows[0]
    for other in rows[1:]:
        for key in ('scene', 'slot_modes', 'timing'):
            if first.metadata[key] != other.metadata[key]:
                raise ValueError(f'Recording batch has different {key}')
        if len(first) != len(other):
            raise ValueError('Recording batch needs equal segment lengths; episodes are not time-aligned by the exporter')
    return ids, rows


def _open_playback(rows, variant, frame_packet=None):
    first = rows[0]
    selector = f'blender.{variant}'
    authored = first.scene().cameras
    camera = CameraSpec(_FALLBACK_CAMERA, (640, 480), Intrinsics(480., 480., 319.5, 239.5),
                        pose=Pose((0, 0, 5), (0, 1, 0, 0)), outputs={'rgb': selector})
    return EpisodeRenderer(first, selector, outputs={c.name: {'rgb': selector} for c in (authored or (camera,))},
                           render_options={'blender': {'device': {'cycles': 'cpu'}}} if variant == 'cycles' else None,
                           batch=rows, frame_packet=frame_packet, fallback_camera=camera, local=True)


def _place_frame(playback, renderer, placed, sink, variant, index):
    playback.prepare(index)
    playback.sync(renderer)
    fallback = getattr(playback, 'fallback_view', None)
    for env, row in enumerate(placed):
        sink.row = row
        renderer._place(env, env, sink)
        renderer._place_splats(env, True, sink)
        for name, camera in renderer._cameras.items():
            pose = renderer._camera_pose(camera, env, env)
            if fallback is not None and name == _FALLBACK_CAMERA:
                pose = pose.copy()
                pose[:3] += fallback - row.offset
            renderer._set_camera(camera, pose, obj=row.cameras[name], sink=sink)
        rig = renderer._apply_rig(variant, env, sink=sink, world=False, light_objects=row.lights)
        if env == 0:
            sink.world_lighting(renderer, rig)


def _build_rows(playback, renderer, ids, offsets):
    bpy, scene = renderer._bpy, renderer.native
    template_camera = scene.camera
    sim = bpy.data.collections.new('sim')
    sim['unienv_recording'] = True
    scene['unienv_recording'] = True
    scene.collection.children.link(sim)
    placed = [PlacedRow(renderer, i, offsets[i], sim) for i in ids]
    if not playback.episode.scene().cameras:
        xyz = np.asarray(list(offsets.values()))
        low, high = xyz.min(axis=0), xyz.max(axis=0)
        playback.fallback_view = (low + high) / 2
        playback.fallback_view[2] += np.linalg.norm(high - low)
    for row in placed:
        row.bindings()
        for name in renderer._cameras:
            obj = bpy.data.objects.new(name, template_camera.data.copy())
            row.collection.objects.link(obj)
            row.link(obj, ('cameras', name))
            row.cameras[name] = obj
    scene.camera = placed[0].objects[next(iter(placed[0].cameras.values()))]
    # Keep static backdrops in the scene but unlink every mutable template.
    originals = set(obj for row in placed for obj in row.objects)
    originals.add(template_camera)
    for obj in originals:
        for collection in tuple(obj.users_collection):
            collection.objects.unlink(obj)
    return placed


def _set_range(scene, frames, dt):
    fps = min(32767, max(1, math.ceil(1. / dt)))
    scene.render.fps = fps
    scene.render.fps_base = fps * dt
    if not math.isclose(scene.render.fps_base / scene.render.fps, dt, rel_tol=1e-6):
        raise ValueError(f'Blender cannot represent the recording period ({dt:g} s)')
    scene.frame_start, scene.frame_end = 1, frames


def export_blend(episode_or_batch, path, envs=None, layout='grid', *, spacing=2., variant='cycles', frame_packet=None):
    """Bake an episode or aligned batch to `.blend` without running physics.

    ``envs`` selects global IDs; the source can be a single episode, a sequence,
    or a mapping from IDs to one aligned episode per row.

    ``frame_packet(source, frame_index)`` may supply L0 ``physics`` and optional
    ``render`` snapshots from another replay implementation; ``None`` denotes
    the initial state. The default reads an Episode's canonical packets.
    """
    if variant != 'cycles':
        raise ValueError('Blender recording export currently requires Cycles; live overview also supports EEVEE')
    start = perf_counter()
    path = Path(path).expanduser().resolve()
    if path.suffix.lower() != '.blend':
        raise ValueError('Blender export path must end in .blend')
    relative = path.stem + '-cache'
    if path.exists() or (path.parent / relative).exists():
        raise FileExistsError(path)
    ids, rows = _rows(episode_or_batch, envs)
    selected = np.zeros(max(ids) + 1, dtype=bool)
    selected[list(ids)] = True
    offsets = env_layout(selected, layout=layout, spacing=spacing)
    dt = float(rows[0].metadata['timing']['control_dt'])
    if not math.isfinite(dt) or dt <= 0.:
        raise ValueError('Recording control_dt must be finite and positive')
    frames = len(rows[0]) + 1
    path.parent.mkdir(parents=True, exist_ok=True)
    cache_bytes = 0
    with TemporaryDirectory(prefix='.unienv-blend-', dir=path.parent) as temporary, _open_playback(rows, variant, frame_packet) as playback:
        folder = Path(temporary)
        directory = folder / relative
        directory.mkdir()
        renderer = playback.world.render_pipeline.renderer_for_route(('blender', variant))
        if not isinstance(renderer, BlenderRenderer):
            raise TypeError('Blender recording export must run inside the Blender Python environment')
        bpy, scene = renderer._bpy, renderer.native
        sink = BakeSink(directory, frames)
        _set_range(scene, frames, dt)
        with ExitStack() as cleanup:
            cleanup.callback(sink.close)
            cleanup.enter_context(renderer.native_changes())
            placed = _build_rows(playback, renderer, ids, offsets)
            camera = scene.camera
            for n in range(frames):
                sink.frame = n + 1
                _place_frame(playback, renderer, placed, sink, variant, None if n == 0 else n - 1)
            texts = sink.finish(bpy, relative)
            for row in placed:
                for light in row.lights:
                    for coll in tuple(row.lights[light].users_collection):
                        coll.objects.unlink(row.lights[light])
            manifest = bpy.data.texts.new(_MANIFEST)
            manifest.write(json.dumps({'version': 1, 'envs': ids, 'offsets': offsets, 'variant': variant,
                                       'frames': frames, 'control_dt': dt, 'frame_time': '(frame - 1) * control_dt',
                                       'entities': list(rows[0].scene().entity_names())}, indent=2))
            manifest.use_fake_user = True
            manifest['unienv_recording'] = True
            scene.camera = camera
            first_camera = next(iter(renderer._cameras.values()))
            renderer._set_camera(first_camera, renderer._sample.values[first_camera.name]['pose'][0],
                                 obj=camera, sink=_NoTransform())
            renderer._passes(variant, ('rgb',))
            scene.render.compositor_device = 'CPU' if variant == 'cycles' else 'GPU'
            scene.frame_set(1)
            # EXR scratch output is a renderer transport, not part of the saved scene.
            for effect in list(scene.compositor_effects):
                scene.compositor_effects.remove(effect)
            _pack_local_assets(scene)
            if any(obj.library or (obj.data and obj.data.library) for obj in scene.objects):
                raise ValueError('The export contains non-local Blender objects or geometry')
            output = folder / path.name
            bpy.data.libraries.write(str(output), {scene, manifest, *texts}, path_remap='NONE', compress=True)
        with ExitStack() as rollback:
            if any(directory.iterdir()):
                cache_bytes = sum(x.stat().st_size for x in directory.iterdir())
                published = path.parent / relative
                published.mkdir()  # never replace a concurrent export's cache directory
                rollback.callback(published.rmdir)
                for file in directory.iterdir():
                    target = published / file.name
                    os.link(file, target)
                    rollback.callback(target.unlink)
            os.link(output, path)  # atomic publish, fails if another writer won
            rollback.pop_all()
    return BlendExport(path, ids, frames, perf_counter() - start, path.stat().st_size, cache_bytes)



def _pack_local_assets(scene):
    # Only visit datablocks used by this render scene; do not pack unrelated
    # images from an already open Blender project. Generated images are already
    # local buffers, while imported file images need an actual PackedFile.
    materials = {slot.material for obj in scene.objects for slot in obj.material_slots if slot.material is not None}
    trees = [m.node_tree for m in materials if m.node_tree is not None] + [scene.world.node_tree]
    visited = set()
    while trees:
        tree = trees.pop()
        if tree in visited:
            continue
        visited.add(tree)
        if tree.library is not None:
            raise ValueError(f'Non-local Blender shader data: {tree.name!r}')
        for node in tree.nodes:
            if (child := getattr(node, 'node_tree', None)) is not None:
                trees.append(child)
            image = getattr(node, 'image', None)
            if image is None:
                continue
            if image.library is not None:
                raise ValueError(f'Non-local Blender image: {image.name!r}')
            if image.source in {'FILE', 'TILED'} and not image.packed_files:
                image.pack()
                if not image.packed_files:
                    raise ValueError(f'Blender could not pack image {image.name!r}')
            elif image.source in {'MOVIE', 'SEQUENCE'}:
                raise ValueError(f'Cannot pack animated image data in Blender export: {image.name!r}')


class _NoTransform:
    def transform(self, obj, matrix):
        pass





class BlendMismatch(ValueError):
    """The exported sim collection no longer matches its episode."""


def _same(received, expected, subject):
    if not np.allclose(received, expected, atol=2e-5, rtol=2e-6):
        raise BlendMismatch(f'{subject} differs from the episode')


class _VerifySink:
    def __init__(self, path, scene, objects):
        self.path, self.scene, self.objects = path, scene, objects
        self.touched = set()
        self.row = None
        self.frame = 1
        self._channels = {}

    def bind_light(self, obj, name):
        self.row.link(obj, ('lights', name), unique_data=True)

    def target(self, obj):
        binding = self.row.objects[obj]
        key = self.row.id, binding['unienv_path']
        self.touched.add(key)
        try:
            target = self.objects[key]
            if not target.matrix_parent_inverse.is_identity:
                raise BlendMismatch(f'{target.name}: parent inverse alters baked placement')
            return target
        except KeyError:
            raise BlendMismatch(f'Env {key[0]} missing sim/{key[1]}') from None

    def _animated(self, owner, property, *, keyed=False):
        from bpy_extras.anim_utils import action_get_channelbag_for_slot

        if owner not in self._channels:
            ad = owner.animation_data
            bag = action_get_channelbag_for_slot(ad.action, ad.action_slot) if ad and ad.action and ad.action_slot else None
            self._channels[owner] = ({(fc.data_path, fc.array_index): (fc, frozenset(float(k.co.x) for k in fc.keyframe_points))
                                      for fc in bag.fcurves} if bag else {})
        channels = self._channels[owner]

        def at(i, current):
            found = channels.get((property, i))
            if keyed and (found is None or self.frame not in found[1]):
                raise BlendMismatch(f'{owner.name}: missing {property}[{i}] keyframe at {self.frame}')
            return current if found is None else found[0].evaluate(self.frame)

        value = getattr(owner, property)
        return at(0, value) if isinstance(value, (float, int, bool)) else tuple(at(i, v) for i, v in enumerate(value))

    def visibility(self, obj, active):
        target = self.target(obj)
        if bool(self._animated(target, 'hide_render', keyed=True)) == active or bool(self._animated(target, 'hide_viewport', keyed=True)) == active:
            raise BlendMismatch(f'{target.name}: visibility differs at frame {self.frame}')

    def transform(self, obj, matrix):
        target = self.target(obj)
        # Blender object channels store TRS, not affine shear. Compare the
        # same channel projection used by the bake sink, not matrix_world.
        loc, quat, scale = matrix.decompose()
        _same(self._animated(target, 'location', keyed=True), loc, f'{target.name} location at frame {self.frame}')
        _same(self._animated(target, 'scale', keyed=True), scale, f'{target.name} scale at frame {self.frame}')
        _same(abs(np.dot(self._animated(target, 'rotation_quaternion', keyed=True), quat)), 1., f'{target.name} rotation at frame {self.frame}')
        _same(target.delta_location, (0., 0., 0.), f'{target.name} delta location')
        _same(target.delta_scale, (1., 1., 1.), f'{target.name} delta scale')
        if target.constraints:
            raise BlendMismatch(f'{target.name}: constraints alter baked channels')

    def _points(self, target, vertices):
        from struct import unpack

        mod = next((m for m in target.modifiers if m.type == 'MESH_CACHE'), None)
        if mod is None or mod.cache_format != 'PC2' or not mod.show_viewport or not mod.show_render:
            raise BlendMismatch(f'{target.name} has no relative PC2 mesh cache')
        if (mod.frame_start, mod.frame_scale, mod.play_mode, mod.time_mode, mod.factor) != (1., 1., 'SCENE', 'FRAME', 1.):
            raise BlendMismatch(f'{target.name}: mesh-cache timing was edited')
        path = (self.path.parent / mod.filepath[2:]).resolve() if mod.filepath.startswith('//') else Path(
            self.row.renderer._bpy.path.abspath(mod.filepath)).resolve()
        if not path.is_relative_to(self.path.parent):
            raise BlendMismatch(f'{target.name}: PC2 lies outside the export directory')
        try:
            with path.open('rb') as file:
                magic, version, count, start, step, frames = unpack('<12siiffi', file.read(32))
                if (magic, version, count, start, step, frames) != (
                        b'POINTCACHE2\0', 1, len(vertices), 1., 1., self.scene.frame_end):
                    raise BlendMismatch(f'{target.name}: invalid PC2 header')
                file.seek(32 + (self.frame - 1) * count * 12)
                received = np.fromfile(file, dtype='<f4', count=count*3).reshape(count, 3)
        except (OSError, ValueError) as exc:
            raise BlendMismatch(f'{target.name}: cannot read PC2 for frame {self.frame}') from exc
        _same(received, vertices, f'{target.name} cache vertices at frame {self.frame}')

    def surface(self, obj, vertices):
        self._points(self.target(obj), vertices)

    def particles(self, surface, positions, active):
        target = self.target(surface.object)
        self.visibility(surface.object, bool(np.any(active)))
        self._points(target, np.where(np.asarray(active)[:, None], positions, 0.))
        key = self.row.id, target['unienv_path'] + '/activity'
        mask = self.objects.get(key)
        if mask is None:
            raise BlendMismatch(f'{target.name}: missing particle activity mesh')
        self.touched.add(key)
        bits = np.zeros((len(active), 3))
        bits[:, 0] = active
        self._points(mask, bits)

    def world_lighting(self, renderer, rig):
        # World shading is scene-wide and not inside the verified sim tree.
        pass

    def light(self, obj, light, exposure):
        from .lighting import set_light

        target = self.target(obj)
        set_light(obj.data, light, exposure)
        for key in ('energy', 'color', 'angle', 'size', 'size_y', 'spot_size', 'spot_blend', 'shadow_soft_size',
                    'use_shadow', 'use_shadow_jitter'):
            if hasattr(target.data, key):
                _same(self._animated(target.data, key, keyed=True), getattr(obj.data, key), f'{target.name}.{key} at frame {self.frame}')


def verify_blend(path, episode, *, frame_packet=None):
    """Check baked transforms, lights, visibility and point-cache rows against L0.

    Import the scene as local data for verification, then dispose of it. The
    original file and all edits outside `sim` are left untouched. Missing PC2
    sidecars are not silently repaired (use ``restore_point_caches`` first).
    """
    import bpy

    path = Path(path).expanduser().resolve()
    data_names = BlenderRenderer.data_collections
    before = {name: {block.as_pointer() for block in getattr(bpy.data, name)} for name in data_names}
    try:
        with bpy.data.libraries.load(str(path)) as (source, dest):
            dest.scenes = source.scenes
            dest.texts = [name for name in source.texts if name == _MANIFEST or name.startswith(_MANIFEST + '.')]
        scenes = [s for s in dest.scenes if s is not None and s.get('unienv_recording')]
        texts = [t for t in dest.texts if t is not None and t.get('unienv_recording')]
        if len(scenes) != 1 or len(texts) != 1:
            raise BlendMismatch('Expected one UniEnv recording scene and manifest')
        scene, manifest = scenes[0], json.loads(texts[0].as_string())
        if manifest.get('version') != 1:
            raise BlendMismatch('Unsupported Blender export manifest')
        ids, rows = _rows(episode, manifest['envs'])
        dt = float(rows[0].metadata['timing']['control_dt'])
        frames = len(rows[0]) + 1
        if not (scene.frame_start == 1 and scene.frame_end == frames == manifest['frames']):
            raise BlendMismatch('Frame range differs from the episode')
        _same(scene.render.fps_base / scene.render.fps, dt, 'Frame period')
        sim = [c for c in scene.collection.children if c.get('unienv_recording')]
        if len(sim) != 1:
            raise BlendMismatch('Expected the sim collection')
        roots = {obj['unienv_env']: obj for child in sim[0].children for obj in child.objects if
                 'unienv_env' in obj and 'unienv_path' not in obj}
        offsets = {i: tuple(manifest['offsets'][str(i)]) for i in ids}
        if roots.keys() != set(ids) or len(sim[0].children) != len(ids):
            raise BlendMismatch('Sim environment layout differs')
        objects = {}
        for obj in sim[0].all_objects:
            if 'unienv_path' in obj:
                key = obj.get('unienv_env'), obj['unienv_path']
                if key in objects or roots.get(key[0]) != obj.parent:
                    raise BlendMismatch(f'{obj.name}: invalid sim object hierarchy')
                objects[key] = obj
            elif obj not in roots.values():
                raise BlendMismatch(f'{obj.name}: unexpected object inside sim')
        variant = manifest['variant']
        with _open_playback(rows, variant, frame_packet) as playback:
            renderer = playback.world.render_pipeline.renderer_for_route(('blender', variant))
            with renderer.native_changes():
                placed = _build_rows(playback, renderer, ids, offsets)
                sink = _VerifySink(path, scene, objects)
                for n in range(frames):
                    sink.frame = n + 1
                    for i, root in roots.items():
                        _same(sink._animated(root, 'location'), offsets[i], f'Env {i} layout')
                        _same(sink._animated(root, 'scale'), (1., 1., 1.), f'Env {i} layout scale')
                        _same(sink._animated(root, 'rotation_euler'), (0., 0., 0.), f'Env {i} layout rotation')
                    _place_frame(playback, renderer, placed, sink, variant, None if n == 0 else n - 1)
                if sink.touched != objects.keys():
                    raise BlendMismatch('Unexpected or no longer recorded objects in sim')
    finally:
        bpy.data.batch_remove(ids=[block for name, ids in before.items() for block in getattr(bpy.data, name)
                                   if block.as_pointer() not in ids])
    return True


__all__ = ('BlendExport', 'BlendMismatch', 'export_blend', 'restore_point_caches', 'verify_blend')
