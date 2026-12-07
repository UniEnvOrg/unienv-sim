"""No-render Blender RNA and imported-scene contracts, in the bpy environment."""
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from unienv_sim import (Alternative, Alternatives, CameraSpec, DistantLight, Intrinsics, Lighting,
                        NativeElement, SceneSpec, SpotLight, make_world)
from unienv_sim.conformance.scenes import initialize


@pytest.fixture
def bpy():
    return pytest.importorskip('bpy')


def camera(variant='cycles', *, fx=50., outputs=None):
    return CameraSpec('c', (64, 64), Intrinsics(fx, 50., 32., 32.),
                      outputs=outputs or {'rgb': f'blender.{variant}'})


def cpu_world(scene, **kwargs):
    return make_world(scene, physics='reference', render='blender',
                      render_options={'blender': {'device': {'cycles': 'cpu'}}}, **kwargs)


@pytest.mark.parametrize('bad, field', [('camera', 'lens'), ('spot', 'spot_size')])
def test_blender_rejects_clamps_before_render(bpy, bad, field):
    cam = camera(fx=.5 if bad == 'camera' else 50.)
    lights = [SpotLight('narrow', cone_angle=.1)] if bad == 'spot' else []
    world = cpu_world(SceneSpec(.02, cameras=[cam], lighting=Lighting(lights=lights)))
    try:
        with pytest.raises(ValueError, match=rf'Blender cannot represent {field}='):
            initialize(world)
    finally:
        world.close()


@pytest.mark.parametrize('key', ['*:render', 'blender-family:render', 'blender.cycles'])
def test_authoritative_plan_and_runtime_reach_native_host_rig(bpy, key):
    # Drive the actual Blender endpoint with the same payloads the proxy sends.
    # A temporary family exercises precedence without requiring an extra installed plugin.
    from unienv_sim.assets._source_selection import consumer_keys
    from unienv_sim.remote.documents import pack_lighting, pack_sample, scene_document
    from unienv_sim.remote.endpoint import Endpoint, MainThread, _WIRE
    from unienv_sim.world.lighting import resolve
    from unienv_sim_blender.spec import BACKEND
    from unienv_sim import __version__

    spec = replace(BACKEND, families=('blender-family',))
    a, b = (Lighting(lights=[DistantLight(name, illuminance=lux)], dome=None)
            for name, lux in [('a', 1000.), ('b', 2000.)])
    keys = consumer_keys('blender', 'render', spec.families, 'cycles')
    less_specific = {k: 'a' for k in ('blender-family:render', '*:render', '*') if keys.index(k) > keys.index(key)}
    alt = Alternatives(Alternative(20, a, 'a'), Alternative(1, b, 'b'), overrides={**less_specific, key: 'b'})
    # Client portable state uses the same authored options. Compose with an installed
    # variant override so the ordinary client runtime checks see 'b'.
    client_alt = Alternatives(*alt.options, overrides={'blender.cycles': 'b'})
    client_scene = SceneSpec(.02, cameras=[camera()], lighting=client_alt)
    scene = replace(client_scene, lighting=alt)
    world = cpu_world(client_scene, num_envs=2)
    ep = Endpoint(spec, MainThread())
    try:
        initialize(world)
        lease, *_ = ep.dispatch('open', (_WIRE, __version__, ['render'], scene_document(scene),
                                          2, None, None, {}, {'device': 'cpu'}, ['cycles']), {})
        plan = resolve(alt, spec.render.capabilities.variants['cycles'].lighting,
                       consumer='blender.cycles', override_keys=keys, num_envs=2)
        ep.dispatch('build', (lease, pack_sample(world.sampled_scene()), {'physics': {}, 'render': {}},
                              {'c': [('rgb', 'cycles')]}, pack_lighting({'cycles': plan}), None), {})
        native = ep.obj
        assert plan.selection.option.name == 'b'
        assert native.lighting('cycles').selection.to_metadata() == plan.selection.to_metadata()
        assert native._apply_rig('cycles', 0).lights[0].name == 'b'
        world.render_pipeline.set_light('b', illuminance=6000., mask=np.array([False, True]))
        ep.dispatch('update_render_lighting', (lease, pack_sample(world.sampled_scene())), {})
        assert native._apply_rig('cycles', 0).lights[0].illuminance == 2000.
        assert native._apply_rig('cycles', 1).lights[0].illuminance == 6000.
        assert {light.name for light in native.native.objects if light.type == 'LIGHT'} == {'b'}
    finally:
        ep.close()
        world.close()


def test_compositor_group_survives_pass_reconfiguration(bpy):
    element = NativeElement('grade', 'blender.cycles', 'compositor', {'output': 'rgb', 'exposure_ev': 1.})
    world = cpu_world(SceneSpec(.02, cameras=[camera()], native_elements=[element]))
    try:
        initialize(world)
        renderer = world.render_pipeline.renderers['blender']
        group = world.native_element('grade')
        assert world.build_report()['native_elements']['grade']['status'] == 'built'
        for passes in [('rgb',), ('depth',), ('rgb', 'depth')]:
            renderer._passes('cycles', passes)
            links = [link for link in renderer._tree.links if getattr(link.from_node, 'node_tree', None) == group]
            assert len(links) == int('rgb' in passes)
            if links:
                assert links[0].to_socket.name == 'rgb'
    finally:
        world.close()


def test_direct_segmentation_populates_each_level():
    from unienv_sim_blender.cryptomatte import object_hash
    from unienv_sim_blender.renderer import BlenderRenderer

    renderer = BlenderRenderer.__new__(BlenderRenderer)
    renderer._luts = {}
    renderer._ids_by_object = {'mesh': {'visual': 3, 'link': 2, 'entity': 1}}
    renderer.segmentation = SimpleNamespace(lookups={('link', 'class'): [0, 0, 4]})
    part = SimpleNamespace(channels={'seg.r': SimpleNamespace(pixels=np.array([object_hash('mesh'), 0], np.uint32).view(np.float32)),
                                     'seg.g': SimpleNamespace(pixels=np.array([1., .5], np.float32))})
    for name, expected in [('visual', 3), ('link', 2), ('entity', 1), ('class', 4)]:
        labels = np.empty(2, np.int32)
        renderer._segmentation(part, 'seg_' + name, labels)
        np.testing.assert_array_equal(labels, [expected, 0])
