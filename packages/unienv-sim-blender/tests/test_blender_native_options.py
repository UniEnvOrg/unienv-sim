import pytest

from unienv_sim import Background, Lighting, RenderSpec, make_world
from unienv_sim.conformance.scenes import initialize
from unienv_sim.conformance.helpers import projection_scene


@pytest.mark.hosting
def test_hosted_cycles_and_view_options_reach_rna(blender_host):
    scene = projection_scene('blender.cycles', ('rgb', 'depth'))
    scene.lighting = Lighting(exposure_ev100=0., background=Background(color=(.12, .12, .12), intensity=1.2))
    scene.render = RenderSpec({'blender': {'cycles': {'samples': 8}, 'view': {'exposure': 1.0}},
                               'blender.cycles': {'cycles': {'samples': 2}},
                               'blender.eevee': {'eevee': {'taa_render_samples': 4}}})
    world = make_world(scene, physics='reference', render='blender', render_host=blender_host,
                       render_options={'blender': {'device': 'cpu'}})
    try:
        initialize(world)
        build_report = world.build_report()
        assert build_report['version'] == 3
        report = build_report['native_options']['render']
        assert report['sections'] == {'blender': 'applied', 'blender.cycles': 'applied', 'blender.eevee': 'not applied'}
        settings = report['variants']['blender.cycles']['effective']
        assert settings['cycles']['samples'] == 2
        assert settings['view']['exposure'] == 1.0
        output = world.render_pipeline.render(['camera'])['camera']['rgb']
        assert output.shape == (1, 80, 112, 3)
        # Standard view: a one-stop increase maps .12 to .24 in linear RGB;
        # sRGB(.24) ≈ 134, whereas ignoring exposure would yield ≈ 97.
        assert all(130 <= int(c) <= 139 for c in output[0, 0, 0]), output[0, 0, 0]
    finally:
        world.close()
