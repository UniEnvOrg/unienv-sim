"""Opt-in native USD + RPC probe; task env needs the mesh, USD and MJCF extras."""
from dataclasses import replace
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Asset, make_world
from unienv_sim.conformance.scenes import asset, initialize
from unienv_sim.conformance.helpers import projection_scene


pytestmark = pytest.mark.hosting


def test_native_usd_link_identity_over_rpc(blender_host):
    pytest.importorskip('pxr.Usd')
    pytest.importorskip('mujoco')
    box = asset('box.urdf')
    usd = box.handle('blender', 'render').file('usd')
    # A render-role USD may omit the scene's synthetic world attachment.
    source = Asset.load({'*': Path(box.sources['*']), 'blender:render': usd})
    scene = projection_scene('blender.eevee', ('rgb', 'depth', 'seg_link'))
    scene = replace(scene, objects=[replace(obj, asset=source) for obj in scene.objects])
    world = make_world(scene, physics='mujoco', render='blender',
                       render_host=blender_host)
    try:
        initialize(world)
        frames = world.render_pipeline.render(['camera'])['camera']
        assert set(np.unique(frames['seg_link'])) == {0, 1, 2}
        assert frames['depth'][0, 26, 68] == pytest.approx(1.46, abs=.001)
    finally:
        world.close()


def test_ranked_sources_use_same_target_and_segmentation_over_rpc(tmp_path, blender_host):
    from unienv_sim import Alternative, Alternatives

    pytest.importorskip('mujoco')
    # Both options have the same collision tree, but one lacks any draws. This
    # exercises two hosted Blender instances, shared segmentation, and reporting.
    portable = Path(asset('box.urdf').sources['*'])
    root = ET.parse(portable).getroot()
    for link in root.findall('link'):
        for visual in link.findall('visual'):
            link.remove(visual)
    hidden = tmp_path / 'hidden.urdf'
    ET.ElementTree(root).write(hidden)
    source = Asset.load(Alternatives(Alternative(10, portable, 'visible'), Alternative(0, hidden, 'hidden'),
                                     overrides={'blender.cycles': 'hidden'}))
    scene = projection_scene('blender.eevee', ('rgb', 'depth', 'seg_link'))
    cameras = [scene.cameras[0], replace(scene.cameras[0], name='cycles', outputs={'seg_link': 'blender.cycles'})]
    scene = replace(scene, cameras=cameras, objects=[replace(obj, asset=source) for obj in scene.objects])
    world = make_world(scene, physics='mujoco', render='blender',
                       render_host=blender_host)
    try:
        initialize(world)
        pipe = world.render_pipeline
        frames = pipe.render(['camera', 'cycles'])
        assert set(np.unique(frames['camera']['seg_link'])) == {0, 1, 2}
        assert set(np.unique(frames['cycles']['seg_link'])) == {0}
        for camera, option in [('camera', 'visible'), ('cycles', 'hidden')]:
            assets = pipe.output_metadata(camera, 'seg_link')['asset_sources']
            assert all(report['option'] == option and report['target'] == 'gltf' for report in assets.values())
    finally:
        world.close()


def test_render_only_backdrop_and_segmentation_over_rpc(tmp_path, blender_host):
    from unienv_sim import Alternative, Alternatives, CameraSpec, Intrinsics, MeshBackdrop, Pose, SceneSpec

    room = tmp_path / 'room.urdf'
    room.write_text('<robot name="room"><link name="wall"><visual name="panel"><geometry>'
                    '<box size=".9 .9 .05"/></geometry></visual></link></robot>')
    scene = SceneSpec(.02, cameras=[CameraSpec('cam', (32, 24), Intrinsics(27, 27, 16, 12),
                                               outputs={'depth': None, 'seg_visual': None})],
                      backdrop=Alternatives(Alternative(0, MeshBackdrop(str(room), Pose((0, 0, 2))), 'room')))
    world = make_world(scene, physics='mujoco', render='blender',
                       render_host=blender_host,
                       render_options={'blender': {'graphics': 'cycles', 'device': 'cpu'}})
    try:
        initialize(world)
        frames = world.render_pipeline.render(['cam'])['cam']
        labels = world.render_pipeline.segmentation_labels('cam', 'visual')
        assert labels[frames['seg_visual'][0, 12, 16]] == '_backdrop/wall/panel'
        assert frames['depth'][0, 12, 16] == pytest.approx(1.975, abs=.03)
        assert '_backdrop' not in world.state()
    finally:
        world.close()


@pytest.mark.parametrize('variant', ['cycles', 'eevee'])
def test_deformable_vertices_and_visual_ids_over_rpc(variant, blender_host):
    from unienv_sim import CameraSpec, ClothGrid, DeformableSpec, Intrinsics, Pose, SceneSpec

    pytest.importorskip('mujoco')
    sheet = DeformableSpec('sheet', 'cloth', ClothGrid((.5, .5), (4, 4)), pose=Pose((0, 0, 1)))
    camera = CameraSpec('camera', (64, 60), Intrinsics(60, 60, 32, 30),
                        outputs=dict.fromkeys(('depth', 'seg_visual'), f'blender.{variant}'))
    world = make_world(SceneSpec(.01, deformables=[sheet], cameras=[camera]), physics='mujoco', render='blender',
                       num_envs=2, render_host=blender_host)
    try:
        initialize(world)
        mask = np.array([False, True])
        positions = world.state(mask)['sheet']['vertex_pos'].copy()
        positions[..., 0] += .40
        world.write_state({'sheet': {'vertex_pos': positions}}, mask=mask)
        pipe = world.render_pipeline
        frames = pipe.render(['camera'])['camera']
        seg = frames['seg_visual']
        labels = pipe.segmentation_labels('camera', 'visual')
        assert labels[seg[0, 30, 32]] == labels[seg[1, 30, 55]] == 'sheet/surface/surface'
        assert seg[1, 30, 32] == 0
        assert frames['depth'][1, 30, 55] == pytest.approx(1., abs=.025)
    finally:
        world.close()


@pytest.mark.parametrize('target', ['glb', 'usda'])
def test_independently_authored_rigid_file_maps_to_canonical_link_over_rpc(tmp_path, target, blender_host):
    from unienv_sim import CameraSpec, Intrinsics, NativeElement, ObjectSpec, Pose, SceneSpec

    canonical = asset('box.urdf')
    path = tmp_path / ('authored.' + target)
    if target == 'glb':
        trimesh = pytest.importorskip('trimesh')
        native = trimesh.Scene()
        native.add_geometry(trimesh.creation.box(extents=(.08, .18, .14)), node_name='artist-mesh')
        path.write_bytes(trimesh.exchange.gltf.export_glb(native, tree_postprocessor=lambda doc: doc['scenes'][0].update(name='box')))
    else:
        pytest.importorskip('pxr.Usd')
        path.write_text('''#usda 1.0
(
    defaultPrim = "box"
    upAxis = "Z"
    metersPerUnit = 1
)
def Xform "box" (prepend apiSchemas = ["PhysicsRigidBodyAPI"]) {
    def Mesh "artist_mesh" {
        point3f[] points = [(-0.18, -0.18, 0), (-0.18, 0.18, 0), (0.18, 0.18, 0), (0.18, -0.18, 0)]
        int[] faceVertexCounts = [4]
        int[] faceVertexIndices = [0, 1, 2, 3]
        uniform token subdivisionScheme = "none"
    }
}
''')
    source = Asset.load({'*': canonical.sources['*'], 'blender:render': path})
    assert source.consistency['blender:render'].ok
    cam = CameraSpec('c', (40, 40), Intrinsics(35., 35., 20., 20.),
                     outputs={'seg_link': 'blender.eevee'})
    scene = SceneSpec(.02, objects=[ObjectSpec('prop', source, fixed=True, pose=Pose((0., 0., 1.)))],
                      cameras=[cam], native_elements=[NativeElement('exposure', 'blender.eevee', 'compositor',
                                                                  {'output': 'rgb', 'exposure_ev': 1.})])
    world = make_world(scene, physics='reference', render='blender', render_host=blender_host)
    try:
        initialize(world)
        assert world.build_report()['native_elements']['exposure']['status'] == 'built'
        with pytest.raises(NotImplementedError, match='renderer host'):
            world.native_element('exposure')
        out = world.render_pipeline.render(['c'])['c']['seg_link'][0]
        assert world.render_pipeline.segmentation_labels('c', 'link')[out[20, 20]] == 'prop/box'
    finally:
        world.close()


def test_docker_blender_gpu_smoke(blender_docker_host):
    scene = projection_scene('blender.eevee', ('rgb', 'depth'))
    world = make_world(scene, physics='reference', render='blender', render_host=blender_docker_host)
    try:
        initialize(world)
        pipe = world.render_pipeline
        assert pipe.render(['camera'])['camera']['rgb'].shape == (1, 80, 112, 3)
        meta = pipe.output_metadata('camera', 'rgb')
        assert meta['render_device'] == 'gpu:vulkan'
        assert 'nvidia' in meta['render_vendor'].lower()
    finally:
        world.close()


def test_park_slot_draws_only_each_rows_active_choice(blender_host):
    from unienv_sim import CameraSpec, Intrinsics, ObjectSlot, ObjectSpec, Pose, SceneSpec

    box = asset('box.urdf')
    slot = ObjectSlot('props', [ObjectSpec('left', box, fixed=True, pose=Pose((-.2, 0, 2))),
                                ObjectSpec('right', box, fixed=True, pose=Pose((.2, 0, 2)))], mode='park')
    cam = CameraSpec('c', (48, 36), Intrinsics(50., 50., 24., 18.), outputs={'seg_visual': 'blender.eevee'})
    world = make_world(SceneSpec(.02, cameras=[cam], slots=[slot]), physics='reference', render='blender',
                       num_envs=8, render_host=blender_host)
    try:
        initialize(world, seed=8)
        choices = world.state()['props']['choice']
        assert set(choices.tolist()) == {0, 1}
        # Render just one row for each choice to exercise masked packed sync.
        rows = [int(np.flatnonzero(choices == i)[0]) for i in (0, 1)]
        mask = np.isin(np.arange(world.batch_size), rows)
        pipe = world.render_pipeline
        labels = pipe.segmentation_labels('c', 'visual')
        seg = pipe.render(['c'], mask=mask)['c']['seg_visual']
        for choice, row in enumerate(rows):
            ours = int(np.flatnonzero(np.flatnonzero(mask) == row)[0])
            active_x, inactive_x = (19, 29) if choice == 0 else (29, 19)
            assert labels[seg[ours, 18, active_x]].startswith(f"props.{slot.choices[choice].name}/")
            assert seg[ours, 18, inactive_x] == 0
    finally:
        world.close()


def test_recorded_camera_and_labels_rerender_without_physics(tmp_path, blender_host):
    pytest.importorskip('h5py')
    from unienv_sim import Pose, make_env
    from unienv_sim.nodes import RecordingNode
    from unienv_sim.recording import Episode, EpisodeRenderer

    scene = projection_scene('reference-camera', ('rgb', 'depth', 'seg_link'))
    scene = replace(scene, cameras=[replace(scene.cameras[0], runtime_control=True)])
    world = make_world(scene, physics='reference', render='reference-camera')
    recorder = RecordingNode(world, directory=tmp_path)
    env = make_env(world, [recorder])
    try:
        env.reset()
        world.render_pipeline.set_camera_pose('camera', Pose((.08, 0, 0)))
        env.step(None)
    finally:
        env.close()
    host = blender_host
    with Episode(recorder.episodes[0]) as episode:
        with EpisodeRenderer(episode, 'blender.cycles', outputs={'camera': {'rgb': None, 'seg_link': None}},
                             render_host=host, render_options={'blender': {'device': 'cpu'}}) as player:
            initial = player.seek(None)['camera']['seg_link']
            current = player.seek(0)['camera']
            assert current['rgb'].dtype == np.uint8
            assert current['seg_link'].dtype == np.int32
            assert set(np.unique(current['seg_link'])) == {0, 1, 2}
            assert not np.array_equal(current['seg_link'], initial)
            assert player.world.render_pipeline.camera_pose('camera')[0, 0] == pytest.approx(.08)
            with pytest.raises(RuntimeError, match='no physics'):
                player.world.step()


def test_host_node_variant_builds_against_bpy_scene(tmp_path, blender_host):
    from unienv_sim import HostNode, NodeVariants, make_env
    from unienv_sim.conformance.scenes import grey_card
    from unienv_sim.conformance.helpers import lighting_camera
    from unienv_sim import DistantLight, Lighting, SceneSpec

    scene = SceneSpec(.02, objects=[grey_card(tmp_path / 'grey.urdf')],
                      cameras=[lighting_camera('blender.cycles', 'c'), lighting_camera('blender.eevee', 'e')],
                      lighting=Lighting(lights=[DistantLight('key', illuminance=300.)], dome=None))
    selection = NodeVariants(name='grade', blender=HostNode('studio_exposure', role='render',
                             config={'variant': 'cycles', 'exposure_ev': 1.}))

    def render(nodes):
        world = make_world(scene, physics='reference', render='blender',
                           render_host=blender_host,
                           render_options={'blender': {'device': {'cycles': 'cpu'}}})
        env = make_env(world, nodes)
        try:
            if nodes:
                assert world.build_report()['native_nodes']['nodes'][0]['placement'] == 'host'
            return world.render_pipeline.render(['c', 'e'])
        finally:
            env.close()

    original, graded = render([]), render([selection])
    for camera, delta in [('c', 15), ('e', 0)]:
        a = original[camera]['rgb'][0, 31:35, 31:35].mean()
        b = graded[camera]['rgb'][0, 31:35, 31:35].mean()
        if delta:
            assert b > a + delta
        else:
            assert b == pytest.approx(a, abs=2.)


def test_material_subsets_share_native_mesh_id(blender_host):
    pytest.importorskip('pxr.Usd')
    from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec

    path = Path(__file__).resolve().parents[2] / 'unienv-sim/tests/fixtures/split_visual.usda'
    source = Asset.load({'*': path, 'blender:render': path})
    cam = CameraSpec('c', (40, 40), Intrinsics(35., 35., 20., 20.),
                     pose=Pose((0., 0., 1.), (0., 1., 0., 0.)), outputs={'seg_visual': 'blender.cycles'})
    scene = SceneSpec(.02, objects=[ObjectSpec('prop', source, fixed=True)], cameras=[cam])
    world = make_world(scene, physics='reference', render='blender', render_host=blender_host,
                       render_options={'blender': {'device': {'cycles': 'cpu'}}})
    try:
        initialize(world)
        pipe = world.render_pipeline
        pixels = pipe.render(['c'])['c']['seg_visual'][0]
        labels = pipe.segmentation_labels('c', 'visual')
        amber, zinc = (next(k for k, v in labels.items() if v.endswith('__' + name)) for name in ('amber', 'zinc'))
        assert pixels[10, 10] == pixels[29, 29] == amber
        assert pipe.output_metadata('c', 'seg_visual')['merged_visual_ids'] == {amber: (amber, zinc)}
    finally:
        world.close()
