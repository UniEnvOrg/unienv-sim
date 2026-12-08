"""No-render Blender RNA and imported-scene contracts, in the bpy environment."""
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from unienv_sim import (Alternative, Alternatives, CameraSpec, DistantLight, Intrinsics, Lighting,
                        NativeElement, SceneSpec, SpotLight, make_world)
from unienv_sim.conformance.scenes import initialize


def camera(variant='cycles', *, fx=50., outputs=None):
    return CameraSpec('c', (64, 64), Intrinsics(fx, 50., 32., 32.),
                      outputs=outputs or {'rgb': f'blender.{variant}'})


def cpu_world(scene, **kwargs):
    return make_world(scene, physics='reference', render='blender',
                      render_options={'blender': {'device': {'cycles': 'cpu'}}}, **kwargs)


@pytest.mark.parametrize('bad, field', [('camera', 'pixel_aspect_x'), ('spot', 'spot_size')])
def test_blender_rejects_clamps_before_render(bpy, bad, field):
    cam = camera(fx=.2 if bad == 'camera' else 50.)
    lights = [SpotLight('narrow', cone_angle=.1)] if bad == 'spot' else []
    world = cpu_world(SceneSpec(.02, cameras=[cam], lighting=Lighting(lights=lights)))
    try:
        with pytest.raises(ValueError, match=rf'Blender cannot represent {field}='):
            initialize(world)
    finally:
        world.close()
    if bad == 'spot':
        scene = SceneSpec(.02, cameras=[cam], lighting=Lighting(lights=[SpotLight('narrow', cone_angle=20.)]))
        world = cpu_world(scene)
        try:
            initialize(world)
            pipe = world.render_pipeline
            with pytest.raises(ValueError, match="cone_angle.*native range"):
                pipe.set_light('narrow', cone_angle=.1)
            np.testing.assert_equal(pipe.light('narrow')['cone_angle'], [20.])
            pipe.set_light('narrow', cone_angle=.5)
            np.testing.assert_equal(pipe.light('narrow')['cone_angle'], [.5])
        finally:
            world.close()


@pytest.mark.parametrize('fx', [.5, 1., 2., 50.])
def test_camera_rescales_lens_without_changing_intrinsics(bpy, fx):
    spec = camera(fx=fx)
    world = cpu_world(SceneSpec(.02, cameras=[spec]))
    try:
        initialize(world)
        scene = world.render_pipeline.renderers['blender'].native
        cam = scene.camera.data
        w, h = spec.resolution
        pixel = scene.render.pixel_aspect_y / scene.render.pixel_aspect_x
        focal_x = w * cam.lens / cam.sensor_width
        assert cam.lens >= 1.
        np.testing.assert_allclose((focal_x, focal_x / pixel, w * (.5 - cam.shift_x) - .5,
                                    h * .5 + w * cam.shift_y / pixel - .5),
                                   (fx, spec.intrinsics.fy, spec.intrinsics.cx, spec.intrinsics.cy), rtol=2e-6)
    finally:
        world.close()


@pytest.mark.parametrize('key', ['*:render', 'blender-family:render', 'blender.cycles'])
def test_authoritative_plan_and_runtime_reach_native_host_rig(bpy, key):
    # Drive the actual Blender endpoint with the same payloads the proxy sends.
    # A temporary family exercises precedence without requiring an extra installed plugin.
    from unienv_sim.assets.source_selection import consumer_keys
    from unienv_sim.remote.documents import pack_lighting, pack_sample, scene_document
    from unienv_sim.remote.endpoint import Endpoint, MainThread, WIRE_VERSION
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
        lease, *_ = ep.dispatch('open', (WIRE_VERSION, __version__, ['render'], scene_document(scene),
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
        effect, = renderer.native.compositor_effects
        assert effect.enable_for_render and effect.node_group == renderer._tree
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
    from unienv_sim_blender._passes import segmentation_pass

    luts = {}
    ids = {'mesh': {'visual': 3, 'link': 2, 'entity': 1}}
    segmentation = SimpleNamespace(lookups={('link', 'class'): [0, 0, 4]})
    part = SimpleNamespace(channels={'seg.r': SimpleNamespace(pixels=np.array([object_hash('mesh'), 0], np.uint32).view(np.float32)),
                                     'seg.g': SimpleNamespace(pixels=np.array([1., .5], np.float32))})
    for name, expected in [('visual', 3), ('link', 2), ('entity', 1), ('class', 4)]:
        labels = np.empty(2, np.int32)
        segmentation_pass(part, 'seg_' + name, labels, luts, ids, segmentation)
        np.testing.assert_array_equal(labels, [expected, 0])


def test_generated_mesh_cache_survives_rebuild_and_isolates_scene_meshes(bpy, monkeypatch, tmp_path, software_draw):
    if not software_draw:
        return
    from pathlib import Path
    from unienv_sim import ObjectSpec, Pose
    from unienv_sim_blender import renderer as blender
    from unienv_sim_blender._mesh_cache import MeshCache

    class CountCache(MeshCache):
        hits = 0
        stores = 0

        def restore(self, *args):
            result = super().restore(*args)
            self.hits += result is not None
            return result

        def remember(self, *args):
            super().remember(*args)
            self.stores += 1

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path))
    cache = CountCache()
    monkeypatch.setattr(blender, '_MESH_CACHE', cache)
    # Force different leases/scenes with repeated GLB content. Native display
    # materials and transforms from the conversion must survive the cache hit.
    cube = str(Path(__file__).resolve().parents[3] / 'examples/assets/cube.urdf')
    outputs = {'depth': 'blender.cycles', 'seg_visual': 'blender.cycles'}
    initial = {k: len(getattr(bpy.data, k)) for k in blender._DATA}

    def scene(n):
        return SceneSpec(.02, cameras=[camera(outputs=outputs)], objects=[
            ObjectSpec(f'cube{i}', cube, fixed=True, pose=Pose((i * .5, 0., 1.), (.9, .2, .3, .1))) for i in range(n)])

    a = cpu_world(scene(1))
    try:
        initialize(a)
        r = a.render_pipeline.renderers['blender']
        obj, local = r._assets['cube0'].nodes[0]
        assert obj.rotation_mode == 'QUATERNION'
        cold_depth = a.render_pipeline.render(['c'])['c']['depth']
        assert np.isfinite(cold_depth).any()
        first_mesh = np.array([tuple(v.co) for v in obj.data.vertices])
        first_pose = np.array(local)
        first_materials = [tuple(material.diffuse_color) for material in obj.data.materials]
        obj.data.vertices[0].co.x += 10
    finally:
        a.close()
    assert {k: len(getattr(bpy.data, k)) for k in blender._DATA} == initial
    assert list((tmp_path / 'blender-meshes').glob('process-*/*.blend'))
    warm = cpu_world(scene(1))
    try:
        initialize(warm)
        obj, _ = warm.render_pipeline.renderers['blender']._assets['cube0'].nodes[0]
        assert obj.rotation_mode == 'QUATERNION'
        np.testing.assert_array_equal(warm.render_pipeline.render(['c'])['c']['depth'], cold_depth)
    finally:
        warm.close()
    assert {k: len(getattr(bpy.data, k)) for k in blender._DATA} == initial
    b = cpu_world(scene(2))
    try:
        initialize(b)
        r = b.render_pipeline.renderers['blender']
        o, pose = r._assets['cube0'].nodes[0]
        other, _ = r._assets['cube1'].nodes[0]
        assert cache.stores == 1 and cache.hits == 3
        assert o.data != other.data
        np.testing.assert_allclose([tuple(v.co) for v in o.data.vertices], first_mesh)
        np.testing.assert_allclose(pose, first_pose)
        np.testing.assert_allclose([tuple(m.diffuse_color) for m in o.data.materials], first_materials)
        assert r._ids_by_object[o.name]['visual'] != r._ids_by_object[other.name]['visual']
        initialize(b)
        assert cache.stores == 1 and cache.hits == 5
    finally:
        b.close()
    assert {k: len(getattr(bpy.data, k)) for k in blender._DATA} == initial


def test_display_scratch_image_reused_resized_and_released(bpy):
    world = cpu_world(SceneSpec(.02, cameras=[camera()]))
    initial = set(image.as_pointer() for image in bpy.data.images)
    try:
        initialize(world)
        r = world.render_pipeline.renderers['blender']

        def convert(w, h, color):
            output = np.empty((h, w, 3), np.uint8)
            pixels = np.broadcast_to(np.array(color, np.float32), (h, w, 3))
            r._display_rgb(pixels, (w, h), output)
            return output

        first = convert(16, 8, (.3, .5, .7))
        ptr = r._view_image.as_pointer()
        rgba = r._view_rgba
        assert r._view_image.as_pointer() == ptr
        np.testing.assert_array_equal(convert(16, 8, (.3, .5, .7)), first)
        assert r._view_rgba is rgba
        different = convert(8, 16, (.7, .5, .3))
        assert different.shape == (16, 8, 3) and not np.array_equal(first[0, 0], different[0, 0])
        assert tuple(r._view_image.size) == (8, 16)
        assert r._view_image.as_pointer() == ptr
        np.testing.assert_array_equal(convert(16, 8, (.3, .5, .7)), first)
    finally:
        world.close()
    assert set(image.as_pointer() for image in bpy.data.images) == initial


def test_blender_draws_once_per_row_for_overlapping_camera_passes(bpy, monkeypatch, software_draw):
    if not software_draw:
        return
    outputs = {'rgb': 'blender.cycles', 'depth': 'blender.cycles'}
    world = cpu_world(SceneSpec(.02, cameras=[camera(outputs=outputs)]), num_envs=3)
    try:
        initialize(world)
        pipeline = world.render_pipeline
        renderer = pipeline.renderers['blender']
        draws = []
        frame = renderer._frame

        def counted(camera, variant, outputs, env, *args):
            draws.append((env, set(outputs)))
            return frame(camera, variant, outputs, env, *args)

        monkeypatch.setattr(renderer, '_frame', counted)
        pipeline.schedule('c', ['rgb'], np.array([True, True, False]))
        pipeline.schedule('c', ['depth'], np.array([False, True, True]))
        result = pipeline.observation('c', ['rgb', 'depth'])
        assert draws == [(i, {'rgb', 'depth'}) for i in range(3)]
        assert np.all(result['rgb'][2] == 0)
        assert np.isnan(result['depth'][0]).all()
        assert not np.isnan(result['depth'][1:]).any()
    finally:
        world.close()
