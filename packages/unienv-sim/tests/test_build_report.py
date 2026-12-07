import json
from pathlib import Path

import numpy as np
import pytest

from unienv_sim import (Background, CameraSpec, DistantLight, DomeLight, Gradient, Intrinsics, Lighting, SceneSpec,
                        make_env, make_world)
from unienv_sim.world.capabilities import LightingCapabilities
from unienv_sim.world.light_texture import bake_gradient, generated_texture, reduce_texture, tint_texture
from unienv_sim.world.lighting import resolve
from unienv_sim.scene.sample import SceneSampler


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
        assert report['version'] == 1 and report['status'] == 'built'
        assert json.loads(json.dumps(report, allow_nan=False)) == report
        rgb = world.render_pipeline.output_metadata('view', 'rgb')
        depth = world.render_pipeline.output_metadata('view', 'depth')
        assert all(item in report['fallbacks'] for item in rgb['fallbacks'])
        assert {item['rule_id'] for item in rgb['fallbacks']} >= {'lighting.distant.drop'}
        assert not depth['fallbacks']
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
    from unienv_sim.assets._cache_store import prune

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path))
    gradient = Gradient()
    a = Path(bake_gradient(gradient, profile=('a',)))
    b = Path(bake_gradient(gradient, profile=('b',)))
    assert a != b and a == Path(bake_gradient(gradient, profile=('a',)))
    assert a.is_relative_to(tmp_path / 'derived' / 'lighting')
    assert a.read_bytes() == b.read_bytes()
    assert tint_texture(a, 'latlong', (1., .5, .25), profile=('a',)) != tint_texture(a, 'latlong', (1., .5, .25), profile=('b',))
    assert reduce_texture(a, profile=('a',)) == reduce_texture(b, profile=('b',))
    assert prune(max_size=0, root=tmp_path)['removed'] == 6
    assert not a.exists() and Path(bake_gradient(gradient, profile=('a',))).is_file()
