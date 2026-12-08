import json
import subprocess
from types import SimpleNamespace

import numpy as np
import pytest
from unienv_sim.assets import _parity_runner as runner


def test_asset_interruption_does_not_leak_previous_result_or_stop_sweep(tmp_path, monkeypatch):
    paths = ['first.xml', 'timeout.xml', 'last.xml']
    monkeypatch.setattr(runner, '_files', lambda args: paths)
    requests = []

    def fake_process(command, log, timeout):
        assert timeout == 2
        from pathlib import Path

        request, result = map(Path, command[-2:])
        cfg = json.loads(request.read_text())
        assert 'paths' not in cfg and not result.exists()
        requests.append(cfg['path'])
        if cfg['path'] == 'timeout.xml':
            raise subprocess.TimeoutExpired(command, timeout)
        status = 'incomplete' if cfg['path'] == 'last.xml' else 'passed'
        result.write_text(json.dumps({'source': cfg['path'], 'backend': cfg['backend'], 'status': status, 'items': []}))

    monkeypatch.setattr(runner, '_run_process', fake_process)
    out = tmp_path / 'results.json'
    args = SimpleNamespace(samples=1, timeout=2, backends=['reference'], out=out, host_env=[], backend_device=[],
                           device='cpu', visuals=False, seed=0, require_coverage=True)
    assert runner.run(args) == 1
    assert requests == paths
    report = json.loads(out.read_text())
    assert report['failed'] == 0 and report['incomplete'] == 2
    assert [(r['source'], r['status']) for r in report['reports']] == list(zip(paths, ['passed', 'incomplete', 'incomplete']))


@pytest.mark.parametrize('extra_joint', ['', '<joint name="extra" type="slide"/>'])
def test_mjcf_scene_placement_is_distinguished_from_a_free_joint(tmp_path, extra_joint):
    pytest.importorskip('mujoco')
    from unienv_sim import Asset
    from unienv_sim.assets.ir import AssetIR

    path = tmp_path / 'scene.xml'
    path.write_text(f'''<mujoco><worldbody>
        <geom name="floor" type="plane" size="0 0 .05" friction=".42 .015 .003"
            solref=".03 .8" contype="0" conaffinity="2"/>
        <body name="mount">{extra_joint}<geom name="mount_box" type="box" size=".1 .1 .1"
            contype="8" conaffinity="4"/></body>
        <body name="robot" pos=".3 .2 .1"><freejoint name="base_position"/>
            <geom name="bumper" size=".07" contype="2" conaffinity="0"/>
            <body name="wrist"><joint name="hinge"/><geom size=".03" contype="4" conaffinity="0"/></body>
        </body>
    </worldbody></mujoco>''')
    asset = Asset.load(path)
    ir = AssetIR.from_dict(asset.ir.to_dict())
    floor = ir.links[0].collisions[0]
    assert floor.groups == ('mjcf:0/2',)
    assert floor.contact.backends['mujoco']['friction'] == (.42, .015, .003)
    assert floor.contact.backends['mujoco']['solref'] == (.03, .8)
    assert ('mjcf:0/2', 'mjcf:4/0') in ir.collision_filter.group_exclusions
    assert all(set(pair) != {'mjcf:0/2', 'mjcf:2/0'} for pair in ir.collision_filter.group_exclusions)
    if extra_joint:
        assert ir.scene_base is None
        return
    assert ir.scene_base == 'base_position'
    assert ir.scene_base_joint.origin.position == (.3, .2, .1)
    assert ir.mobile_links == {'robot', 'wrist'}
    assert ir.anchored_links == {'world', 'mount'}


def test_hull_distance_has_same_interior_and_exterior_semantics():
    scipy = pytest.importorskip('scipy.spatial')
    pytest.importorskip('trimesh')
    from unienv_sim.assets.loaded_parity import _signed_hull_distance

    verts = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)])
    points = np.array([[0, 0, 0], [1, 0, 0], [1, 0, 1], [2, 2, 0], [.5, .1, .3], [2, 0, 0]])
    np.testing.assert_allclose(_signed_hull_distance(points, verts, scipy.ConvexHull(verts)),
                               [-1, 0, 0, np.sqrt(2), -.5, 1])


def test_missing_coverage_only_fails_in_strict_mode(tmp_path, monkeypatch):
    from unienv_sim.assets.ir import AssetIR, Link
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances

    monkeypatch.setattr(runner, '_files', lambda args: ['unavailable.xml'])
    limitation = 'docs/backends/upstream/isaaclab.yaml:asset_parity.cooked_collision_pair_table'
    missing = True

    def audit(_, config, __):
        a = Audit(config['backend'], AssetIR('box', 'box', (Link('box'),)), ParityTolerances())
        a.item('collision_geometry', 'box', 'unavailable', cause='upstream_observation_unavailable',
               limitation=limitation)
        if missing:
            a.item('unexpected', 'box', 'unavailable', cause='native_observation_unavailable')
        return dict(a.result(), source=config['path'])

    monkeypatch.setattr(runner, '_run_asset', audit)
    args = SimpleNamespace(samples=1, timeout=2, backends=['reference'], out=tmp_path / 'out.json',
                           host_env=[], backend_device=[], device='cpu', visuals=False, seed=0, require_coverage=False)
    assert runner.run(args) == 0
    args.require_coverage = True
    assert runner.run(args) == 1
    report = json.loads(args.out.read_text())
    assert report['incomplete_causes'] == {'native_observation_unavailable': 1}
    assert report['documented_unavailable'] == {limitation: 1}

    missing = False
    assert runner.run(args) == 0
    report = json.loads(args.out.read_text())
    row, = report['reports']
    item, = row['items']
    assert row['status'] == 'passed_with_documented_gaps' and report['incomplete'] == 0
    assert item['status'] == 'unavailable' and item['coverage'] == 'documented_limitation'
    assert item['limitation'] == limitation

    from unienv_sim.assets._parity_triage import classify_build

    prefix = 'ValueError: mjx: cannot lower composed scene to the JAX implementation: '
    assert classify_build('mjx', prefix + '(mjtGeom.mjGEOM_CAPSULE, mjtGeom.mjGEOM_MESH) margin/gap not implemented.') == 'upstream'
    assert classify_build('mjx', prefix + '[<mjtTrn.mjTRN_BODY: 5>] not supported') == 'upstream'
    assert classify_build('mjx', prefix + 'undefined margin/gap not implemented') == 'unexplained'


@pytest.mark.skipif(__import__("sys").platform != "linux", reason="Linux SIGKILL parent-death integration")
def test_killing_supervisor_kills_active_worker(tmp_path):
    import os
    import signal
    import sys
    import time

    pid_file = tmp_path / "worker-pid"
    worker = """
import os, sys, time
from pathlib import Path
from unienv_sim._owned_process import arm_worker
arm_worker(os.getppid())
Path(sys.argv[1]).write_text(str(os.getpid()))
time.sleep(90)
"""
    supervisor = """
import sys
from unienv_sim.assets._parity_runner import _run_process
_run_process([sys.executable, '-c', sys.argv[1], sys.argv[2]], sys.stderr, 90)
"""
    with subprocess.Popen([sys.executable, "-c", supervisor, worker, str(pid_file)], start_new_session=True) as process:
        deadline = time.monotonic() + 10
        try:
            while not pid_file.exists() and time.monotonic() < deadline:
                time.sleep(.02)
            worker_pid = int(pid_file.read_text())
            os.killpg(process.pid, signal.SIGKILL)
            assert process.wait(timeout=3) == -signal.SIGKILL
            from pathlib import Path

            stat = Path(f"/proc/{worker_pid}/stat")
            deadline = time.monotonic() + 3
            while stat.exists() and time.monotonic() < deadline:
                try:
                    if stat.read_text().rsplit(")", 1)[1].lstrip().startswith("Z"):
                        break  # Reparented but exited, holding no resources.
                except FileNotFoundError:
                    break
                time.sleep(.02)
            else:
                assert not stat.exists(), "supervisor SIGKILL left the worker alive"
        finally:
            if process.poll() is None:
                process.kill()


@pytest.mark.skipif(__import__("os").name != "posix", reason="POSIX SIGTERM handler")
def test_sigterm_publishes_all_finished_pairs_since_last_snapshot(tmp_path):
    import signal
    import sys
    import time

    supervisor = """
import sys, time
from pathlib import Path
from types import SimpleNamespace
from unienv_sim.assets import _parity_runner as runner

root = Path(sys.argv[1])
runner.monotonic = lambda: 0  # force only the initial periodic snapshot
runner._files = lambda args: ['one', 'two', 'three', 'interrupted', 'unstarted']
def pair(tmp, config, env):
    path = config['path']
    if path == 'interrupted':
        (root / 'in-progress').touch()
        time.sleep(90)
    return dict(source=path, backend=config['backend'], status='passed', items=[])
runner._run_asset = pair
raise SystemExit(runner.run(SimpleNamespace(samples=1, timeout=2, backends=['reference'],
    out=root / 'report.json', host_env=[], backend_device=[], device='cpu',
    visuals=False, seed=0, require_coverage=True)))
"""
    out = tmp_path / "report.json"
    with subprocess.Popen([sys.executable, "-c", supervisor, str(tmp_path)]) as process:
        try:
            deadline = time.monotonic() + 10
            while not (tmp_path / "in-progress").exists():
                assert process.poll() is None and time.monotonic() < deadline
                time.sleep(.02)
            assert [r['source'] for r in json.loads(out.read_text())['reports']] == ['one']
            process.send_signal(signal.SIGTERM)
            assert process.wait(timeout=5) == 128 + signal.SIGTERM
        finally:
            if process.poll() is None:
                process.kill()
    report = json.loads(out.read_text())
    assert [r['source'] for r in report['reports']] == ['one', 'two', 'three']
    assert report['failed'] == report['incomplete'] == 0


def test_exclusions_need_input_evidence(tmp_path):
    from unienv_sim.assets._parity_triage import import_exclusion, mjcf_include_sites
    from unienv_sim.assets.convert import AssetError, Diagnostic

    stray = tmp_path / 'stray.xml'
    stray.write_text('<mujoco><worldbody><body childclass="typo"/></worldbody></mujoco>')
    error = AssetError('MJCF compile', (Diagnostic('error', 'MJCF_COMPILE_ERROR',
                                                  'unknown default class; load the top-level model for an include fragment'),))
    assert import_exclusion(stray, error, ()) == (None, None)
    assert runner._error(stray, 'mujoco', str(error), stage='import')['status'] == 'failed'
    main = tmp_path / 'main.xml'
    main.write_text('<mujoco><include file="stray.xml"/></mujoco>')
    sites = mjcf_include_sites([main, stray])
    nested = tmp_path / 'models' / 'sub.xml'
    nested.parent.mkdir()
    nested.write_text('<mujocoinclude><include file="stray.xml"/></mujocoinclude>')
    root = tmp_path / 'nested.xml'
    root.write_text('<mujoco><include file="models/sub.xml"/></mujoco>')
    assert mjcf_include_sites([root])[str(stray)] == [str(nested)]
    cause, evidence = import_exclusion(stray, error, sites[str(stray)])
    assert cause == 'non_standalone_candidate' and evidence == {'included_by': [str(main)]}
    assert runner._error(stray, 'mujoco', str(error), stage='import', cause=cause)['items'][0]['category'] is None
    keyframe = tmp_path / 'overlay.xml'
    keyframe.write_text('<mujoco><keyframe><key qpos="0 1"/></keyframe></mujoco>')
    assert import_exclusion(keyframe, error, ())[0] == 'non_standalone_candidate'
    keyframe.write_text('<mujoco><keyframe><key name="empty"/></keyframe></mujoco>')
    assert import_exclusion(keyframe, error, ()) == (None, None)
    keyframe.write_text('<mujoco><worldbody><body/></worldbody><keyframe><key qpos="0 1"/></keyframe></mujoco>')
    assert import_exclusion(keyframe, error, ()) == (None, None)
    overlay = tmp_path / 'actuators.xml'
    overlay.write_text('<mujoco><worldbody><site name="world"/></worldbody><actuator>'
                       '<general site="body" refsite="world"/></actuator></mujoco>')
    assert import_exclusion(overlay, error, ())[1] == {'unbound_transmission_references': ['site:body']}
    overlay.write_text('<mujoco><worldbody><site name="world"/></worldbody><actuator>'
                       '<general site="world"/></actuator></mujoco>')
    assert import_exclusion(overlay, error, ()) == (None, None)
    source = tmp_path / 'item.urdf'
    source.write_text('<robot name="item"><link name="body"><visual><geometry><mesh filename="body.obj"/>'
                      '</geometry></visual></link></robot>')
    error = AssetError('missing', (Diagnostic('error', 'MESH_NOT_FOUND', "could not resolve 'body.obj'"),))
    assert import_exclusion(source, error, ()) == ('asset_defect', {'missing_local_files': [str(tmp_path / 'body.obj')]})
    (tmp_path / 'body.obj').touch()
    assert import_exclusion(source, error, ()) == (None, None)
    assert runner._error(stray, 'mujoco', 'CUDA error: out of memory')['status'] == 'incomplete'


def test_only_empty_structural_mjcf_sections_are_fragments(tmp_path):
    from unienv_sim.assets._parity_triage import empty_mjcf_fragment
    from unienv_sim.assets.ir import AssetIR, Link, Provenance

    path = tmp_path / 'section.xml'
    provenance = Provenance(str(path), 'mjcf', '', 'test', '1')
    ir = AssetIR('test', 'link', (Link('link'),), provenance=provenance)
    path.write_text('<mujoco><default/></mujoco>')
    assert empty_mjcf_fragment(ir)
    path.write_text('<mujoco><worldbody/></mujoco>')
    assert not empty_mjcf_fragment(ir)


def test_regularized_response_requires_authored_rows_and_rejects_wrong_gain():
    from unienv_sim.assets.loaded_parity import (_compare_impedance, _contact_free, _explained_response,
                                                _regularized_response)

    rows = dict(jacobian=[[1., -1.]], resistance=[.5], friction_bounds=[None])
    assert _compare_impedance(rows, rows)['verified']
    assert not _compare_impedance(rows, dict(rows, resistance=[.6]))['verified']
    oracle = _regularized_response(rows, np.eye(2), np.zeros((2, 2)), np.zeros(2), np.ones((2, 1)))
    assert oracle is not None
    predicted = oracle(np.array([1., 0.]), .1)[0]
    assert predicted == pytest.approx(.06)
    assert _explained_response(.05, predicted, predicted, .002, .30)
    assert not _explained_response(.05, 1.3 * predicted, predicted, .002, .30)
    assert _contact_free({'active_contacts': 0})
    assert not _contact_free({'active_contacts': 1}) and not _contact_free(None)


def test_native_inertia_explanations_require_numeric_evidence():
    from unienv_sim.assets.ir import Box, CollisionGeom, Inertial, Link
    from unienv_sim.assets.loaded_parity import _newton_inertia_approximation, _unspecified_usd_inertia

    link = Link('base', Inertial(1.), collisions=(CollisionGeom('box', Box((1., 1., 1.))),))
    ref = np.diag([1e-8, .1, .1])
    calc = ref + np.eye(3) * (1e-7 - 1e-8 + 1e-6)
    model = {'newton_version': '1.6.1'}
    assert _newton_inertia_approximation(model, link, ref, calc)[0] == 'native_inertia_regularization'
    assert _newton_inertia_approximation(model, link, ref, calc * 1.3) is None
    opts = {'usd_mass_api': True, 'fixed_links': ['base']}
    assert _unspecified_usd_inertia(opts, link, np.zeros((3, 3)), np.eye(3)) is not None
    assert _unspecified_usd_inertia(opts, link, np.zeros((3, 3)), -np.eye(3)) is None
    assert _unspecified_usd_inertia(dict(opts, fixed_links=[]), link, np.zeros((3, 3)), np.eye(3)) is None


def test_reports_refuse_mixed_revisions(tmp_path):
    def row(commit):
        return dict(status='passed', items=[], audit_commit=commit)
    out = tmp_path / 'report.json'
    with pytest.raises(ValueError, match='different or unstamped commits'):
        runner._publish(out, [row('a'), row('b')])
    assert not out.exists()
    runner._publish(out, [row('a'), row('a')])
    assert json.loads(out.read_text())['audit_commit'] == 'a'


def test_physx_report_link_resolves_to_registered_probe():
    from pathlib import Path
    yaml = pytest.importorskip('yaml')
    import inspect
    from unienv_sim.assets import _loaded_model
    root = next(p for p in Path(__file__).resolve().parents if (p / 'docs/backends/upstream').is_dir())
    path = 'docs/backends/upstream/isaaclab.yaml'
    rows = yaml.safe_load((root / path).read_text())
    row, = [r for r in rows if r['feature'] == 'asset_parity.cooked_collision_pair_table']
    assert f'{path}:{row["feature"]}' in inspect.getsource(_loaded_model._isaac)
    assert row['rung'] == 'refused' and row['probe'] == 'test_isaaclab.py::test_physx_disposable_repx_reads_geometry_and_filter_membership'


def test_resume_keeps_completed_rows_and_runs_only_remaining_pairs(tmp_path, monkeypatch):
    from pathlib import Path

    paths = ['a.xml', 'b.xml']
    monkeypatch.setattr(runner, '_files', lambda _: paths)
    report = tmp_path / 'report.json'
    first = dict(source=paths[0], backend='reference', audit_commit='tip', status='passed', items=[])
    called = []

    def one(_tmp, config, _host):
        called.append(config['path'])
        return dict(first, source=config['path'])

    monkeypatch.setattr(runner, '_run_asset', one)
    args = SimpleNamespace(samples=1, timeout=2, backends=['reference'], out=report,
                           host_env=[], backend_device=[], device='cpu', visuals=False, seed=0,
                           require_coverage=True, completed=[first], snapshot_each_pair=True)
    assert runner.run(args) == 0
    assert called == ['b.xml']
    stored = json.loads(Path(report).read_text())
    assert stored['reports'] == [first, dict(first, source='b.xml')]
    args.completed = [first, first]
    with pytest.raises(ValueError, match='duplicate or unplanned'):
        runner.run(args)


@pytest.mark.parametrize(('ideal', 'measured', 'prediction', 'atol', 'rtol'), [
    (0., .002, .001, .005, 0.),  # Tight tolerance passes, but only a 2× improvement.
    (0., .020, .018, .004, 0.),  # Improvement passes, but fails atol/4.
    (0., .100, .090, 0., .20),  # Improvement passes, but fails rtol/4.
])
def test_native_response_needs_both_strict_tolerances_and_fourfold_improvement(ideal, measured, prediction, atol, rtol):
    from unienv_sim.assets.loaded_parity import _explained_response

    assert not _explained_response(ideal, measured, prediction, atol, rtol)


@pytest.mark.parametrize('dry_friction', [0., 1.])
def test_rigid_parity_probe_uses_noslip_only_for_authored_dry_friction(dry_friction):
    from unienv_sim import Asset
    from unienv_sim.assets import AssetIR, Inertial, Joint, Link
    from unienv_sim.assets.loaded_parity import _rigid_probe_options, run_loaded
    from unienv_sim.plugins import get_backend

    mujoco = pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')
    get_backend('mujoco')
    ir = AssetIR('slide', 'base', (Link('base'), Link('carriage', Inertial(1., inertia=(.01, .01, .01, 0, 0, 0)))),
                 (Joint('slide', 'prismatic', 'base', 'carriage', axis=(1., 0., 0.), friction=dry_friction),))
    options = _rigid_probe_options('mujoco', ir)
    assert _rigid_probe_options('mjx', ir) == {}
    model = mujoco.MjModel.from_xml_string(f'<mujoco><option gravity=".5 0 0" integrator="implicitfast"/>'
        f'<worldbody><body><joint type="slide" axis="1 0 0" frictionloss="{dry_friction}"/>'
        '<geom size=".1" mass="1"/></body></worldbody></mujoco>')
    data = mujoco.MjData(model)
    mujoco.mj_step(model, data)
    assert data.qvel[0] > 9e-5
    model.opt.noslip_iterations = options.get('option', {}).get('noslip_iterations', 0)
    mujoco.mj_resetData(model, data)
    mujoco.mj_step(model, data)
    if dry_friction:
        assert abs(data.qvel[0]) < 1e-10
    else:
        assert data.qvel[0] > 9e-5
    report = run_loaded(Asset(ir), 'mujoco', samples=1)
    assert report['evidence'].get('native_probe_options', {}) == options


@pytest.mark.parametrize('bad', [None, 'translation', 'scalar', 'orientation', 'norm'])
def test_sampled_fk_joint_readback_ignores_only_quaternion_signs(bad):
    from unienv_sim.assets.ir import AssetIR, Joint, Link
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _kinematics
    from unienv_sim.state import fields as f
    from unienv_sim.state.kinematics import body_poses_from_joints

    ir = AssetIR('quats', 'base', tuple(Link(n) for n in ('base', 'floating', 'ball', 'hinge')),
                 (Joint('free', 'floating', 'base', 'floating'), Joint('ball', 'spherical', 'floating', 'ball'),
                  Joint('hinge', 'revolute', 'ball', 'hinge')))
    root = np.array([[0., 0., 0., 1., 0., 0., 0.]])

    class World:
        def write_state(self, state):
            self.expected = state['asset'][f.JOINT_POS].copy()
            self.measured = self.expected.copy()
            self.measured[:, 3:11] *= -1  # Two independent valid sign choices.
            if bad == 'translation':
                self.measured[0, 0] += .1
            elif bad == 'scalar':
                self.measured[0, -1] += .1
            elif bad == 'orientation':
                self.measured[0, 3:7] = np.roll(self.measured[0, 3:7], 1)
            elif bad == 'norm':
                self.measured[0, 3:7] *= 2.

        def state(self):
            return {'asset': {f.JOINT_POS: self.measured,
                              f.BODY_POSE: body_poses_from_joints(ir, root, self.expected)}}

    a = Audit('test', ir, ParityTolerances())
    _kinematics(a, World(), 'asset', {f.ROOT_POSE: root}, 2, 0, lambda: None, {})
    report = a.result()
    assert report['checks']['joint_state'] == {('passed' if bad is None else 'failed'): 2}
    assert report['checks']['kinematics.orientation'] == {'passed': 8}


@pytest.mark.parametrize('count,identified,cooked_count,source,expected', [
    (34, True, 4, 'PhysX RepX', 'failed'),          # At most 64 faces and no vertex cap.
    (40, True, 4, 'PhysX RepX', 'approximated'),    # Polygon cap alone.
    (76, True, 4, 'PhysX RepX', 'approximated'),    # Both caps.
    (76, False, 4, 'PhysX RepX', 'failed'),         # A proximity match is not source identity.
    (76, True, 40, 'PhysX RepX', 'failed'),        # Cooked mesh itself exceeds the polygon cap.
    (76, True, 4, 'fallback', 'failed'),          # Only the terminal native observation qualifies.
])
def test_physx_cap_reports_measured_out_of_gate_loss(monkeypatch, count, identified, cooked_count, source, expected):
    pytest.importorskip('scipy')
    pytest.importorskip('trimesh')
    from unienv_sim.assets import loaded_parity as parity
    from unienv_sim.assets.ir import AssetIR, CollisionGeom, Link, Mesh

    def cloud(n):
        z = 1 - 2 * ((np.arange(n) + .5) / n)
        phi = np.arange(n) * np.pi * (3 - np.sqrt(5.))
        return np.column_stack((np.sqrt(1 - z*z) * np.cos(phi), np.sqrt(1 - z*z) * np.sin(phi), z))

    monkeypatch.setattr(parity, '_cloud', lambda *_: cloud(count))
    geom = CollisionGeom('authored', Mesh('unused.obj'), mesh_approximation='convex_hull')
    a = parity.Audit('isaaclab', AssetIR('hull', 'base', (Link('base', collisions=(geom,)),)), parity.ParityTolerances())
    shape = dict(type='convex_mesh', hull=cloud(cooked_count), position=(0., 0., 0.), quaternion=(1., 0., 0., 0.),
                 size=(), shape_path='/Asset/base/WeldedCollision0', original_name='C0_authored')
    if identified:
        shape['canonical_slot'] = 0
    parity._collisions(a, {'collision_source': source, 'geoms': {'base': [shape]}}, 0)
    assert [item['status'] for item in a.items] == [expected, expected]
    distance = a.items[1]
    assert distance['actual'] > distance['tolerance']['absolute'] == .001
    if expected == 'approximated':
        evidence = distance['explanation']
        assert evidence['canonical_vertices'] == count
        assert evidence['canonical_polygons'] == 2*count - 4
        assert evidence['cooked_vertices'] == 4 and evidence['cooked_polygons'] == 4
        assert evidence['signed_distance_m'] == distance['actual']
        assert evidence['native_shape'] == '/Asset/base/WeldedCollision0'
