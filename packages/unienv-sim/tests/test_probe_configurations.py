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


@pytest.mark.parametrize('margin,pass_expected', [(.005, True), (.03, False)])
def test_actuator_probe_stays_outside_authored_limit_margins(tmp_path, margin, pass_expected):
    pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')
    xml = tmp_path / 'limited.xml'
    xml.write_text(f'''<mujoco model="limited"><option timestep=".002"/>
      <worldbody><body name="mount"><body name="slide_body">
      <joint name="slide" type="slide" range="0 .05" margin="{margin}"/>
      <geom type="sphere" size=".02" mass="1"/>
      </body></body></worldbody>
      <actuator><position name="servo" joint="slide" kp="600"/></actuator></mujoco>''')
    asset = Asset.load(xml)
    report = run_loaded(asset, 'mujoco', device='cpu', seed=0, samples=1)
    if pass_expected:
        q, = report['evidence']['actuator_probe_q']
        assert margin < q < .05 - margin
        assert report['checks']['actuator_response'] == {'passed': 1}
    else:
        assert 'actuator_probe_q' not in report['evidence']
        item, = (x for x in report['items'] if x['check'] == 'actuator_response')
        assert item['status'] == 'unavailable' and item['cause'] == 'coverage'
        assert "joint 'slide'" in item['detail'] and 'authored limit margin' in item['detail']


def test_contact_free_pose_with_active_tendon_limit_is_rejected(tmp_path):
    pytest.importorskip('mujoco')
    from unienv_sim.assets._probe_configurations import CanonicalContacts

    xml = tmp_path / 'tendon.xml'
    xml.write_text('''<mujoco model="limited_tendon"><worldbody><body name="mount">
      <body name="slide_body"><joint name="slide" type="slide" range="0 .1"/>
      <geom type="sphere" size=".02" mass="1"/></body></body></worldbody>
      <tendon><fixed name="stroke" range="0 .04" margin=".005">
      <joint joint="slide" coef="1"/></fixed></tendon></mujoco>''')
    asset = Asset.load(xml)
    screen = CanonicalContacts(asset, asset.ir)
    at_midpoint = screen(np.array([[.05]]))
    assert at_midpoint['active_pairs'] == 0
    assert at_midpoint['active_limits'] == [{'kind': 'tendon', 'name': 'stroke'}]
    evidence = {}
    chosen = select_configuration(asset.ir, 0, screen, lambda _: None, evidence)
    assert .005 < chosen.item() < .035
    assert evidence['limit_rejections'] > 0
    assert 'active_limits' not in screen(chosen)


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


def test_loaded_probe_vetoes_native_same_pose_contact_without_stepped_readback(contact_arm, monkeypatch):
    from unienv_sim.assets import loaded_parity

    observe = loaded_parity.contact_evidence
    observed = 0

    def native(*args):
        nonlocal observed
        observed += 1
        return {'active_pairs': 1, 'deepest': [{'geoms': ['variant_a', 'variant_b']}]} if observed == 1 else observe(*args)

    monkeypatch.setattr(loaded_parity, 'contact_evidence', native)
    monkeypatch.setattr(loaded_parity, 'stepped_contact_evidence', lambda *_: None)
    report = run_loaded(contact_arm(.2), 'mujoco', device='cpu', seed=7, samples=1)
    evidence = report['evidence']['actuator_probe_sampling']
    assert evidence['native_rejections'] == 1
    assert any(trial.get('native', {}).get('active_pairs') == 1 for trial in evidence['trials'])
    assert evidence['selected']['native']['active_pairs'] == 0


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


@pytest.mark.parametrize('damping,hosted', [(.2, False), (.2, True), (4., False)])
def test_capped_drive_on_fixed_standalone_scene_base(tmp_path, damping, hosted):
    pytest.importorskip('mujoco')
    pytest.importorskip('unienv_sim_mujoco.spec')
    pytest.importorskip('pxr.Usd')
    from pxr import Usd, UsdGeom, UsdPhysics as P
    from unienv_sim import HostConfig

    path = tmp_path / 'lid.usda'
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    UsdGeom.SetStageUpAxis(stage, 'Z')
    stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, '/Bin').GetPrim())
    for name, z in [('base', -.2), ('lid', .2)]:
        body = UsdGeom.Xform.Define(stage, '/Bin/' + name).GetPrim()
        P.RigidBodyAPI.Apply(body)
        if name == 'base':
            P.ArticulationRootAPI.Apply(body)
        cube = UsdGeom.Cube.Define(stage, f'/Bin/{name}/box')
        cube.CreateSizeAttr(.1)
        cube.AddTranslateOp().Set((0., 0., z))
        P.CollisionAPI.Apply(cube.GetPrim())
    hinge = P.RevoluteJoint.Define(stage, '/Bin/hinge')
    hinge.CreateBody0Rel().SetTargets(['/Bin/base'])
    hinge.CreateBody1Rel().SetTargets(['/Bin/lid'])
    hinge.CreateLowerLimitAttr(-90.)
    hinge.CreateUpperLimitAttr(2.)
    drive = P.DriveAPI.Apply(hinge.GetPrim(), 'angular')
    drive.CreateStiffnessAttr(20.)
    drive.CreateDampingAttr(damping)
    drive.CreateMaxForceAttr(1.)
    stage.GetRootLayer().Save()
    asset = Asset.load(path)
    base = asset.ir.standalone_scene_base.name
    report = run_loaded(asset, 'mujoco', device='cpu', samples=1, host=HostConfig() if hosted else None)
    evidence = report['evidence']
    assert evidence['actuator_probe_pin'] == {'mode': 'fixed_scene_base', 'joint': base, 'joints': ['hinge']}
    assert 'timestep_after_probe' in evidence and 'actuator_surrogate' not in evidence
    assert len(evidence['actuator_probe_q']) == 1
    if damping == 4.:
        # Verified placement is not sufficient for a pass: this drive's
        # response remains below resolution even on the bounded retry.
        item, = (i for i in report['items'] if i['check'] == 'actuator_response')
        assert item['status'] == 'unavailable' and 'below resolution' in item['detail']
        assert 0. < abs(item['actual']) <= item['tolerance']['resolution']
    else:
        assert report['checks']['actuator_response'] == {'passed': 1}, report['items']


def test_fixed_scene_coordinates_require_complete_scalar_map():
    from dataclasses import replace
    from unienv_sim.assets.loaded_parity import _fixed_scene_coordinates
    from unienv_sim.state import fields as f
    from unienv_sim.world.index import EntityIndex

    ir = AssetIR('arm', 'base', tuple(map(Link, ('base', 'A', 'B'))),
                 (Joint('a', 'revolute', 'base', 'A'), Joint('b', 'revolute', 'A', 'B')))
    index = EntityIndex(('a', 'b'), (), (1, 0), ())
    state = {f.JOINT_POS: np.zeros((1, 2)), f.JOINT_VEL: np.zeros((1, 2))}
    assert _fixed_scene_coordinates(index, state, ir)
    assert not _fixed_scene_coordinates(replace(index, joint_names=('b', 'a')), state, ir)
    assert not _fixed_scene_coordinates(replace(index, native_joint_ids=(0, 0)), state, ir)
    assert not _fixed_scene_coordinates(replace(index, native_joint_ids=(1, 2)), state, ir)
    assert not _fixed_scene_coordinates(index, {**state, f.JOINT_POS: np.zeros((1, 9))}, ir)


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



@pytest.mark.parametrize('approximation', ('boundingSphere', 'convexHull'))
def test_canonical_collision_screen_checks_usd_mesh_approximation(tmp_path, approximation):
    pytest.importorskip('mujoco')
    pytest.importorskip('pxr.Usd')
    from unienv_sim.assets._probe_configurations import CanonicalContacts, ProbeUnavailable
    from unienv_sim.assets.composition import Composition, PartInterface
    from unienv_sim.assets import Frame

    path = tmp_path / 'slide.usda'
    path.write_text('''#usda 1.0
(
    defaultPrim = "Robot"
    metersPerUnit = 1
    upAxis = "Z"
)
def Xform "Robot" {
    def Xform "Base" (prepend apiSchemas = ["PhysicsRigidBodyAPI", "PhysicsMassAPI"]) {
        float physics:mass = 1
        float3 physics:diagonalInertia = (.1, .1, .1)
        def Mesh "Collider" (prepend apiSchemas = ["PhysicsCollisionAPI", "PhysicsMeshCollisionAPI"]) {
            token physics:approximation = "APPROXIMATION"
            uniform token subdivisionScheme = "none"
            point3f[] points = [(-.05,-.5,-.05),(.05,-.5,-.05),(.05,.5,-.05),(-.05,.5,-.05),
                                (-.05,-.5,.05),(.05,-.5,.05),(.05,.5,.05),(-.05,.5,.05)]
            int[] faceVertexCounts = [4,4,4,4,4,4]
            int[] faceVertexIndices = [0,3,2,1,4,5,6,7,0,1,5,4,2,3,7,6,0,4,7,3,1,2,6,5]
        }
    }
    def Xform "Slider" (prepend apiSchemas = ["PhysicsRigidBodyAPI", "PhysicsMassAPI"]) {
        float physics:mass = 1
        float3 physics:diagonalInertia = (.1, .1, .1)
        def Sphere "Tip" (prepend apiSchemas = ["PhysicsCollisionAPI"]) {
            double radius = .04
        }
    }
    def PhysicsPrismaticJoint "Slide" {
        rel physics:body0 = </Robot/Base>
        rel physics:body1 = </Robot/Slider>
        uniform token physics:axis = "X"
        bool physics:collisionEnabled = true
        float physics:lowerLimit = -2
        float physics:upperLimit = 2
    }
}
'''.replace('APPROXIMATION', approximation))
    asset = Asset.load(path)
    # A bounding sphere enclosing the source vertices reaches at least .5 m
    # along X, but the triangle-mesh substitute reaches only .05 m.
    if approximation == 'boundingSphere':
        with pytest.raises(ProbeUnavailable, match='usd_collision_approximation'):
            CanonicalContacts(asset, asset.ir)
        asset._interface = PartInterface('arm', {'flange': Frame('flange', 'Slider')})
        composed = Asset.compose(Composition('arm', {'arm': asset}, ()), name='composed')
        with pytest.raises(ProbeUnavailable, match='usd_collision_approximation'):
            CanonicalContacts(composed, composed.ir)
    else:
        screen = CanonicalContacts(asset, asset.ir)
        for x, contacts in ((.30, 0), (.05, 1)):
            q = np.asarray([[x if j.type == 'prismatic' else 0. for j in asset.ir.movable_joints]])
            assert screen(q)['active_pairs'] == contacts


def test_canonical_collision_screen_refuses_convexification_of_usd_primitive(tmp_path):
    pytest.importorskip('mujoco')
    pytest.importorskip('pxr.Usd')
    from unienv_sim.assets._probe_configurations import CanonicalContacts, ProbeUnavailable

    path = tmp_path / 'cylinder.usda'
    path.write_text('''#usda 1.0
(metersPerUnit = 1)
def Cylinder "Roller" (prepend apiSchemas = ["PhysicsCollisionAPI"]) {
    uniform token axis = "X"
    double radius = 0.05
    double height = 0.3
}
''')
    asset = Asset.load(path)
    with pytest.raises(ProbeUnavailable, match='usd_primitive_transform'):
        CanonicalContacts(asset, asset.ir)
    # The exported mesh is also identified as inexact independently of the USD loss.
    with pytest.raises(ProbeUnavailable, match='mesh_collision'):
        CanonicalContacts(Asset(asset.ir), asset.ir)


def test_canonical_collision_screen_preserves_mjcf_convex_hull(tmp_path):
    pytest.importorskip('mujoco')
    from unienv_sim.assets._probe_configurations import CanonicalContacts

    (tmp_path / 'tetra.obj').write_text('''v 0 0 0
v .1 0 0
v 0 .1 0
v 0 0 .1
f 1 3 2
f 1 2 4
f 1 4 3
f 2 3 4
''')
    model = tmp_path / 'hull.xml'
    model.write_text('''<mujoco>
      <asset><mesh name="tetra" file="tetra.obj"/></asset>
      <worldbody>
        <body name="base"><geom type="mesh" mesh="tetra"/>
          <body name="tip" pos="0.02 0.02 0.02">
            <joint name="slide" type="slide" axis="1 0 0" range="-.2 .2"/>
            <geom size=".01"/>
          </body>
        </body>
      </worldbody>
    </mujoco>''')
    asset = Asset.load(model)
    native = CanonicalContacts(asset, asset.ir)
    converted = CanonicalContacts(Asset(asset.ir), asset.ir)
    assert converted.source == 'canonical_ir_to_mjcf'
    for q, expected in [(0., 1), (.16, 0)]:
        assert native(np.array([[q]]))['active_pairs'] == converted(np.array([[q]]))['active_pairs'] == expected


def test_canonical_collision_screen_refuses_inverted_usd_group_in_composition(tmp_path):
    pytest.importorskip('mujoco')
    pytest.importorskip('pxr.Usd')
    from unienv_sim.assets import Frame
    from unienv_sim.assets._probe_configurations import CanonicalContacts, ProbeUnavailable
    from unienv_sim.assets.composition import Composition, PartInterface

    path = tmp_path / 'inverted.usda'
    path.write_text('''#usda 1.0
(metersPerUnit = 1)
def Sphere "Ball" (prepend apiSchemas = ["PhysicsCollisionAPI"]) {
    double radius = .025
}
def PhysicsCollisionGroup "Group" (prepend apiSchemas = ["CollectionAPI:colliders"]) {
    rel collection:colliders:includes = </Ball>
    bool physics:invertFilteredGroups = true
}
''')
    part = Asset.load(path)
    source = part._imports[part._canonical]
    loss, = [e for e in source.loss.entries if e.feature == 'usd_collision_group']
    assert loss.category == 'refused' and loss.collision_exact is False
    part._interface = PartInterface('arm', {'flange': Frame('flange', part.ir.root)})
    assembly = Asset.compose(Composition('arm', {'arm': part}, ()), name='assembly')
    for asset in (part, assembly):
        with pytest.raises(ProbeUnavailable, match='usd_collision_group'):
            CanonicalContacts(asset, asset.ir)

    # A refused import must also block when no producer marked its exactness.
    from dataclasses import replace
    part._imports[part._canonical] = replace(source, loss=replace(source.loss, entries=(replace(loss, collision_exact=None),)))
    with pytest.raises(ProbeUnavailable, match='usd_collision_group'):
        CanonicalContacts(assembly, assembly.ir)


def test_diagnostic_wrapper_pin_only_clears_floors(tmp_path):
    pytest.importorskip('mujoco')
    from unienv_sim.assets._probe_configurations import (
        CanonicalContacts, FLOOR_CLEARANCE_M, FLOOR_DROP_M, pinned_surrogate,
    )

    path = tmp_path / 'scene.xml'
    path.write_text('''<mujoco model="grounded">
      <compiler angle="radian"/>
      <worldbody><geom name="floor" type="plane" size="1 1 .01"/>
        <geom name="obstacle" type="box" size=".01 .01 .01" pos=".15 0 .06"/>
        <body name="base" pos="0 0 .06"><freejoint name="floating"/>
          <geom name="base_geom" type="sphere" size=".06"/>
          <body name="tip" pos=".15 0 0"><joint name="z" type="slide" range="-.12 .12"/>
            <geom name="finger" size=".005"/></body>
        </body>
      </worldbody><actuator><position name="servo" joint="z" kp="1"/></actuator>
    </mujoco>''')
    asset = Asset.load(path)
    reference, floors = pinned_surrogate(asset.ir)
    ir = reference.with_pinned_scene_base()
    assert floors == ('floor',) and asset.ir.scene_base == 'floating' and ir.scene_base is None
    original, obstacle = asset.ir.links[0].collisions
    lowered, unchanged = ir.links[0].collisions
    assert unchanged == obstacle
    assert lowered.origin.position[2] == original.origin.position[2] - FLOOR_DROP_M
    pinned = Asset(ir)
    screen = CanonicalContacts(pinned, ir, floors=floors, reference_ir=reference)
    assert any('obstacle' in geom for geom in screen(np.array([[0.]]))['deepest'][0]['geoms'])
    assert screen(np.array([[.03]]))['active_pairs'] == 0
    q = np.array([[.005 - .06 - FLOOR_DROP_M + FLOOR_CLEARANCE_M / 2]])
    assert CanonicalContacts(pinned, ir, reference_ir=reference)(q)['active_pairs'] == 0
    hit, = screen(q)['deepest']
    assert any('finger' in geom for geom in hit['geoms'])
    assert hit['distance_m'] == pytest.approx(-FLOOR_CLEARANCE_M / 2)


def test_usd_preserves_a_marked_free_scene_wrapper(tmp_path):
    pytest.importorskip('mujoco')
    pytest.importorskip('pxr')
    path = tmp_path / 'scene.xml'
    path.write_text('''<mujoco model="scene"><worldbody>
      <geom name="ground" type="plane" size="1 1 .01"/>
      <geom name="curb" type="box" size=".05 .05 .05" pos=".5 0 .05"/>
      <body name="base" pos="0 0 .1"><freejoint name="floating"/>
        <geom type="sphere" size=".03"/>
        <body name="tip" pos="0 0 .1"><joint name="slide" type="slide"/><geom size=".03"/></body>
      </body>
    </worldbody></mujoco>''')
    original = Asset.load(path)
    assert original.ir.scene_base == 'floating'
    realized = Asset.load(original.export('usd', tmp_path / 'converted', role='physics').path)
    assert realized.ir.scene_base == 'floating'
    assert realized.ir.scene_base_joint.parent == realized.ir.root == original.ir.root
    assert realized.ir.scene_base_joint.child == 'base'
    assert realized.ir.mobile_links == original.ir.mobile_links
    assert realized.ir.links[0].inertial is None  # The anchor's curb has volume, but is not a rigid body.
    assert type(realized.ir.links[0].collisions[0].geometry).__name__ == 'Plane'
    assert not any(d.code == 'USD_FREE_BASE' for d in realized.diagnostics)


def test_unmarked_scene_base_keeps_legacy_recording_fingerprint():
    from dataclasses import replace

    from unienv_sim.assets import Box, CollisionGeom
    from unienv_sim.assets._resources import fingerprint

    ir = AssetIR('example', 'world', (Link('world'), Link('base', collisions=(CollisionGeom('shell', Box((1., 2., 3.))),))),
                 (Joint('floating', 'floating', 'world', 'base'),))
    legacy = ir.to_dict()
    assert 'scene_base' not in legacy
    assert AssetIR.from_dict(legacy) == ir
    # Recorded with main before scene_base was added to the schema.
    assert fingerprint(ir) == '8a01aaf58c037488a656b05ef089c504e0dfa681410c7b5b4bbe470808c9a585'

    marked = replace(ir, scene_base='floating')
    assert marked.to_dict()['scene_base'] == 'floating'
    assert AssetIR.from_dict(marked.to_dict()) == marked
    assert fingerprint(marked) != fingerprint(ir)
    assert marked.content_hash() != ir.content_hash()


@pytest.mark.parametrize('floor', [False, True])
def test_source_clock_survives_pinned_probe_paths(tmp_path, floor):
    pytest.importorskip('mujoco')
    from unienv_sim import HostConfig

    path = _floating_slide(tmp_path / 'pin.xml', floor=floor)
    path.write_text(path.read_text().replace('<worldbody>', '<option timestep=".004"/><worldbody>'))
    report = run_loaded(Asset.load(path), 'mujoco', device='cpu', samples=1, host=HostConfig())
    timing = report['evidence']['timestep']
    assert timing['timestep_s'] == timing['native_subtimestep_s'] == .004, report['items']
    assert timing['control_dt_s'] == .012
    if floor:
        _assert_unpinned(report)
        surrogate = report['evidence']['actuator_surrogate']
        assert surrogate['evidence_only']
        assert surrogate['evidence']['timestep'] == timing
    else:
        pin = report['evidence']['actuator_probe_pin']
        assert pin['source_match'] and pin['native_subtimestep_s'] == .004, report['items']
        assert 'physics_timestep' not in report['checks']


def test_refused_mjcf_tendon_drive_does_not_block_exact_collision_observation(tmp_path):
    pytest.importorskip('mujoco')
    from unienv_sim.assets._probe_configurations import _blocking_source_losses
    from unienv_sim.assets.loaded_parity import run_loaded

    path = tmp_path / 'tendon.xml'
    path.write_text('''<mujoco><worldbody>
      <body name="a"><joint name="a" type="slide" range="-.1 .1"/><geom name="a" size=".01"/></body>
      <body name="b" pos=".2 0 0"><joint name="b" type="slide" range="-.1 .1"/><geom name="b" size=".01"/></body>
      </worldbody><tendon><fixed name="pair"><joint joint="a" coef="1"/><joint joint="b" coef="1"/>
      </fixed></tendon><actuator><motor name="drive" tendon="pair"/></actuator></mujoco>''')
    # Use an otherwise native source, including the drive that cannot be
    # represented as a portable scalar transmission.
    asset = Asset.load({'*': path})
    source = asset._imports[asset._canonical]
    loss, = [entry for entry in source.loss.entries if entry.feature == 'tendon_actuator']
    assert loss.category == 'refused' and loss.collision_exact is True
    assert not list(_blocking_source_losses(asset))
    report = run_loaded(asset, 'mujoco', samples=1, device='cpu')
    assert report['checks']['collision_geometry.volume'] == {'passed': 2}, report['items']
    assert report['status'] == 'incomplete'
    assert any(item['check'].startswith('actuator_response') and item['status'] == 'unavailable'
               for item in report['items'])


@pytest.mark.parametrize('selected_key', ['mujoco:physics', 'mujoco:render'])
@pytest.mark.parametrize('verbatim_part', [False, True], ids=['standalone', 'verbatim_part'])
def test_g7_records_omitted_actuators_only_from_the_selected_native_sources(tmp_path, selected_key, verbatim_part):
    pytest.importorskip('mujoco')
    import json

    from unienv_sim.assets import Frame
    from unienv_sim.assets.composition import Composition, PartInterface
    from unienv_sim.assets.loaded_parity import run_loaded

    passive = '''<mujoco><worldbody>
      <body name="a"><joint name="a" type="slide" range="-.1 .1"/><geom name="a" size=".01"/></body>
      <body name="b" pos=".2 0 0"><joint name="b" type="slide" range="-.1 .1"/><geom name="b" size=".01"/></body>
      </worldbody><tendon><fixed name="pair"><joint joint="a" coef="1"/><joint joint="b" coef="1"/>
      </fixed></tendon></mujoco>'''
    (tmp_path/'passive.xml').write_text(passive)
    (tmp_path/'driven.xml').write_text(passive.replace('</mujoco>',
        '<actuator><motor name="drive" tendon="pair"/></actuator></mujoco>'))
    manifest = tmp_path/'manifest.json'
    manifest.write_text(json.dumps({'sources': {'*': 'passive.xml', selected_key: 'driven.xml'}}))
    asset = Asset.load(manifest)
    assert not asset.ir.actuators
    if verbatim_part:
        asset._interface = PartInterface('arm', {'flange': Frame('flange', 'a')})
        asset = Asset.compose(Composition('arm', {'arm': asset}, ()), name='assembly')
    report = run_loaded(asset, 'mujoco', device='cpu', samples=1)
    assert report['checks']['collision_geometry.volume'] == {'passed': 2}
    if verbatim_part:
        assert report['evidence']['realization']['status'] == 'passed'
        assert report['evidence']['part_selections'][0]['source_key'] == (
            selected_key if selected_key == 'mujoco:physics' else '*')
    if selected_key == 'mujoco:physics':
        assert report['status'] == 'incomplete'
        gap, = [item for item in report['items'] if item['check'] == 'actuator_response.native_only']
        assert gap['cause'] == 'canonical_representation_gap' and gap['status'] == 'unavailable'
        assert "actuator 'drive'" in gap['detail']
        if verbatim_part:
            assert gap['subject'].startswith('arm/')
    else:
        assert report['status'] == 'passed', report['items']


@pytest.mark.parametrize('source_key', ['*', 'mujoco:physics', 'mujoco:render'])
def test_mjcf_read_only_sensor_loss_does_not_prevent_measuring_colliders(tmp_path, source_key):
    pytest.importorskip('mujoco')
    from unienv_sim.assets.loaded_parity import run_loaded

    passive = '''<mujoco><worldbody><body name="part"><geom name="ball" size=".05"/>
        <site name="sample" size=".01"/></body></worldbody></mujoco>'''
    path, with_sensor = tmp_path / 'passive.xml', tmp_path / 'sensor.xml'
    path.write_text(passive)
    with_sensor.write_text(passive.replace('</mujoco>',
        '<sensor><framepos name="position" objtype="site" objname="sample"/></sensor></mujoco>'))
    asset = Asset.load({'*': path, source_key: with_sensor})
    source = asset._imports[source_key]
    refusal, = [loss for loss in source.loss.entries if loss.feature == 'sensor']
    assert refusal.collision_exact is True and refusal.category == 'refused'
    assert "sensor 'position' (framepos)" in refusal.detail
    assert "framepos[@name='position']" in refusal.item
    report = run_loaded(asset, 'mujoco', samples=1, device='cpu')
    assert report['checks']['collision_geometry.volume'] == {'passed': 1}
    assert report['checks']['collision_geometry.signed_distance'] == {'passed': 1}
    if source_key == 'mujoco:render':
        assert 'sensor.native_only' not in report['checks']
        assert report['status'] == 'passed'
    else:
        assert report['checks']['sensor.native_only'] == {'unavailable': 1}
        assert report['status'] == 'incomplete'


@pytest.mark.parametrize('source_key', ['*', 'mujoco:physics'])
def test_mjcf_file_attachment_fails_closed_with_compiled_sensor_diagnostic(tmp_path, source_key):
    mj = pytest.importorskip('mujoco')
    from unienv_sim.assets.convert import AssetError

    (tmp_path / 'sensor.xml').write_text('''<mujoco><worldbody><body name="part">
        <geom name="g" size=".05"/><site name="sample"/></body></worldbody>
        <sensor><framepos name="position" objtype="site" objname="sample"/></sensor></mujoco>''')
    direct = tmp_path / 'passive.xml'
    direct.write_text('''<mujoco><worldbody><body name="child_part">
        <geom name="child_g" size=".05"/><site name="child_sample"/></body></worldbody></mujoco>''')
    attached = tmp_path / 'attached.xml'
    attached.write_text('''<mujoco><asset><model name="child" file="sensor.xml"/></asset><worldbody>
        <attach model="child" body="part" prefix="child_"/></worldbody></mujoco>''')
    compiled = mj.MjModel.from_xml_path(str(attached))
    assert compiled.nsensor == 1 and compiled.sensor(0).name == 'child_position'
    with pytest.raises(AssetError) as exc:
        Asset.load({'*': direct, source_key: attached})
    detail = ' '.join(str(d) for d in exc.value.diagnostics)
    assert 'MJCF_ATTACHMENT_UNVERIFIED' in detail and "sensor 'child_position' (framepos)" in detail


def test_mjcf_attachment_scan_uses_native_nested_include_precedence(tmp_path):
    mj = pytest.importorskip('mujoco')
    from unienv_sim.assets.convert import AssetError

    sub = tmp_path / 'sub'
    sub.mkdir()
    root = tmp_path / 'root.xml'
    root.write_text('<mujoco><include file="sub/nest.xml"/></mujoco>')
    (sub / 'nest.xml').write_text('<mujocoinclude><include file="part.xml"/></mujocoinclude>')
    (sub / 'part.xml').write_text('<mujocoinclude><worldbody><body name="decoy"><geom size=".05"/>'
                                '</body></worldbody></mujocoinclude>')
    (tmp_path / 'part.xml').write_text('<mujocoinclude><asset><model name="child" file="child.xml"/></asset>'
                                     '<worldbody><attach model="child" body="part" prefix="child_"/>'
                                     '</worldbody></mujocoinclude>')
    (tmp_path / 'child.xml').write_text('<mujoco><worldbody><body name="part"><geom size=".05"/>'
                                      '</body></worldbody></mujoco>')
    compiled = mj.MjModel.from_xml_path(str(root))
    assert compiled.body(1).name == 'child_part' and not compiled.nsensor
    with pytest.raises(AssetError) as exc:
        Asset.load(root)
    detail = ' '.join(str(d) for d in exc.value.diagnostics)
    assert 'MJCF_INCLUDE_UNVERIFIED' in detail and 'Ambiguous MJCF include' in detail


def test_mjcf_symlinked_includes_keep_each_lexical_directory(tmp_path):
    mj = pytest.importorskip('mujoco')
    from unienv_sim.assets._resources import resource_files
    from unienv_sim.assets.convert import AssetError

    x, y, shared = (tmp_path / p for p in ('x', 'y', 'shared'))
    for directory in (x, y, shared):
        directory.mkdir()
    (shared / 'nest.xml').write_text('<mujocoinclude><include file="part.xml"/></mujocoinclude>')
    for directory in (x, y):
        (directory / 'nest.xml').symlink_to(shared / 'nest.xml')
    root = tmp_path / 'root.xml'
    root.write_text('<mujoco><include file="x/nest.xml"/><include file="y/nest.xml"/></mujoco>')
    (x / 'part.xml').write_text('<mujocoinclude><asset><model name="child" file="child.xml"/></asset>'
                               '<worldbody><attach model="child" body="part" prefix="child_"/>'
                               '</worldbody></mujocoinclude>')
    (y / 'part.xml').write_text('<mujocoinclude><worldbody><body name="ordinary"><geom size=".05"/>'
                               '</body></worldbody></mujocoinclude>')
    (x / 'child.xml').write_text('<mujoco><worldbody><body name="part"><geom size=".05"/>'
                                      '</body></worldbody></mujoco>')
    compiled = mj.MjModel.from_xml_path(str(root))
    assert {compiled.body(i).name for i in range(1, 3)} == {'child_part', 'ordinary'} and not compiled.nsensor
    with pytest.raises(ValueError, match='File-backed MJCF <attach>'):
        resource_files(root)
    with pytest.raises(AssetError) as exc:
        Asset.load(root)
    detail = ' '.join(str(d) for d in exc.value.diagnostics)
    assert 'MJCF_ATTACHMENT_UNVERIFIED' in detail and str(x / 'part.xml') in detail



def test_mjcf_rejects_native_backslash_include_with_literal_decoy(tmp_path):
    mj = pytest.importorskip('mujoco')
    from unienv_sim.assets._resources import native_source_hashes
    from unienv_sim.assets.convert import AssetError

    sub = tmp_path / 'sub'
    sub.mkdir()
    root = tmp_path / 'root.xml'
    name = r'sub\part.xml'
    root.write_text(f'<mujoco><include file="{name}"/></mujoco>')
    (tmp_path / name).write_text('<mujocoinclude><worldbody><body name="decoy"><geom size=".05"/>'
                                 '</body></worldbody></mujocoinclude>')
    (sub / 'part.xml').write_text('<mujocoinclude><asset><model name="child" file="child.xml"/></asset>'
                                 '<worldbody><attach model="child" body="part" prefix="child_"/>'
                                 '</worldbody></mujocoinclude>')
    (sub / 'child.xml').write_text('<mujoco><worldbody><body name="part"><geom size=".05"/>'
                                  '</body></worldbody></mujoco>')
    assert mj.MjModel.from_xml_path(str(root)).body(1).name == 'child_part'
    with pytest.raises(AssetError) as exc:
        Asset.load(root)
    assert any(d.code == 'MJCF_INCLUDE_UNVERIFIED' for d in exc.value.diagnostics)
    with pytest.raises(ValueError, match='Unsafe MJCF include'):
        native_source_hashes(root)


def test_mjcf_hashes_compiled_asset_path_after_included_compiler_override(tmp_path, monkeypatch):
    mj = pytest.importorskip('mujoco')
    from unienv_sim.assets._resources import native_source_hashes

    a, b = tmp_path / 'a', tmp_path / 'b'
    a.mkdir()
    b.mkdir()
    tetrahedron = 'v 0 0 0\nv {k} 0 0\nv 0 {k} 0\nv 0 0 {k}\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n'
    (a / 'object.obj').write_text(tetrahedron.format(k=10))
    actual = b / 'object.obj'
    actual.write_text(tetrahedron.format(k=2))
    root, inc = tmp_path / 'root.xml', tmp_path / 'compiler.xml'
    body = ('<asset><mesh name="shape" file="object.obj"/></asset>'
            '<worldbody><body name="b"><geom type="mesh" mesh="shape"/></body></worldbody>')
    inc.write_text('<mujocoinclude><compiler assetdir="b"/></mujocoinclude>')
    root.write_text('<mujoco><compiler meshdir="a"/><include file="compiler.xml"/>' + body + '</mujoco>')
    model = mj.MjModel.from_xml_path(str(root))
    assert b'b/object.obj' in model.paths and model.body(1).mass.item() == pytest.approx(4000. / 3.)
    before = native_source_hashes(root)
    assert {'compiler.xml', 'b/object.obj'} <= before.keys() and 'a/object.obj' not in before
    assert Asset.load(root).ir.links[-1].inertial.mass == pytest.approx(4000. / 3.)
    # Advance the effective native filesystem stamp without a sleep.
    import os

    st = actual.stat()
    actual.write_text(tetrahedron.format(k=4))
    os.utime(actual, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))

    def reject_global_eviction(*_):
        pytest.fail('bypassed imports must not evict unrelated native assets')

    monkeypatch.setattr(mj, 'mj_clearCache', reject_global_eviction)
    after = native_source_hashes(root)
    assert after['b/object.obj'] != before['b/object.obj'] and after['root.xml'] == before['root.xml']
    assert Asset.load(root).ir.links[-1].inertial.mass == pytest.approx(32000. / 3.)


@pytest.mark.parametrize('compiler_dir', [None, 'meshdir', 'assetdir'])
def test_mjcf_does_not_cache_an_asset_search_fallback(tmp_path, monkeypatch, compiler_dir):
    mj = pytest.importorskip('mujoco')
    from unienv_sim.assets._resources import source_fingerprint

    monkeypatch.setenv('XDG_CACHE_HOME', str(tmp_path / 'cache'))
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache' / 'unienv_sim'))
    root = tmp_path / 'root.xml'
    if compiler_dir is None:
        include_dir = fallback = tmp_path / 'sub'
        preferred = tmp_path
        include_dir.mkdir()
        root.write_text('<mujoco><include file="sub/body.xml"/></mujoco>')
    else:
        include_dir = fallback = tmp_path
        preferred = tmp_path / 'meshes'
        preferred.mkdir()
        root.write_text(f'<mujoco><compiler {compiler_dir}="meshes"/><include file="body.xml"/></mujoco>')
    (include_dir / 'body.xml').write_text('''<mujocoinclude><asset><mesh name="shape" file="object.obj"/></asset>
        <worldbody><body name="b"><geom type="mesh" mesh="shape"/></body></worldbody></mujocoinclude>''')
    tetrahedron = 'v 0 0 0\nv {k} 0 0\nv 0 {k} 0\nv 0 0 {k}\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n'
    fallback_file, preferred_file = fallback / 'object.obj', preferred / 'object.obj'
    fallback_file.write_text(tetrahedron.format(k=2))
    old = Asset.load(root)
    before = source_fingerprint(root, old.ir)
    assert Asset.load(root).ir.links[-1].inertial.mass == pytest.approx(4000. / 3.)
    assert source_fingerprint(root, old.ir) == before
    assert fallback_file.relative_to(tmp_path).as_posix() in old._imports['*'].native_files

    # No existing dependency changed, but the compiled search winner did.
    preferred_file.write_text(tetrahedron.format(k=4))
    native = mj.MjModel.from_xml_path(str(root))
    assert native.body(1).mass.item() == pytest.approx(32000. / 3.)
    assert bytes(preferred_file.relative_to(tmp_path).as_posix(), 'utf-8') in native.paths
    assert source_fingerprint(root, old.ir) != before  # even with the previous IR
    updated = Asset.load(root)
    assert updated.ir.links[-1].inertial.mass == pytest.approx(32000. / 3.)
    assert preferred_file.relative_to(tmp_path).as_posix() in updated._imports['*'].native_files


@pytest.mark.parametrize('force_policy', [False, True])
def test_mjcf_uncached_import_preserves_reference_texture(tmp_path, monkeypatch, force_policy):
    mj = pytest.importorskip('mujoco')
    from PIL import Image

    assets = tmp_path / 'assets'
    assets.mkdir()
    tex = assets / 'tex.png'
    Image.new('RGB', (2, 2), (23, 42, 61)).save(tex)
    root = tmp_path / 'root.xml'
    embed = 'auto' if force_policy else 'false'
    root.write_text(f'''<mujoco><compiler texturedir="assets"/><asset>
        <texture name="tex" type="2d" file="tex.png" embed="{embed}"/>
        <material name="finish" texture="tex"/></asset>
        <worldbody><body name="b"><geom size=".05" material="finish"/></body></worldbody></mujoco>''')
    if force_policy:
        class NativeSpec:
            @staticmethod
            def from_file(*args, native=mj.MjSpec.from_file, **kwargs):
                spec = native(*args, **kwargs)
                spec.compiler.passthrough = mj.mjtPassthrough.mjPASSTHROUGH_TEXTURES
                return spec

        monkeypatch.setattr(mj, 'MjSpec', NativeSpec)
    model = mj.MjSpec.from_file(str(root)).compile()
    assert model.tex_adr.tolist() == [-1]
    asset = Asset.load(root)
    import_result = asset._imports['*']
    assert import_result.native_files['assets/tex.png']
    assert asset.ir.links[-1].visuals[0].material.base_color_texture == 'assets/tex.png'
