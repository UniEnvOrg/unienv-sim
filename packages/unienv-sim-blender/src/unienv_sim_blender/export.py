"""Export canonical episode frames to an ordinary editable Blender scene."""

import json
import math
import os
import subprocess
import sys
from collections.abc import Mapping
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from errno import EACCES, ENOSYS, ENOTSUP, EPERM, EXDEV
from pathlib import Path
from shutil import copyfile, copyfileobj, rmtree
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import perf_counter

import numpy as np

from unienv_sim import CameraSpec, Intrinsics, Pose
from unienv_sim.recording import Episode
from unienv_sim.recording.render import EpisodeRenderer
from unienv_sim.remote.launch import by_backend
from unienv_sim.viz.layout import env_layout
from unienv_sim.world.graphics import GraphicsUnavailable

from ._bake import BakeSink, PlacedRow
from ._point_cache import CACHE_MODIFIER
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
        """Average size of the complete export, including any external bake."""
        return (self.blend_bytes + self.cache_bytes) / (len(self.envs) * self.frames)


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


def _open_playback(rows, variant, frame_packet=None, *, deformable_shading='smooth'):
    first = rows[0]
    selector = f'blender.{variant}'
    authored = first.scene().cameras
    camera = CameraSpec(_FALLBACK_CAMERA, (640, 480), Intrinsics(480., 480., 319.5, 239.5),
                        pose=Pose((0, 0, 5), (0, 1, 0, 0)), outputs={'rgb': selector})
    settings = {'deformable_shading': deformable_shading}
    if variant == 'cycles':
        settings['device'] = {'cycles': 'cpu'}
    return EpisodeRenderer(first, selector, outputs={c.name: {'rgb': selector} for c in (authored or (camera,))},
                           render_options={'blender': settings},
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
            sink.world_lighting(renderer, rig, variant)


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
    # Intrinsics are static per camera name; only per-row poses are keyed.
    cameras = {name: template_camera.data.copy() for name in renderer._cameras}
    for row in placed:
        row.bindings()
        for name, data in cameras.items():
            obj = bpy.data.objects.new(name, data)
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
    return placed, sim


def _set_range(scene, frames, dt):
    fps = min(32767, max(1, math.ceil(1. / dt)))
    scene.render.fps = fps
    scene.render.fps_base = fps * dt
    if not math.isclose(scene.render.fps_base / scene.render.fps, dt, rel_tol=1e-6):
        raise ValueError(f'Blender cannot represent the recording period ({dt:g} s)')
    scene.frame_start, scene.frame_end = 1, frames


def export_blend(episode_or_batch, path, envs=None, layout='grid', *, spacing=2., variant='cycles', frame_packet=None,
                 pack_caches=True, deformable_shading='smooth', host=None):
    """Bake an episode or aligned batch to `.blend` without running physics.

    ``envs`` selects global IDs; the source can be a single episode, a sequence,
    or a mapping from IDs to one aligned episode per row.

    ``frame_packet(source, frame_index)`` may supply L0 ``physics`` and optional
    ``render`` snapshots from another replay implementation; ``None`` denotes
    the initial state. The default reads an Episode's canonical packets.
    Pass ``host=HostConfig(interpreter=...)`` to bake disk-backed episodes
    in another local Python process, or configure ``hosting.blender``.
    ``pack_caches=False`` keeps native GN bakes in a relative bundle.
    Use ``deformable_shading='flat'`` to preview the deforming faces.
    """
    if variant not in {'cycles', 'eevee'}:
        raise ValueError('Blender recording export requires cycles or eevee')
    start = perf_counter()
    path = Path(path).expanduser().resolve()
    if path.suffix.lower() != '.blend':
        raise ValueError('Blender export path must end in .blend')
    relative = path.stem + '-cache'
    if path.exists() or (not pack_caches and (path.parent / relative).exists()):
        raise FileExistsError(path)
    ids, rows = _rows(episode_or_batch, envs)
    config = _export_host(host)
    if config is not None:
        if frame_packet is not None:
            raise ValueError('A custom frame_packet needs local bpy; hosted export reopens disk-backed Episodes')
        result = _run_host(config, 'export', rows, path, ids=ids, layout=layout, spacing=spacing,
                           variant=variant, pack_caches=pack_caches, deformable_shading=deformable_shading)
        return BlendExport(path, tuple(result['envs']), result['frames'], result['seconds'],
                           result['blend_bytes'], result['cache_bytes'])
    selected = np.zeros(max(ids) + 1, dtype=bool)
    selected[list(ids)] = True
    offsets = env_layout(selected, layout=layout, spacing=spacing)
    dt = float(rows[0].metadata['timing']['control_dt'])
    if not math.isfinite(dt) or dt <= 0.:
        raise ValueError('Recording control_dt must be finite and positive')
    frames = len(rows[0]) + 1
    path.parent.mkdir(parents=True, exist_ok=True)
    cache_bytes = 0
    with (TemporaryDirectory(prefix='.unienv-blend-', dir=path.parent) as temporary,
          _open_playback(rows, variant, frame_packet, deformable_shading=deformable_shading) as playback):
        folder = Path(temporary)
        directory = None if pack_caches else folder / relative
        renderer = playback.world.render_pipeline.renderer_for_route(('blender', variant))
        if not isinstance(renderer, BlenderRenderer):
            raise TypeError('Blender recording export must run inside the Blender Python environment')
        bpy, scene = renderer._bpy, renderer.native
        sink = BakeSink(folder, frames)
        _set_range(scene, frames, dt)
        with ExitStack() as cleanup:
            cleanup.callback(sink.close)
            cleanup.enter_context(renderer.native_changes())
            placed, sim = _build_rows(playback, renderer, ids, offsets)
            camera = scene.camera
            for n in range(frames):
                sink.frame = n + 1
                _place_frame(playback, renderer, placed, sink, variant, None if n == 0 else n - 1)
            sink.finish_lights(bpy, sim, placed)
            sink.finish(bpy, directory, relative)
            for row in placed:
                for light in row.lights:
                    for coll in tuple(row.lights[light].users_collection):
                        coll.objects.unlink(row.lights[light])
            manifest = bpy.data.texts.new(_MANIFEST)
            manifest.write(json.dumps({'version': 2, 'pack_caches': pack_caches, 'envs': ids, 'offsets': offsets, 'variant': variant,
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
            with NamedTemporaryFile(suffix='.blend', dir=folder, delete=False) as staging:
                library = Path(staging.name)
            bpy.data.libraries.write(str(library), {scene, manifest}, path_remap='NONE', fake_user=True)
        output = folder / path.name
        _save_project(bpy, library, output)
        with ExitStack() as rollback:
            if directory is not None and directory.is_dir():
                cache_bytes = sum(x.stat().st_size for x in directory.rglob('*') if x.is_file())
                published = path.parent / relative
                published.mkdir()  # refuse to overwrite another bake
                rollback.callback(rmtree, published)
                for entry in directory.iterdir():
                    entry.rename(published / entry.name)
            _publish(output, path)
            rollback.pop_all()
    return BlendExport(path, ids, frames, perf_counter() - start, path.stat().st_size, cache_bytes)


def _save_project(bpy, library, output):
    # libraries.write lacks active Scene/Screen pointers in its file-global
    # header. A normal Save As fills them in. Do it out of process so neither
    # opening nor saving affects the caller's data, path or UI.
    script = Path(__file__).with_name('_save_blend.py')
    executable = bpy.app.binary_path
    if executable:  # Standalone Blender supplies its binary; the bpy module reports an empty path.
        command = [executable, '--background', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1',
                   '--python', str(script), '--']
    else:
        command = [sys.executable, str(script)]
    proc = subprocess.run([*command, str(library), str(output)], capture_output=True, text=True)
    if proc.returncode or not output.is_file():
        raise RuntimeError(f'Blender could not save the recording project ({proc.returncode}):\n'
                           f'{(proc.stdout + proc.stderr)[-8192:]}')


def _publish(source, destination):
    try:
        os.link(source, destination)
    except OSError as exc:
        if exc.errno not in {EACCES, ENOSYS, ENOTSUP, EPERM, EXDEV}:
            raise
        # FAT and some mounted filesystems do not implement hard links.
        # Exclusive create retains the no-clobber contract; remove our own
        # incomplete output on error. Other writers' files stay untouched.
        with source.open('rb') as incoming, destination.open('xb') as outgoing:
            try:
                copyfileobj(incoming, outgoing)
            except BaseException:
                outgoing.close()
                destination.unlink()
                raise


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
    def __init__(self, scene, objects, collections, pack_caches):
        self.scene, self.objects, self.collections = scene, objects, collections
        self.pack_caches = pack_caches
        self._shared_active = {}
        self._depsgraph = None
        self.touched = set()
        self.row = None
        self.frame = 1
        self._channels = {}

    def prepare_frame(self, frame):
        self.frame = frame
        self._shared_active.clear()
        if self._surfaces:
            with self._bpy.context.temp_override(scene=self.scene, view_layer=self.scene.view_layers[0]):
                self.scene.frame_set(frame)
                self._depsgraph = self._bpy.context.evaluated_depsgraph_get()

    def prepare_surfaces(self, bpy, path):
        self._bpy = bpy
        self._surfaces = []
        for obj in self.objects.values():
            mod = obj.modifiers.get(CACHE_MODIFIER)
            if mod is None:
                continue
            bake = mod.bakes[0] if mod.type == 'NODES' and len(mod.bakes) == 1 else None
            if (bake is None or bake.bake_mode != 'ANIMATION' or not mod.show_viewport or not mod.show_render
                    or bake.bake_target != ('PACKED' if self.pack_caches else 'DISK')
                    or (bake.frame_start, bake.frame_end) != (1, self.scene.frame_end)):
                raise BlendMismatch(f'{obj.name}: geometry bake is missing or its timing changed')
            if bake.bake_target == 'DISK':
                raw = bake.directory if bake.use_custom_path else mod.bake_directory
                directory = path.parent / raw[2:] if raw.startswith('//') else Path(raw)
                if not raw or not directory.is_dir():
                    raise BlendMismatch(f'{obj.name}: bake cache directory {directory} is missing; '
                                        'keep the cache bundle next to the .blend file')
            # Read the canonical point stream, not the particle instances or
            # isosurface built by the following modifier. These are throwaway
            # verification objects loaded from the file, never live edits.
            for other in obj.modifiers:
                if other != mod:
                    other.show_viewport = False
            self._surfaces.append(obj)

    def finish_frame(self):
        for target, rows in self._shared_active.items():
            if rows != self.collections.keys():
                raise BlendMismatch(f'{target.name}: shared sun is not active in every row at frame {self.frame}')

    def bind_light(self, obj, name):
        self.row.link(obj, ('lights', name), unique_data=True)
        target = self.target(obj)
        if target.type != 'LIGHT' or target.data.type != obj.data.type:
            raise BlendMismatch(f'{target.name}: light type differs from the bake')
        expected = None if target.parent is None else self.collections[self.row.id]
        linking = target.light_linking
        if linking.receiver_collection != expected or linking.blocker_collection != expected:
            raise BlendMismatch(f'{target.name}: receiver or blocker light linking differs from the bake')

    def target(self, obj):
        binding = self.row.objects[obj]
        key = self.row.id, binding['unienv_path']
        if obj.type == 'LIGHT' and (None, key[1]) in self.objects:
            key = None, key[1]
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
            if ad and (ad.drivers or ad.nla_tracks or ad.action_influence != 1. or ad.action_blend_type != 'REPLACE'):
                raise BlendMismatch(f'{owner.name}: animation overrides alter baked channels')
            bag = action_get_channelbag_for_slot(ad.action, ad.action_slot) if ad and ad.action and ad.action_slot else None
            if bag and any(fc.modifiers or fc.mute for fc in bag.fcurves):
                raise BlendMismatch(f'{owner.name}: muted or modified baked channels')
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
        if target.rotation_mode != 'QUATERNION':
            raise BlendMismatch(f'{target.name}: rotation mode differs from the bake')
        loc, quat, scale = matrix.decompose()
        # A shared sun keeps the first row's authored location; it has no
        # optical effect. Rotation and lighting channels must match every row.
        if target.parent is not None or self.row.id == next(iter(self.collections)):
            _same(self._animated(target, 'location', keyed=True), loc, f'{target.name} location at frame {self.frame}')
        _same(self._animated(target, 'scale', keyed=True), scale, f'{target.name} scale at frame {self.frame}')
        _same(abs(np.dot(self._animated(target, 'rotation_quaternion', keyed=True), quat)), 1., f'{target.name} rotation at frame {self.frame}')
        _same(target.delta_location, (0., 0., 0.), f'{target.name} delta location')
        _same(target.delta_rotation_quaternion, (1., 0., 0., 0.), f'{target.name} delta rotation')
        _same(target.delta_scale, (1., 1., 1.), f'{target.name} delta scale')
        if target.constraints:
            raise BlendMismatch(f'{target.name}: constraints alter baked channels')

    def _points(self, target, vertices):
        if target.modifiers.get(CACHE_MODIFIER) is None:
            raise BlendMismatch(f'{target.name} has no Geometry Nodes bake')
        evaluated = target.evaluated_get(self._depsgraph).data
        if len(evaluated.vertices) != len(vertices):
            raise BlendMismatch(f'{target.name}: geometry point count differs at frame {self.frame}')
        xyz = np.empty((len(vertices), 3), dtype=np.float32)
        evaluated.vertices.foreach_get('co', xyz.ravel())
        _same(xyz, vertices, f'{target.name} baked vertices at frame {self.frame}')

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

    def world_lighting(self, renderer, rig, variant):
        # World shading is scene-wide and not inside the verified sim tree.
        pass

    def light(self, obj, light, exposure):
        from .lighting import set_light

        target = self.target(obj)
        if target.parent is None:
            self._shared_active.setdefault(target, set()).add(self.row.id)
        set_light(obj.data, light, exposure)
        for key in ('energy', 'color', 'angle', 'size', 'size_y', 'spot_size', 'spot_blend', 'shadow_soft_size',
                    'use_shadow', 'use_shadow_jitter'):
            if hasattr(target.data, key):
                _same(self._animated(target.data, key, keyed=True), getattr(obj.data, key), f'{target.name}.{key} at frame {self.frame}')


def verify_blend(path, episode, *, frame_packet=None, host=None):
    """Check baked transforms, lights, visibility and point-cache rows against L0.

    Import the scene as local data for verification, then dispose of it. The
    original file and all edits outside `sim` are left untouched. Verification
    reads the saved file, not the unsaved edits in the current session.
    """
    path = Path(path).expanduser().resolve()
    config = _export_host(host)
    if config is not None:
        if frame_packet is not None:
            raise ValueError('A custom frame_packet needs local bpy; hosted verification reopens disk-backed Episodes')
        ids, rows = _rows(episode, None)
        return _run_host(config, 'verify', rows, path, ids=ids)
    import bpy

    data_names = BlenderRenderer.data_collections
    before = {name: {block.as_pointer() for block in getattr(bpy.data, name)} for name in data_names}
    try:
        with ExitStack() as scratch:
            source_path = path
            if bpy.data.filepath and Path(bpy.data.filepath).resolve() == path:
                # Use the same directory so native // bake paths keep working.
                temp = scratch.enter_context(NamedTemporaryFile(suffix='.blend', dir=path.parent, delete=False))
                source_path = Path(temp.name)
                scratch.callback(source_path.unlink, missing_ok=True)
                temp.close()
                copyfile(path, source_path)
            with bpy.data.libraries.load(str(source_path)) as (source, dest):
                dest.scenes = source.scenes
                dest.texts = [name for name in source.texts if name == _MANIFEST or name.startswith(_MANIFEST + '.')]
        scenes = [s for s in dest.scenes if s is not None and s.get('unienv_recording')]
        texts = [t for t in dest.texts if t is not None and t.get('unienv_recording')]
        if len(scenes) != 1 or len(texts) != 1:
            raise BlendMismatch('Expected one UniEnv recording scene and manifest')
        scene, manifest = scenes[0], json.loads(texts[0].as_string())
        if manifest.get('version') != 2:
            raise BlendMismatch('Unsupported Blender export manifest')
        ids, rows = _rows(episode, manifest['envs'])
        dt = float(rows[0].metadata['timing']['control_dt'])
        frames = len(rows[0]) + 1
        if not (scene.frame_start == 1 and scene.frame_end == frames == manifest['frames']):
            raise BlendMismatch('Frame range differs from the episode')
        if scene.frame_step != 1 or (scene.render.frame_map_old, scene.render.frame_map_new) != (100, 100):
            raise BlendMismatch('Frame remap or step differs from the episode')
        _same(scene.render.fps_base / scene.render.fps, dt, 'Frame period')
        if manifest.get('frame_time') != '(frame - 1) * control_dt':
            raise BlendMismatch('Manifest frame-to-time mapping differs from the episode')
        _same(manifest.get('control_dt', 0.), dt, 'Manifest frame period')
        sim = [c for c in scene.collection.children if c.get('unienv_recording')]
        if len(sim) != 1:
            raise BlendMismatch('Expected the sim collection')
        env_collections = {child.get('unienv_env'): child for child in sim[0].children if 'unienv_env' in child}
        shared = [child for child in sim[0].children if child.get('unienv_shared_lights')]
        roots = {obj['unienv_env']: obj for child in env_collections.values() for obj in child.objects if
                 'unienv_env' in obj and 'unienv_path' not in obj}
        offsets = {i: tuple(manifest['offsets'][str(i)]) for i in ids}
        if (roots.keys() != set(ids) or env_collections.keys() != set(ids) or len(shared) > 1
                or len(sim[0].children) != len(ids) + len(shared)):
            raise BlendMismatch('Sim environment layout differs')
        shared_objects = set(shared[0].objects) if shared else set()
        if shared and shared[0].children:
            raise BlendMismatch('Unexpected collection inside shared lights')
        objects = {}
        for obj in sim[0].all_objects:
            if 'unienv_path' in obj:
                key = obj.get('unienv_env'), obj['unienv_path']
                if obj in shared_objects:
                    valid_parent = key[0] is None and obj.parent is None and obj.type == 'LIGHT' and obj.data.type == 'SUN'
                else:
                    valid_parent = key[0] in roots and roots[key[0]] == obj.parent
                if key in objects or not valid_parent:
                    raise BlendMismatch(f'{obj.name}: invalid sim object hierarchy or light type')
                objects[key] = obj
            elif obj not in roots.values():
                raise BlendMismatch(f'{obj.name}: unexpected object inside sim')
        variant = manifest['variant']
        with _open_playback(rows, variant, frame_packet) as playback:
            renderer = playback.world.render_pipeline.renderer_for_route(('blender', variant))
            with renderer.native_changes():
                placed, _ = _build_rows(playback, renderer, ids, offsets)
                sink = _VerifySink(scene, objects, {i: env_collections[i] for i in ids}, manifest['pack_caches'])
                sink.prepare_surfaces(bpy, path)
                for n in range(frames):
                    sink.prepare_frame(n + 1)
                    for i, root in roots.items():
                        if root.rotation_mode != 'XYZ' or root.constraints or root.parent is not None:
                            raise BlendMismatch(f'Env {i} root placement was altered')
                        _same(root.delta_location, (0., 0., 0.), f'Env {i} delta translation')
                        _same(root.delta_rotation_euler, (0., 0., 0.), f'Env {i} delta rotation')
                        _same(root.delta_scale, (1., 1., 1.), f'Env {i} delta scale')
                        _same(sink._animated(root, 'location'), offsets[i], f'Env {i} layout')
                        _same(sink._animated(root, 'scale'), (1., 1., 1.), f'Env {i} layout scale')
                        _same(sink._animated(root, 'rotation_euler'), (0., 0., 0.), f'Env {i} layout rotation')
                    _place_frame(playback, renderer, placed, sink, variant, None if n == 0 else n - 1)
                    sink.finish_frame()
                if sink.touched != objects.keys():
                    raise BlendMismatch('Unexpected or no longer recorded objects in sim')
    finally:
        bpy.data.batch_remove(ids=[block for name, ids in before.items() for block in getattr(bpy.data, name)
                                   if block.as_pointer() not in ids])
    return True


def _export_host(host):
    if host is None or host is False:
        try:
            import bpy  # noqa: F401
        except (ImportError, OSError) as exc:
            if host is False:  # Explicit local execution, including in the child process.
                raise GraphicsUnavailable('Local Blender export requires bpy 5.3 in this interpreter') from exc
        else:
            return None
    config = by_backend('blender', host)
    if config and config.interpreter and not (config.address or config.docker or config.env):
        return config
    raise GraphicsUnavailable('Blender recording export needs bpy 5.3 on Python 3.13 or '
                              'host=HostConfig(interpreter="/path/to/blender-env/bin/python")')


def _run_host(host, operation, rows, path, *, ids, **options):
    if not all(isinstance(row, Episode) for row in rows):
        raise TypeError('A hosted Blender export requires disk-backed Episode objects')
    if isinstance(layout := options.get('layout'), Mapping):
        options['layout'] = {int(i): list(offset) for i, offset in layout.items()}
    with TemporaryDirectory(prefix='unienv-blend-host-') as tmp:
        request = Path(tmp) / 'request.json'
        response = Path(tmp) / 'response.json'
        request.write_text(json.dumps(dict(operation=operation, path=str(path), ids=ids, options=options,
            episodes=[str(row.path.resolve()) if row.ref is None else
                      [str(row.path.resolve()), row.ref.id] for row in rows])), encoding='utf-8')
        command = [host.interpreter, '-m', 'unienv_sim_blender._export_worker', str(request), str(response)]
        proc = subprocess.run(command, capture_output=True, text=True, timeout=host.call_timeout, check=False)
        if not response.is_file():
            raise RuntimeError(f'Blender export host failed ({proc.returncode}):\n{proc.stderr[-8192:]}')
        reply = json.loads(response.read_text(encoding='utf-8'))
    if proc.returncode or 'error' in reply:
        kind, message = reply.get('error', ('RuntimeError', proc.stderr[-8192:]))
        error = {'BlendMismatch': BlendMismatch, 'FileExistsError': FileExistsError, 'ValueError': ValueError,
                 'GraphicsUnavailable': GraphicsUnavailable}.get(kind, RuntimeError)
        raise error(message)
    return reply['result']


def _worker(request, response):
    work = json.loads(Path(request).read_text(encoding='utf-8'))
    try:
        with ExitStack() as stack:
            rows = {i: stack.enter_context(Episode(source) if isinstance(source, str) else Episode(*source))
                    for i, source in zip(work['ids'], work['episodes'])}
            if work['operation'] == 'export':
                options = work['options']
                if isinstance(layout := options['layout'], dict):
                    options['layout'] = {int(i): v for i, v in layout.items()}
                result = asdict(export_blend(rows, work['path'], host=False, **options))
                result['path'] = str(result['path'])
            elif work['operation'] == 'verify':
                result = verify_blend(work['path'], rows, host=False)
            else:
                raise ValueError('Unknown Blender export operation')
        reply = {'result': result}
    except Exception as exc:
        reply = {'error': (type(exc).__name__, str(exc))}
    Path(response).write_text(json.dumps(reply), encoding='utf-8')


__all__ = ('BlendExport', 'BlendMismatch', 'export_blend', 'verify_blend')
