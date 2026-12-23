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
        assert 0 < timeout <= 2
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


def test_hull_distance_has_same_interior_and_exterior_semantics():
    scipy = pytest.importorskip('scipy.spatial')
    pytest.importorskip('trimesh')
    from unienv_sim.assets.loaded_parity import _signed_hull_distance

    verts = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)])
    points = np.array([[0, 0, 0], [1, 0, 0], [1, 0, 1], [2, 2, 0], [.5, .1, .3], [2, 0, 0]])
    np.testing.assert_allclose(_signed_hull_distance(points, verts, scipy.ConvexHull(verts)),
                               [-1, 0, 0, np.sqrt(2), -.5, 1])


def test_ovphysx_loaded_link_poses_flush_and_use_native_link_order():
    from unienv_sim.assets._loaded_model import link_poses

    # PhysX tensors use world-space xyz + xyzw, and native link order can
    # differ from the canonical order. Rebuild the pose only from the tensor.
    native = np.zeros((1, 2, 7))
    def forward():
        native[0] = [[12., 20., 30., 0., 1., 0., 0.], [11., 22., 33., 0., 0., 0., 1.]]

    body = SimpleNamespace(data=SimpleNamespace(body_link_pose_w=native))
    binding = SimpleNamespace(native=body, welded_static=False, scene_base=False,
                              index=SimpleNamespace(native_body_ids=[1, 0]))
    world = SimpleNamespace(backend_name='ovphysx', index={'asset': binding.index}, _rigids={'asset': binding},
                            native=SimpleNamespace(forward=forward), _origins=np.array([[10., 20., 30.]]))
    assert link_poses(world, 'asset') == [[[1., 2., 3., 1., 0., 0., 0.], [2., 0., 0., 0., 0., 1., 0.]]]
    binding.welded_static = True
    assert link_poses(world, 'asset') is None  # No canonical FK substitute.


def test_ovphysx_loaded_link_poses_do_not_certify_synthetic_scene_anchors(tmp_path):
    pytest.importorskip("mujoco")
    from dataclasses import replace

    from unienv_sim.assets import Asset
    from unienv_sim.assets._loaded_model import link_poses
    from unienv_sim.assets.ir import Frame
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _kinematics
    from unienv_sim.state import fields as f
    from unienv_sim.state.kinematics import body_poses_from_joints

    model = tmp_path / 'floating.xml'
    model.write_text('''<mujoco><worldbody>
      <geom name="curb" type="box" size=".05 .05 .05" pos=".5 0 .05"/>
      <body name="base" pos="0 0 .1"><freejoint name="floating"/><geom size=".03"/></body>
    </worldbody></mujoco>''')
    ir = Asset.load(model).ir
    assert ir.scene_base == 'floating' and ir.anchored_links == {'world'}
    ir = replace(ir, frames=(Frame('curb_frame', 'world'),))
    root = np.array([[0., 0., 0., 1., 0., 0., 0.]])
    raw = np.zeros((1, 1, 7))
    current = {f.ROOT_POSE: root}

    def write_state(state):
        current.update(state['asset'])

    def forward():
        mobile = body_poses_from_joints(ir, root, current[f.JOINT_POS])[:, 1]
        raw[:, 0] = mobile[:, [0, 1, 2, 4, 5, 6, 3]]

    def synthetic_poses():
        pytest.fail('the application pose helper synthesizes a world anchor')

    binding = SimpleNamespace(native=SimpleNamespace(data=SimpleNamespace(body_link_pose_w=raw)),
                              welded_static=False, scene_base=ir.scene_base_joint, link_poses=synthetic_poses,
                              index=SimpleNamespace(body_names=['world', 'base'], native_body_ids=[-1, 0]))
    world = SimpleNamespace(backend_name='ovphysx', index={'asset': binding.index}, _rigids={'asset': binding},
                            native=SimpleNamespace(forward=forward), _origins=np.zeros((1, 3)),
                            state=lambda: {'asset': current}, write_state=write_state)
    audit = Audit('ovphysx', ir, ParityTolerances())
    _kinematics(audit, world, 'asset', current, 2, 0, lambda: link_poses(world, 'asset'), {})
    result = audit.result()
    assert result['status'] == 'incomplete'
    assert result['checks']['kinematics.position'] == {'passed': 2}
    assert result['checks']['kinematics.orientation'] == {'passed': 2}
    assert [(i['subject'], i['status'], i['cause']) for i in result['items']] == [
        (name, 'unavailable', 'native_observation_unavailable')
        for _ in range(2) for name in ('world', 'curb_frame')]


def test_native_audit_has_bounded_budget(tmp_path, monkeypatch):
    backend, timeout = 'ovphysx', 150.
    monkeypatch.setattr(runner, 'monotonic', lambda: 0.)
    seen = []

    def blocked(command, log, timeout, **kwargs):
        seen.append(timeout)
        assert json.loads((tmp_path / 'request.json').read_text())['timeout'] == timeout
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(runner, '_run_process', blocked)
    result = runner._run_asset(tmp_path, dict(backend=backend, path='fixture.xml', timeout=timeout), None)
    assert seen == [timeout]
    assert result['status'] == 'incomplete' and result['items'][0]['cause'] == 'worker_timeout'


def test_missing_coverage_only_fails_in_strict_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, '_files', lambda args: ['unavailable.xml'])
    monkeypatch.setattr(runner, '_run_asset', lambda tmp, config, env: {
        'source': config['path'], 'backend': config['backend'], 'status': 'incomplete',
        'items': [{'status': 'unavailable', 'cause': 'observability'}],
    })
    args = SimpleNamespace(samples=1, timeout=2, backends=['reference'], out=tmp_path / 'out.json',
                           host_env=[], backend_device=[], device='cpu', visuals=False, seed=0, require_coverage=False)
    assert runner.run(args) == 0
    args.require_coverage = True
    assert runner.run(args) == 1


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


@pytest.mark.parametrize('backend', ['mujoco', 'mjwarp'])
def test_loaded_probe_resolution_for_bounded_fr3_servo_and_paired_fingers(tmp_path, backend):
    """FR3 joint-5 drive constants and the two coupled Franka-finger drives."""
    from unienv_sim import Asset
    from unienv_sim.assets.loaded_parity import run_loaded
    from unienv_sim.plugins import get_backend

    pytest.importorskip('mujoco')
    pytest.importorskip(f'unienv_sim_{backend}.spec')
    if backend == 'mjwarp' and not pytest.importorskip('torch').cuda.is_available():
        pytest.skip('MuJoCo Warp requires a CUDA device')
    get_backend(backend)
    model = tmp_path / 'bounded.xml'
    model.write_text('''<mujoco model="bounded">
      <compiler angle="radian"/><option integrator="implicitfast"/>
      <worldbody><body name="arm">
        <inertial pos="0 0 0" mass="1" diaginertia=".36 .36 .36"/>
        <joint name="fr3_joint5" axis="0 0 1" range="-2.9 2.9" frictionloss=".763" armature=".074"/>
        <body name="left_finger"><inertial pos="0 0 0" mass=".105" diaginertia=".01 .01 .01"/>
          <joint name="finger_joint1" type="slide" axis="0 1 0" range="0 .04"/>
        </body>
        <body name="right_finger"><inertial pos="0 0 0" mass=".105" diaginertia=".01 .01 .01"/>
          <joint name="finger_joint2" type="slide" axis="0 -1 0" range="0 .04"/>
        </body>
      </body></worldbody>
      <equality><joint joint1="finger_joint1" joint2="finger_joint2" solimp=".95 .99 .001" solref=".005 1"/></equality>
      <actuator>
        <position name="fr3_joint5" joint="fr3_joint5" kp="2000" kv="200" forcerange="-12 12"/>
        <position name="finger_joint1" joint="finger_joint1" kp="100" kv="10" ctrlrange="0 .04" forcerange="-100 100"/>
        <position name="finger_joint2" joint="finger_joint2" kp="100" kv="10" ctrlrange="0 .04" forcerange="-100 100"/>
      </actuator>
    </mujoco>''')
    report = run_loaded(Asset.load(model), backend, samples=4, seed=0)
    assert report['checks']['actuator_response'] == {'passed': 3}, report['items']
    evidence = report['evidence']['actuator_probe_resolution']
    for name, friction, effort_cap in [('fr3_joint5', .763, 12.), ('finger_joint1', 0., 100.), ('finger_joint2', 0., 100.)]:
        row = evidence[name]
        assert row['authored_friction'] == pytest.approx(friction)
        assert abs(row['initial_prediction']) <= report['tolerances']['response_velocity'] < abs(row['retry_prediction'])
        assert abs(row['retry_command_step']) <= .2 * effort_cap / (2000. if friction else 100.)


@pytest.mark.parametrize('dt,steps', [(.002, 4), (1 / 1020, 8)])
def test_slow_paired_slides_compare_all_coordinates_at_first_resolved_horizon(tmp_path, dt, steps):
    from unienv_sim import Asset
    from unienv_sim.assets.loaded_parity import run_loaded

    pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')
    path = tmp_path / 'paired.xml'
    path.write_text('''<mujoco model="paired"><option integrator="implicitfast"/>
      <default><joint type="slide" armature="5" damping="1400" range="0 .04"/>
        <position kp="20000" forcerange="-70 70" ctrlrange="0 .04"/></default>
      <worldbody><body name="hand">
        <body name="left"><joint name="a" axis="0 1 0"/>
          <inertial pos="0 0 0" mass=".015" diaginertia=".001 .001 .001"/></body>
        <body name="right"><joint name="b" axis="0 -1 0"/>
          <inertial pos="0 0 0" mass=".015" diaginertia=".001 .001 .001"/></body>
      </body></worldbody>
      <equality><joint joint1="a" joint2="b" solimp=".999 .999 .001" solref=".005 1"/></equality>
      <actuator><position name="left" joint="a"/><position name="right" joint="b"/></actuator>
    </mujoco>''')
    report = run_loaded(Asset.load(path), 'mujoco', device='cpu', physics_options={'timestep': dt})
    assert report['checks']['actuator_response'] == {'passed': 2}, report['items']
    for name in ('left', 'right'):
        row = report['evidence']['actuator_probe_horizon'][name]
        assert row['steps'] == steps and row['horizon_s'] == pytest.approx(dt * steps)
        assert row['first_native_ratio'] <= 1. and min(row['native_ratio'], row['reference_ratio']) >= 2.
        assert len(row['expected']) == len(row['actual']) == 2


@pytest.mark.parametrize('dt,cap', [(.001, 25), (.005, 10)])
def test_actuator_hold_never_passes_a_subthreshold_plateau_or_skips_a_disagreement(dt, cap):
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _held_response

    def rollout(driven, steps):
        for n in range(1, steps + 1):
            ref = np.array([min(n, 5) * .001, 0.]) if driven else np.zeros(2)
            native = np.minimum(ref, .0039) if plateau else np.array([ref[0], .005 if driven and n == 4 else 0.])
            yield ref, native

    for plateau, verdict in [(True, 'unavailable'), (False, 'failed')]:
        ir = SimpleNamespace(links=(), joints=(), frames=(), actuators=())
        audit = Audit('mujoco', ir, ParityTolerances())
        _held_response(audit, 'drive', dt, .001, rollout, driven=None, soft=True)
        assert audit.items[0]['status'] == verdict
        row = audit.evidence['actuator_probe_horizon']['drive']
        assert row['steps'] == (cap if plateau else 4)
        assert row['horizon_s'] <= .05


@pytest.mark.parametrize('bias,cap,stuck', [(0., 1., True), (1.5, 2.5, False)])
def test_loaded_probe_deadband_requires_native_effort_and_rest(tmp_path, bias, cap, stuck):
    from unienv_sim import Asset
    from unienv_sim.assets import loaded_parity

    pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')
    model = tmp_path / 'deadband.xml'
    model.write_text(f'''<mujoco model="deadband"><option integrator="implicitfast"/>
      <worldbody><body><joint name="slide" type="slide" frictionloss="1" range="-1 1"/>
        <geom size=".1" mass="2" contype="0" conaffinity="0"/></body></worldbody>
      <actuator><general name="drive" joint="slide" gainprm="50" biastype="affine"
        biasprm="{bias} -50 0" forcerange="-{cap} {cap}"/></actuator>
    </mujoco>''')
    report = loaded_parity.run_loaded(Asset.load(model), 'mujoco', device='cpu')
    row = report['evidence']['actuator_probe_resolution']['drive']
    assert ('native_deadband' in row) is stuck
    if stuck:
        assert report['status'] == 'incomplete'
        assert 'actuator_probe_horizon' not in report['evidence']
        item, = [item for item in report['items'] if item['check'] == 'actuator_response']
        assert item['status'] == 'unavailable' and item['category'] == 'approximated'
        deadband = row['native_deadband']
        assert deadband['native_effort_delta'] == pytest.approx(.2)
        assert 0. < deadband['native_effort_delta'] < deadband['native_friction']
        assert abs(deadband['baseline_velocity']) <= 1e-6 and abs(deadband['native_velocity']) <= 1e-6
    else:
        # The bias has already overcome friction. The measured and predicted
        # *differences* both clear 2x resolution at 42 ms, not before.
        assert report['status'] == 'passed'
        hold = report['evidence']['actuator_probe_horizon']['drive']
        assert hold['steps'] == 21 and hold['horizon_s'] == pytest.approx(.042)
        assert hold['first_native_ratio'] < 1. and min(hold['reference_ratio'], hold['native_ratio']) >= 2.
        assert hold['actual'] == pytest.approx(hold['expected'])
    before, wrong = {'effort': [0.]}, {'effort': [0.], 'friction': [1.]}
    assert loaded_parity.measured_deadband(before, wrong, 0, .2, 1., 0., 0., 0.) is None
    assert loaded_parity.measured_deadband(before, None, 0, .2, 1., 0., 0., 0.) is None


@pytest.mark.parametrize('mass,canonical_gain,native_gain,cap,canonical_friction,native_friction,expected', [
    (1.4, 2000, 2000, 12, .763, 2., 'failed'),
    (4., 50, 5000, 100, 0., 0., 'failed'),
    (1.4, 2000, 1, 12, .763, .763, 'failed'),
])
def test_loaded_probe_checks_both_native_and_oracle_resolution(tmp_path, mass, canonical_gain, native_gain, cap,
                                                               canonical_friction, native_friction, expected):
    from unienv_sim import Asset
    from unienv_sim.assets.loaded_parity import run_loaded

    pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')
    canonical, native = (tmp_path / f'{name}.xml' for name in ('canonical', 'native'))
    for path, gain, friction in [(canonical, canonical_gain, canonical_friction), (native, native_gain, native_friction)]:
        path.write_text(f'''<mujoco model="resolution"><worldbody><body name="link">
        <joint name="slide" type="slide" axis="1 0 0" range="-1 1" frictionloss="{friction}"/>
        <geom size=".1" mass="{mass}" contype="0" conaffinity="0"/>
        </body></worldbody><actuator><position name="drive" joint="slide" kp="{gain}" forcerange="-{cap} {cap}"/>
        </actuator></mujoco>''')
    asset = Asset.load({'*': canonical, 'mujoco:physics': native}, strict=False,
                       strict_sources={'mujoco:physics': False})
    report = run_loaded(asset, 'mujoco', device='cpu', samples=1, seed=0)
    if canonical_friction != native_friction:
        failure, = [i for i in report['items'] if i['check'] == 'joint_friction']
        assert failure['status'] == 'failed'
        assert failure['expected'] == [canonical_friction] * 2
        assert failure['actual'] == [native_friction] * 2
    assert report['status'] == 'failed'
    item, = [item for item in report['items'] if item['check'] == 'actuator_response']
    assert item['status'] == expected
    threshold = report['tolerances']['response_velocity']
    if canonical_friction != native_friction:
        # The higher friction used to leave the one-step response unresolved.
        hold = report['evidence']['actuator_probe_horizon']['drive']
        assert hold['first_native_ratio'] < 1. and hold['steps'] == 8
        assert abs(item['expected']) > abs(item['actual']) >= 2 * threshold
    elif native_gain > canonical_gain:
        assert abs(item['expected']) < threshold < abs(item['actual'])
    else:
        assert abs(item['actual']) < threshold < abs(item['expected'])
        if expected == 'failed':
            assert item['actual'] == pytest.approx(0., abs=1e-6)


@pytest.fixture
def parallel_slides(tmp_path):
    model = tmp_path / 'parallel_slides.xml'
    model.write_text('''<mujoco model="parallel_slides"><worldbody><body name="base">
      <body name="left"><joint name="q1" type="slide" axis="1 0 0" range="0 .5"/>
        <inertial pos="0 0 0" mass=".005" diaginertia=".01 .01 .01"/></body>
      <body name="right"><joint name="q2" type="slide" axis="1 0 0" range="-.5 .5"/>
        <inertial pos="0 0 0" mass=".005" diaginertia=".01 .01 .01"/></body>
    </body></worldbody><equality>
      <connect name="loop" body1="left" body2="right" anchor="0 0 0" solimp=".9999 .9999 .001" solref=".005 1"/>
    </equality><actuator><motor name="drive" joint="q1"/></actuator></mujoco>''')
    return model


@pytest.mark.parametrize('value', ['[]', '{"nowhere": {}}', '{"mujoco": null}', '{"mujoco": {"timestep": 0}}',
                                   '{"mujoco": {"option": {"timestep": 0.1}}}', '{"mujoco": {"bogus": 1}}',
                                   '{"mujoco": {"option": {"bad": 5}}}', '{"mujoco": {}, "mujoco": {}}'])
def test_invalid_parity_physics_options(value):
    pytest.importorskip('unienv_sim_mujoco.spec')
    with pytest.raises(ValueError):
        runner._physics_options(value, ('mujoco',))


@pytest.mark.parametrize('hosted', [False, True])
def test_custom_parity_cli_clock_reference_and_receipt(tmp_path, parallel_slides, hosted):
    from hashlib import sha256
    import sys

    pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')
    out = tmp_path / 'receipt.json'
    options = {'mujoco': {'adapter': {'timestep': .004}, 'option': {'cone': 'elliptic', 'impratio': 7,
                           'iterations': 90, 'ls_iterations': 45, 'disableflags': ['multiccd']}}}
    text = json.dumps(options)
    path = tmp_path / 'profile.json'
    path.write_text(text)
    command = [sys.executable, '-m', 'unienv_sim', 'assets', 'parity', '--source', str(parallel_slides),
               '--out', str(out), '--backends', 'mujoco', '--device', 'cpu',
               '--physics-options', str(path) if hosted else text]
    if hosted:
        command.extend(['--host-python', f'mujoco={sys.executable}'])
    subprocess.run(command, check=True)
    payload = json.loads(out.read_text())
    row, = payload['reports']
    for receipt, expected in ((payload, options), (row, options['mujoco'])):
        assert receipt['options'] == 'custom' and receipt['physics_options'] == expected
        canonical = json.dumps(expected, sort_keys=True, separators=(',', ':')).encode()
        assert receipt['physics_options_sha256'] == sha256(canonical).hexdigest()
    evidence = row['evidence']
    clock = evidence['timestep']
    assert clock['mode'] == 'custom' and clock['control_dt_s'] == .012
    readback = evidence['timestep_after_probe']['solver_readback']
    assert readback == evidence['transient_oracle']['reference_solver'] == clock['solver_readback']
    assert readback == {'timestep': .004, 'cone': 'elliptic', 'impratio': 7, 'iterations': 90,
                        'ls_iterations': 45, 'tolerance': 1e-8, 'enable_multiccd': False}


def test_custom_parity_does_not_substitute_a_one_step_oracle(parallel_slides):
    pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')
    from unienv_sim import Asset
    from unienv_sim.assets.loaded_parity import run_loaded

    report = run_loaded(Asset.load(parallel_slides), 'mujoco', device='cpu', physics_options={'substeps': 2})
    assert report['status'] == 'incomplete'
    assert report['checks']['equality_parameters'] == {'unavailable': 1}
    assert 'multiple native substeps' in report['evidence']['transient_oracle']['reason']


def test_newton_custom_oracle_floor_and_unrepresentable_options():
    mj = pytest.importorskip('mujoco')
    from unienv_sim.assets._soft_equality_probe import _reference_options, ProbeUnavailable

    request = {'solver': {'cone': 'elliptic', 'enable_multiccd': True, 'tolerance': 1e-8}}
    opt = _reference_options(mj, None, 'isaaclab-newton', .00202, request)
    assert opt.tolerance == 1e-6 and request['solver']['tolerance'] == 1e-8
    assert opt.cone == mj.mjtCone.mjCONE_ELLIPTIC and not opt.disableflags & mj.mjtDisableBit.mjDSBL_MULTICCD
    with pytest.raises(ProbeUnavailable, match='solver.njmax'):
        _reference_options(mj, None, 'isaaclab-newton', .00202, {'solver': {'njmax': 500}})


def test_loaded_point_loop_projects_response_and_detects_a_missing_native_constraint(tmp_path, monkeypatch, parallel_slides):
    from unienv_sim import Asset, HostConfig
    from unienv_sim.assets.loaded_parity import run_loaded

    pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')
    from unienv_sim_mujoco import model as runtime_model
    from unienv_sim_mujoco.world import MujocoWorld

    model = parallel_slides
    asset = Asset.load(model)
    assert asset.ir.loop_closures[0].solver_parameters.solref == (.005, 1.)
    report = run_loaded(asset, 'mujoco', device='cpu', samples=2, seed=0)
    assert report['checks']['actuator_response'] == {'passed': 1}, report['items']
    assert report['checks']['closed_chain_sustained'] == {'passed': 1}, report['items']
    evidence = report['evidence']
    oracle = evidence['transient_oracle']
    assert oracle['mode'] == 'canonical_mjcf_soft_equality', oracle
    assert oracle['canonical_sources'][0]['files'][model.name] == asset.ir.provenance.source_hash
    assert oracle['timestep_s'] == .002 and oracle['mujoco_version']
    assert evidence['timestep'] == {'mode': 'mjcf_effective', 'timestep_s': .002, 'control_dt_s': .01,
                                    'world_timestep_s': .002, 'world_subtimestep_s': .002,
                                    'native_timestep_s': .002, 'native_subtimestep_s': .002}
    assert evidence['hard_tangent_transient']['actuator_response']['drive']['within_tolerance']
    selected = evidence['actuator_probe_sampling']['selected']
    assert selected['canonical']['active_pairs'] == selected['native']['active_pairs'] == 0
    fit = selected['point_loops']
    assert fit['max_anchor_residual_m'] < 1e-8
    assert (fit['jacobian_rank'], fit['independent_dofs']) == (1, 1)
    assert evidence['actuator_probe_q'] == pytest.approx([.125, .125])

    hosted = run_loaded(asset, 'mujoco', device='cpu', samples=2, seed=0, host=HostConfig())
    assert hosted['status'] == 'passed', hosted['items']
    assert hosted['evidence']['transient_oracle']['construction'] == 'plain_mujoco_pinned_files'
    assert hosted['checks']['equality_parameters'] == {'passed': 1}
    assert hosted['evidence']['timestep'] == evidence['timestep']

    # An included authored step need not divide the nominal control interval.
    clock = tmp_path / 'clock.xml'
    clock.write_text('<mujocoinclude><option timestep=".004"/></mujocoinclude>')
    timed = tmp_path / 'timed.xml'
    timed.write_text(model.read_text().replace('<worldbody>', '<include file="clock.xml"/><worldbody>', 1))
    for _ in range(2):  # metadata survives the native import cache hit
        timed_report = run_loaded(Asset.load(timed), 'mujoco', device='cpu', samples=2, seed=0)
        timing = timed_report['evidence']['timestep']
        assert timing == {'mode': 'mjcf_effective', 'timestep_s': .004, 'control_dt_s': .012,
                          'world_timestep_s': .004, 'world_subtimestep_s': .004,
                          'native_timestep_s': .004, 'native_subtimestep_s': .004}
        assert timed_report['evidence']['transient_oracle']['timestep_s'] == .004
        assert timed_report['status'] == 'passed', timed_report['items']
    with monkeypatch.context() as patch:
        compile_timed = MujocoWorld._compile_physics
        def wrong_clock(self, native):
            # Fault only in the solver, after the wrapper chose its schedule.
            assert self.world_timestep == self.world_subtimestep == native.opt.timestep == .004
            native.opt.timestep = .0044
            return compile_timed(self, native)

        patch.setattr(MujocoWorld, '_compile_physics', wrong_clock)
        retimed = run_loaded(Asset.load(timed), 'mujoco', device='cpu', samples=2, seed=0)
    assert retimed['status'] == 'incomplete', retimed['items']
    assert retimed['checks'] == {'physics_timestep': {'unavailable': 1}}
    assert 'loaded solver step 0.0044 s' in retimed['items'][0]['detail']
    assert retimed['evidence']['timestep']['world_timestep_s'] == .004
    assert retimed['evidence']['timestep']['native_timestep_s'] == .0044

    # The source-effective step follows the compiler for either unique
    # nested include. Changing a missing candidate must invalidate the
    # import cache; when both exist the asset is no longer auditable.
    import mujoco
    from unienv_sim.assets._probe_clock import ProbeClock
    from unienv_sim.assets.convert import AssetError

    nested = tmp_path / 'nested'
    nested.mkdir()
    (nested / 'l1.xml').write_text('<mujocoinclude><include file="clock.xml"/></mujocoinclude>')
    competing = nested / 'clock.xml'
    saved = timed.read_text()
    timed.write_text(saved.replace('file="clock.xml"', 'file="nested/l1.xml"'))
    assert ProbeClock.source(Asset.load(timed)).timestep_s == .004
    competing.write_text('<mujocoinclude><option timestep=".002"/></mujocoinclude>')
    assert mujoco.MjModel.from_xml_path(str(timed)).opt.timestep == .004
    with pytest.raises(AssetError, match='Ambiguous MJCF include'):
        Asset.load(timed)
    clock.unlink()
    assert ProbeClock.source(Asset.load(timed)).timestep_s == .002

    # The independent soft oracle does not authorize a contact-contaminated
    # transient, even if the same-q canonical and native screens are empty.
    from unienv_sim.assets import loaded_parity
    with monkeypatch.context() as patch:
        patch.setattr(loaded_parity, 'stepped_contact_evidence',
                      lambda *_: {'engine': 'mujoco', 'active_contacts': 1})
        contact = run_loaded(asset, 'mujoco', device='cpu', samples=2, seed=0)
    assert contact['status'] == 'incomplete', contact['items']
    assert contact['checks']['actuator_response'] == {'unavailable': 1}
    assert contact['checks']['equality_parameters'] == {'passed': 1}
    assert any(item['cause'] == 'coverage' and 'baseline step' in item['detail'] for item in contact['items'])

    # Change the loader shared by the runtime attachment paths, upstream of
    # the compiled model. The pinned files and imported IR have not changed.
    native_spec = runtime_model.native_spec
    def faulty_loader(path):
        spec = native_spec(path)
        for equality in spec.equalities:
            equality.solref[0] *= 10
        return spec

    with monkeypatch.context() as patch:
        patch.setattr(runtime_model, 'native_spec', faulty_loader)
        broken = run_loaded(asset, 'mujoco', device='cpu', samples=2, seed=0)
    item, = (i for i in broken['items'] if i['check'] == 'equality_parameters')
    assert item['status'] == 'failed'
    assert item['expected']['loop']['eq_solref'][0] == .005
    assert item['actual']['loop']['eq_solref'][0] == .05

    # Reopen via the disk cache after verifying the unchanged include. Editing
    # only that include must not silently replace both sides of the comparison.
    root, equality = tmp_path / 'with_include.xml', tmp_path / 'eq.xml'
    pre, tail = model.read_text().split('<equality>', 1)
    xml, post = tail.split('</equality>', 1)
    root.write_text(pre + '<include file="eq.xml"/>' + post)
    equality.write_text('<mujocoinclude><equality>' + xml + '</equality></mujocoinclude>')
    included = Asset.load(root)
    included_report = run_loaded(included, 'mujoco', device='cpu', samples=2, seed=0)
    assert included_report['status'] == 'passed', included_report['items']
    assert 'eq.xml' in included_report['evidence']['transient_oracle']['canonical_sources'][0]['files']
    included = Asset.load(root)
    equality.write_text(equality.read_text().replace('solref=".005 1"', 'solref=".05 1"'))
    broken = run_loaded(included, 'mujoco', device='cpu', samples=2, seed=0)
    item, = (i for i in broken['items'] if i['check'] == 'equality_parameters')
    assert item['status'] == 'failed' and 'dependency changed after import: eq.xml' in item['detail']
    assert broken['evidence']['transient_oracle']['mode'] == 'hard_tangent'

    unnamed = tmp_path / 'unnamed.xml'
    unnamed.write_text(model.read_text().replace('<motor name="drive"', '<motor').replace('<joint name="q2"', '<joint'))
    anonymous = run_loaded(Asset.load(unnamed), 'mujoco', device='cpu', samples=2, seed=0)
    assert anonymous['status'] == 'passed', anonymous['items']
    oracle = anonymous['evidence']['transient_oracle']
    assert '__mj_joint_1' in oracle['joint_order']
    assert '__mj_actuator_0' in oracle['responses']['actuator_response']

    # Release-manifest dependency checks are for eligible soft oracles only.
    # An unpinned include does not make an untuned hard-tangent audit inexact.
    from unienv_sim.assets.ir import file_hash
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({'sources': {'*': root.name}, 'hashes': {root.name: file_hash(root)}}))
    tuned_package = Asset.load(manifest)
    from unienv_sim.assets._soft_equality_probe import reference
    audit = SimpleNamespace(evidence={})
    assert reference(audit, tuned_package, None, SimpleNamespace(backend_name='genesis'), 'asset', None, host=None) is None
    assert audit.evidence['transient_oracle']['mode'] == 'hard_tangent'
    assert reference(audit, tuned_package, SimpleNamespace(world_timestep=.005),
                     SimpleNamespace(backend_name='mujoco'), 'asset', None, host=None) is None
    equality.write_text(equality.read_text().replace(' solimp=".9999 .9999 .001" solref=".05 1"', ''))
    untuned = run_loaded(Asset.load(manifest), 'mujoco', device='cpu', samples=2, seed=0)
    assert 'equality_parameters' not in untuned['checks'], untuned['items']
    assert untuned['evidence']['transient_oracle']['mode'] == 'hard_tangent'

    # Disable the loaded equality without weakening the canonical IR. A light
    # follower or a second fault in the drive can hide the missing loop if
    # only the driven speed is checked.
    compile_physics = MujocoWorld._compile_physics
    set_targets = MujocoWorld.set_actuator_targets
    original = model.read_text()
    for mass, scale in ((.005, 1.), (.0005, 1.), (.005, .5)):
        head, tail = original.rsplit('mass=".005"', 1)
        model.write_text(f'{head}mass="{mass}"{tail}')
        with monkeypatch.context() as patch:
            def missing_loop(self, native):
                native.eq_active0[:] = 0
                return compile_physics(self, native)

            def scaled_targets(self, entity, kind, target, **kwargs):
                return set_targets(self, entity, kind, scale * target, **kwargs)

            patch.setattr(MujocoWorld, '_compile_physics', missing_loop)
            patch.setattr(MujocoWorld, 'set_actuator_targets', scaled_targets)
            broken = run_loaded(Asset.load(model), 'mujoco', device='cpu', samples=2, seed=0)
        assert broken['checks']['actuator_response'] == {'failed': 1}, broken['items']
        assert broken['checks']['closed_chain_sustained'] == {'failed': 1}, broken['items']
        assert broken['checks']['equality_parameters'] == {'failed': 1}, broken['items']
        item, = (i for i in broken['items'] if i['check'] == 'actuator_response')
        assert item['expected'][1] > .002
        assert item['actual'][1] == 0. and item['actual'][0] > 0.

    model.write_text(original.replace('range="-.5 .5"', 'range="-.5 .5" stiffness="1" springref=".25"'))
    asset = Asset.load(model)
    report = run_loaded(asset, 'mujoco', device='cpu', samples=2, seed=0)
    assert report['checks']['passive_spring_preload'] == {'passed': 1}, report['items']
    assert report['checks']['closed_chain_sustained'] == {'passed': 2}, report['items']

    def missing_spring(self, native):
        native.jnt_stiffness[:] = 0.
        return compile_physics(self, native)

    with monkeypatch.context() as patch:
        patch.setattr(MujocoWorld, '_compile_physics', missing_spring)
        broken = run_loaded(asset, 'mujoco', device='cpu', samples=2, seed=0)
    assert broken['checks']['actuator_response'] == {'passed': 1}, broken['items']
    assert broken['checks']['passive_spring_preload'] == {'failed': 1}, broken['items']
    assert broken['evidence']['closed_chain_sustained']['asset']['status'] == 'failed', broken['items']
    item, = (i for i in broken['items'] if i['check'] == 'passive_spring_preload')
    assert min(item['expected']) > .02 and item['actual'] == pytest.approx([0., 0.], abs=1e-10)

    for field, authored, altered in (('eq_solref', .005, .05), ('eq_solimp', .9999, .1)):
        with monkeypatch.context() as patch:
            def softer_equality(self, native):
                getattr(native, field)[0, 0] = altered
                return compile_physics(self, native)

            patch.setattr(MujocoWorld, '_compile_physics', softer_equality)
            broken = run_loaded(asset, 'mujoco', device='cpu', samples=2, seed=0)
        item, = (i for i in broken['items'] if i['check'] == 'equality_parameters')
        assert item['status'] == 'failed'
        expected, = item['expected'].values()
        actual, = item['actual'].values()
        assert expected[field][0] == authored and actual[field][0] == altered

    # A coupling-only system uses the same oracle if the canonical MJCF
    # explicitly declares tuning, even when it spells the native defaults.
    model.write_text(original.replace('<connect name="loop" body1="left" body2="right" anchor="0 0 0" '
        'solimp=".9999 .9999 .001" solref=".005 1"/>',
        '<joint name="ratio" joint1="q2" joint2="q1" polycoef="0 1 0 0 0" solref=".02 1"/>'))
    asset = Asset.load(model)
    assert asset.ir.couplings[0].solver_parameters is None
    report = run_loaded(asset, 'mujoco', device='cpu', samples=2, seed=0)
    assert report['status'] == 'passed', report['items']
    assert report['evidence']['transient_oracle']['mode'] == 'canonical_mjcf_soft_equality'
    undeclared = tmp_path / 'undeclared.xml'
    undeclared.write_text(model.read_text().replace(' solref=".02 1"', ''))
    report = run_loaded(Asset.load(undeclared), 'mujoco', device='cpu', samples=2, seed=0)
    assert report['evidence']['transient_oracle']['mode'] == 'hard_tangent'

    def wrong_ratio(self, native):
        native.eq_data[0, 1] *= 2
        return compile_physics(self, native)

    monkeypatch.setattr(MujocoWorld, '_compile_physics', wrong_ratio)
    broken = run_loaded(asset, 'mujoco', device='cpu', samples=2, seed=0)
    item, = (i for i in broken['items'] if i['check'] == 'equality_parameters')
    assert item['status'] == 'failed'
    expected, = item['expected'].values()
    actual, = item['actual'].values()
    assert expected['eq_data'][1] == 1. and actual['eq_data'][1] == 2.


@pytest.mark.parametrize('authored', [False, True])
def test_g7_observes_native_mjcf_explicit_pair_identities(tmp_path, monkeypatch, authored):
    mj = pytest.importorskip('mujoco')
    from unienv_sim import Asset
    from unienv_sim.assets.loaded_parity import run_loaded
    from unienv_sim_mujoco.world import MujocoWorld

    path = tmp_path / 'pair.xml'
    pair = '<contact><pair geom1="ga" geom2="gb"/></contact>' if authored else ''
    path.write_text(f'''<mujoco><worldbody><body name="base">
      <body name="a"><joint name="a" type="slide"/><geom name="ga" type="box" size=".02 .02 .02"
           contype="1" conaffinity="0"/></body>
      <body name="b"><joint name="b" type="slide"/><geom name="gb" type="box" size=".02 .02 .02"
           contype="1" conaffinity="0"/></body>
      </body></worldbody>{pair}</mujoco>''')
    asset = Asset.load(path)
    if authored:
        report = run_loaded(asset, 'mujoco', samples=1, device='cpu')
        assert report['checks']['collision_filter.explicit_pairs'] == {'passed': 1}, report['items']
        assert report['status'] == 'incomplete'  # Pair parameters are still native-only.
        return

    compile = MujocoWorld.compile
    contacts = []

    def inject_pair(self):
        self._spec.add_pair(geomname1='__entity0:ga', geomname2='__entity0:gb')
        compile(self)
        model = self._host
        data = mj.MjData(model)
        mj.mj_fwdPosition(model, data)
        contacts.append(data.ncon)

    monkeypatch.setattr(MujocoWorld, 'compile', inject_pair)
    report = run_loaded(asset, 'mujoco', samples=1, device='cpu')
    assert contacts == [4], [item["detail"] for item in report["items"]]
    assert report['status'] == 'failed', report['items']
    assert report['checks']['collision_filter.explicit_pairs'] == {'failed': 1}
    assert report['checks']['collision_filter'] == {'failed': 1}


@pytest.mark.parametrize('fault', [None, 'drop_duplicate', 'pair_parameters', 'geom_size', 'geom_mesh', 'alternate'])
def test_g7_measures_sealed_native_pair_and_geometry_readback(tmp_path, monkeypatch, fault):
    pytest.importorskip('mujoco')
    from unienv_sim import Asset
    from unienv_sim.assets._native_collision_probe import GEOM_CHECK, PAIR_CHECK
    from unienv_sim.assets.ir import file_hash
    from unienv_sim.assets.loaded_parity import run_loaded
    from unienv_sim_mujoco.world import MujocoWorld

    mesh = tmp_path / 'mesh.obj'
    mesh.write_text('v 0 0 0\nv .04 0 0\nv 0 .03 0\nv 0 0 .02\nf 1 3 2\nf 1 2 4\nf 2 3 4\nf 1 4 3\n')
    path = tmp_path / 'pair.xml'
    path.write_text('''<mujoco><asset>
      <mesh name="mesh" file="mesh.obj"/>
      </asset><worldbody><body name="base">
        <body name="a"><joint name="a" type="slide"/><geom name="ga" type="box" size=".02 .02 .02"
            contype="0" conaffinity="0"/></body>
        <body name="b" pos="0 .2 0"><joint name="b" type="slide"/><geom name="gb" type="mesh" mesh="mesh"
            contype="0" conaffinity="0"/></body>
      </body></worldbody><contact>
        <pair name="original" geom1="ga" geom2="gb" friction=".25 .5 .001 .002 .003"/>
        <pair name="duplicate" geom1="ga" geom2="gb" friction=".5 .25 .001 .002 .003"/>
      </contact></mujoco>''')
    sources, hashes = {'*': path.name}, {p.name: file_hash(p) for p in (path, mesh)}
    if fault == 'alternate':
        other = tmp_path / 'alternate.xml'
        other.write_text(path.read_text().replace('name="duplicate"', 'name="other"'))
        sources['mujoco:physics'] = other.name
        hashes[other.name] = file_hash(other)
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({'sources': sources, 'hashes': hashes}))
    asset = Asset.load(manifest)
    compile_physics = MujocoWorld._compile_physics
    compile_world = MujocoWorld.compile

    def alter_pairs(self):
        self._spec.delete(self._spec.pairs[1])
        return compile_world(self)

    def alter_model(self, m):
        if fault == 'pair_parameters':
            m.pair_friction[0, 0] += .125
        elif fault == 'geom_size':
            m.geom('__entity0:ga').size[0] *= .5
        elif fault == 'geom_mesh':
            m.mesh_vert[0, 0] += .001
        return compile_physics(self, m)

    if fault == 'drop_duplicate':
        monkeypatch.setattr(MujocoWorld, 'compile', alter_pairs)
    elif fault not in (None, 'alternate'):
        monkeypatch.setattr(MujocoWorld, '_compile_physics', alter_model)
    report = run_loaded(asset, 'mujoco', samples=1, device='cpu')
    if fault == 'alternate':
        assert PAIR_CHECK not in report['checks'] and GEOM_CHECK not in report['checks'], report
        assert report['status'] == 'incomplete'
        return
    checks, evidence = report['checks'], report['evidence']['native_collision_reference']
    assert evidence['source_sha256'] == hashes[path.name] and evidence['collider_count'] == 2
    assert evidence['pair_rows'] == 2 and evidence['loaded_pair_rows'] == (1 if fault == 'drop_duplicate' else 2)
    assert checks[PAIR_CHECK] == {'failed' if fault in ('drop_duplicate', 'pair_parameters') else 'passed': 1}
    assert checks[GEOM_CHECK] == {'failed' if fault in ('geom_size', 'geom_mesh') else 'passed': 1}
    assert report['status'] == ('failed' if fault else 'passed'), report['items']
    if fault in ('geom_size', 'geom_mesh'):
        item, = (i for i in report['items'] if i['check'] == GEOM_CHECK)
        assert item['actual']['changed'][0]['fields'] == ['size' if fault == 'geom_size' else 'mesh_vert']


@pytest.mark.parametrize('fault', [None, 'parameters', 'drop_duplicate', 'cross_part', 'geometry', 'mask',
                                   'filterparent', 'exclude', 'drift', 'non_strict'])
def test_g7_sealed_explicit_pairs_on_verbatim_graft(tmp_path, monkeypatch, fault):
    mj = pytest.importorskip('mujoco')
    from unienv_sim import Asset
    from unienv_sim.assets._native_collision_probe import GEOM_CHECK, PAIR_CHECK
    from unienv_sim.assets.composition import Composition, Mount
    from unienv_sim.assets.ir import file_hash
    from unienv_sim.assets.loaded_parity import run_loaded
    from unienv_sim_mujoco.world import MujocoWorld

    def part(role, name, frames, xml):
        root = tmp_path / name
        root.mkdir()
        path = root / 'model.xml'
        path.write_text(f'<mujoco model="{name}">{xml}</mujoco>')
        interface = {'role': role, 'frames': {f: {'link': name, 'pose': [0, 0, 0, 1, 0, 0, 0]} for f in frames}}
        (root / 'manifest.json').write_text(json.dumps({'interface': interface, 'sources': {'*': path.name},
                                                        'hashes': {path.name: file_hash(path)}}))
        return Asset.load(root)

    arm = part('arm', 'wrist', ['flange'], '''<worldbody><body name="wrist"><joint name="raise" type="slide"/>
        <geom name="base" size=".01"/></body></worldbody>''')
    hand = part('eef', 'palm', ['mount', 'tcp'], '''<worldbody><body name="palm">
        <geom name="ga" size=".01" contype="0" conaffinity="0"/>
        <body name="finger" pos="0 .2 0"><joint name="jaw" type="slide"/>
        <geom name="gb" size=".01" contype="0" conaffinity="0"/></body></body></worldbody>
        <contact><pair geom1="ga" geom2="gb" friction=".25 .5 .001 .002 .003"/>
                 <pair geom1="ga" geom2="gb" friction=".5 .25 .001 .002 .003"/></contact>
        <actuator><motor name="drive" joint="jaw"/></actuator>''')
    recipe = Composition('arm', {'arm': arm, 'hand': hand}, (Mount('hand', 'arm', 'flange', prefix='g_'),),
                         strict=fault != 'non_strict')
    asset = Asset.compose(recipe, name='assembly')
    compile_world, compile_physics = MujocoWorld.compile, MujocoWorld._compile_physics

    def alter_spec(self):
        if fault == 'drop_duplicate':
            self._spec.delete(self._spec.pairs[1])
        elif fault == 'exclude':
            self._spec.delete(self._spec.excludes[0])
        elif fault == 'cross_part':
            self._spec.add_pair(geomname1='__entity0:base', geomname2='__entity0:g_gb')
        return compile_world(self)

    def alter_model(self, m):
        if fault == 'parameters':
            m.pair_friction[0, 0] += .125
        elif fault == 'geometry':
            m.geom('__entity0:base').size[0] *= .5  # Even a part without explicit pairs must be checked.
        elif fault == 'mask':
            m.geom('__entity0:g_ga').contype[0] = 1
        elif fault == 'filterparent':
            m.opt.disableflags ^= int(mj.mjtDisableBit.mjDSBL_FILTERPARENT)
        elif fault == 'drift':
            with (tmp_path / 'palm/model.xml').open('a') as out:
                out.write(' ')
        return compile_physics(self, m)

    monkeypatch.setattr(MujocoWorld, 'compile', alter_spec)
    monkeypatch.setattr(MujocoWorld, '_compile_physics', alter_model)
    result = run_loaded(asset, 'mujoco', samples=1, device='cpu')
    checks = result['checks']
    if fault is None:
        assert result['status'] == 'passed', result['items']
        assert checks[PAIR_CHECK] == checks[GEOM_CHECK] == checks['actuator_response'] == {'passed': 1}
        evidence = result['evidence']['native_collision_reference']
        assert evidence['pair_rows'] == 2 and evidence['distinct_pair_endpoints'] == 1
        assert evidence['collider_count'] == 3
        assert result['evidence']['actuator_probe_sampling']['collision_source'] == 'canonical_mjcf_graft'
    elif fault == 'non_strict':
        assert result['status'] == 'incomplete' and 'native_collision_reference' not in result['evidence']
        assert any('collision transport is inexact' in i['detail'] for i in result['items'])
    else:
        assert result['status'] == 'failed', result['items']
        check = GEOM_CHECK if fault in ('geometry', 'mask', 'exclude', 'filterparent') else PAIR_CHECK
        assert checks[check] == {'failed': 1}, result['items']


def test_mjx_loaded_point_loop_uses_the_matched_pinned_reference(tmp_path, monkeypatch, parallel_slides):
    from unienv_sim import Asset
    from unienv_sim.assets.loaded_parity import run_loaded

    mjx = _verified_mjx()
    model = parallel_slides
    asset = Asset.load(model)
    # An alternate file must not inherit the pinned reference or its audit failure.
    exact = run_loaded(asset, 'mjx', device='cpu', samples=2, seed=0)
    assert exact['status'] == 'passed', exact['items']
    assert exact['evidence']['transient_oracle']['mode'] == 'canonical_mjcf_soft_equality'

    # Faults only in lowered MJX state/options leave the host template intact.
    # Soft, slow limits transmit less than the probe can resolve in one step.
    soft = tmp_path / 'soft.xml'
    soft.write_text(model.read_text().replace('solimp=".9999 .9999 .001" solref=".005 1"',
                                              'solimp=".0005 .0005 .001" solref=".02 1"'))
    make_data = mjx.make_data
    with monkeypatch.context() as patch:
        def disabled_data(*args, **kwargs):
            data = make_data(*args, **kwargs)
            return data.replace(eq_active=data.eq_active * False)

        patch.setattr(mjx, 'make_data', disabled_data)
        broken = run_loaded(Asset.load(soft), 'mjx', device='cpu', samples=2, seed=0)
    item, = (i for i in broken['items'] if i['check'] == 'equality_parameters')
    assert item['status'] == 'failed'
    assert item['expected']['loop']['eq_active'] and not item['actual']['loop']['eq_active']
    assert item['expected']['loop']['eq_active0'] == item['actual']['loop']['eq_active0'] == 1
    responses = broken['evidence']['transient_oracle']['responses']['actuator_response']['drive']
    assert 0 < responses['expected'][1] < .002 and responses['native'][1] == 0.

    put_model = mjx.put_model
    for key in ('fricmix', 'solmix'):
        with monkeypatch.context() as patch:
            def changed_option(*args, **kwargs):
                native = put_model(*args, **kwargs)
                value = type(getattr(native.opt, key))(1)
                return native.replace(opt=native.opt.replace(**{key: value}))

            patch.setattr(mjx, 'put_model', changed_option)
            broken = run_loaded(asset, 'mjx', device='cpu', samples=2, seed=0)
        assert broken['evidence']['transient_oracle']['mode'] == 'hard_tangent'
        item, = (i for i in broken['items'] if i['check'] == 'equality_parameters')
        assert item['status'] == 'unavailable' and item['detail'].endswith(f': {key}')
    changed_mjx = tmp_path / 'mjx.xml'
    changed_mjx.write_text(model.read_text().replace('solimp=".9999 .9999 .001"', 'solimp=".9998 .9998 .001"'))
    variant = Asset.load({'*': model, 'mjx': changed_mjx}, strict_sources={'mjx': False})
    row = run_loaded(variant, 'mjx', device='cpu', samples=2, seed=0)
    assert row['evidence']['asset_selection']['mjx:physics']['source_key'] == 'mjx'
    assert row['evidence']['transient_oracle']['mode'] == 'hard_tangent'
    assert 'equality_parameters' not in row['checks']


def test_soft_equality_reference_pins_the_same_isolated_mjcf_root(tmp_path, monkeypatch):
    mj = pytest.importorskip('mujoco')
    from unienv_sim import Asset, HostConfig
    from unienv_sim.assets._probe_configurations import ProbeUnavailable
    from unienv_sim.assets._soft_equality_probe import _pin_source_root
    from unienv_sim.assets.loaded_parity import run_loaded
    from unienv_sim_mujoco.world import MujocoWorld

    path = tmp_path / 'free.xml'
    # Adjacent body geoms would collide with parent filtering disabled. The
    # source's implicit parent exclusion must be kept before pinning the root.
    path.write_text('''<mujoco><option timestep=".001"/><worldbody>
      <body name="base" pos="0 0 1"><freejoint name="placement"/><geom name="base" size=".02"/>
        <body name="left"><joint name="slide" type="slide" axis="1 0 0" range="-.3 .3"/>
          <geom name="slider" size=".01" mass=".1"/>
        </body>
        <body name="right" pos="0 .2 0"><joint name="follower" type="slide" axis="1 0 0" range="-.3 .3"/>
          <geom name="follower" size=".01" mass=".1"/>
        </body>
      </body></worldbody><actuator><position name="drive" joint="slide" kp="100"/></actuator>
      <equality><joint name="follow" joint1="follower" joint2="slide" solref=".01 1"/></equality></mujoco>''')
    asset = Asset.load(path)
    assert any(d.code == 'MJCF_FREE_BASE' for d in asset.diagnostics)
    source = mj.MjModel.from_xml_path(str(path))
    assert (source.nq, source.nv, source.nexclude) == (9, 8, 0)
    for host in (None, HostConfig()):
        report = run_loaded(asset, 'mujoco', samples=1, seed=0, device='cpu', host=host)
        oracle = report['evidence']['transient_oracle']
        assert oracle['mode'] == 'canonical_mjcf_soft_equality', report['items']
        assert oracle['root_pin'] == {'body': 'base', 'nq': 2, 'nv': 2, 'source_free_joint': 'placement'}
        assert oracle['canonical_sources'][0]['files'][path.name] == asset.ir.provenance.source_hash
        assert report['checks']['equality_parameters'] == {'passed': 1}
        assert report['checks']['actuator_response'] == {'passed': 1}
        assert report['evidence']['actuator_probe_sampling']['selected']['native']['active_pairs'] == 0

    # Same dimensions are not enough: another source body cannot stand in for
    # the canonical root of this asset.
    with pytest.raises(ProbeUnavailable, match='source root free joint'):
        _pin_source_root(mj, mj.MjSpec.from_file(str(path)), 'left')

    compile_physics = MujocoWorld._compile_physics
    def wrong_root(self, native):
        # Keep the scalar space intact but move the actual pinned body, not
        # UniEnv's stored entity pose. Native readback must catch this.
        if native.nmocap:
            native.body_pos[native.body('__entity0:base').id, 2] += .1
        return compile_physics(self, native)

    with monkeypatch.context() as patch:
        patch.setattr(MujocoWorld, '_compile_physics', wrong_root)
        wrong = run_loaded(asset, 'mujoco', samples=1, device='cpu')
    assert wrong['checks']['equality_parameters'] == {'unavailable': 1}
    assert wrong['checks']['actuator_response'] == {'unavailable': 1}
    assert 'matching isolated native root pin' in wrong['evidence']['transient_oracle']['reason']

    def detached_root(self, native):
        if native.nmocap:
            # The dimensions and poses remain, but the native root is detached.
            part = self._parts['asset']
            assert part.fixed
            native.body_parentid[native.body('__entity0:base').id] = 0
        return compile_physics(self, native)

    with monkeypatch.context() as patch:
        patch.setattr(MujocoWorld, '_compile_physics', detached_root)
        wrong = run_loaded(asset, 'mujoco', samples=1, device='cpu')
    assert wrong['checks']['equality_parameters'] == {'unavailable': 1}
    assert wrong['checks']['actuator_response'] == {'unavailable': 1}

    # A static branch leaves nq/nv and the source root's immediate placement
    # unchanged. Inject it only in the adapter's pinned scene, not the MJCF.
    compile_scene = MujocoWorld.compile
    plugin = '<extension><plugin plugin="mujoco.sdf.torus"><instance name="native_plugin"/></plugin></extension>'
    with pytest.raises(ProbeUnavailable, match='native plugins'):
        spec = mj.MjSpec.from_string(path.read_text().replace('<worldbody>', plugin + '<worldbody>'))
        assert spec.compile().nplugin == 1
        _pin_source_root(mj, spec, 'base')

    def extra_scaffold(self, location):
        part = self._parts['asset']
        if part.fixed:
            body = self._spec.worldbody
            if location == 'wrapper':
                body = self._spec.body(part.wrapper)
            if location == 'plugin':
                xml = self._spec.to_xml().replace('<worldbody>', plugin + '<worldbody>')
                self._spec = mj.MjSpec.from_string(xml)
                assert self._spec.compile().nplugin == 1
            elif location == 'camera_target':
                root = self._spec.body(part.prefix + 'base')
                root.add_camera(name='outside_target', mode=mj.mjtCamLight.mjCAMLIGHT_TARGETBODY,
                                targetbody=part.wrapper, pos=(0., 0., .3))
                self._spec.add_sensor(name='camera_quat', type=mj.mjtSensor.mjSENS_FRAMEQUAT,
                                      objtype=mj.mjtObj.mjOBJ_CAMERA, objname='outside_target')
            elif location == 'flex':
                self._spec.add_flex(name='foreign_flex', dim=2, vertbody=[part.wrapper] * 3,
                                    vert=[1., 0., 0., 1., .1, 0., 1., 0., .1], elem=[0, 1, 2],
                                    radius=.001, contype=1, conaffinity=1)
            elif location in ('world_exclude', 'wrapper_exclude'):
                outside = 'world' if location == 'world_exclude' else part.wrapper
                self._spec.add_exclude(bodyname1=outside, bodyname2=part.prefix + 'left')
            else:
                if location != 'world_geom':
                    body = body.add_body(name='not_from_source', pos=(1., 0., 0.))
                body.add_geom(name='foreign_geom', size=(.02, 0., 0.))
        return compile_scene(self)

    for location in ('wrapper', 'world', 'world_geom', 'flex', 'world_exclude', 'wrapper_exclude', 'plugin', 'camera_target'):
        with monkeypatch.context() as patch:
            patch.setattr(MujocoWorld, 'compile', lambda w: extra_scaffold(w, location))
            wrong = run_loaded(asset, 'mujoco', samples=1, device='cpu')
        assert wrong['checks']['equality_parameters'] == {'unavailable': 1}, wrong['items']
        assert wrong['checks']['actuator_response'] == {'unavailable': 1}

    # Inject the sibling in a fresh host process too. The client must honor
    # the actual worker's refusal; its declared scene has no extra geometry.
    import os

    (tmp_path / 'sitecustomize.py').write_text('''from unienv_sim_mujoco.world import MujocoWorld
_compile = MujocoWorld.compile
def compile(self):
    part = self._parts['asset']
    if part.fixed:
        wrapper = self._spec.body(part.wrapper)
        body = wrapper.add_body(name='not_from_source', pos=(1., 0., 0.))
        body.add_geom(name='foreign_geom', size=(.02, 0., 0.))
    return _compile(self)
MujocoWorld.compile = compile
''')
    with monkeypatch.context() as patch:
        patch.setenv('PYTHONPATH', str(tmp_path) + os.pathsep + os.environ.get('PYTHONPATH', ''))
        wrong = run_loaded(asset, 'mujoco', samples=1, device='cpu', host=HostConfig())
    assert wrong['checks']['equality_parameters'] == {'unavailable': 1}, wrong['items']
    assert wrong['checks']['actuator_response'] == {'unavailable': 1}

    def wrong_equality(self, native):
        if native.nmocap:
            native.eq_solref[0, 0] *= 2
        return compile_physics(self, native)

    with monkeypatch.context() as patch:
        patch.setattr(MujocoWorld, '_compile_physics', wrong_equality)
        fault = run_loaded(asset, 'mujoco', samples=1, device='cpu')
    assert fault['status'] == 'failed'
    item, = [item for item in fault['items'] if item['check'] == 'equality_parameters']
    assert item['expected']['follow']['eq_solref'][0] == .01
    assert item['actual']['follow']['eq_solref'][0] == .02


def _verified_mjx():
    # Importability alone is not sufficient. The adapter reads version-pinned
    # derived state, and MJX model fields must match the native MuJoCo wheel.
    from importlib.metadata import PackageNotFoundError, version

    from unienv_sim.plugins.upstream import satisfies

    spec = pytest.importorskip('unienv_sim_mjx.spec').BACKEND
    for package in ('mujoco', 'mujoco-mjx', 'jax'):
        expected = spec.verified_with[package]
        try:
            installed = version(package)
        except PackageNotFoundError:
            pytest.skip(f'MJX test requires {package} {expected}')
        if not satisfies(installed, expected):
            pytest.skip(f'MJX test requires {package} {expected}, found {installed}')
    return pytest.importorskip('mujoco.mjx')


@pytest.fixture
def warp_mocap_scaffold():
    from types import SimpleNamespace as NS

    mj = pytest.importorskip('mujoco')
    host = mj.MjModel.from_xml_string('''<mujoco><worldbody><body name="wrapper" mocap="true">
        <body name="asset" pos="0 0 0"><light target="tip" mode="targetbody"/>
          <body name="tip"><joint type="slide"/><geom size=".02"/></body>
        </body></body></worldbody></mujoco>''')
    part = NS(fixed=True, root=host.body('wrapper').id, ir=NS(root='asset'), prefix='',
              body_id=lambda m, name: m.body(name).id)
    expected = {'body': 'asset', 'nq': 1, 'nv': 1}
    equalities = dict.fromkeys(('eq_type', 'eq_objtype', 'eq_obj1id', 'eq_obj2id'), ())
    return mj, host, part, expected, equalities


def test_native_pin_accepts_warp_scaffold(warp_mocap_scaffold):
    mw = pytest.importorskip('mujoco_warp')
    wp = pytest.importorskip('warp')
    from unienv_sim.assets._soft_equality_probe import _loaded_root_pin

    mj, host, part, expected, equalities = warp_mocap_scaffold
    with wp.ScopedDevice('cpu'):
        direct = mw.put_model(host)
    assert direct.mocap_bodyid.numpy().tolist() == [part.root]
    assert _loaded_root_pin(mj, part, host, direct, equalities) == expected


def test_native_pin_reads_mjx_warp_implementation(warp_mocap_scaffold):
    mjx = _verified_mjx()
    pytest.importorskip('warp')
    jax = pytest.importorskip('jax')
    from unienv_sim.assets._soft_equality_probe import _loaded_root_pin

    mj, host, part, expected, equalities = warp_mocap_scaffold
    lowered = mjx.put_model(host, impl='warp', device=jax.devices('cpu')[0])
    assert 'light_targetbodyid' not in dir(lowered)
    assert _loaded_root_pin(mj, part, host, lowered, equalities) == expected
    fault = lowered._impl.replace(light_targetbodyid=np.asarray([part.root], dtype=np.int32))
    assert _loaded_root_pin(mj, part, host, lowered.replace(_impl=fault), equalities) is None


def test_newton_referenced_route_excludes_hosted_standalone(tmp_path, monkeypatch):
    pytest.importorskip('mujoco')
    pytest.importorskip('pxr.Usd')
    pytest.importorskip('unienv_sim_isaaclab.spec')
    from unienv_sim import Asset
    from unienv_sim.assets._loaded_model import realization_evidence
    from unienv_sim.assets._soft_equality_probe import checked_referenced_usd
    from unienv_sim.assets.asset import Assets
    from unienv_sim.plugins import get_backend
    from unienv_sim.remote.documents import FileHandle, archive_assets, open_assets

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))
    source = tmp_path / 'standalone.xml'
    source.write_text('<mujoco><worldbody><body name="box"><geom type="box" size=".1 .1 .1"/>'
                      '</body></worldbody></mujoco>')
    backend = get_backend('isaaclab-newton')
    handle = Asset.load(source).handle(backend.name, 'physics')
    archive = archive_assets(backend, Assets({'asset': handle}, 'physics'), Assets({}, 'render'), {'physics'})
    hosted = open_assets(json.loads(json.dumps(archive)))[0]['asset']
    assert isinstance(hosted, FileHandle)
    assert not checked_referenced_usd(hosted, realization_evidence(hosted))


@pytest.mark.parametrize('fingers,imp', [
    (('right_finger_joint', 'left_finger_joint'), (.9, .95)),   # FR3 × ALOHA
    (('finger_joint1', 'finger_joint2'), (.95, .99)),          # FR3 × Franka Hand
], ids=['aloha', 'franka-hand'])
def test_newton_referenced_assembly_measures_equality_without_transient_oracle(tmp_path, fingers, imp):
    from copy import deepcopy

    from unienv_sim import Asset
    from unienv_sim.assets._soft_equality_probe import (
        REFERENCED_EQ,
        REFERENCED_SIGNATURE,
        allows_signature_fallback,
        finish_referenced_equality,
        needs_graft_proof,
        reference,
    )
    from unienv_sim.assets.ir import file_hash
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances
    from unienv_sim.state.fields import ROOT_POSE

    mj = pytest.importorskip('mujoco')
    arm, hand = tmp_path / 'arm', tmp_path / 'hand'
    for folder, xml in ((arm, '<mujoco><worldbody><body name="base"><geom size=".1"/></body></worldbody></mujoco>'),
                        (hand, f'''<mujoco><worldbody>
        <body name="finger1"><joint name="{fingers[0]}" type="slide"/><geom size=".01"/></body>
        <body name="finger2"><joint name="{fingers[1]}" type="slide"/><geom size=".01"/></body>
        </worldbody><equality><joint joint1="{fingers[0]}" joint2="{fingers[1]}"
          polycoef="0 1 0 0 0" solref=".005 1" solimp="{imp[0]} {imp[1]} .001 .5 2"/>
        </equality><actuator><motor joint="{fingers[1]}"/></actuator></mujoco>''')):
        folder.mkdir()
        model = folder / 'model.xml'
        model.write_text(xml)
        interface = {'role': 'arm', 'frames': {'flange': {'link': 'base'}}} if folder == arm else {'role': 'eef', 'frames': {'tcp': {'link': 'finger1'}, 'mount': {'link': 'world'}}}
        (folder / 'manifest.json').write_text(json.dumps({'sources': {'*': model.name}, 'interface': interface,
                                                        'hashes': {model.name: file_hash(model)}}))
    recipe = tmp_path / 'composition.json'
    recipe.write_text(json.dumps({'root': 'arm', 'parts': {'arm': str(arm), 'hand': str(hand)},
                                  'mounts': [{'child': 'hand', 'parent': 'arm', 'at': 'flange', 'prefix': 'g_'}]}))
    (tmp_path / 'manifest.json').write_text(json.dumps({'composition': recipe.name, 'hashes': {recipe.name: file_hash(recipe)}}))
    asset = Asset.load(tmp_path)
    runtime = Asset.compose(asset.composition, name='runtime')
    assert needs_graft_proof(asset) and allows_signature_fallback(asset)
    assert needs_graft_proof(runtime) and not allows_signature_fallback(runtime)
    native = {'eq_type': int(mj.mjtEq.mjEQ_JOINT), 'eq_objtype': int(mj.mjtObj.mjOBJ_UNKNOWN),
              'eq_active0': True, 'eq_active': True, 'eq_data': [0., 1.] + [0.] * 8 + [1.],
              'eq_solref': np.asarray([.005, 1.], np.float32).tolist(),
              'eq_solimp': np.asarray([*imp, .001, .5, 2.], np.float32).tolist(),
              'objects': ['g_' + name for name in fingers]}
    observed = {'solver': 'SolverMuJoCo', 'fixed': True, 'scale': 1., 'checked_referenced_usd': True,
                'scene_options': {'timestep': .002, 'integrator': int(mj.mjtIntegrator.mjINT_IMPLICITFAST),
                                  'disableflags': int(mj.mjtDisableBit.mjDSBL_MULTICCD | mj.mjtDisableBit.mjDSBL_FILTERPARENT
                                                      | mj.mjtDisableBit.mjDSBL_NATIVECCD), 'run_collision_detection': True},
                'equalities': {'native-label': native}}
    initial = {ROOT_POSE: np.array([[0., 0., 0., 1., 0., 0., 0.]])}

    def probe(packet, *, drive_status='passed'):
        world = SimpleNamespace(world_timestep=.002, physics_assets={'asset': asset.handle('mujoco', 'physics')})
        adapter = SimpleNamespace(backend_name='isaaclab-newton', _loaded_parity=lambda *_: packet)
        audit = Audit('isaaclab-newton', asset.ir, ParityTolerances())
        assert reference(audit, asset, world, adapter, 'asset', initial, host=object()) is None
        audit.item('actuator_response', asset.ir.actuators[0].name, drive_status)
        finish_referenced_equality(audit)
        report = audit.result()
        assert report['evidence']['transient_oracle']['mode'] == 'hard_tangent'
        return report

    exact = probe(observed)
    assert exact['status'] == 'incomplete', exact['items']
    assert exact['checks'][REFERENCED_SIGNATURE] == {'passed': 1}
    gap, = exact['items']
    assert (gap['check'], gap['status'], gap['ledger_key']) == ('equality_parameters', 'unavailable', REFERENCED_EQ)
    assert 'ledger_key' not in probe(observed, drive_status='skipped')['items'][0]
    for field, faulty in (('eq_solimp', [.95, .99, .01, .5, 2.]), ('eq_solref', [.02, 1.]),
                          ('eq_active', False), ('objects', list(reversed(native['objects'])))):
        report = probe({**observed, 'equalities': {'native-label': {**native, field: faulty}}})
        assert report['status'] == 'failed' and report['checks'][REFERENCED_SIGNATURE] == {'failed': 1}
        assert all('ledger_key' not in item for item in report['items'])
    for rows in ({}, {'first': deepcopy(native), 'duplicate': native}):
        assert probe({**observed, 'equalities': rows})['status'] == 'failed'
    flags = observed['scene_options']['disableflags']
    wrong = {**observed['scene_options'], 'disableflags': flags ^ int(mj.mjtDisableBit.mjDSBL_NATIVECCD)}
    for changed in ({'checked_referenced_usd': False}, {'scale': .9}, {'scene_options': {}}, {'scene_options': wrong}):
        report = probe({**observed, **changed})
        assert report['checks']['equality_parameters'] == {'unavailable': 1}
        assert 'ledger_key' not in report['items'][0]
    with (hand / 'model.xml').open('a') as stream:
        stream.write('<!-- mutated after import -->')
    assert probe(observed)['checks']['equality_parameters'] == {'failed': 1}


@pytest.mark.parametrize('factor, expected', [(1.0005, 'passed'), (1.1, 'failed')])
def test_static_inertia_tolerance_scales_to_small_objects(factor, expected):
    import numpy as np

    from unienv_sim.assets.ir import AssetIR, Inertial, Link
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _static

    moments = (1.e-5, 1.1e-5, 1.2e-5)
    inertia = Inertial(.05, inertia=(*moments, 0., 0., 0.))
    ir = AssetIR('small', 'root', (Link('root', inertial=inertia),))
    audit = Audit('mujoco', ir, ParityTolerances())
    tensor = np.diag(np.asarray(moments) * factor)
    tensor[0, 1] = tensor[1, 0] = 1e-10
    model = {'bodies': {'root': {'mass': .05 * factor, 'tensor': tensor, 'com': (0., 0., 0.)}}}
    _static(audit, model)
    checks = audit.result()['checks']
    assert checks['inertia.mass'] == checks['inertia.tensor'] == {expected: 1}


def test_static_skips_mjcf_intermediate_link_without_native_body():
    from unienv_sim.assets.ir import AssetIR, Inertial, Link
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _static

    inertia = Inertial(.2, inertia=(1e-3, 1e-3, 1e-3, 0., 0., 0.))
    ir = AssetIR('sink', 'root', (Link('root', inertial=inertia), Link('__mj_intermediate_handle_1'),
                                  Link('handle', inertial=inertia)))
    audit = Audit('mujoco', ir, ParityTolerances())
    body = {'mass': .2, 'tensor': [[1e-3, 0., 0.], [0., 1e-3, 0.], [0., 0., 1e-3]], 'com': (0., 0., 0.)}
    _static(audit, {'bodies': {'root': body, 'handle': body}, 'empty_frames': {'__mj_intermediate_handle_1'}})
    checks = audit.result()['checks']
    assert checks['inertia'] == {'skipped': 1}
    assert checks['inertia.mass'] == checks['inertia.tensor'] == {'passed': 2}
    # A missing ordinary massless link still reports that its native mass is unobservable.
    ir = AssetIR('sink', 'root', (Link('root', inertial=inertia), Link('frame')))
    audit = Audit('mujoco', ir, ParityTolerances())
    _static(audit, {'bodies': {'root': body}, 'empty_frames': {'frame'}})
    assert audit.result()['checks']['inertia.mass'] == {'passed': 1, 'unavailable': 1}


def test_soft_equality_reference_applies_nested_position_gain_overrides(tmp_path):
    mj = pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')
    from unienv_sim import Asset
    from unienv_sim.assets.composition import Composition, Mount
    from unienv_sim.assets.loaded_parity import run_loaded
    from unienv_sim.assets.overrides import AssetOverrides
    from unienv_sim.assets._soft_equality_probe import _native_spec

    def part(name, xml, role, frames):
        folder = tmp_path / name
        folder.mkdir()
        (folder / 'model.xml').write_text(xml)
        (folder / 'manifest.json').write_text(json.dumps({'sources': {'*': 'model.xml'},
                                                         'interface': {'role': role, 'frames': frames}}))
        return Asset.load(folder)

    arm = part('arm', '''<mujoco><worldbody><body name="carrier">
        <inertial mass="1" pos="0 0 0" diaginertia=".1 .1 .1"/>
        <joint name="axis" type="slide" axis="0 0 1" range="-.1 .1"/>
        </body></worldbody><actuator>
        <position name="carrier_drive" joint="axis" kp="20" kv="2" ctrlrange="-.1 .1"/>
        </actuator></mujoco>''', 'arm', {'flange': {'link': 'carrier'}})
    hand = part('hand', '''<mujoco><worldbody><body name="hand">
        <body name="a"><joint name="drive" type="slide" axis="1 0 0" range="-.2 .2"/>
          <inertial mass=".15" pos="0 0 0" diaginertia=".001 .001 .001"/></body>
        <body name="b"><joint name="follow" type="slide" axis="1 0 0" range="-.2 .2"/>
          <inertial mass=".1" pos="0 0 0" diaginertia=".001 .001 .001"/></body>
        </body></worldbody><actuator>
        <position name="servo" joint="drive" gear="2" kp="7" kv=".5" ctrlrange="-.4 .4" forcerange="-5 5"/>
        </actuator><equality><joint name="follow_eq" joint1="follow" joint2="drive"
          solref=".005 1" polycoef="0 1 0 0 0"/></equality></mujoco>''', 'eef',
                {'mount': {'link': 'hand'}, 'tcp': {'link': 'hand'}})

    def gains(actuators):
        return AssetOverrides.from_dict({'actuators': actuators})

    body = Asset.compose(Composition('arm', {'arm': arm}, (), interface=arm.interface), name='body',
                         overrides=gains({'axis': {'kind': 'position', 'kp': 750., 'kd': 3.}}))
    recipe = Composition('body', {'body': body, 'hand': hand}, (Mount('hand', 'body', 'flange', prefix='h_'),))
    asset = Asset.compose(recipe, name='position_override_oracle', overrides=gains({
        'axis': {'kd': 4.}, 'h_drive': {'kind': 'position', 'kp': 480., 'kd': 3.},
    }))
    model = _native_spec(mj, asset).compile()
    carrier, servo = model.actuator('carrier_drive'), model.actuator('h_servo')
    assert carrier.gainprm[0] == 750. and carrier.biasprm[:3].tolist() == [0., -750., -4.]
    assert servo.gainprm[0] == 120. and servo.biasprm[:3].tolist() == [0., -120., -.75]
    assert servo.ctrlrange.tolist() == [-.4, .4] and servo.forcerange.tolist() == [-5., 5.]
    np.testing.assert_allclose(model.eq_solref, [[.005, 1.]])
    report = run_loaded(asset, 'mujoco', device='cpu', samples=2, seed=0)
    assert report['status'] == 'passed', json.dumps(report['items'])
    oracle = report['evidence']['transient_oracle']
    assert oracle['mode'] == 'canonical_mjcf_soft_equality', oracle
    assert {'part': ['body'], 'actuator_gain_overrides': {'axis': {'kp': 750., 'kd': 3.}}} in oracle['canonical_sources']
    assert report['checks']['equality_parameters'] == {'passed': 1}
    assert report['checks']['actuator_response'] == {'passed': 2}

    from unienv_sim.assets._probe_configurations import ProbeUnavailable

    for invalid in ({'h_follow': {'kp': 2.}}, {'h_drive': {'kind': 'effort'}}, {'h_drive': {'effort_limit': 3.}}):
        unsupported = Asset.compose(recipe, name='unsupported', overrides=gains(invalid))
        with pytest.raises(ProbeUnavailable, match='position gain override'):
            _native_spec(mj, unsupported)


@pytest.mark.parametrize('restriction', ['', 'gear="2"', 'ctrlrange="-1 1"'])
def test_soft_equality_newton_motor_conversion_matches_mujoco_composition(tmp_path, restriction):
    mj = pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')
    from unienv_sim import Asset
    from unienv_sim.assets._probe_configurations import ProbeUnavailable
    from unienv_sim.assets._soft_equality_probe import _native_spec
    from unienv_sim.assets.composition import Composition
    from unienv_sim.assets.overrides import ActuatorOverride, AssetOverrides
    from unienv_sim_mujoco.composition_overrides import apply_composition_overrides

    path = tmp_path / 'motor.xml'
    path.write_text(f'''<mujoco><worldbody><body name="hand"><joint name="drive"/><geom size=".1"/></body>
        </worldbody><actuator><motor name="servo" joint="drive" forcerange="-1.4 1.4" {restriction}/></actuator></mujoco>''')
    (tmp_path / 'manifest.json').write_text(json.dumps({'sources': {'*': path.name}, 'interface': {
        'role': 'arm', 'frames': {'flange': {'link': 'hand'}}}}))
    recipe = Composition('hand', {'hand': Asset.load(tmp_path)}, ())
    original = Asset.compose(recipe, name='rig')
    overrides = AssetOverrides(actuators={'drive': ActuatorOverride(kind='position', kp=5., kd=.08)})
    patched = original.with_overrides(overrides)
    if restriction:
        with pytest.raises(ProbeUnavailable, match='unsupported stateless'):
            _native_spec(mj, patched, newton=True)
        return
    native = _native_spec(mj, original)
    apply_composition_overrides(native, original.ir, patched.ir, overrides)
    expected = native.compile().actuator('servo')
    actual = _native_spec(mj, patched, newton=True).compile().actuator('servo')
    for field in ('gainprm', 'biasprm', 'forcerange'):
        np.testing.assert_array_equal(getattr(actual, field), getattr(expected, field))
    assert actual.biasprm[:3].tolist() == [0., -5., -.08] and actual.forcerange.tolist() == [-1.4, 1.4]
    with pytest.raises(ProbeUnavailable, match='unsupported stateless'):
        _native_spec(mj, patched)  # Other backends retain their original scope.
    for invalid in (ActuatorOverride(kind='position', kp=5.), ActuatorOverride(kp=5., kd=.08)):
        with pytest.raises(ProbeUnavailable, match='unsupported stateless'):
            _native_spec(mj, original.with_overrides(AssetOverrides(actuators={'drive': invalid})), newton=True)
