"""Static option validation uses first-party spec files, never simulator imports."""
import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
from unienv_sim import PhysicsSpec, RenderSpec, SceneSpec, make_world
from unienv_sim.plugins import BackendSpec
from unienv_sim.world.native_options import (
    check_versions,
    read_schema,
    render_groups,
    resolve,
)


@pytest.fixture
def declared(monkeypatch):
    root = Path(__file__).resolve().parents[3] / 'packages'
    for package in root.glob('*/src'):
        monkeypatch.syspath_prepend(str(package))
    result = {}
    for name in ('mujoco', 'mjwarp', 'mjx', 'genesis', 'isaaclab', 'blender'):
        module = importlib.import_module(f'unienv_sim_{name}.spec')
        for item in vars(module).values():
            if isinstance(item, BackendSpec):
                result[item.name] = item
    return result


def test_family_merge_and_matching_field_rejection(declared):
    sections = {'mujoco': {'option': {'iterations': 20, 'noslip_iterations': 3}},
                'mjwarp': {'option': {'iterations': 11}}, 'other': {'irrelevant': 8}}
    groups, status = resolve(declared['mjwarp'], 'physics', sections)
    assert groups == {'option': {'iterations': 11, 'noslip_iterations': 3}}
    assert status == {'mujoco': 'applied', 'mjwarp': 'applied', 'other': 'not applied'}
    with pytest.raises(ValueError, match=r'mjx: native option option.noslip_iterations.*does not consume'):
        resolve(declared['mjx'], 'physics', sections)


@pytest.mark.parametrize(('value', 'match'), [({'bogus': 1}, 'unknown or unsupported field'),
    ({'iterations': True}, 'expected integer'), ({'iterations': 0}, 'minimum'),
    ({'gravity': [0, 0, -3]}, 'PhysicsSpec.gravity'), ({'timestep': 0.01}, 'top-level backend timestep'),
    ({'o_solref': [0.02]}, 'items'), ({'disableflags': ['bogus']}, 'expected one of')])
def test_validation(declared, value, match):
    with pytest.raises(ValueError, match=match):
        resolve(declared['mujoco'], 'physics', {'mujoco': {'option': value}})


def test_optional_enum_lists_all_valid_spellings(declared):
    with pytest.raises(ValueError, match=r"rigid.broadphase_traversal: expected one of .*sap.*all_vs_all.*None"):
        resolve(declared['genesis'], 'physics', {'genesis': {'rigid': {'broadphase_traversal': 'unknown'}}})


def test_adapter_group_is_explicit_and_validated(declared):
    spec = declared['mujoco']
    with pytest.raises(ValueError, match=r'mujoco.*misprint.*unknown or unsupported group'):
        resolve(spec, 'physics', {'mujoco': {'misprint': 3}})
    with pytest.raises(ValueError, match=r'mujoco.*unknown adapter.*misprint'):
        resolve(spec, 'physics', {'mujoco': {'adapter': {'misprint': 3}}})
    with pytest.raises(ValueError, match=r'mujoco.*substeps.*unknown or unsupported group'):
        resolve(spec, 'physics', {'mujoco': {'substeps': 2}})


def test_default_and_variant_settings_are_recordable(declared):
    sections = {'blender': {'cycles': {'samples': 8}, 'eevee': {'taa_render_samples': 32}},
                'blender.cycles': {'cycles': {'samples': 3}}, '*:render': {'view': {'exposure': 0.5}}}
    scene = SceneSpec(.02, render=RenderSpec(sections))
    restored = SceneSpec.from_dict(json.loads(json.dumps(scene.to_dict(), allow_nan=False)))
    cfgs, _ = render_groups(declared['blender'], restored.render.backends, ('cycles', 'eevee'))
    assert cfgs == {'cycles': {'cycles': {'samples': 3}, 'view': {'exposure': 0.5}},
                    'eevee': {'eevee': {'taa_render_samples': 32}, 'view': {'exposure': 0.5}}}


def test_schema_version_warning_is_process_local(declared, monkeypatch):
    from unienv_sim.world import native_options

    monkeypatch.setattr(native_options.metadata, 'version', lambda _: '77.1')
    with pytest.warns(RuntimeWarning, match=r'mujoco.*installed 77.1'):
        check_versions(declared['mujoco'])
    for spec in declared.values():
        schema = read_schema(spec.native_options_schema)
        assert schema['backend'] == spec.name and schema['versions']
        assert all(f['needs_rebuild'] and f['description'] for role in ('physics', 'render')
                   for group in schema.get(role, {}).values() for f in group.values())


def test_freeze_validates_before_native_import():
    subprocess.run([sys.executable, '-c', '''
import sys
from pathlib import Path
from unienv_sim import SceneSpec, PhysicsSpec, make_world
from unienv_sim.plugins import registry
sys.path.insert(0, sys.argv[1])
from unienv_sim_mujoco.spec import BACKEND
installed = registry.backends()
installed['mujoco'] = registry.BackendStatus(BACKEND, 'unienv-sim-mujoco', True)
registry.backends = lambda: installed
w = make_world(SceneSpec(.02, physics=PhysicsSpec(backends={'mujoco': {'option': {'gravity': [0, 0, -5]}}})), physics='mujoco')
try:
    w.freeze_scene()
except ValueError as exc:
    assert 'PhysicsSpec.gravity' in str(exc), exc
else:
    raise AssertionError('reserved option was accepted')
assert 'mujoco' not in sys.modules
''', str(Path(__file__).resolve().parents[2] / 'unienv-sim-mujoco/src')], check=True)


def test_build_provenance_marks_sections_for_another_backend():
    world = make_world(SceneSpec(.02, physics=PhysicsSpec(backends={'uninstalled': {'anything': 4}}),
                                 render=RenderSpec({'uninstalled': {'other': True}})), physics='reference')
    try:
        world.freeze_scene()
        build = world.build_report()['native_options']
        assert build['physics']['sections'] == build['render']['sections'] == {'uninstalled': 'not applied'}
        assert world.recorded_scene().metadata['native_options'] == build
    finally:
        world.close()


def test_constructor_options_record_as_grouped_scene_options():
    pytest.importorskip('mujoco')
    from unienv_sim.conformance.scenes import initialize

    world = make_world(SceneSpec(.02), physics='mujoco', options={'timestep': .002})
    try:
        initialize(world)
        scene = world.recorded_scene()
        assert scene.physics.backends['mujoco:physics'] == {'adapter': {'timestep': .002}}
        replay = make_world(scene, physics='mujoco')
        try:
            initialize(replay)
            assert replay.world_timestep == world.world_timestep
        finally:
            replay.close()
    finally:
        world.close()


@pytest.mark.parametrize('version', [None, 1])
def test_legacy_scene_document_replays_with_grouped_adapter_options(version):
    pytest.importorskip('mujoco')
    from unienv_sim.conformance.scenes import initialize

    # This is also the scene document shape embedded by the v1 recorder.
    document = {'control_dt': .02, 'physics': {'backends': {'mujoco:physics': {'timestep': .001}}}}
    if version is not None:
        document['schema_version'] = version
    with pytest.warns(DeprecationWarning, match=r"timestep.*\['adapter'\]") as warnings:
        scene = SceneSpec.from_dict(document)
    assert len(warnings) == 1
    assert document['physics']['backends']['mujoco:physics'] == {'timestep': .001}
    assert scene.to_dict()['schema_version'] == 2
    assert scene.physics.backends['mujoco:physics'] == {'adapter': {'timestep': .001}}
    world = make_world(scene, physics='mujoco')
    try:
        initialize(world)
        assert world.world_timestep == pytest.approx(.001)
        assert world.step() == pytest.approx(.001)
    finally:
        world.close()


def test_authored_flat_options_warn_once_and_v2_requires_groups():
    raw = {'mujoco': {'timestep': .002, 'threads': 1, 'option': {'iterations': 7}},
           'ovphysx': {'env_spacing': 3.}}
    with pytest.warns(DeprecationWarning, match=r"threads.*timestep.*\['adapter'\].*env_spacing") as warnings:
        physics = PhysicsSpec(backends=raw)
    assert len(warnings) == 1
    assert physics.backends['mujoco'] == {'adapter': {'timestep': .002, 'threads': 1}, 'option': {'iterations': 7}}
    assert raw['mujoco']['timestep'] == .002
    with pytest.raises(ValueError, match=r"move flat adapter settings.*\['adapter'\]"):
        SceneSpec.from_dict({'schema_version': 2, 'control_dt': .02, 'physics': {'backends': raw}})


def test_physics_constructor_deprecation_is_visible_under_default_filters(tmp_path, monkeypatch):
    monkeypatch.delenv('PYTHONWARNINGS', raising=False)
    script = tmp_path / 'author_scene.py'
    script.write_text('from unienv_sim import PhysicsSpec\n'
                      'PhysicsSpec(backends={"mujoco": {"timestep": .002, "threads": 1}})\n')
    run = subprocess.run([sys.executable, str(script)], check=True, capture_output=True, text=True)
    assert f'{script}:2: DeprecationWarning:' in run.stderr
    assert run.stderr.count('DeprecationWarning:') == 1 and "['adapter']" in run.stderr


def test_effective_native_options_returns_only_published_or_transport_evidence():
    from types import SimpleNamespace

    from unienv_sim.world.native_options import effective_native_options, publish

    adapter = SimpleNamespace()
    assert effective_native_options(adapter) == {}
    publish(adapter, "physics", {"pair": (1, 2)})
    assert effective_native_options(adapter) == {"physics": {"pair": [1, 2]}}
    adapter.read_native_options = lambda: {"render": {"gpu": 0}}
    assert effective_native_options(adapter) == {"render": {"gpu": 0}}


def test_native_option_range_is_checked_only_for_selected_fields(declared, monkeypatch):
    import warnings
    from unienv_sim.world import native_options

    spec = declared['mujoco']
    schema = {'versions': {'lib': '>=4.1,<4.3'}, 'physics': {'option': {
        'old': {'type': 'integer', 'requires': {'lib': '<4.2'}},
    }}}
    monkeypatch.setattr(native_options, 'read_schema', lambda _: schema)
    monkeypatch.setattr(native_options.metadata, 'version', lambda _: '4.2.0')
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        check_versions(spec)
    section = {'option': {'old': 3}}
    assert resolve(spec, 'physics', {'other': section})[0] == {}
    with pytest.raises(ValueError, match=r'option.old.*requires lib<4.2.*installed 4.2.0'):
        resolve(spec, 'physics', {'mujoco': section})
    # Hosted client still enforces value types without consulting its own simulator version.
    assert resolve(spec, 'physics', {}, overrides=section, check_requirements=False)[0] == section
    with pytest.raises(ValueError, match='expected integer'):
        resolve(spec, 'physics', {}, overrides={'option': {'old': 'bad'}}, check_requirements=False)
    monkeypatch.setattr(native_options.metadata, 'version', lambda _: '4.1.1')
    assert resolve(spec, 'physics', {}, overrides=section)[0] == section


@pytest.mark.parametrize('backend', ['mujoco', 'mjwarp', 'mjx'])
def test_mujoco_range_keeps_floor_options(declared, backend, monkeypatch):
    from unienv_sim.world import native_options

    spec = declared[backend]
    schema = read_schema(spec.native_options_schema)
    assert all(spec.verified_with[key] == value for key, value in schema['versions'].items())
    flags = schema['physics']['option']['enableflags']['items']['enum']
    assert 'primalnoslip' not in flags
    if backend == 'mjwarp':
        assert not {'ipc', 'speculative'}.intersection(flags)
        for key in ('disableactuator', 'fricmix', 'solmix'):
            assert schema['physics']['option'][key]['unsupported']
    sections = {backend: {'option': {'sdf_initpoints': 8}}}
    if backend == 'mjx':
        with pytest.raises(ValueError, match='does not consume'):
            resolve(spec, 'physics', sections)
        return
    monkeypatch.setattr(native_options.metadata, 'version', lambda _: '4.1.2')
    assert resolve(spec, 'physics', sections)[0]['option']['sdf_initpoints'] == 8
    monkeypatch.setattr(native_options.metadata, 'version', lambda _: '4.2.0')
    with pytest.raises(ValueError, match='sdf_initpoints: requires mujoco<4.2'):
        resolve(spec, 'physics', sections)
