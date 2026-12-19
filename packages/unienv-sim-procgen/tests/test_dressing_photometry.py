"""OVRTX 0.7 acceptance sweep. Point UNIENV_TEST_DRESSING_LAYOUTS at the
primed offline cohort, named {kitchen,office,living_room}.{0..11}.json.
"""

import json
import os
from importlib.metadata import version
from math import atan2, cos, pi, sin
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest


def _render(layout, dressing, *, sunlit):
    from unienv_sim import Asset, AssetIR, CameraSpec, Intrinsics, ObjectSpec, Pose, SceneContributions, SceneSpec
    from unienv_sim.assets import Box, Link, PBRMaterial, VisualGeom
    from unienv_sim.conformance.scenes import host
    from unienv_sim.recording import EpisodeRenderer
    from unienv_sim.state.kinematics import link_pose_map
    from unienv_sim_assets.layout import decode_layout
    from unienv_sim_collection.scenes import build_room
    from unienv_sim_procgen._dressing_light import work_point

    recipe = decode_layout(layout, pinned=True)
    x, y, z = work_point(recipe)
    if sunlit:
        # Same camera as the ego sheet: just behind the front edge, aimed
        # down 0.47 rad. Do not shade the desk with a card for this test.
        edge = np.mean(recipe.workstations[0].top.edge, axis=0)
        normal = edge - [x, y]
        normal /= np.linalg.norm(normal)
        a, b = (-pi/2 - .47)/2, atan2(normal[0], -normal[1])/2
        pose = Pose((*map(float, edge + .54 * normal), z + .65),
                    (cos(b)*cos(a), cos(b)*sin(a), sin(b)*sin(a), sin(b)*cos(a)))
        camera = CameraSpec('cam', (640, 416), Intrinsics(292, 292, 319.5, 207.5),
                            pose=pose, near=.03, far=30., outputs={})
    else:
        camera = CameraSpec('cam', (144, 144), Intrinsics(170, 170, 71.5, 71.5),
                            pose=Pose((x, y, z + .33), (0., 1., 0., 0.)), outputs={})
    world = SimpleNamespace(scene=SceneContributions(SceneSpec(.01, cameras=[camera])))
    build_room(world, layout, dressing=dressing, desk_finish='sampled' if dressing == 'v3' else None)
    if not sunlit:
        mat = PBRMaterial('grey', base_color=(.18, .18, .18, 1.), metallic=0., roughness=1.)
        card = VisualGeom('card', Box((.16, .16, .002)), material=mat)
        asset = Asset(AssetIR('grey', 'base', (Link('base', visuals=(card,)),)))
        world.scene.add(ObjectSpec('card', asset, pose=Pose((x, y, z + .002)), fixed=True))
    scene = world.scene.snapshot()

    # Render the baked configuration, without another physics settle or
    # introducing an additional camera rig that might shade the work surface.
    state = {}
    for obj in (*scene.robots, *scene.objects):
        root = obj.pose if isinstance(obj, ObjectSpec) else obj.base_pose
        poses = link_pose_map(obj.asset.ir, getattr(obj, 'initial_joint_positions', None), root)
        state[obj.name] = {'root_pose': np.array((*root.position, *root.quat), dtype='f'),
                           'body_pose': np.array([(*p.position, *p.quat) for p in poses.values()], dtype='f')}
    metadata = {'seed': {'world': 0}, 'slot_modes': {}, 'sampled_scene': {},
                'assets': {'physics': {}}, 'backends': {'physics': 'mujoco'}}
    source = SimpleNamespace(scene=lambda: scene, metadata=metadata, initial={'physics': state})
    with EpisodeRenderer(source, 'isaaclab-newton.ovrtx', outputs={'cam': {'rgb': None}}, local=True,
                         frame_packet=lambda row, i: row.initial) as replay:
        return host(replay.seek(None)['cam']['rgb'])[0, :, :, :3].copy()


def _grey_card(layout, dressing):
    rgb = _render(layout, dressing, sunlit=False)[48:96, 48:96].mean(axis=(0, 1))

    # sRGB luma and CIELAB chroma of the central swatch, D65 reference.
    encoded = rgb / 255
    linear = np.where(encoded > .04045, ((encoded + .055) / 1.055)**2.4, encoded / 12.92)
    xyz = np.array([[.4124564, .3575761, .1804375], [.2126729, .7151522, .0721750],
                    [.0193339, .1191920, .9503041]]) @ linear / [.95047, 1., 1.08883]
    x, y, z = np.where(xyz > (6/29)**3, np.cbrt(xyz), xyz / (3*(6/29)**2) + 4/29)
    return rgb @ [.2126, .7152, .0722], 500*(x-y), 200*(y-z)


@pytest.fixture
def cohort():
    if not (root := os.getenv('UNIENV_TEST_DRESSING_LAYOUTS')):
        pytest.skip('Set UNIENV_TEST_DRESSING_LAYOUTS to a primed calibration cohort')
    pytest.importorskip('ovrtx')
    if not version('ovrtx').startswith('0.7.'):
        pytest.skip('Calibrated on OVRTX 0.7')
    return Path(root)


@pytest.mark.gpu
@pytest.mark.parametrize('dressing', ['v1', 'v2'])
@pytest.mark.parametrize('program', ['kitchen', 'office', 'living_room'])
def test_grey_card(cohort, program, dressing):
    from unienv_sim_assets.layout import decode_layout
    from unienv_sim_procgen._dressing_light import calibrated_lighting

    values = []
    for i in range(12):
        path = cohort / f'{program}.{i}.json'
        layout = json.loads(path.read_text())
        _, params = calibrated_lighting(decode_layout(layout, pinned=True), program)
        if params['sun_lux']:
            continue  # direct sun prioritises highlights over middle grey
        y, a, b = _grey_card(layout, dressing)
        print('grey_card', path.stem, y, a, b)
        assert abs(y - 118) <= 12 and max(abs(a), abs(b)) <= 4, (path.name, y, a, b)
        values.append(y)
    assert values and abs(np.mean(values) - 118) <= 6


@pytest.mark.gpu
@pytest.mark.parametrize('dressing', ['v1', 'v2', 'v3'])
@pytest.mark.parametrize('seed', [2, 3, 5])
def test_sunlit_desk(cohort, seed, dressing):
    from unienv_sim_procgen import dress_room

    layout = json.loads((cohort / f'office.{seed}.json').read_text())
    params = dress_room(layout, version=dressing).manifest['lighting']
    assert params['sun_lux'] > 0
    delta = params['exposure_ev100'] - params['grey_ev100']
    assert 0 < delta <= 1
    rgb = _render(layout, dressing, sunlit=True)
    if seed == 2:
        # Fixed pilot framing: the left patch of the white desktop is in
        # direct sun; right is shaded. Opaque window shadows lose this contrast.
        assert rgb[236:269, 245:295].mean() > rgb[236:269, 440:490].mean() + 40
    clipped = np.any(rgb == 255, axis=2).mean()
    print('sunlit_desk', seed, delta, clipped)
    assert clipped <= .01 or delta == pytest.approx(1.), (seed, clipped, delta)
