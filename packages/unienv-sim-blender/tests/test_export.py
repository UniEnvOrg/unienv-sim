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


def _record(*, num_envs=1, steps=2, deformables=()):
    # Exercise the storage-independent replay path with canonical L0 packets.
    # The hosted round trip below separately exercises on-disk HDF5 episodes.
    camera = CameraSpec('main', (48, 32), Intrinsics(45, 45, 23.5, 15.5), outputs={'rgb': 'reference-camera'},
                        pose=Pose((0, 0, 0)))
    scene = SceneSpec(.04, cameras=[camera], objects=[ObjectSpec('box', asset('box.urdf'), pose=Pose((0, 0, 1)))],
                      lighting=Lighting(lights=[DistantLight('key', illuminance=1000.)]), deformables=deformables)
    world = make_world(SceneSpec(scene.control_dt, cameras=scene.cameras, objects=scene.objects, lighting=scene.lighting),
                       physics='reference', render='reference-camera', num_envs=num_envs, seed=8)
    env = make_env(world, [])
    try:
        env.reset()
        base = plain(_build_metadata(world))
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
        assert len(sim.children) == 16
        meshes = [o.data for o in sim.all_objects if o.type == 'MESH']
        assert len(meshes) == 16 and len(set(meshes)) == 1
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


def test_native_point_cache_round_trip_and_embedded_recovery(tmp_path):
    from unienv_sim import ClothGrid, DeformableSpec
    from unienv_sim_blender.export import verify_blend
    import os
    import subprocess
    import sys

    cloth = DeformableSpec('cloth', 'cloth', ClothGrid((.28, .28), (4, 4)), pose=Pose((0, 0, .8)))
    episode, = _record(deformables=[cloth])
    path = tmp_path / 'cloth.blend'
    result = export_blend(episode, path)
    assert result.cache_bytes > 0
    assert verify_blend(path, episode)
    cache, = list((tmp_path / 'cloth-cache').glob('*.pc2'))
    payload = cache.read_bytes()
    cache.unlink()
    script = '''
import bpy, numpy as np, sys
from unienv_sim_blender.export import restore_point_caches
path = sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
assert len(restore_point_caches(path)) == 1
scene = bpy.context.scene
obj = next(o for o in scene.objects if o.get('unienv_path') == 'cloth/surface')
assert not obj.data.shape_keys
positions = []
for f in (1, 3):
    scene.frame_set(f)
    data = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    positions.append(np.array([tuple(v.co) for v in data.vertices]))
assert (positions[1][:,2] - positions[0][:,2]).mean() > .3, positions
'''
    subprocess.run([sys.executable, '-c', script, str(path)], check=True, timeout=30, env=os.environ.copy())
    assert cache.read_bytes() == payload
    assert verify_blend(path, episode)


def test_export_pixels_match_the_live_blender_renderer(tmp_path):
    import subprocess
    import sys
    from PIL import Image
    from unienv_sim.recording.render import EpisodeRenderer

    episode, = _record()
    target = tmp_path / 'pixels.blend'
    export_blend(episode, target)
    with EpisodeRenderer(episode, 'blender.cycles', render_options={'blender': {'device': {'cycles': 'cpu'}}},
                         local=True) as playback:
        expected = playback.seek(1)['main']['rgb'][0]
    png = tmp_path / 'frame.png'
    script = '''
import bpy,sys
bpy.ops.wm.open_mainfile(filepath=sys.argv[-2], load_ui=False)
s = bpy.context.scene
s.frame_set(3)
s.render.image_settings.file_format = 'PNG'
s.render.image_settings.color_mode = 'RGBA'
s.render.filepath = sys.argv[-1]
bpy.ops.render.render(write_still=True)
'''
    subprocess.run([sys.executable, '-c', script, str(target), str(png)], check=True, timeout=60, capture_output=True)
    rgba = np.asarray(Image.open(png))
    actual = np.where(rgba[..., 3:] > 0, rgba[..., :3], 0)
    # The independent Cycles draws use different sampling seeds and PNG
    # dithers. Require sub-one-level average error and matching silhouette.
    delta = np.abs(actual.astype(float) - expected)
    assert delta.mean() < .9 and np.quantile(delta, .99) < 4 and delta.max() <= 12
    expected_shape = expected[..., 0].astype(float) - expected[..., 2] > 12
    actual_shape = actual[..., 0].astype(float) - actual[..., 2] > 12
    assert expected_shape.sum() >= 20
    assert np.count_nonzero(expected_shape & actual_shape) / np.count_nonzero(expected_shape | actual_shape) > .85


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


def test_particle_activity_round_trips_in_separate_mesh_cache(tmp_path):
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


@pytest.mark.hosting
def test_mujoco_hdf5_episode_exports_and_verifies_in_blender(tmp_path, blender_host):
    import subprocess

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
    assert (recording / 'storage.hdf5').is_file()
    path = tmp_path / 'mujoco-recording.blend'
    script = '''
import sys
from pathlib import Path

import bpy
from unienv_sim.recording import Episode
from unienv_sim_blender.export import export_blend, verify_blend

recording, path = map(Path, sys.argv[1:])
with Episode(recording) as episode:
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
    result = subprocess.run([blender_host.interpreter, '-c', script, str(recording), str(path)],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert path.is_file()
