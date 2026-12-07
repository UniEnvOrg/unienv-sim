import os

import pytest

from unienv_sim import HostConfig, RenderSpec, make_world
from unienv_sim.conformance.scenes import initialize
from unienv_sim.conformance.test_render import _projection_scene


def test_hosted_cycles_and_view_options_reach_rna():
    interpreter = os.environ.get('UNIENV_BLENDER_TEST_PYTHON')
    if not interpreter:
        pytest.skip('set UNIENV_BLENDER_TEST_PYTHON to the Blender host interpreter')
    scene = _projection_scene('blender.cycles', ('rgb', 'depth'))
    scene.render = RenderSpec({'blender': {'cycles': {'samples': 8}, 'view': {'exposure': .25}},
                               'blender.cycles': {'cycles': {'samples': 2}},
                               'blender.eevee': {'eevee': {'taa_render_samples': 4}}})
    world = make_world(scene, physics='reference', render='blender', render_host=HostConfig(interpreter=interpreter),
                       render_options={'blender': {'device': 'cpu'}})
    try:
        initialize(world)
        report = world.build_report()['native_options']['render']
        assert report['sections'] == {'blender': 'applied', 'blender.cycles': 'applied', 'blender.eevee': 'not applied'}
        settings = report['variants']['blender.cycles']['effective']
        assert settings['cycles']['samples'] == 2
        assert settings['view']['exposure'] == .25
        assert world.render_pipeline.render(['camera'])['camera']['rgb'].shape == (1, 80, 112, 3)
    finally:
        world.close()
