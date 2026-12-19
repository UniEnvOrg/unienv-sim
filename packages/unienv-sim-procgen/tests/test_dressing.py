"""V1 contract. Asset integration runs with the public material/HDRI cache primed."""

from contextlib import closing
from copy import deepcopy
from dataclasses import replace
from math import cos, pi, sin, sqrt
from types import SimpleNamespace

import numpy as np
import pytest
from unienv_sim import CameraSpec, Intrinsics, Pose, SceneSpec, make_env, make_world
from unienv_sim.conformance.scenes import initialize
from unienv_sim.nodes import RecordingNode
from unienv_sim.recording import Episode, EpisodeRenderer, recorded_replay_fingerprint, replay_fingerprint
from unienv_sim_assets import resolve
from unienv_sim_assets.errors import PackageNotFound
from unienv_sim_assets.layout import decode_layout, layout_digest
from unienv_sim_collection.scenes import build_room, room_visual_layer
from unienv_sim_procgen import dress_room
from unienv_sim_procgen._dressing_light import _balanced, _lux, work_point
from unienv_sim_procgen.dressing_palette import FINISHES, PAINTS

SKY = ('hf://UniEnvOrg/unienv-sim-assets/hdri/kloofendal_48d_partly_cloudy@0.1.0'
       '#sha256:2e855c770d348fb6a13d3b0071bd4569d6296ff1df9a45157c85d279e039e050')


def recipe(seed=1):
    plaster = ('hf://UniEnvOrg/unienv-sim-assets/material/white_plaster_02@0.1.0'
               '#sha256:2840bf79b6ec9cdd0aa32255193b65fe7f041104b5a0a5ad68a1f41eb2ad1196')
    contact = dict(static_friction=.55, dynamic_friction=.4, restitution=.15,
                   source='derived:material_class:painted_drywall', **{'class': 'painted_drywall'})
    slots = ('wall', 'floor', 'ceiling')
    return dict(version=2, generator=dict(name='unienv-sim-procgen/office', seed=seed, version='0.0.2',
                                          catalog_snapshot='sha256:' + 'b' * 64),
                shell=dict(size=[4., 4., 2.8], baseboard=.095, door=[1., 2.1], door_offset=.35,
                           window=[1.4, 1.1, 1.], window_offset=-.3),
                fixtures={}, objects={}, receptacles={}, materials=dict.fromkeys(slots, plaster),
                physics={'shell': dict.fromkeys(slots, contact)},
                lighting=dict(ceiling=[dict(position=[0., 0., 2.76], size=[.9, .75], power=8000., temperature_k=4200)],
                              sun=dict(pose=dict(position=[2., 1., 3.], quat=[1., 0., 0., 0.]),
                                       temperature_k=5500., illuminance=200.),
                              dome=SKY, dome_intensity=60., exposure_ev100=7.25))


@pytest.fixture
def layout():
    refs = (ref for kind, options in FINISHES.items() if kind != 'tile' for ref in options)
    for ref in (SKY, recipe()['materials']['wall'], *refs):
        try:
            resolve(ref, offline=True)
        except PackageNotFound:
            pytest.skip(f'Prime public media cache: {ref}')
    return recipe()


def test_palette_and_photometry():
    from unienv_sim import PointLight, RectLight

    assert len({p.name for p in PAINTS}) == 24
    assert all(45 <= p.lrv <= 85 for p in PAINTS)
    assert _balanced(4600) == pytest.approx(6006.75, abs=.1)
    assert _balanced(6504) == pytest.approx(6504.)
    point = work_point(decode_layout(recipe(), pinned=True))
    assert point == (0., 0., .75)
    assert _lux(PointLight('sconce', Pose((0., 0., 1.75)), power=400.), point) == pytest.approx(100/pi)
    panel = RectLight('panel', Pose((0., 0., 2.75)), power=400., size=(.001, .001))
    assert _lux(panel, point) == pytest.approx(100/pi)
    with pytest.raises(ValueError, match='version'):
        dress_room(recipe(), version='unknown')


def test_sun_projection_and_highlight_cap(layout):
    from unienv_sim_procgen._dressing_light import calibrated_lighting

    # East-facing, 45° elevation. The projected rectangle spans the window
    # even though all four corners miss. A west-facing window gets no sun.
    layout['lighting']['sun'].update(illuminance=5000., pose=dict(
        position=[0., 0., 3.], quat=[cos(pi/8), 0., sin(pi/8), 0.]))
    recipe = decode_layout(layout, pinned=True)
    top = SimpleNamespace(free=((1., -1.2), (1.3, -1.2), (1.3, .6), (1., .6)), z=.75)
    room = SimpleNamespace(shell=recipe.shell, workstations=(SimpleNamespace(top=top),), lighting=recipe.lighting)
    rig, data = calibrated_lighting(room, 'office')
    assert data['sun_lux'] == pytest.approx(5000 / sqrt(2))
    assert data['highlight_capped'] and rig.exposure_ev100 == data['grey_ev100'] + 1.
    room.shell = replace(recipe.shell, window_wall='west')
    rig, data = calibrated_lighting(room, 'office')
    assert data['sun_lux'] == 0 and rig.exposure_ev100 == data['grey_ev100']


@pytest.mark.parametrize(('seed', 'finish', 'digest'), [
    (1, 'paint', 'b956d7837f27f28826a5eb50a7a43e1953f0864799e09c567ce20dac5ca7eef6'),
    (9, 'wallpaper', 'ba224d4b950722e742e5c7008b464dacbf370fc265dfd23c57fca38a2a850fd1'),
    (19, 'wainscot', '31deda85a7e349cedd1719fbf3eda6acd778148acadef0d6a69137a55646fc8a'),
    (25, 'wainscot', '9a594f53dc8e595d40809752943c115a35bd9c1b54301f1a7021aab2ac6327a2'),
])
def test_determinism_and_apertures(layout, seed, finish, digest):
    layout['generator']['seed'] = seed
    a = dress_room(layout)
    b = dress_room(decode_layout(layout, pinned=True))
    assert a.asset.ir.content_hash() == b.asset.ir.content_hash()
    assert a.manifest == b.manifest
    assert a.manifest['asset_digest'] == digest
    assert finish in a.manifest['walls'].values()
    assert dress_room(recipe(2)).manifest['digest'] != a.manifest['digest']
    link, = a.asset.ir.links
    assert link.inertial is None and not link.collisions and not a.asset.ir.joints
    materials = {v.name: v.material for v in link.visuals}
    assert all(m.base_color_texture and m.normal_texture and m.metallic_roughness_texture
               for m in materials.values())
    trim_ref = a.manifest['materials']['trim']
    assert trim_ref not in FINISHES['wainscot']
    assert trim_ref in FINISHES['wood_trim' if a.manifest['trim'] == 'wood' else 'paint']
    if finish == 'wainscot':
        assert materials['wall_panel'].base_color_texture != materials['trim'].base_color_texture
        assert materials['wall_panel'].base_color == materials['trim'].base_color
        assert a.manifest['materials']['wainscot'] == FINISHES['wainscot'][int(seed == 19)]
    for visual in link.visuals:
        if not visual.name.startswith('wall_'):
            continue
        mesh = visual.geometry
        uv = np.asarray(mesh.texcoords)
        assert uv.min() >= 0 and uv.max() <= 1
        triangles = np.asarray(mesh.vertices)[np.asarray(mesh.faces)]
        normals = np.asarray(mesh.normals)[:, 0]
        edge = triangles[:, 1:] - triangles[:, :1]
        assert (np.sum(np.cross(edge[:, 0], edge[:, 1]) * normals, axis=1) > 0).all()
        for normal, axis, lo, hi, bottom, top in [((0, 1, 0), 0, -.15, .85, 0, 2.1),
                                                  ((-1, 0, 0), 1, -1., .4, 1., 2.1)]:
            faces = triangles[(normals == normal).all(axis=1)]
            if len(faces):
                assert np.allclose(abs(faces[:, :, 1-axis]), 1.9985)
                u, z = faces[:, :, axis], faces[:, :, 2]
                assert np.all((u.max(1) <= lo+1e-8) | (u.min(1) >= hi-1e-8) |
                              (z.max(1) <= bottom+1e-8) | (z.min(1) >= top-1e-8))


@pytest.mark.parametrize(('ref', 'grain'), tuple(zip(FINISHES['wood_trim'], (0, 1), strict=True)))
def test_wood_trim_grain_follows_jamb_and_sill(layout, ref, grain):
    from unienv_sim_procgen.dressing import _mesh

    # Oak grain runs along U, kitchen wood along V. Check triangle edges
    # on the exposed face, including triangles split at repeat seams.
    for axis, size in [(2, (.055, .021, 2.)), (0, (1.5, .063, .055))]:
        trim = _mesh('trim', ref)
        trim.block((0., 0., 0.), size)
        mesh = trim.visual().geometry
        faces = np.asarray(mesh.normals)[:, 0, 1] == -1.
        assert faces.any()
        points = np.asarray(mesh.vertices)[np.asarray(mesh.faces)[faces], axis]
        uv = np.asarray(mesh.texcoords)[faces, :, grain]
        np.testing.assert_allclose(np.abs(np.diff(points)), np.abs(np.diff(uv)) * trim.tile, atol=1e-8)


def _camera():
    return CameraSpec('cam', (80, 60), Intrinsics(55, 55, 39.5, 29.5),
                      pose=Pose((0., 0., 1.), (sqrt(.5), -sqrt(.5), 0., 0.)),
                      runtime_control=True, outputs={'rgb': 'mujoco.gl', 'seg_link': 'mujoco.gl'})


@pytest.mark.parametrize('render', [False, 'mujoco'])
def test_dressing_no_physics_change(layout, render):
    pytest.importorskip('mujoco')

    def tables(version):
        spec = SceneSpec(.01, cameras=[_camera()] if render else [])
        with closing(make_world(spec, physics='mujoco', render=render, device='cpu')) as world:
            build_room(world, layout, dressing=version)
            initialize(world)
            assert '_backdrop' not in world.physics_assets
            hashes = {k: replay_fingerprint(h.canonical_ir) for k, h in world.physics_assets.items()}
            model = world.native[0]
            rows = {}
            for prefix, count in (('body_', model.nbody), ('geom_', model.ngeom)):
                names = [getattr(model, prefix[:-1])(i).name for i in range(count)]
                keep = np.array([not name.startswith('__backdrop:') for name in names])
                if version and render:
                    assert not keep.all()
                    for mask in ('contype', 'conaffinity'):
                        assert not getattr(model, prefix + mask)[~keep].any()
                for key in dir(model):
                    if key.startswith(prefix) and isinstance(value := getattr(model, key), np.ndarray):
                        rows[key] = value[keep].tobytes()
            return hashes, rows

    base, plain = tables(None)
    dressed, extra = tables('v1')
    assert base == dressed
    assert base['shell'] == dress_room(layout).shell_fingerprint
    assert plain.keys() == extra.keys()
    assert [k for k, v in plain.items() if extra[k] != v] == []


@pytest.mark.parametrize('live', [None, 'v1'])
def test_replay_layer(layout, tmp_path, live):
    pytest.importorskip('mujoco')
    pytest.importorskip('h5py')
    from unienv_sim import Asset, AssetIR, ObjectSpec
    from unienv_sim.assets import Box, CollisionGeom, Link, VisualGeom

    box = Box((.1,) * 3)
    # Exercise a room + v1 layer with segment IDs that span two bytes.
    extras = tuple(VisualGeom(f'out_{i}', box, Pose((4., 0., 0.))) for i in range(256)) if not live else ()
    link = Link('base', visuals=(VisualGeom('box', box), *extras), collisions=(CollisionGeom('box', box),))
    obj = ObjectSpec('cube', Asset(AssetIR('cube', 'base', (link,))), pose=Pose((0., 0., .8)))
    world = make_world(SceneSpec(.01, objects=[obj], cameras=[_camera()]), physics='mujoco', device='cpu')
    offset = Pose((.2, .1, .0))
    build_room(world, layout, offset=offset, dressing=live)
    node = RecordingNode(world, directory=tmp_path, level='L0')
    with make_env(world, [node]) as env:
        env.reset()
        world.render_pipeline.set_camera_pose('cam', replace(_camera().pose, position=(.15, .2, 1.1)))
        env.step(None)
    with Episode(node.episodes[0]) as episode:
        recorded = episode.scene()
        for obj in recorded.objects:
            assert recorded_replay_fingerprint(obj.asset) == episode.metadata['assets']['physics'][obj.name]['replay_hash']
        layer = room_visual_layer(layout, recorded)
        if not live:
            assert recorded.backdrop is None
            bad = replace(layer, bind=dict(layer.bind, fingerprint='0' * 64))
            with pytest.raises(ValueError, match='fingerprint'):
                EpisodeRenderer(episode, 'mujoco.gl', visual_layer=bad)
            metadata = deepcopy(episode.metadata)
            metadata['assets']['physics']['cube']['replay_hash'] = '0' * 64
            stale = SimpleNamespace(metadata=metadata, scene=episode.scene)
            with pytest.raises(ValueError, match="canonical asset 'cube'"):
                EpisodeRenderer(stale, 'mujoco.gl', visual_layer=layer, local=True)
        outputs = dict.fromkeys(['rgb', 'seg_entity', 'seg_link', 'seg_class', 'seg_visual'])
        options = dict(outputs={'cam': outputs}, local=True)
        with EpisodeRenderer(episode, 'mujoco.gl', visual_layer=None if live else layer, **options) as renderer:
            assert renderer.world.scene.backdrop.options[0].value.pose == offset
            assert renderer.world.scene.lighting.exposure_ev100 == layer.lighting.exposure_ev100
            assert renderer.world.scene.lighting.lights[0].pose.position == (.2, .1, 2.76)
            pipe = renderer.world.render_pipeline
            assert pipe.output_metadata('cam', 'rgb')['visual_layer']['digest'] == layer.manifest['digest']
            frame = renderer.seek(0)['cam']
            np.testing.assert_allclose(pipe.camera_pose('cam')[0, :3], (.15, .2, 1.1))
            for level, suffix in [('link', '/base'), ('entity', ''), ('class', ''), ('visual', '/base/wall_paint')]:
                labels = pipe.segmentation_labels('cam', level)
                assert labels[frame['seg_' + level][0, 30, 40]] == 'room_dressing' + suffix
            assert frame['rgb'].std() > 1


def _work_table_layout():
    import json
    from random import Random
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_procgen.workstation import reserve

    data = recipe()
    station = reserve(marvin_ccs_696_workstation(), data['shell'], [], [], Random(1))
    data.update(version=3, workstations=[dict(station.row, blocked_articulations={})])
    return json.loads(json.dumps(data))


def test_layout_digest_defaults():
    data = _work_table_layout()
    row, = data['workstations']
    expected = 'sha256:d4686bc59556cf3045e8cb5d63f48d7a53ff0b614f51e626ed297916947def20'
    assert layout_digest(decode_layout(data)) == expected
    row['flush_neighbors'] = []
    assert layout_digest(decode_layout(data)) == expected

    # A real reservation, unlike the default, is part of the visual seed.
    for name in ('counter', 'neighbor'):
        data['fixtures'][name] = dict(ref=f'hf://UniEnvOrg/unienv-sim-assets/fixtures/{name}@0.1.0')
        contact = dict(friction=dict(value=.5, source='test'), restitution=dict(value=.1, source='test'))
        data['physics'][name] = dict(mass=dict(base=dict(kg=10., source=['test'])), contacts=dict(base=contact))
    row.pop('random_table', None)
    row.update(mode='furniture', surface='counter', supports=['counter'])
    plain = layout_digest(decode_layout(data))
    row['flush_neighbors'] = ['neighbor']
    assert layout_digest(decode_layout(data)) != plain


# Full dressing manifests at d800a5d31; table finish choices at 497c0b82d.
@pytest.mark.parametrize(('seed', 'finish', 'digest'), [
    (1, 'walnut', 'sha256:57c266868d246afca193a0a44830fc15d98a402e2ba0a72963ea19456cc1ec70'),
    (2, 'oak', 'sha256:4573cb8abb48db18f1165f3c7286640b9e4dee1fb80ca472b104b0e9c2b290e1'),
    (3, 'laminate', 'sha256:84ef4e7e4e7afe920b9be3fce4d3739150ab0992b05a812a40362ad929833a61'),
])
def test_workstation_visual_seeds(layout, seed, finish, digest):
    from unienv_sim_collection.scenes.rooms import _sampled_finish

    data = _work_table_layout()
    data['generator']['seed'] = seed
    decoded = decode_layout(data, pinned=True)
    assert dress_room(decoded, version='v1').manifest['digest'] == digest
    try:
        assert _sampled_finish(decoded, decoded.workstations[0].surface.name)[0] == finish
    except PackageNotFound as exc:
        pytest.skip(str(exc))


def test_sampled_table(layout):
    from unienv_sim import SceneContributions
    from unienv_sim.physics.materials import MATERIALS
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_collection.scenes import TableRecipe, table_visual_materials
    from unienv_sim_collection.scenes.table import _TOP_CLASS, _table_spec
    from unienv_sim_collection.scenes.rooms import _sampled_finish

    data = _work_table_layout()
    decoded = decode_layout(data, pinned=True)
    station, = decoded.workstations
    t = station.surface
    legacy = TableRecipe(t.size, t.top, t.leg)

    def build(**kwargs):
        world = SimpleNamespace(scene=SceneContributions(SceneSpec(.01)))
        handle = build_room(world, data, **kwargs)
        # The station spec hash keys park records, not the runtime table IR.
        assert handle.workstations == decoded.workstations
        assert handle.workstations[0].spec_sha256 == marvin_ccs_696_workstation()._digest()
        scene = world.scene.snapshot()
        return scene, next(o.asset.ir for o in scene.objects if o.name == t.name)

    plain, old = build()
    # Replay identity of the untinted fallback at d7d4fec1e.
    obj = next(o for o in plain.objects if o.name == t.name)
    assert recorded_replay_fingerprint(obj.asset) == '2bcd2de57673094be56b9c0dfa170c24fdb43b529f1504e9c9b6644eaaeca7d6'
    expected = _table_spec(t.name, legacy, t.pose).asset.ir
    assert old.to_dict() == expected.to_dict() == build(table_finish=None)[1].to_dict()
    assert build(table_finish='sampled', table_recipes={t.name: legacy})[1].to_dict() == old.to_dict()
    with pytest.raises(ValueError, match='table_finish'):
        build(table_finish='random')
    try:
        scene, asset = build(table_finish='sampled')
    except PackageNotFound as exc:
        pytest.skip(str(exc))
    finish, materials = _sampled_finish(decoded, t.name)
    assert finish == 'walnut'
    assert table_visual_materials(data, plain) == {t.name: materials}
    assert not table_visual_materials(data, scene)
    assert build(table_finish='sampled')[1].to_dict() == asset.to_dict()
    before, = old.links
    after, = asset.links
    for a, b in zip(before.visuals, after.visuals, strict=True):
        assert replace(a, material=materials.get(a.name, materials['*'])) == b
    for a, b in zip(before.collisions, after.collisions, strict=True):
        assert replace(a, contact=b.contact) == b
    contact = after.collisions[0].contact
    assert contact.friction == MATERIALS[_TOP_CLASS[finish]].dynamic_friction
    assert contact.backends['mujoco']['solref'] == (.004, 1.)
    assert build(table_finish='sampled', tuned_contact=False)[1].links[0].collisions == (
        build(tuned_contact=False)[1].links[0].collisions)


def _compare_table_render(path, renderer):
    from unienv_sim import Asset
    from unienv_sim.conformance.scenes import host
    from unienv_sim_collection.scenes import table_visual_materials

    data = _work_table_layout()
    with Episode(path) as episode:
        recorded = episode.scene()
        layer = room_visual_layer(data, recorded)
        materials = table_visual_materials(data, recorded)
        assert materials
        styled = replace(layer, visual_materials=materials)
        name, = materials
        outputs = dict.fromkeys(['rgb', 'depth', 'seg_entity', 'seg_link', 'seg_visual', 'seg_class'])
        options = dict(outputs={'cam': outputs}, local=True)
        # A material overlay must not hide a real change to the table's friction.
        obj = next(o for o in recorded.objects if o.name == name)
        link, = obj.asset.ir.links
        top, *legs = link.collisions
        changed = replace(top, contact=replace(top.contact, friction=1.7))
        ir = replace(obj.asset.ir, links=(replace(link, collisions=(changed, *legs)),))
        stale = replace(recorded, objects=[replace(o, asset=Asset(ir)) if o is obj else o for o in recorded.objects])
        with pytest.raises(ValueError, match=f"canonical asset '{name}'"):
            EpisodeRenderer(SimpleNamespace(metadata=episode.metadata, scene=lambda: stale), renderer,
                            visual_layer=styled, **options)
        frames = []
        for variant in (layer, styled):
            with EpisodeRenderer(episode, renderer, visual_layer=variant, **options) as replay:
                assert recorded_replay_fingerprint(replay.world.physics_assets[name]) == (
                    episode.metadata['assets']['physics'][name]['replay_hash'])
                info = replay.world.render_pipeline.output_metadata('cam', 'rgb')['visual_layer']
                assert ('visual_materials_digest' in info) == (variant is styled)
                frames.append({k: host(v).copy() for k, v in replay.seek(0)['cam'].items()})
        assert not np.array_equal(frames[0]['rgb'], frames[1]['rgb'])
        for key in outputs.keys() - {'rgb'}:
            np.testing.assert_array_equal(frames[0][key], frames[1][key])


def test_table_material_replay(layout, tmp_path):
    import os
    import subprocess
    from unienv_sim_collection.scenes import table_visual_materials

    pytest.importorskip('mujoco')
    pytest.importorskip('h5py')
    data = _work_table_layout()
    t = decode_layout(data, pinned=True).workstations[0].surface
    x, y, _ = t.pose.position
    cam = replace(_camera(), pose=Pose((x, y, t.size[2] + 1.), (0., 1., 0., 0.)), outputs={})
    world = make_world(SceneSpec(.01, cameras=[cam]), physics='mujoco', device='cpu')
    build_room(world, data)
    node = RecordingNode(world, directory=tmp_path, level='L0')
    with make_env(world, [node]) as env:
        env.reset()
        env.step(None)
    with Episode(node.episodes[0]) as episode:
        try:
            assert table_visual_materials(data, episode.scene())
        except PackageNotFound as exc:
            pytest.skip(str(exc))
        path = episode.path
    _compare_table_render(path, 'mujoco.gl')
    if newton := os.getenv('UNIENV_TEST_OVRTX_PYTHON'):
        env = dict(os.environ, UNIENV_ISAAC_BACKEND='isaaclab-newton', PYTORCH_JIT='0')
        subprocess.run([newton, __file__, str(path)], env=env, check=True, timeout=300)


if __name__ == '__main__':
    import sys
    _compare_table_render(sys.argv[1], 'isaaclab-newton.ovrtx')
