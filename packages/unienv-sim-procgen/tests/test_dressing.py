"""Room dressing contract. Asset integration runs with the public material/HDRI cache primed."""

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
    assert calibrated_lighting(room, 'office', luminance=.79)[1] == data

    # In V3 only, allow for OVRTX's sunlit peak. The slab luminance
    # comes from the layout candidate, with the original 80% floor.
    room.shell = recipe.shell
    room.lighting['sun']['illuminance'] = 80.
    _, old = calibrated_lighting(room, 'office')
    _, v3 = calibrated_lighting(room, 'office', luminance=.79)
    assert 'sun_peak_gain' not in old
    assert v3['highlight_albedo'] == .8 and v3['finish_luminance'] == .79
    assert v3['sun_peak_gain'] > 1. and v3['grey_ev100'] == old['grey_ev100']
    assert old['exposure_ev100'] < v3['exposure_ev100'] < old['grey_ev100'] + 1.
    _, bright = calibrated_lighting(room, 'office', luminance=.95)
    assert bright['highlight_albedo'] == .95 and bright['exposure_ev100'] > v3['exposure_ev100']


@pytest.mark.parametrize(('seed', 'finish', 'digest'), [
    (1, 'paint', 'b956d7837f27f28826a5eb50a7a43e1953f0864799e09c567ce20dac5ca7eef6'),
    (9, 'wallpaper', 'ba224d4b950722e742e5c7008b464dacbf370fc265dfd23c57fca38a2a850fd1'),
    (19, 'wainscot', '31deda85a7e349cedd1719fbf3eda6acd778148acadef0d6a69137a55646fc8a'),
    (25, 'wainscot', '9a594f53dc8e595d40809752943c115a35bd9c1b54301f1a7021aab2ac6327a2'),
])
def test_determinism_and_apertures(layout, seed, finish, digest):
    layout['generator']['seed'] = seed
    a = dress_room(layout, version='v1')
    b = dress_room(decode_layout(layout, pinned=True), version='v1')
    assert a.asset.ir.content_hash() == b.asset.ir.content_hash()
    assert a.manifest == b.manifest
    assert a.manifest['asset_digest'] == digest
    assert finish in a.manifest['walls'].values()
    assert dress_room(recipe(2), version='v1').manifest['digest'] != a.manifest['digest']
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


@pytest.fixture(scope='module')
def kit():
    from unienv_sim_procgen._dressing_fixtures import FIXTURES

    for entry in FIXTURES:
        try:
            resolve(entry.ref, offline=True)
        except PackageNotFound:
            pytest.skip(f'Prime public fixture cache: {entry.ref}')


def test_v4_trim_profile():
    from unienv_sim_collection.scenes.shell import oriented_shell_boxes
    from unienv_sim_procgen.dressing import _cover_trim

    shell = decode_layout(recipe(), pinned=True).shell
    spans = []
    for role, size, pos, axis in oriented_shell_boxes(shell):
        if role != 'baseboard':
            continue
        center, extent = _cover_trim(shell, size, pos, axis, .0955)
        normal = 1 - axis
        assert center[axis] == pos[axis] and extent[axis] == pytest.approx(size[axis] + .001)
        back = abs(pos[normal]) + size[normal] / 2
        assert abs(center[normal]) + extent[normal] / 2 == pytest.approx(back - .0001)
        assert abs(center[normal]) - extent[normal] / 2 == pytest.approx(back - size[normal] - .0005)
        spans.append(tuple(round(center[2] + s * extent[2] / 2, 6) for s in (-1, 1)))
    assert set(spans) == {(.0001, .0955), (.0955, 2.0995), (.9445, 1.0005), (1.0005, 2.0995), (2.0995, 2.1555)}


def test_v4_trim_clearance(layout, kit):
    from unienv_sim_collection.scenes.shell import oriented_shell_boxes

    current = dress_room(layout)
    assert current.manifest['version'] == 'v4'
    prev = dress_room(layout, version='v3')
    assert current.shell_fingerprint == prev.shell_fingerprint
    for key in ('materials', 'walls', 'lighting', 'desk_finishes'):
        assert current.manifest[key] == prev.manifest[key]
    shell = decode_layout(layout, pinned=True).shell

    def overlaps(asset):
        link, = asset.ir.links
        assert not link.collisions
        mesh = next(v.geometry for v in link.visuals if v.name == 'trim')
        triangles = np.asarray(mesh.vertices)[np.asarray(mesh.faces)]
        # A triangle coplanar with a box face must be flat on its axis
        # and overlap the open intervals on the other two axes.
        low, high = triangles.min(1), triangles.max(1)
        for role, size, pos, _ in oriented_shell_boxes(shell):
            if role != 'baseboard':
                continue
            lo, hi = np.asarray(pos) - np.asarray(size) / 2, np.asarray(pos) + np.asarray(size) / 2
            for axis in range(3):
                other = [i for i in range(3) if i != axis]
                inside = ((high > lo + 1e-8) & (low < hi - 1e-8))[:, other].all(1)
                for plane in (lo[axis], hi[axis]):
                    flat = (abs(triangles[:, :, axis] - plane) < 1e-8).all(1)
                    if (inside & flat).any():
                        yield axis, plane

    assert list(overlaps(prev.asset))  # positive control
    assert not list(overlaps(current.asset))


@pytest.fixture(params=['v1', 'v2', 'v4'])
def dressing(request):
    if request.param != 'v1':
        request.getfixturevalue('kit')
    return request.param


@pytest.mark.parametrize('render', [False, 'mujoco'])
def test_dressing_no_physics_change(layout, render, dressing):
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
    dressed, extra = tables(dressing)
    assert base == dressed
    assert base['shell'] == dress_room(layout, version=dressing).shell_fingerprint
    assert plain.keys() == extra.keys()
    assert [k for k, v in plain.items() if extra[k] != v] == []


@pytest.mark.parametrize('live', [False, True])
def test_replay_layer(layout, tmp_path, live, dressing):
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
    build_room(world, layout, offset=offset, dressing=dressing if live else None)
    node = RecordingNode(world, directory=tmp_path, level='L0')
    with make_env(world, [node]) as env:
        env.reset()
        world.render_pipeline.set_camera_pose('cam', replace(_camera().pose, position=(.15, .2, 1.1)))
        env.step(None)
    with Episode(node.episodes[0]) as episode:
        recorded = episode.scene()
        for obj in recorded.objects:
            assert recorded_replay_fingerprint(obj.asset) == episode.metadata['assets']['physics'][obj.name]['replay_hash']
        layer = room_visual_layer(layout, recorded, version=dressing)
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


def test_v2_room_and_keep_out(layout, kit):
    a = dress_room(layout, version='v2')
    b = dress_room(decode_layout(layout, pinned=True), version='v2', keep_out=[])
    assert a.manifest == b.manifest
    assert a.asset.ir.content_hash() == b.asset.ir.content_hash()
    assert a.manifest['asset_digest'] == '9b74761abf53c4115219dcf9c115f56e4796e5e1caf04e662ea45515e37b686d'
    assert a.manifest['baseboard_height'] == pytest.approx(layout['shell']['baseboard'] + .0004)
    link, = a.asset.ir.links
    assert not link.inertial and not link.collisions and not a.asset.ir.joints
    visuals = {v.name: v for v in link.visuals}
    assert len(visuals) == len(link.visuals)
    assert {'window', 'outlet', 'switch', 'art', 'shelf'} <= set(a.manifest['visual_classes'].values())
    assert visuals['window_glass'].material.transmission == .97
    assert visuals['window_frame'].material.base_color == visuals['trim'].material.base_color
    assert visuals['window_frame'].material.base_color_texture == visuals['trim'].material.base_color_texture
    fixtures = a.manifest['fixtures']
    for kind, z in (('outlet', .3), ('switch', 1.2), ('art', 1.64)):
        entry = next(i for i in fixtures if i['kind'] == kind)
        assert entry['pose']['position'][2] == z
        assert '#sha256:' in entry['ref']
    shelf, = [np.asarray(i['clearance']) for i in fixtures if i['kind'] == 'shelf']
    items = [np.asarray(i['clearance']) for i in fixtures if i['kind'] == 'shelf_decor']
    assert len(items) == 3
    for item in items:
        assert (item[0] >= shelf[0]).all() and (item[1] <= shelf[1]).all()
    blocked = dress_room(layout, version='v2', keep_out=[((-2., -2., 0.), (2., 2., 2.8))])
    assert not blocked.manifest['fixtures']
    assert {r['kind'] for r in blocked.manifest['drops']} == {'shelf', 'sill'}
    assert not any(v.name.startswith('shelf') for v in blocked.asset.ir.links[0].visuals)
    assert a.shell_fingerprint == blocked.shell_fingerprint == dress_room(layout).shell_fingerprint
    assert a.manifest['digest'] != blocked.manifest['digest']


@pytest.mark.parametrize('bad', [[(1, 2)], [(0, 0, 0), (0, 1, 1)], [(0, 0, 0), (1, 1, np.nan)]])
def test_bad_keep_out(bad):
    with pytest.raises(ValueError, match='keep_out'):
        dress_room(recipe(), version='v2', keep_out=[bad])


def test_station_reservations():
    from unienv_sim_assets.layout import ReservedBox, WorkstationTable
    from unienv_sim_procgen._dressing_v2 import reservations

    ws = SimpleNamespace(footprint=((1., 1.), (1.1, 1.1)), base=SimpleNamespace(z=.8),
                         top=SimpleNamespace(free=((0., 1.), (.4, 1.4)), z=.9),
                         approach=ReservedBox(Pose((0., 0., .2)), (.5, .5, .4)),
                         swept=(ReservedBox(Pose((0., -.8, 1.)), (1., .4, .5)),), mode='table',
                         surface=WorkstationTable('table', Pose((-1., 0., 0.), (sqrt(.5), 0., 0., sqrt(.5))),
                                                  (1.2, .5, .9), .03, .05))
    blocks = reservations(SimpleNamespace(workstations=(ws,), shell=SimpleNamespace(size=(4., 4., 2.8))), None)
    for center in ((1., 1., .2), (.1, 1.1, 2.6), (.1, 0., .2), (.4, -.8, 1.), (-1., .5, .8)):
        assert blocks.intersects(center, (.02,)*3)
    for center in ((1., 1., 1.), (.1, 1.1, .8), (-1.5, 0., .8)):
        assert not blocks.intersects(center, (.02,)*3)


def test_kitchen_slots_and_swing_clearance(layout, kit):
    from random import Random

    from unienv_sim_assets.layout import Placement
    from unienv_sim_procgen._dressing_fixtures import by_kind
    from unienv_sim_procgen._dressing_v2 import _Plan, _runs, reservations

    root = 'hf://UniEnvOrg/unienv-sim-assets/fixtures/molmospaces/cabinet_'
    base = root + 'base_60@0.1.1#sha256:6cfaf7bdeff4d7b0d3c9f44f4af95ac228ea9bfd779546b21f9273e3c167c82b'
    corner = root + 'corner_120@0.1.1#sha256:264cfd88b5eade5f8c8f5671c7a58d208c36c5fae8d463e49ac0ab22d1ee6137'
    sink = root + 'sink_80@0.1.1#sha256:290453e318266bf6189d35ed400a29231f931f7ef92e2acff60738da3036c031'
    upper = by_kind('wall_cabinet')[0].ref
    for ref in (base, corner, sink, *FINISHES['tile']):
        try:
            resolve(ref, offline=True)
        except PackageNotFound:
            pytest.skip(f'Prime kitchen modules: {ref}')
    # Small L with one occupied slot, two vacant slots and a rear sink deck.
    parts = (Placement('corner', corner, Pose((-1.376, 1.376, 0.)), 0., {}),
             Placement('one', base, Pose((-.474, 1.635, 0.)), -pi/2, {}),
             Placement('occupied', upper, Pose((-.474, 1.7955, 1.45)), -pi/2, {}),
             Placement('two', base, Pose((.128, 1.635, 0.)), -pi/2, {}),
             Placement('sink', sink, Pose((.830, 1.635, 0.)), -pi/2, {}))
    room = replace(decode_layout(layout, pinned=True), fixtures=parts)

    def kitchen(keep_out=(), *, station=False, toaster_gap=None):
        blocks = reservations(room, keep_out)
        if station:
            blocks.station, blocks.caller = blocks.caller, []
        plan = _Plan(room, {'materials': {}}, Random(1), blocks)
        if toaster_gap is not None:
            box = np.array([[0., 1.6, .902], [.28, 2.-toaster_gap, 1.13]])
            plan.pieces.append(SimpleNamespace(name='toast', box=box, tags=['toaster']))
            plan.busy.append(box)
        plan.kitchen(list(_runs(room.shell, plan.pieces)))
        return plan

    plan = kitchen()
    assert not plan.choices['drops']
    assert plan.choices['materials']['backsplash'] in FINISHES['tile']
    assert {'backsplash', 'backsplash_edge'} <= {v.name for v in plan.visuals}
    patches = plan.choices['backsplash']
    assert {r['wall'] for r in patches if r['slot'] == 'corner'} == {'north', 'west'}
    assert all(r['rect'][2:] == pytest.approx((.901, 1.45)) for r in patches)
    assert all(r['rect'][0] == -2. or r['rect'][1] == 2. for r in patches if r['slot'] == 'corner')
    fixtures = plan.choices['fixtures']
    assert [f['pose']['position'][0] for f in fixtures if f['kind'] == 'cabinet'] == pytest.approx([.128, .830])
    assert next(f for f in fixtures if f['kind'] == 'faucet')['pose']['position'][2] == pytest.approx(.901)
    assert next(f for f in fixtures if f['kind'] == 'outlet')['pose']['position'][2] == 1.1
    # A portable toaster displaces the socket, not the tile, except if
    # pressed right against the wall. The profile itself clears by 0.5 mm.
    portable = kitchen(toaster_gap=.02)
    assert portable.choices['backsplash'] == patches
    for r in portable.choices['fixtures']:
        if r['kind'] == 'outlet' and r['wall'] == 'north':
            assert not 0. <= r['pose']['position'][0] <= .28
    for v in plan.visuals:
        if v.name.startswith('backsplash'):
            xy = np.asarray(v.geometry.vertices)[:, :2]
            assert (np.abs(xy).max(axis=1) >= 1.9995-1e-8).all()
    tight = kitchen(toaster_gap=.0001)
    assert tight.choices['drops'][0]['reason'] == 'appliance_contact'
    assert tight.choices['backsplash'] != patches
    # 50 cm from wall, beyond the *closed* .361 m cabinet but in its sweep.
    swing = ((.10, 1.49, 1.6), (.15, 1.51, 1.7))
    for station, reason in ((False, 'keep_out'), (True, 'workstation')):
        guarded = kitchen([swing], station=station)
        assert guarded.choices['drops'] == [dict(kind='cabinet', wall='north', slot='two', reason=reason)]
        assert guarded.choices['backsplash'] == patches


def test_cut_tile_projection():
    from unienv_sim_procgen._dressing_v2 import _cut, _exposed, exposed_wall

    finish = {'backsplash': [dict(wall='north', rect=(-1., 1., .9, 1.45))]}
    assert exposed_wall((-1., 1., 0., 2.), 'north', finish) == [(-1., 1., 0., .9), (-1., 1., 1.45, 2.)]
    # A sill or appliance splits a run. Finish only the external seam.
    assert list(_cut((-1., 1., .9, 1.45), ((-.5, 1.), (.5, 2.)))) == [
        (-1., -.5, .9, 1.45), (.5, 1., .9, 1.45), (-.5, .5, .9, 1.)]
    assert list(_exposed(.9, 1.45, [(.9, 1.)])) == [(1., 1.45)]
    assert list(_exposed(.9, 1.45, [(.9, 1.45)])) == []


@pytest.mark.parametrize('version', ['v2', 'v3', 'v4'])
def test_default_table_only(layout, kit, version):
    from unienv_sim import SceneContributions
    from unienv_sim_collection.scenes import table_visual_materials

    data = _work_table_layout()
    t = decode_layout(data, pinned=True).workstations[0].surface
    full = [((-3., -3., 0.), (3., 3., 3.))]

    def scene(**kwargs):
        world = SimpleNamespace(scene=SceneContributions(SceneSpec(.01)))
        build_room(world, data, **kwargs)
        return world.scene.snapshot()

    plain = scene()
    dressed = scene(dressing=version, keep_out=full)
    assert {o.name: recorded_replay_fingerprint(o.asset) for o in plain.objects} == {
        o.name: recorded_replay_fingerprint(o.asset) for o in dressed.objects}
    assert not room_visual_layer(data, plain).visual_materials
    try:
        sampled = scene(table_finish='sampled')
    except PackageNotFound as exc:
        pytest.skip(str(exc))
    layer = room_visual_layer(data, plain, version=version, keep_out=full)
    assert set(layer.visual_materials) == {t.name}
    assert layer.visual_materials == table_visual_materials(data, plain)
    assert not room_visual_layer(data, sampled, version=version, keep_out=full).visual_materials


@pytest.fixture(scope='module')
def desk_layout():
    import json
    from random import Random
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_collection.scenes._room_finishes import _DESK_TOPS
    from unienv_sim_procgen._dressing_v2 import _item
    from unienv_sim_procgen.placement import Placed
    from unienv_sim_procgen.workstation import reserve

    ref = next(iter(_DESK_TOPS))
    try:
        item = _item(ref, resolve(ref, offline=True).path)
    except PackageNotFound:
        pytest.skip(f'Prime public desk cache: {ref}')
    p = np.array([0., 0., -item.bounds[0][2]])
    bounds = item.bounds + p
    desk = Placed('desk_0', item, p, (1., 0., 0., 0.), bounds, bounds)
    data = recipe()
    station = reserve(marvin_ccs_696_workstation(), data['shell'], [], [desk], Random(2))
    data.update(version=3, workstations=[dict(station.row, blocked_articulations={})])
    data['objects'][desk.name] = desk.row()
    data['physics'][desk.name] = item.physics
    return json.loads(json.dumps(data))


def test_desk_reservation(desk_layout):
    from unienv_sim_collection.scenes._room_finishes import desk_finishes
    from unienv_sim_procgen._dressing_light import surface_luminance

    decoded = decode_layout(desk_layout, pinned=True)
    assert desk_finishes(decoded) == {'desk_0': 'laminate'}
    assert surface_luminance(decoded, desk_finishes(decoded)) == .791938
    assert surface_luminance(decode_layout(_work_table_layout()), {}) == .109462
    # A fixed desk elsewhere in the room isn't a workstation. No fuzzy
    # matching of look-alike packages or unreviewed versions either.
    assert not desk_finishes(replace(decoded, workstations=()))
    obj, = decoded.objects
    other = replace(obj, ref=obj.ref.replace('@0.2.1', '@0.2.2'))
    assert not desk_finishes(replace(decoded, objects=(other,)))


def test_desk_finish(layout, kit, desk_layout):
    from unienv_sim import SceneContributions
    from unienv_sim_collection.embodiments import marvin_ccs_696_workstation
    from unienv_sim_procgen._station_cache import physics_digest

    decoded = decode_layout(desk_layout, pinned=True)

    def build(**options):
        world = SimpleNamespace(scene=SceneContributions(SceneSpec(.01)))
        handle = build_room(world, desk_layout, **options)
        # Park records use the baked spec digest, not the desk's appearance.
        assert handle.workstations == decoded.workstations
        assert handle.workstations[0].spec_sha256 == marvin_ccs_696_workstation()._digest()
        scene = world.scene.snapshot()
        obj = next(o for o in scene.objects if o.name == 'desk_0')
        return scene, obj.asset.with_overrides(obj.overrides)

    with pytest.raises(ValueError, match='desk_finish'):
        build(desk_finish='random')
    plain, old = build()
    # Recorded desk and room manifests at 6f044b9d0.
    assert recorded_replay_fingerprint(old) == '8a3d2da1e53cf29e90d3142522a8ecf2132b85ecdb6fb1eed6a20e38c61b6bbc'
    assert old.ir.content_hash() == build(desk_finish=None)[1].ir.content_hash()
    v1 = room_visual_layer(decoded, plain, version='v1')
    v2 = room_visual_layer(decoded, plain, version='v2')
    assert v1.manifest['digest'] == 'sha256:89177995333c7709a2edfb1ba7c623e5f950f88b8dfeb12a6ff9d36c8110869f'
    assert v2.manifest['digest'] == 'sha256:049b5acf2c8b7dbc3bdb0276ec9e81219a60617ed049241a6198bd843653ce8e'
    assert not v1.visual_materials and not v2.visual_materials
    try:
        sampled, new = build(desk_finish='sampled')
    except PackageNotFound as exc:
        pytest.skip(str(exc))
    assert physics_digest(old) == physics_digest(new)
    a, = old.ir.links
    b, = new.ir.links
    assert a.collisions == b.collisions and a.inertial == b.inertial
    top = 'desk_01_mesh_00__m_opaque__plastic__glossy_white_a01'
    changed = {y.name: y.material for x, y in zip(a.visuals, b.visuals, strict=True) if x.material != y.material}
    assert set(changed) == {top}
    assert 'white_laminate' in changed[top].base_color_texture
    v3 = room_visual_layer(desk_layout, plain, version='v3')
    assert v3.visual_materials == {'desk_0': changed}
    assert v3.manifest == dict(v2.manifest, version='v3', digest=v3.manifest['digest'],
                               desk_finishes={'desk_0': 'laminate'})
    assert v3.manifest['digest'] != v2.manifest['digest']
    assert not room_visual_layer(decoded, sampled, version='v3').visual_materials


def test_desk_material_replay(layout, kit, desk_layout, tmp_path):
    from unienv_sim.conformance.scenes import host

    pytest.importorskip('mujoco')
    pytest.importorskip('h5py')
    cam = replace(_camera(), pose=Pose((0., 0., 1.8), (0., 1., 0., 0.)), outputs={})
    world = make_world(SceneSpec(.01, cameras=[cam]), physics='mujoco', device='cpu')
    build_room(world, desk_layout)
    node = RecordingNode(world, directory=tmp_path, level='L0')
    with make_env(world, [node]) as env:
        env.reset()
        env.step(None)
    outputs = dict.fromkeys(['rgb', 'depth', 'seg_entity', 'seg_link', 'seg_visual', 'seg_class'])
    frames = []
    with Episode(node.episodes[0]) as ep:
        scene = ep.scene()
        desk = next(o for o in scene.objects if o.name == 'desk_0')
        top = next(v for v in desk.asset.ir.links[0].visuals if 'glossy_white' in v.name)
        for version in ('v2', 'v3'):
            try:
                layer = room_visual_layer(desk_layout, scene, version=version)
            except PackageNotFound as exc:
                pytest.skip(str(exc))
            if version == 'v2':
                # Compare two canonical exports. Native USD stores a single
                # material-subset mesh, not the three named IR visuals.
                layer = replace(layer, visual_materials={desk.name: {top.name: top.material}})
            with EpisodeRenderer(ep, 'mujoco.gl', visual_layer=layer, outputs={'cam': outputs}, local=True) as replay:
                assert recorded_replay_fingerprint(replay.world.physics_assets['desk_0']) == (
                    ep.metadata['assets']['physics']['desk_0']['replay_hash'])
                info = replay.world.render_pipeline.output_metadata('cam', 'rgb')['visual_layer']
                assert info['visual_materials_digest'] and info['version'] == version
                frames.append({k: host(v).copy() for k, v in replay.seek(0)['cam'].items()})
    assert not np.array_equal(frames[0]['rgb'], frames[1]['rgb'])
    for key in outputs.keys() - {'rgb'}:
        np.testing.assert_array_equal(frames[0][key], frames[1][key])
