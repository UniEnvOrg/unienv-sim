"""Recording-to-blend round trips in the existing bpy environment."""

from dataclasses import dataclass

import numpy as np
import pytest

from unienv_sim import CameraSpec, DistantLight, Intrinsics, Lighting, ObjectSpec, Pose, SceneSpec, make_env, make_world
from unienv_sim.conformance.scenes import asset
from unienv_sim.state import fields as f
from unienv_sim.nodes.recording import _build_metadata
from unienv_sim.recording.episode import plain, row
from unienv_sim_blender.export import export_blend


@dataclass
class CanonicalEpisode:
    metadata: dict
    initial: dict
    frames: list

    def scene(self):
        return SceneSpec.from_dict(self.metadata['scene'])

    def frame(self, i):
        return {'state': self.frames[i]}

    def __len__(self):
        return len(self.frames)


def _record(*, num_envs=1, steps=2, deformables=(), lighting=None, resolution=(48, 32), focal=45., camera_pose=Pose()):
    # Exercise the storage-independent replay path with canonical L0 packets.
    # The hosted round trip below separately exercises on-disk HDF5 episodes.
    w, h = resolution
    camera = CameraSpec('main', resolution, Intrinsics(focal, focal, (w-1)/2, (h-1)/2),
                        outputs={'rgb': 'reference-camera'}, pose=camera_pose)
    scene = SceneSpec(.04, cameras=[camera], objects=[ObjectSpec('box', asset('box.urdf'), pose=Pose((0, 0, 1)))],
                      lighting=lighting or Lighting(lights=[DistantLight('key', illuminance=1000.)]), deformables=deformables)
    world = make_world(SceneSpec(scene.control_dt, cameras=scene.cameras, objects=scene.objects, lighting=scene.lighting),
                       physics='reference', render='reference-camera', num_envs=num_envs, seed=8)
    env = make_env(world, [])
    try:
        env.reset()
        base = plain(_build_metadata(world, canonical=True))
        base['scene'] = scene.to_dict()
        sample = world.sampled_scene().values
        soft = {}
        if deformables:
            from unienv_sim.scene.sample import SceneSampler
            from unienv_sim.assets.deformables import rest_geometry, prepare_deformable_asset

            sample.update(SceneSampler(scene, num_envs, 8).sample('build').values)
            for spec in deformables:
                ir = prepare_deformable_asset(spec).ir
                rest = rest_geometry(ir, spec.representation)
                vertices = rest.vertices + spec.pose.position
                if spec.representation == 'particles':
                    soft[spec.name] = {f.PARTICLE_POS: np.broadcast_to(vertices, (num_envs, *vertices.shape)),
                                       f.PARTICLE_ACTIVE: np.ones((num_envs, len(vertices)), dtype=bool)}
                else:
                    soft[spec.name] = {f.VERTEX_POS: np.broadcast_to(vertices, (num_envs, *vertices.shape))}
        def packet():
            recorded = world.record_state()
            recorded['physics'].update(soft)
            return recorded
        episodes = [CanonicalEpisode({**base, 'env_index': i, 'seed': {'world': 8},
                                      'sampled_scene': plain(row(sample, i))},
                                     row(packet(), i, copy=True), []) for i in range(num_envs)]
        for i in range(steps):
            q = np.tile([i * .11, 0, 1, 1, 0, 0, 0], (num_envs, 1))
            world.write_state({'box': {'root_pose': q}})
            env.step(None)
            for spec in deformables:
                data = soft[spec.name]
                if spec.representation == 'particles':
                    data[f.PARTICLE_POS] = data[f.PARTICLE_POS] + [0, 0, .2]
                    data[f.PARTICLE_ACTIVE][:] = False
                    data[f.PARTICLE_ACTIVE][:, i] = True
                else:
                    data[f.VERTEX_POS] = data[f.VERTEX_POS] + [0, 0, .2]
            snapshot = packet()
            for j, episode in enumerate(episodes):
                episode.frames.append(row(snapshot, j, copy=True))
    finally:
        env.close()
    return episodes


def test_export_16_grid_uses_linked_meshes_and_recorded_frame_rate(bpy, tmp_path):
    report = export_blend(_record(num_envs=16), tmp_path / 'result.blend')
    assert report.envs == tuple(range(16))
    assert report.frames == 3
    assert report.blend_bytes > 0 and report.cache_bytes == 0
    with bpy.data.libraries.load(str(report.path)) as (source, target):
        assert len(source.scenes) == 1
        target.scenes = source.scenes
    scene, = target.scenes
    try:
        assert scene.frame_end == 3
        assert scene.render.fps / scene.render.fps_base == pytest.approx(25)
        sim, = [c for c in scene.collection.children if c.name.startswith('sim')]
        assert sum('unienv_env' in child for child in sim.children) == 16
        meshes = [o.data for o in sim.all_objects if o.type == 'MESH']
        assert len(meshes) == 16 and len(set(meshes)) == 1
        cameras = [o.data for o in sim.all_objects if o.type == "CAMERA"]
        assert len(cameras) == 16 and len(set(cameras)) == 1
        assert tuple(scene.objects['env_015'].location) == (6., 6., 0.)
    finally:
        bpy.data.scenes.remove(scene)


def test_reopened_export_outside_sim_edits_pass_and_sim_edit_fails(bpy, tmp_path):
    from unienv_sim_blender.export import BlendMismatch, verify_blend

    episode, = _record()
    path = tmp_path / 'base.blend'
    export_blend(episode, path)
    assert verify_blend(path, episode)
    with bpy.data.libraries.load(str(path)) as (src, dst):
        dst.scenes, dst.texts = src.scenes, src.texts
    scene, = dst.scenes
    ornament = bpy.data.objects.new('My edit', None)
    scene.collection.objects.link(ornament)
    edited = tmp_path / 'edited.blend'
    bpy.data.libraries.write(str(edited), {scene, *dst.texts})
    assert verify_blend(edited, episode)
    assert 'My edit' in scene.objects
    box = next(o for o in scene.objects if o.type == 'MESH')
    scene.frame_set(2)
    box.location.x += .4
    box.keyframe_insert('location', frame=2)
    changed = tmp_path / 'moved.blend'
    bpy.data.libraries.write(str(changed), {scene, *dst.texts})
    with pytest.raises(BlendMismatch, match='location'):
        verify_blend(changed, episode)


@pytest.mark.parametrize('packed', [True, False])
def test_geometry_bake_round_trip_is_movable_and_survives_resave(tmp_path, packed):
    import shutil
    import subprocess
    import sys

    from unienv_sim import ClothGrid, DeformableSpec
    from unienv_sim_blender.export import verify_blend

    cloth = DeformableSpec('cloth', 'cloth', ClothGrid((.28, .28), (4, 4)), pose=Pose((0, 0, .8)))
    episode, = _record(deformables=[cloth])
    path = tmp_path / 'cloth.blend'
    result = export_blend(episode, path, pack_caches=packed)
    assert (result.cache_bytes == 0) == packed
    assert result.bytes_per_env_frame == (result.blend_bytes + result.cache_bytes) / result.frames
    assert not list(tmp_path.rglob('*.pc2'))
    assert verify_blend(path, episode)
    moved = tmp_path / 'moved'
    moved.mkdir()
    shutil.move(path, moved / path.name)
    if not packed:
        assert list((tmp_path / 'cloth-cache').rglob('*.blob'))
        shutil.move(tmp_path / 'cloth-cache', moved / 'cloth-cache')
    path = moved / path.name
    script = """
import bpy, numpy as np, sys
path = sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
scene = bpy.context.scene
obj = next(o for o in scene.objects if o.get('unienv_path') == 'cloth/surface')
assert not obj.data.shape_keys
assert [m.type for m in obj.modifiers] == ['NODES']
positions = []
for f in (1, 3):
    scene.frame_set(f)
    data = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    positions.append(np.array([tuple(v.co) for v in data.vertices]))
assert (positions[1][:,2] - positions[0][:,2]).mean() > .3, positions
scene.collection.objects.link(bpy.data.objects.new('Freely edited', None))
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=path)
"""
    subprocess.run([sys.executable, '-c', script, str(path)], check=True, timeout=30)
    assert verify_blend(path, episode)


def _draw_export(path, target, *frames):
    import subprocess
    import sys

    script = '''
import bpy, sys
from pathlib import Path
path, target, *frames = sys.argv[1:]
bpy.ops.wm.open_mainfile(filepath=path, load_ui=False, use_scripts=False)
scene = bpy.context.scene
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
for frame in map(int, frames):
    scene.frame_set(frame)
    scene.render.filepath = str(Path(target) / f'{frame}.png')
    bpy.ops.render.render(write_still=True)
'''
    result = subprocess.run([sys.executable, '-c', script, str(path), str(target), *map(str, frames)],
                            capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'Library file, loading empty scene' not in result.stdout + result.stderr
    from PIL import Image

    return [np.asarray(Image.open(target / f'{frame}.png').convert('RGB')) for frame in frames]


@pytest.mark.parametrize('num_envs', [4, 16])
@pytest.mark.parametrize('variant', ['cycles', pytest.param('eevee', marks=pytest.mark.blender_gpu)])
def test_export_pixels_match_the_live_blender_renderer(tmp_path, num_envs, variant, request):
    if variant == 'eevee':
        request.getfixturevalue('blender_gpu')
    from unienv_sim import Background, PointLight
    from unienv_sim.recording.render import EpisodeRenderer

    light = Lighting(lights=[DistantLight('key', illuminance=5000., pose=Pose(quat=(0., 1., 0., 0.))),
                             PointLight('fill', power=500., pose=Pose((-.3, -.3, .4)), cast_shadows=False)],
                     dome=None, background=Background(color=(0., 0., 0.)))
    source = _record(num_envs=num_envs, lighting=light, resolution=(144, 112), focal=160.)
    single, batch = tmp_path / 'single.blend', tmp_path / 'batch.blend'
    export_blend(source[0], single, variant=variant)
    export_blend(source, batch, spacing=5., variant=variant)
    baseline = _draw_export(single, tmp_path, 1, 2, 3)
    tiled = _draw_export(batch, tmp_path, 1, 2, 3)
    selectors = {'blender': {'device': {'cycles': 'cpu'}}} if variant == 'cycles' else None
    with EpisodeRenderer(source[0], f'blender.{variant}', render_options=selectors, local=True) as playback:
        for i, (a, b) in enumerate(zip(baseline, tiled)):
            expected = playback.seek(None if i == 0 else i - 1)['main']['rgb'][0]
            foreground = expected.max(axis=-1) > 12
            assert foreground.sum() > 250 and expected[foreground].mean() > 20
            delta = np.abs(b.astype(float) - expected)
            assert delta.mean() < 1.2 and np.quantile(delta, .99) < 12
            assert abs(float(b[foreground].mean()) - float(a[foreground].mean())) < 3.
            b_fg = b.max(axis=-1) > 12
            assert np.count_nonzero(foreground & b_fg) / np.count_nonzero(foreground | b_fg) > .94


@pytest.mark.parametrize('variant', ['cycles', pytest.param('eevee', marks=pytest.mark.blender_gpu)])
def test_export_camera_sky_uses_live_latlong_orientation(tmp_path, variant, request):
    if variant == 'eevee':
        request.getfixturevalue('blender_gpu')
    from PIL import Image
    from unienv_sim import Background
    from unienv_sim.recording.render import EpisodeRenderer

    # Smooth asymmetric longitudinal and vertical bands isolate addressing
    # from Blender's pixel jitter and texture-filter differences.
    x = np.arange(256) * (2 * np.pi / 256)
    y = np.arange(128)[:, None]
    rgb = np.empty((128, 256, 3), dtype=np.uint8)
    rgb[..., 0] = 108 + 90 * np.sin(x + .3)
    rgb[..., 1] = 140 + 55 * np.cos(x - .6)
    rgb[..., 2] = y
    path = tmp_path / 'sky.png'
    Image.fromarray(rgb).save(path)
    light = Lighting(lights=[], dome=None, background=Background(texture=str(path), rotation=.43, intensity=120.))
    episode, = _record(lighting=light, resolution=(96, 64), focal=65., camera_pose=Pose(quat=(.70710678, 0, .70710678, 0)))
    target = tmp_path / 'sky.blend'
    export_blend(episode, target, variant=variant)
    selectors = {'blender': {'device': {'cycles': 'cpu'}}} if variant == 'cycles' else None
    with EpisodeRenderer(episode, f'blender.{variant}', render_options=selectors, local=True) as playback:
        expected = playback.seek(0)['main']['rgb'][0]
    path.unlink()  # the scene must carry its own image
    actual, = _draw_export(target, tmp_path, 2)
    delta = np.abs(actual.astype(float) - expected)
    assert np.ptp(expected[..., 0]) > 25
    assert delta.mean() < 1.5 and np.quantile(delta, .99) < 6, (delta.mean(), np.quantile(delta, .99))


def test_live_overview_leaves_standard_camera_unchanged():
    from unienv_sim import DomeLight

    def camera(name):
        return CameraSpec(name, (96, 64), Intrinsics(70, 70, 47.5, 31.5), outputs={'rgb': 'blender.cycles'},
                          pose=Pose((0, 0, 0)))
    scene = SceneSpec(.02, cameras=[camera('individual'), camera('grid')],
                      objects=[ObjectSpec('box', asset('box.urdf'), pose=Pose((0, 0, 1)))],
                      lighting=Lighting(dome=DomeLight(intensity=200.)))
    world = make_world(scene, physics='reference', render='blender', num_envs=3,
                       render_options={'blender': {'device': {'cycles': 'cpu'},
                                                   'overview': {'camera': 'grid', 'layout': 'row', 'spacing': .45}}})
    env = make_env(world, [])
    try:
        env.reset()
        pipe = world.render_pipeline
        initial = pipe.render(['individual'])['individual']['rgb']
        grid = pipe.render(['grid'], [True, False, True])['grid']['rgb']
        assert grid.shape == (2, 64, 96, 3)
        np.testing.assert_array_equal(grid[0], grid[1])
        # Two disjoint horizontal silhouettes occupy different columns.
        columns = np.flatnonzero((grid[0, ..., 0].astype(float) - grid[0, ..., 2] > 12).any(axis=0))
        assert len(columns) and np.max(np.diff(columns)) > 3
        np.testing.assert_array_equal(pipe.render(['individual'])['individual']['rgb'], initial)
    finally:
        env.close()


def test_particle_activity_round_trips_in_geometry_bake(tmp_path):
    import subprocess
    import sys
    from unienv_sim import DeformableSpec, ParticleBlock
    from unienv_sim_blender.export import verify_blend

    points = DeformableSpec('cloud', 'particles', ParticleBlock((.15, .15, .15)), max_particles=8,
                            particle_kind='granular', pose=Pose((0, 0, .8)))
    episode, = _record(deformables=[points])
    path = tmp_path / 'particles.blend'
    export_blend(episode, path)
    assert verify_blend(path, episode)
    script = '''
import bpy,numpy as np,sys
bpy.ops.wm.open_mainfile(filepath=sys.argv[-1], load_ui=False)
s = bpy.context.scene
items = {o.get('unienv_path'): o for o in s.objects}
mask, obj = items['cloud/particles/activity'], items['cloud/particles']
counts = []
for frame, active in ((1, None), (2, 0), (3, 1)):
    s.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    xyz = [v.co.x for v in mask.evaluated_get(dg).data.vertices]
    if active is not None:
        assert np.flatnonzero(xyz).tolist() == [active], xyz
    counts.append(len(obj.evaluated_get(dg).data.vertices))
assert counts[0] == 8*counts[1] and counts[1] == counts[2] and counts[1] > 0, counts
'''
    subprocess.run([sys.executable, '-c', script, str(path)], check=True, timeout=30)


def test_slot_visibility_and_replay_callback_are_baked(bpy, tmp_path):
    from unienv_sim import ObjectSlot
    from unienv_sim.scene.sample import SceneSampler
    from unienv_sim_blender.export import verify_blend

    source, = _record()
    source_scene = source.scene()
    choices = [ObjectSpec(name, source_scene.objects[0].asset) for name in ('one', 'two')]
    slot = ObjectSlot('items', choices, mode='park')
    source_scene.slots = [slot]
    source_scene.objects = []
    source.metadata['scene'] = source_scene.to_dict()
    source.metadata['slot_modes'] = {'items': 'park'}
    source.metadata['assets']['physics'] = {}  # source L0 fixtures do not have a physical solver
    source.metadata['sampled_scene'] = plain(row(SceneSampler(source_scene, 1, 8).sample('build').values, 0))
    seen = []

    def portable_packet(episode, index):
        seen.append(index)
        packet = episode.initial if index is None else episode.frame(index)['state']
        return {'physics': {'items': {**packet['physics']['box'], f.SLOT_CHOICE: np.int32(index == 1)}}}

    path = tmp_path / 'slot.blend'
    export_blend(source, path, frame_packet=portable_packet)
    assert set(seen) == {None, 0, 1}
    assert verify_blend(path, source, frame_packet=portable_packet)
    with bpy.data.libraries.load(str(path)) as (src, dst):
        dst.scenes = src.scenes
    scene, = dst.scenes
    from bpy_extras.anim_utils import action_get_channelbag_for_slot

    for name, expected in [('one', [0, 0, 1]), ('two', [1, 1, 0])]:
        obj = next(o for o in scene.objects if o.get('unienv_path', '').startswith(f'items/{name}/'))
        data = obj.animation_data
        curve = action_get_channelbag_for_slot(data.action, data.action_slot).fcurves.find('hide_render')
        assert [curve.evaluate(frame) for frame in (1, 2, 3)] == expected


def test_camera_free_episode_creates_a_grid_preview(bpy, tmp_path):
    from unienv_sim_blender.export import verify_blend

    sources = _record(num_envs=2, steps=1)
    scene = sources[0].scene()
    scene.cameras = []
    for source in sources:
        source.metadata['scene'] = scene.to_dict()
        source.metadata['sampled_scene'].pop('main')
    path = tmp_path / 'camera-free.blend'
    export_blend(sources, path, layout='row', spacing=3.)
    assert verify_blend(path, sources)
    with bpy.data.libraries.load(str(path)) as (src, dst):
        dst.scenes = src.scenes
    scene, = dst.scenes
    assert scene.camera['unienv_path'] == 'cameras/unienv_overview'
    assert tuple(scene.camera.location) == pytest.approx((1.5, 0., 8.))


def _record_mujoco_hdf5(tmp_path):
    pytest.importorskip('mujoco')
    pytest.importorskip('h5py')
    from unienv_sim.nodes import RecordingNode

    scene = SceneSpec(.02, objects=[ObjectSpec('box', asset('box.urdf'), pose=Pose((0, 0, 1)))],
                      cameras=[CameraSpec('main', (48, 32), Intrinsics(45, 45, 23.5, 15.5),
                                          outputs={'rgb': 'reference-camera'})])
    world = make_world(scene, physics='mujoco', render='reference-camera')
    recorder = RecordingNode(world, directory=tmp_path / 'recordings', level='L0')
    env = make_env(world, [recorder])
    try:
        env.reset()
        for _ in range(3):
            env.step(None)
    finally:
        env.close()
    recording, = recorder.episodes
    assert (recording.dataset / 'storage.hdf5').is_file()
    return recording


def test_mujoco_hdf5_records_exports_and_verifies_in_one_process(bpy, tmp_path):
    from unienv_sim.recording import Episode
    from unienv_sim_blender.export import verify_blend

    recording = _record_mujoco_hdf5(tmp_path)
    path = tmp_path / 'local-recording.blend'
    with Episode(recording) as episode:
        assert episode.metadata['backends']['physics'] == 'mujoco'
        initial_z = episode.initial['physics']['box']['root_pose'][2]
        last_z = episode.frame(2)['state']['physics']['box']['root_pose'][2]
        assert last_z < initial_z
        active_scene, mainfile = bpy.context.scene, bpy.data.filepath
        report = export_blend(episode, path, host=False)
        assert bpy.context.scene == active_scene and bpy.data.filepath == mainfile
        assert report.frames == 4 and report.blend_bytes > 0
        assert verify_blend(path, episode, host=False)
        with bpy.data.libraries.load(str(path)) as (src, dst):
            dst.scenes = src.scenes
        scene, = dst.scenes
        try:
            box = next(o for o in scene.objects if o.get('unienv_path', '').startswith('box/'))
            with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
                heights = []
                for frame in (1, 4):
                    scene.frame_set(frame)
                    graph = bpy.context.evaluated_depsgraph_get()
                    heights.append(box.evaluated_get(graph).matrix_world.translation.z)
            assert heights[1] - heights[0] == pytest.approx(last_z - initial_z, abs=1e-5)
        finally:
            bpy.data.scenes.remove(scene)


@pytest.mark.hosting
def test_mujoco_hdf5_episode_exports_and_verifies_in_blender(tmp_path, blender_host):
    import subprocess

    recording = _record_mujoco_hdf5(tmp_path)
    from unienv_sim.recording import Episode
    from unienv_sim_blender.export import verify_blend

    hosted_path = tmp_path / 'hosted-recording.blend'
    with Episode(recording) as episode:
        report = export_blend(episode, hosted_path, host=blender_host)
        assert report.path == hosted_path and report.frames == 4
        assert verify_blend(hosted_path, episode, host=blender_host)
    path = tmp_path / 'mujoco-recording.blend'
    script = '''
import sys
from pathlib import Path

import bpy
from unienv_sim.recording import Episode
from unienv_sim_blender.export import export_blend, verify_blend

recording, episode_id, output = sys.argv[1:]
path = Path(output)
with Episode(recording, int(episode_id)) as episode:
    assert episode.metadata['backends']['physics'] == 'mujoco'
    assert len(episode) == 3
    initial_z = episode.initial['physics']['box']['root_pose'][2]
    last_z = episode.frame(2)['state']['physics']['box']['root_pose'][2]
    assert last_z < initial_z
    report = export_blend(episode, path)
    assert report.frames == 4 and report.blend_bytes > 0
    assert verify_blend(path, episode)
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    assert scene.frame_end == 4
    box = next(obj for obj in scene.objects if obj.get('unienv_path', '').startswith('box/'))
    scene.frame_set(1)
    first = box.matrix_world.translation.z
    scene.frame_set(4)
    assert abs((box.matrix_world.translation.z - first) - (last_z - initial_z)) < 1e-5
'''
    result = subprocess.run([blender_host.interpreter, '-c', script, str(recording.dataset), str(recording.id), str(path)],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert path.is_file()


def test_verify_open_saved_scene_rejects_animation_overrides(bpy, tmp_path):
    import subprocess
    import sys

    from unienv_sim_blender.export import BlendMismatch, verify_blend

    episode, = _record()
    path = tmp_path / 'base.blend'
    export_blend(episode, path)
    script = '''
import bpy, sys
from pathlib import Path
base = Path(sys.argv[-1])
bpy.context.preferences.filepaths.save_version = 0
for edit in ['untouched', 'remap', 'step', 'driver', 'influence', 'nla', 'rotation']:
    bpy.ops.wm.open_mainfile(filepath=str(base), load_ui=False)
    scene = bpy.context.scene
    obj = next(o for o in scene.objects if o.type == 'MESH')
    if edit == 'untouched':
        scene.collection.objects.link(bpy.data.objects.new('Outside sim', None))
    elif edit == 'remap':
        scene.render.frame_map_new = 50
    elif edit == 'step':
        scene.frame_step = 2
    elif edit == 'driver':
        obj.driver_add('location', 0).driver.expression = '1.5'
    elif edit == 'influence':
        obj.animation_data.action_influence = .5
    elif edit == 'nla':
        anim = obj.animation_data
        anim.nla_tracks.new().strips.new('Extra', 1, anim.action)
    elif edit == 'rotation':
        obj.rotation_mode = 'XYZ'
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(base.with_stem(edit)))
'''
    subprocess.run([sys.executable, '-c', script, str(path)], check=True, timeout=30)
    # Verification inside the very session in which the edited file is open.
    # Preserve the test runner's existing Blender session via a subprocess.

    check = '''
import bpy, runpy, sys
from pathlib import Path
from unienv_sim_blender.export import verify_blend
source, edited = sys.argv[1:]
episode, = runpy.run_path(source)['_record']()
bpy.ops.wm.open_mainfile(filepath=edited, load_ui=False)
assert verify_blend(edited, episode)
assert 'Outside sim' in bpy.context.scene.objects
assert Path(bpy.data.filepath) == Path(edited)
'''
    subprocess.run([sys.executable, '-c', check, __file__, str(path.with_stem('untouched'))], check=True, timeout=30)
    for edit, reason in [('remap', 'remap'), ('step', 'step'), ('driver', 'animation overrides'),
                         ('influence', 'animation overrides'), ('nla', 'animation overrides'),
                         ('rotation', 'rotation mode')]:
        with pytest.raises(BlendMismatch, match=reason):
            verify_blend(path.with_stem(edit), episode)


def test_cannot_export_more_direct_light_rows_than_cycles_links(bpy, tmp_path):
    from unienv_sim import PointLight
    from unienv_sim.world.graphics import GraphicsUnavailable

    path = tmp_path / 'too-many.blend'
    with pytest.raises(GraphicsUnavailable, match='63 linked rows'):
        export_blend(_record(num_envs=64, steps=1, lighting=Lighting(lights=[PointLight('local')])), path)
    assert not path.exists()


def test_publish_without_hardlinks_does_not_clobber(tmp_path, monkeypatch):
    import errno
    from unienv_sim_blender import export

    def no_links(*_):
        raise OSError(errno.ENOTSUP, 'filesystem without hard links')

    monkeypatch.setattr(export.os, 'link', no_links)
    source, dest = tmp_path / 'staged.blend', tmp_path / 'published.blend'
    source.write_bytes(b'first')
    export._publish(source, dest)
    assert dest.read_bytes() == b'first'
    source.write_bytes(b'second')
    with pytest.raises(FileExistsError):
        export._publish(source, dest)
    assert dest.read_bytes() == b'first'


def test_export_128_default_lit_envs_use_one_shared_sun(bpy, tmp_path):
    from unienv_sim_blender.export import verify_blend

    episodes = _record(num_envs=128, steps=1, lighting=Lighting())
    path = tmp_path / 'large.blend'
    report = export_blend(episodes, path)
    assert len(report.envs) == 128
    assert verify_blend(path, episodes)
    with bpy.data.libraries.load(str(path)) as (src, dst):
        dst.scenes = src.scenes
    scene, = dst.scenes
    try:
        sun, = [obj for obj in scene.objects if obj.type == 'LIGHT']
        assert sun.data.type == 'SUN' and sun.parent is None
        assert sun.light_linking.receiver_collection is None and sun.light_linking.blocker_collection is None
        assert sun.users_collection[0].get('unienv_shared_lights')
    finally:
        bpy.data.scenes.remove(scene)


def test_suns_with_differing_recorded_animation_are_not_shared(bpy, tmp_path):
    from unienv_sim_blender.export import verify_blend

    episodes = _record(num_envs=2, lighting=Lighting())
    for episode in episodes:
        for packet in [episode.initial, *episode.frames]:
            packet['render'] = {'options': {'0': {'lights': {'key': {'illuminance': 1000.}}}}}
    # Identical initial suns, but row 1 changes irradiance during playback.
    episodes[1].frames[0]['render']['options']['0']['lights']['key']['illuminance'] = 1500.
    path = tmp_path / 'different.blend'
    export_blend(episodes, path)
    assert verify_blend(path, episodes)
    with bpy.data.libraries.load(str(path)) as (src, dst):
        dst.scenes = src.scenes
    scene, = dst.scenes
    try:
        suns = [obj for obj in scene.objects if obj.type == 'LIGHT']
        assert len(suns) == 2 and all(sun.light_linking.receiver_collection for sun in suns)
    finally:
        bpy.data.scenes.remove(scene)


def test_verify_reports_missing_external_geometry_cache(tmp_path, bpy):
    from unienv_sim import ClothGrid, DeformableSpec
    from unienv_sim_blender.export import BlendMismatch, verify_blend

    cloth = DeformableSpec('cloth', 'cloth', ClothGrid((.28, .28), (4, 4)), pose=Pose((0, 0, .8)))
    episode, = _record(deformables=[cloth])
    original = tmp_path / 'cloth.blend'
    export_blend(episode, original, pack_caches=False)
    folder = tmp_path / 'without_bundle'
    folder.mkdir()
    moved = original.rename(folder / original.name)
    with pytest.raises(BlendMismatch, match=r'bake cache directory .*cloth-cache.* is missing'):
        verify_blend(moved, episode)


@pytest.mark.parametrize('edit', ['receiver_missing', 'blocker_wrong_row', 'shared_receiver', 'type', 'color'])
def test_verify_rejects_light_linking_and_light_edits(bpy, tmp_path, edit):
    from unienv_sim import PointLight
    from unienv_sim_blender.export import BlendMismatch, verify_blend

    episodes = _record(num_envs=2, lighting=Lighting(lights=[DistantLight('day'), PointLight('local')]))
    original = tmp_path / 'light.blend'
    export_blend(episodes, original)
    assert verify_blend(original, episodes)
    with bpy.data.libraries.load(str(original)) as (src, dst):
        dst.scenes, dst.texts = src.scenes, src.texts
    scene, = dst.scenes
    try:
        env = {c['unienv_env']: c for c in scene.collection.children[0].children if 'unienv_env' in c}
        light = next(o for o in env[1].all_objects if o.type == 'LIGHT')
        if edit == 'receiver_missing':
            light.light_linking.receiver_collection = None
        elif edit == 'blocker_wrong_row':
            light.light_linking.blocker_collection = env[0]
        elif edit == 'shared_receiver':
            sun = next(o for o in scene.objects if o.type == 'LIGHT' and o.data.type == 'SUN')
            sun.light_linking.receiver_collection = env[0]
        elif edit == 'type':
            light.data.type = 'SPOT'
        else:
            scene.frame_set(1)
            light.data.color = (0.2, 0.4, 0.7)
            light.data.keyframe_insert('color', frame=1)
        changed = tmp_path / 'changed.blend'
        bpy.data.libraries.write(str(changed), {scene, *dst.texts}, fake_user=True)
        with pytest.raises(BlendMismatch, match='light linking|light type|color'):
            verify_blend(changed, episodes)
    finally:
        bpy.data.scenes.remove(scene)


@pytest.mark.parametrize('shading', [None, 'flat'])
def test_deformed_cloth_keeps_shading_in_baked_frames(bpy, tmp_path, shading):
    from unienv_sim import ClothGrid, DeformableSpec
    from unienv_sim.recording.render import EpisodeRenderer
    from unienv_sim_blender.export import verify_blend

    cloth = DeformableSpec('cloth', 'cloth', ClothGrid((.54, .52), (8, 8)),
                           pose=Pose((0., 0., .78)), color=(.04, .38, .74, 1.))
    episode, = _record(deformables=[cloth], lighting=Lighting(), resolution=(160, 144), focal=165.,
                       camera_pose=Pose((0, 0, 1.64), (0, 1, 0, 0)))
    for index, packet in enumerate([episode.initial, *episode.frames]):
        pos = packet['physics']['cloth'][f.VERTEX_POS].copy()
        pos[:, 2] = .76 + .085 * np.sin(10. * pos[:, 0] + index) * np.cos(8. * pos[:, 1])
        packet['physics']['cloth'][f.VERTEX_POS] = pos
    opt = {'deformable_shading': shading} if shading else {}
    path = tmp_path / 'drape.blend'
    export_blend(episode, path, **opt)
    assert verify_blend(path, episode)
    baked = _draw_export(path, tmp_path, 1, 3)
    opt['device'] = {'cycles': 'cpu'}
    with EpisodeRenderer(episode, 'blender.cycles', render_options={'blender': opt}, local=True) as playback:
        for index, actual in zip((None, 1), baked):
            live = playback.seek(index)['main']['rgb'][0]
            delta = np.abs(actual.astype(float) - live)
            assert delta.mean() < 1.2 and np.quantile(delta, .99) < 10
    with bpy.data.libraries.load(str(path)) as (src, dst):
        dst.scenes = src.scenes
    scene, = dst.scenes
    try:
        cloth_obj = next(o for o in scene.objects if o.get('unienv_path') == 'cloth/surface')
        with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
            for frame in (1, 3):
                scene.frame_set(frame)
                mesh = cloth_obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
                assert len(mesh.polygons) > 50
                assert all(poly.use_smooth == (shading is None) for poly in mesh.polygons)
    finally:
        bpy.data.scenes.remove(scene)


def test_hosted_request_preserves_episode_id_and_legacy_paths(tmp_path, monkeypatch):
    from types import SimpleNamespace

    pytest.importorskip('h5py')
    from unienv_sim.recording import Episode, export_episode
    from unienv_sim_blender import export

    from unienv_sim.nodes import RecordingNode

    world = make_world(SceneSpec(.02, objects=[ObjectSpec('box', asset('box.urdf'))]),
                       physics='reference', num_envs=2)
    recorder = RecordingNode(world, directory=tmp_path)
    with make_env(world, [recorder]) as env:
        env.reset()
        env.step(None)
    legacy = tmp_path / 'legacy'
    export_episode(recorder.episodes[0], legacy)

    def run(command, **kwargs):
        export._worker(*command[-2:])
        return SimpleNamespace(returncode=0)

    # Exercise the JSON request and response without importing bpy.
    monkeypatch.setattr(export.subprocess, 'run', run)
    monkeypatch.setattr(export, 'verify_blend', lambda path, rows, **kw: [r.metadata['env_index'] for r in rows.values()])
    host = SimpleNamespace(interpreter='python', call_timeout=10)
    with Episode(recorder.episodes[1]) as second, Episode(legacy) as first:
        assert export._run_host(host, 'verify', [second, first], tmp_path / 'test.blend', ids=[1, 0]) == [1, 0]
