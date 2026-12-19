import json
from dataclasses import replace

import numpy as np
import pytest
from unienv_sim import (
    Alternative,
    Alternatives,
    Background,
    CameraSpec,
    DomeLight,
    HDRIBackdrop,
    Intrinsics,
    Lighting,
    MeshBackdrop,
    Pose,
    SceneSpec,
    SelectionError,
    SplatBackdrop,
    SplatSpec,
    make_world,
)
from unienv_sim.world.backdrop import resolve_backdrop
from unienv_sim.world.capabilities import LightingCapabilities, RenderCapabilities
from unienv_sim.world.graphics import GraphicsUnavailable
from unienv_sim.world.lighting import resolve


def test_backdrop_json_and_lazy_refusal(tmp_path):
    sky = tmp_path / 'sky.png'
    sky.touch()  # selecting a background does not decode it
    backdrop = Alternatives(Alternative(20, MeshBackdrop('must-not-open.urdf'), 'room'),
                            Alternative(10, SplatBackdrop(SplatSpec('room', 'must-not-open.ply')), 'splat'),
                            Alternative(0, HDRIBackdrop(Background(texture=str(sky))), 'sky'))
    scene = SceneSpec(.02, backdrop=backdrop)
    assert SceneSpec.from_dict(json.loads(json.dumps(scene.to_dict()))).backdrop == backdrop
    caps = RenderCapabilities(lighting=LightingCapabilities(background=frozenset({'texture'})))
    rig = resolve(Lighting(), caps.lighting, consumer='fixture.view')

    def never(option):
        pytest.fail(f'opened unneeded mesh option {option!r}')

    plan = resolve_backdrop(backdrop, caps, rig, backend='fixture', variant='view', keys=(), outputs={'rgb'}, asset_for=never)
    data = plan.to_metadata()
    assert data['option'] == 'sky' and data['category'] == 'exact'
    assert [row['category'] for row in data['considered']] == ['refused', 'refused', 'exact']
    with pytest.raises(SelectionError, match=r'pinned.*\[refused\].*mesh'):
        resolve_backdrop(replace(backdrop, overrides={'*': 'room'}), caps, rig, backend='fixture', variant='view',
                         keys=('*',), outputs={'rgb'}, asset_for=never)


def test_backdrop_refuses_coupled_dome_and_splat_segmentation(tmp_path):
    hdr = tmp_path / 'missing.exr'
    splat = tmp_path / 'missing.ply'
    backdrop = Alternatives(Alternative(1, SplatBackdrop(SplatSpec('room', str(splat))), 'splat'),
                            Alternative(0, HDRIBackdrop(Background(texture=str(hdr), intensity=500.)), 'sky'))
    caps = RenderCapabilities(splat_outputs=frozenset({'rgb', 'depth'}), backdrop_splats=frozenset({'.ply'}),
                              lighting=LightingCapabilities(background=frozenset({'texture'}), dome=frozenset({'uniform'}),
                                                            dome_background_coupled=True))
    rig = resolve(Lighting(dome=DomeLight()), caps.lighting, consumer='fixture.view')
    with pytest.raises(SelectionError, match=r'splat_segmentation.*couples the visible sky'):
        resolve_backdrop(backdrop, caps, rig, backend='fixture', variant='view', keys=(),
                         outputs={'seg_entity'}, asset_for=lambda x: x)


@pytest.mark.parametrize('backend', ['mujoco', 'mjwarp'])
def test_mesh_backdrop_is_not_state_or_collision_and_gets_core_id(backend, tmp_path):
    pytest.importorskip('mujoco')
    if backend == 'mjwarp':
        torch = pytest.importorskip('torch')
        pytest.importorskip('mujoco_warp')
        if not torch.cuda.is_available():
            pytest.skip('MJWarp requires CUDA')
    from unienv_sim.conformance.scenes import host, initialize

    path = tmp_path / 'room.urdf'
    path.write_text('''<robot name="room"><link name="wall"><visual name="panel">
      <geometry><box size=".9 .9 .05"/></geometry></visual><collision>
      <geometry><box size=".9 .9 .05"/></geometry></collision></link></robot>''')
    camera = CameraSpec('cam', (40, 40), Intrinsics(40, 40, 20, 20),
                        outputs={'depth': None, 'seg_entity': None, 'seg_link': None, 'seg_visual': None, 'seg_class': None})
    scene = SceneSpec(.02, cameras=[camera], backdrop=Alternatives(
        Alternative(10, SplatBackdrop(SplatSpec('unavailable', 'unused.ply')), 'splat'),
        Alternative(0, MeshBackdrop(str(path), Pose((0, 0, 2))), 'room')))
    world = make_world(scene, physics=backend)
    try:
        try:
            initialize(world)
        except GraphicsUnavailable as exc:
            pytest.skip(str(exc))
        assert '_backdrop' not in world.state()
        assert '_backdrop' not in world.physics_assets
        pipe = world.render_pipeline
        frame = pipe.render(['cam'])['cam']
        assert host(frame['depth'])[0, 20, 20] == pytest.approx(1.975, rel=.02)
        for level in ('entity', 'link', 'visual', 'class'):
            values = host(frame[f'seg_{level}'])[0]
            labels = pipe.segmentation_labels('cam', level)
            assert labels[values[20, 20]].startswith('_backdrop')
            assert values[0, 0] == 0
        metadata = pipe.output_metadata('cam', 'seg_visual')['backdrop']
        assert metadata['option'] == 'room'
        assert metadata['considered'][0]['category'] == 'refused'
        assert metadata == next(iter(pipe.backdrop_report().values()))
        model = world.native[0] if backend == 'mujoco' else world._host
        assert not np.any(model.geom_contype) and not np.any(model.geom_conaffinity)
    finally:
        world.close()


def test_two_variants_share_ids_but_route_different_backdrops(tmp_path):
    pytest.importorskip('mujoco')
    Image = pytest.importorskip('PIL.Image')
    from unienv_sim.conformance.scenes import initialize

    room = tmp_path / 'room.urdf'
    room.write_text('<robot name="room"><link name="wall"><visual><geometry>'
                    '<box size="1 1 .1"/></geometry></visual></link></robot>')
    hdr = tmp_path / 'sky.png'
    Image.new('RGB', (16, 8), (10, 30, 250)).save(hdr)
    cameras = [CameraSpec(name, (24, 24), Intrinsics(22, 22, 12, 12),
                          outputs={'rgb': f'mujoco.{name}', 'seg_entity': f'mujoco.{name}'})
               for name in ('filament', 'gl')]
    scene = SceneSpec(.02, cameras=cameras, backdrop=Alternatives(
        Alternative(10, MeshBackdrop(str(room), Pose((0, 0, 2))), 'room'),
        Alternative(0, HDRIBackdrop(Background(texture=str(hdr), intensity=500.)), 'sky'),
        overrides={'mujoco.gl': 'sky'}))
    world = make_world(scene, physics='mujoco')
    try:
        try:
            initialize(world)
        except GraphicsUnavailable as exc:
            pytest.skip(str(exc))
        pipe = world.render_pipeline
        assert pipe.renderer_for_route(('mujoco', 'gl')) is world._composed_world
        assert pipe.renderer_for_route(('mujoco', 'filament')) is not world._composed_world
        frame = pipe.render(['gl', 'filament'])
        assert not frame['gl']['seg_entity'].any()
        assert frame['filament']['seg_entity'][0, 12, 12] > 0
        assert int(frame['gl']['rgb'][0, 12, 12, 2]) > int(frame['gl']['rgb'][0, 12, 12, 0])
        assert pipe.segmentation_labels('gl', 'entity') == pipe.segmentation_labels('filament', 'entity')
        assert pipe.output_metadata('gl', 'rgb')['backdrop']['reason'] == "override 'mujoco.gl'"
    finally:
        world.close()


def test_ranked_explicit_no_backdrop():
    choices = Alternatives(Alternative(1, SplatBackdrop(SplatSpec('room', 'unused.ply')), 'splat'),
                           Alternative(0, None, 'without'))
    scene = SceneSpec(.02, backdrop=choices)
    assert SceneSpec.from_dict(scene.to_dict()).backdrop == choices
    caps = RenderCapabilities()
    plan = resolve_backdrop(choices, caps, None, backend='fixture', variant='view', keys=(),
                            outputs={'rgb'}, asset_for=lambda _: pytest.fail('unexpected asset load'))
    assert plan.value is None and plan.to_metadata()['kind'] == 'none'


def test_composite_backdrop_preserves_rank_and_kind_slots(tmp_path):
    from unienv_sim import CompositeBackdrop
    from unienv_sim.scene.spec import with_backdrop
    from unienv_sim.world.backdrop import instance_backdrop

    sky, file = tmp_path / 'sky.png', tmp_path / 'scene.ply'
    sky.touch()
    file.touch()
    hdri = HDRIBackdrop(Background(texture=str(sky)))
    splat = SplatBackdrop(SplatSpec('scene', str(file)))
    choices = with_backdrop(Alternatives(Alternative(1, hdri, 'sky'), Alternative(0, None)), splat)
    with pytest.raises(ValueError, match='Duplicate'):
        with_backdrop(choices, splat)
    assert choices.options[0].value == CompositeBackdrop((hdri, splat))
    scene = SceneSpec(.02, backdrop=choices)
    assert SceneSpec.from_dict(json.loads(json.dumps(scene.to_dict()))).backdrop == choices
    caps = RenderCapabilities(splat_outputs=frozenset({'rgb'}), backdrop_splats=frozenset({'.ply'}),
                              lighting=LightingCapabilities(background=frozenset({'texture'})))
    rig = resolve(Lighting(), caps.lighting, consumer='fixture.view')
    plan = resolve_backdrop(choices, caps, rig, backend='fixture', variant='view', keys=(), outputs={'rgb'},
                            asset_for=lambda _: pytest.fail('no mesh'))
    assert instance_backdrop(plan).keys() == {'splat', 'background'}
    assert plan.to_metadata()['items'] == ['hdri', 'splat']
