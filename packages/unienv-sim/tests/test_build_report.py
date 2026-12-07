import json
from pathlib import Path

import numpy as np
import pytest
from unienv_sim import (
    Background,
    CameraSpec,
    DistantLight,
    DomeLight,
    Gradient,
    Intrinsics,
    Lighting,
    SceneSpec,
    make_env,
    make_world,
)
from unienv_sim.scene.sample import SceneSampler
from unienv_sim.world.capabilities import LightingCapabilities
from unienv_sim.world.light_texture import (
    bake_gradient,
    generated_texture,
    reduce_texture,
    tint_texture,
)
from unienv_sim.world.lighting import resolve


def test_reports_only_applied_lighting_and_filters_outputs():
    rig = Lighting(background=Background(gradient=Gradient()), dome=None,
                   lights=[DistantLight('sun', angle=0., temperature_k=4500., cast_shadows=False)])
    camera = CameraSpec('view', (8, 8), Intrinsics(6, 6, 4, 4), outputs={'rgb': None, 'depth': None})
    world = make_world(SceneSpec(.02, lighting=rig, cameras=[camera]), physics='reference')
    assert world.build_report()['status'] == 'open'
    world.freeze_scene()
    assert world.build_report()['status'] == 'frozen'
    env = make_env(world, [])
    try:
        report = world.build_report()
        assert report['version'] == 3 and report['status'] == 'built'
        assert json.loads(json.dumps(report, allow_nan=False)) == report
        rgb = world.render_pipeline.output_metadata('view', 'rgb')
        depth = world.render_pipeline.output_metadata('view', 'depth')
        assert all(item in report['fallbacks'] for item in rgb['fallbacks'])
        assert {item['rule_id'] for item in rgb['fallbacks']} >= {'lighting.distant.drop'}
        assert not depth['fallbacks']
        assert 'fallbacks' not in report['lighting']['reference.points']
        assert report['render_fallbacks']['reference.points'] == [
            row for row in report['fallbacks'] if row['role'] == 'render']
        report['decisions'].clear()
        assert world.build_report()['decisions']
    finally:
        env.close()


def test_failed_freeze_exposes_structured_refusal_on_world_and_exception():
    camera = CameraSpec('view', (8, 8), Intrinsics(6, 6, 4, 4), outputs={'seg_visual': None})
    world = make_world(SceneSpec(.02, cameras=[camera]), physics='reference')
    with pytest.raises(ValueError, match='seg_visual') as exc:
        world.freeze_scene()
    report = world.build_report()
    assert report == exc.value.build_report and report['status'] == 'failed'
    assert report['failure']['stage'] == 'freeze'
    assert report['fallbacks'][0]['subject_id'] == 'camera/view/seg_visual'
    assert report['fallbacks'][0]['refusal']['code'] == 'unsupported'
    assert not world.scene.frozen
    world.close()


def test_flat_hdri_has_no_applied_key_or_capacity_drop(tmp_path, monkeypatch):
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path))
    path = generated_texture(np.ones((8, 16, 3), np.float32), exr=False)
    rig = Lighting(dome=DomeLight(texture=path, visible=False),
                   lights=[DistantLight('sun', cast_shadows=False, angle=0.)])
    caps = LightingCapabilities(max_lights=1)
    plan = resolve(rig, caps, consumer='test')
    assert any(item.rule_id == 'lighting.capacity' for item in plan.selection.fallbacks)
    applied = plan.applied(SceneSampler(SceneSpec(.02, lighting=rig), 2).sample('build'))
    assert [item.rule_id for item in applied] == ['lighting.dome.ambient']


def test_derived_lighting_cache_content_recipe_and_pruning(tmp_path, monkeypatch):
    from unienv_sim.assets import cache_store

    writes = []
    original = cache_store.derived_file

    def tracked(*args, **kwargs):
        writes.append(args[1])
        return original(*args, **kwargs)

    monkeypatch.setattr(cache_store, 'derived_file', tracked)
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path))
    gradient = Gradient()
    a = Path(bake_gradient(gradient, profile=('a',)))
    b = Path(bake_gradient(gradient, profile=('b',)))
    assert a != b and a == Path(bake_gradient(gradient, profile=('a',)))
    assert a.is_relative_to(tmp_path / 'derived' / 'lighting')
    assert a.read_bytes() == b.read_bytes()
    assert tint_texture(a, 'latlong', (1., .5, .25), profile=('a',)) != tint_texture(a, 'latlong', (1., .5, .25), profile=('b',))
    assert reduce_texture(a, profile=('a',)) == reduce_texture(b, profile=('b',))
    for _ in range(3):
        assert Path(bake_gradient(gradient, profile=('a',))) == a
        tint_texture(a, 'latlong', (1., .5, .25), profile=('a',))
        reduce_texture(a, profile=('a',))
    assert len(writes) == 6  # one disk lock/touch per distinct recipe, not per row
    assert cache_store.prune(max_size=0, root=tmp_path)['removed'] == 6
    assert not a.exists() and Path(bake_gradient(gradient, profile=('a',))).is_file()
    assert len(writes) == 7



@pytest.mark.parametrize(('case', 'rule', 'subject'), [
    ('device', 'world.device.unsupported', 'world/device'),
    ('variant', 'output.instance.unsupported', 'camera/view/rgb'),
    ('unknown', 'output.instance.unsupported', 'camera/view/rgb'),
    ('overlay', 'output.overlay.unsupported', 'camera/view/rgb_debug'),
    ('native', 'world.host.non_recordable', 'native_element/demo'),
])
def test_capability_errors_are_typed_in_failed_build(case, rule, subject):
    from unienv_sim import HostConfig, UnsupportedError

    outputs = {'rgb': {'variant': 'reference.bad', 'unknown': 'missing-backend'}.get(case)}
    if case == 'overlay':
        outputs = {'rgb_debug': 'overlay'}
    scene = SceneSpec(.02, cameras=[CameraSpec('view', (8, 8), Intrinsics(6, 6, 4, 4), outputs=outputs)])
    world = make_world(scene, physics='reference', device='cuda' if case == 'device' else None,
                       physics_host=HostConfig() if case == 'native' else None)
    if case == 'native':
        from unienv_sim import NativeElement

        world.scene.add(NativeElement('demo', 'reference', 'demo', callback=lambda ctx, element: None), owner='test')
    with pytest.raises(UnsupportedError) as exc:
        world.freeze_scene()
    item, = exc.value.items
    assert (item.rule_id, item.subject_id, item.category) == (rule, subject, 'refused')
    assert world.build_report()['fallbacks'] == [{**item.to_metadata(), 'outputs': []}]
    world.close()


def test_visual_material_fallback_is_not_reported_for_depth():
    from unienv_sim import ParityRule, ParityRules
    from unienv_sim.world.build_report import BuildReport

    material = ParityRules('material', (ParityRule('material.normal.drop', 'material.normal', 'dropped', 'omit'),))
    item = material.decide('material.normal.drop', 'entity/ball/face', role='render', consumer='renderer.gl')
    ledger = BuildReport()
    ledger.add(item)
    assert ledger.output_fallbacks('camera/p/rgb', consumers=['renderer.gl']) == ledger.records()
    assert not ledger.output_fallbacks('camera/p/depth', consumers=['renderer.gl'], appearance=False)


def _report_section(report):
    return {'test_backend': {'approximation_count': sum(row['category'] == 'approximated' for row in report['decisions'])}}


@pytest.mark.parametrize('hosted', [False, pytest.param(True, marks=pytest.mark.hosting)])
def test_backend_report_section_uses_client_ledger(monkeypatch, hosted):
    from dataclasses import replace

    from unienv_sim import HostConfig
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.plugins import registry

    original = registry.backends

    def backends():
        backends = original()
        status = backends['reference']
        backends['reference'] = replace(status, spec=replace(status.spec, report_sections=f'{__name__}:_report_section'))
        return backends

    monkeypatch.setattr(registry, 'backends', backends)
    scene = SceneSpec(.02, cameras=[CameraSpec('view', (8, 8), Intrinsics(6, 6, 4, 4),
                                            outputs={'rgb': None, 'depth': None, 'rgb_debug': 'overlay'})])
    # Hosted physics with a separate renderer: both routes must use the client-side ledger.
    world = make_world(scene, physics='reference', render='reference-camera',
                       physics_host=HostConfig() if hosted else None)
    try:
        initialize(world)
        report = world.build_report()
        assert report['test_backend'] == _report_section(report)['test_backend']
        assert report['test_backend']['approximation_count'] > 0
    finally:
        world.close()


def test_host_describe_reads_contract_not_report():
    from types import SimpleNamespace

    from unienv_sim.plugins import get_backend
    from unienv_sim.remote.endpoint import Endpoint, MainThread

    endpoint = Endpoint(get_backend('reference'), MainThread())
    endpoint.lease, endpoint.roles = 'lease', {'physics'}
    endpoint.obj = SimpleNamespace(state_space={}, index={}, _built_asset_scales={'block': 2.})
    # A contract refresh must not require assembling any build evidence.
    assert endpoint.dispatch('describe', ('lease',), {}) == ({}, {}, {'block': 2.})


def test_slot_refusal_reports_every_unsupported_slot():
    from unienv_sim import ObjectSlot, ObjectSpec, UnsupportedError
    from unienv_sim.conformance.scenes import asset

    box = asset('box.urdf')
    slots = [ObjectSlot(name, [ObjectSpec('box', box)], mode=mode)
             for name, mode in [('a', 'native'), ('b', 'park'), ('c', 'native')]]
    world = make_world(SceneSpec(.02, slots=slots), physics='reference')
    try:
        with pytest.raises(UnsupportedError, match="unsupported for 'a'") as refused:
            world.freeze_scene()
        assert [item.subject_id for item in refused.value.items] == ['slot/a', 'slot/c']
        assert [item['subject_id'] for item in world.build_report()['fallbacks']] == ['slot/a', 'slot/c']
    finally:
        world.close()


def test_slot_reports_use_ordered_adapter_declarations():
    from unienv_sim.plugins.capabilities import PhysicsCapabilities
    from unienv_sim.world.build_report import slot_decision

    caps = PhysicsCapabilities(adapter_rules=(('slot', 'park', 'slot.park.filtered', 'row-local isolation'),))
    a = slot_decision(caps, 'plug', 'blocks', 'park')
    b = slot_decision(caps, 'plug', 'blocks', 'reload')
    assert (a.rule_id, a.subject_id, a.consumer, a.role, a.category, a.detail) == (
        'slot.park.filtered', 'slot/blocks', 'plug:physics', 'physics', 'mapped', 'row-local isolation')
    assert (b.rule_id, b.subject_id, b.category, b.detail) == ('slot.reload', 'slot/blocks', 'exact', 'reload')


def test_adapter_report_preserves_slot_and_render_decision_order():
    from unienv_sim import ObjectSlot, ObjectSpec
    from unienv_sim.conformance.helpers import projection_scene
    from unienv_sim.conformance.scenes import asset, initialize

    scene = projection_scene('reference.points', ('depth', 'seg_link'))
    box = asset('box.urdf')
    scene.slots = [ObjectSlot('slot', [ObjectSpec('first', box), ObjectSpec('second', box)], mode='park')]
    world = make_world(scene, physics='reference', seed=5, num_envs=2)
    try:
        initialize(world)
        report = world.build_report()
        assert report['status'] == 'built'
        assert [(r['rule_id'], r['subject_id'], r['category'], r['consumer']) for r in report['decisions']] == [
            ('slot.park', 'slot/slot', 'approximated', 'reference:physics'),
            ('lighting.distant.drop', 'light/key', 'dropped', 'reference.points'),
            ('lighting.dome.uniform.drop', 'dome', 'dropped', 'reference.points'),
            ('lighting.background.color.drop', 'background', 'dropped', 'reference.points'),
        ]
        assert report['slots']['slot']['fallbacks'] == report['fallbacks'][:1]
    finally:
        world.close()
