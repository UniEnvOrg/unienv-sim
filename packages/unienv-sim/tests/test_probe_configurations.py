import numpy as np
import pytest
from unienv_sim import Asset
from unienv_sim.assets.ir import Actuator, AssetIR, Joint, JointCoupling, JointLimits, Link
from unienv_sim.assets._probe_configurations import (
    BUDGET, _candidates, select_configuration,
)
from unienv_sim.assets.loaded_parity import run_loaded


def test_probe_stream_respects_coupled_and_signed_control_limits():
    # b = 0.4 - 2*a, c = b + 0.2; the c position servo has negative gear.
    ir = AssetIR('arm', 'base', tuple(map(Link, ('base', 'A', 'B', 'C'))),
                 (Joint('a', 'revolute', 'base', 'A', limits=JointLimits(-1., 1.)),
                  Joint('b', 'revolute', 'A', 'B', limits=JointLimits(-.1, .2)),
                  Joint('c', 'revolute', 'B', 'C')),
                 actuators=(Actuator('servo', 'c', 'position', ctrl_range=(-.72, -.48), gear=-2.),),
                 couplings=(JointCoupling('c', 'b', offset=.2), JointCoupling('b', 'a', -2., .4)))
    q = np.concatenate([pose for _, pose in _candidates(ir, 5, BUDGET)])
    assert len(q) == BUDGET
    np.testing.assert_array_equal(q, np.concatenate([pose for _, pose in _candidates(ir, 5, BUDGET)]))
    assert not np.array_equal(q[2], dict(_candidates(ir, 6, BUDGET))[2][0])
    assert np.all((.24 <= q[:, 2]) & (q[:, 2] <= .36))
    np.testing.assert_allclose(q[:, 1], .4 - 2 * q[:, 0])
    np.testing.assert_allclose(q[:, 2], q[:, 1] + .2)


@pytest.fixture
def contact_arm(tmp_path):
    pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')

    def build(travel):
        path = tmp_path / 'arm.xml'
        path.write_text(f'''<mujoco model="slide">
          <option><flag filterparent="disable"/></option>
          <worldbody><body name="mount"><geom name="bumper" size=".04"/>
          <body name="carriage"><joint name="slide" type="slide" axis="1 0 0" range="{-travel} {travel}"/>
          <geom name="carriage_geom" size=".04" mass="1"/></body></body></worldbody>
          <actuator><position name="servo" joint="slide" kp="1000"/></actuator></mujoco>''')
        return Asset.load(path)

    return build


def test_loaded_probe_skips_contact_and_uses_a_deterministic_fallback(contact_arm):
    asset = contact_arm(.2)
    reports = [run_loaded(asset, 'mujoco', device='cpu', seed=7, samples=1) for _ in range(2)]
    evidence = reports[0]['evidence']
    assert evidence['actuator_probe_q'] == reports[1]['evidence']['actuator_probe_q']
    probe = evidence['actuator_probe_sampling']
    assert probe == reports[1]['evidence']['actuator_probe_sampling']
    assert probe['canonical_rejections'] > 0
    assert probe['trials'][0]['canonical']['deepest'][0]['geoms'] == ['bumper', 'carriage_geom']
    assert probe['selected']['canonical']['active_pairs'] == probe['selected']['native']['active_pairs'] == 0
    assert reports[0]['checks']['actuator_response'] == {'passed': 1}


def test_loaded_probe_exhaustion_is_coverage_not_a_pass(contact_arm):
    report = run_loaded(contact_arm(.005), 'mujoco', device='cpu', seed=7, samples=1)
    evidence = report['evidence']
    assert report['status'] == 'incomplete'
    assert report['checks']['actuator_response'] == {'unavailable': 1}
    assert 'actuator_probe_q' not in evidence
    probe = evidence['actuator_probe_sampling']
    assert probe['screened'] == probe['canonical_rejections'] == BUDGET
    assert len(probe['trials']) <= 8 and 'selected' not in probe
    item, = [x for x in report['items'] if x['check'] == 'actuator_response']
    assert item['cause'] == 'coverage' and 'no contact-free' in item['detail']


def _floating_slide(path, *, floor, delay='', margin=0.):
    plane = '<geom name="floor" type="plane" size="2 2 .05"/>' if floor else ''
    bumper = f'<geom name="bumper" size=".02" pos=".18 0 .2" margin="{margin}"/>' if floor else ''
    path.write_text(f'''<mujoco model="slide"><worldbody>{plane}{bumper}
      <body name="mount" pos="0 0 .2"><freejoint name="floating"/>
        <geom name="base" size=".02" mass="1"/>
        <body name="carriage" pos=".1 0 0">
          <joint name="slide" type="slide" axis="1 0 0" range="-.02 .02"/>
          <geom name="tip" size=".02" mass="1"/>
        </body>
      </body></worldbody>
      <actuator><position name="drive" joint="slide" kp="1000" {delay}/></actuator>
    </mujoco>''')
    return path


def _assert_unpinned(report):
    assert report['checks']['native_build'] == {'passed': 1}
    assert report['checks']['actuator_response'] == {'unavailable': 1}
    assert report['status'] == 'incomplete'
    assert 'actuator_probe_q' not in report['evidence']
    item, = [x for x in report['items'] if x['check'] == 'actuator_response']
    assert item['cause'] == 'coverage'


@pytest.mark.parametrize('variant', ('delayed_drive', 'native_contact'))
def test_wrapper_is_never_rebuilt_from_ir_for_actuation(tmp_path, variant):
    pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')
    if variant == 'delayed_drive':
        asset = Asset.load(_floating_slide(tmp_path / 'delay.xml', floor=True, delay='nsample="1000" delay=".5"'))
    else:
        canonical = _floating_slide(tmp_path / 'canonical.xml', floor=True)
        selected = _floating_slide(tmp_path / 'alternate.xml', floor=True, margin=.08)
        asset = Asset.load({'*': canonical, 'mujoco:physics': selected}, strict_sources={'mujoco:physics': False})
    report = run_loaded(asset, 'mujoco', device='cpu', samples=1)
    selection = report['evidence']['asset_selection']['mujoco:physics']
    assert selection['native'] and selection['source_key'] == ('*' if variant == 'delayed_drive' else 'mujoco:physics')
    _assert_unpinned(report)


def test_isolated_pin_keeps_native_source_and_fails_if_it_changes(tmp_path, monkeypatch):
    pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')
    from unienv_sim.assets import loaded_parity

    # A delay is native-only. If the pin substituted canonical IR, the drive
    # would respond immediately and pass instead of failing the prediction.
    asset = Asset.load(_floating_slide(tmp_path / 'native.xml', floor=False, delay='nsample="1000" delay=".5"'))
    report = run_loaded(asset, 'mujoco', device='cpu', samples=1)
    assert report['evidence']['actuator_probe_pin']['source_match']
    assert report['checks']['actuator_response'] == {'failed': 1}

    actual = loaded_parity._pin_identity
    identities = []

    def changed(world):
        identity = actual(world)
        identities.append(identity)
        return identity if len(identities) == 1 else (*identity[:2], 'changed model bytes')

    monkeypatch.setattr(loaded_parity, '_pin_identity', changed)
    report = run_loaded(asset, 'mujoco', device='cpu', samples=1)
    assert len(identities) == 2 and identities[0] == identities[1] is not None
    assert not report['evidence']['actuator_probe_pin']['source_match']
    _assert_unpinned(report)


def test_native_veto_uses_next_canonical_candidate():
    ir = AssetIR('slide', 'a', (Link('a'), Link('b')),
                 (Joint('slide', 'prismatic', 'a', 'b', limits=JointLimits(-1., 1.), default_position=.5),))
    native_q = []
    evidence = {}

    def native(q):
        native_q.append(q.item())
        return {'active_pairs': int(len(native_q) == 1)}

    assert select_configuration(ir, 0, lambda q: {'active_pairs': 0}, native, evidence).item() == .5
    assert native_q == [0., .5]
    assert evidence['native_rejections'] == 1
    assert evidence['selected']['attempt'] == 1


def test_canonical_collision_reference_preserves_both_coupled_slide_coordinates():
    pytest.importorskip('mujoco')
    from unienv_sim import Pose
    from unienv_sim.assets import CollisionGeom, Sphere
    from unienv_sim.assets._probe_configurations import CanonicalContacts

    # On MuJoCo 3.12, the full MJCF exporter passes a 12-entry affine equality
    # record to an 11-entry API. Only the collision reference can omit it.
    def sphere(name):
        return CollisionGeom(name, Sphere(.04))

    ir = AssetIR('coupled', 'base', (Link('base'), Link('left', collisions=(sphere('left_ball'),)),
                                    Link('right', collisions=(sphere('right_ball'),))),
                 (Joint('a', 'prismatic', 'base', 'left', axis=(1., 0., 0.), limits=JointLimits(-.2, .2)),
                  Joint('b', 'prismatic', 'base', 'right', origin=Pose((.02, 0., 0.)), axis=(-1., 0., 0.),
                        limits=JointLimits(-.2, .2))),
                 actuators=(Actuator('servo', 'a', 'position', kp=20.),), couplings=(JointCoupling('b', 'a'),))
    asset = Asset(ir)
    collision = CanonicalContacts(asset, ir)
    assert collision.source == 'canonical_ir_to_mjcf'
    assert collision.model.neq == collision.model.nu == 0
    assert collision(np.array([[0., 0.]]))['active_pairs'] == 1
    assert collision(np.array([[-.1, -.1]]))['active_pairs'] == 0
    assert asset.ir.couplings == (JointCoupling('b', 'a'),) and len(asset.ir.actuators) == 1
