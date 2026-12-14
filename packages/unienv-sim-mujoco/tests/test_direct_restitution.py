"""Direct solref parity with portable, batched impact geometries."""
import os

import numpy as np
import pytest

from unienv_sim import Asset, ObjectSpec, PhysicsSpec, Pose, SceneSpec, make_world
from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, ContactParams, Inertial, Link, Plane, Sphere
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.plugins import resolve_component


_COEFFICIENTS = np.array([.1, .2, .5, .8, .95, .99], dtype=np.float32)


def _body(name, geometry, *, authored=None, fixed=False, quaternion=(1., 0., 0., 0.), inertia=.02, friction=.01):
    link = Link(name, None if fixed else Inertial(1., inertia=(inertia, inertia, inertia, 0., 0., 0.)),
                collisions=(CollisionGeom(name, geometry, contact=ContactParams(friction=friction, restitution=authored)),))
    return ObjectSpec(name, Asset(AssetIR(name, name, (link,))), fixed=fixed, pose=Pose(quat=quaternion))


@pytest.fixture(params=['mujoco', 'mjwarp'])
def restitution_backend(request):
    if request.param == 'mjwarp' and os.environ.get('UNIENV_TEST_MJWARP_GPU') != '1':
        pytest.skip('set UNIENV_TEST_MJWARP_GPU=1 for the Warp CUDA parity probe')
    return request.param


@pytest.mark.parametrize('geometry,tilt', [('sphere', 0.), ('box', 0.), ('box', .4), ('edge', .4)])
@pytest.mark.parametrize('dt', [.001, .002, .004])
def test_direct_restitution_batched_impact(restitution_backend, geometry, tilt, dt, cone="elliptic"):
    backend = restitution_backend
    q = (np.cos(tilt / 2), 0., np.sin(tilt / 2), 0.)
    normal = np.array([np.sin(tilt), 0., np.cos(tilt)])
    impact = Sphere(.1) if geometry == 'sphere' else Box((.2, .2, .2))
    edge = .23 if geometry == 'edge' else 0.
    obj_q = (np.cos((tilt + edge)/2), 0., np.sin((tilt + edge)/2), 0.)
    extent = .1 * (np.cos(edge) + np.sin(edge))
    friction = .05 if cone == 'pyramidal' else .01
    scene = SceneSpec(.008, physics=PhysicsSpec(gravity=(0., 0., 0.)), objects=[
        _body('ground', Plane((2., 2.)), fixed=True, quaternion=q, authored=0., friction=friction),
        _body('impact', impact, inertia=.004 if geometry == 'sphere' else 1. / 150., friction=friction)])
    coefficients = _COEFFICIENTS
    options = {"timestep": dt, "cone": cone, "option": {"tolerance": 1e-6 if backend == "mjwarp" else 1e-10}}
    if backend.startswith('mjx.'):
        options['impl'] = backend.rsplit('.', 1)[1]
        backend = 'mjx'
    if backend in {'mjx', 'mjwarp'}:
        options['runtime_body_properties'] = True
    world = initialize(make_world(scene, physics=backend, num_envs=len(coefficients), options=options))
    try:
        props = resolve_component(backend, 'BodyProperties')(world, 'restitution')
        assert world.world_subtimestep == pytest.approx(dt)
        for name in ('ground', 'impact'):
            props.set(name, 'restitution', coefficients[:, None])
            np.testing.assert_allclose(host(props.get(name, 'restitution'))[:, 0], coefficients, atol=2e-7)
        # Start one-and-a-half native steps before impact. The geometry first
        # touches during the same control interval at all three subdivisions.
        pose = np.r_[normal * (extent + 1.5 * dt), obj_q]
        twist = np.r_[-normal, (0., 0., 0.)]
        world.write_state({'impact': {'root_pose': np.broadcast_to(pose, (len(coefficients), 7)).copy(),
                                      'root_twist': np.broadcast_to(twist, (len(coefficients), 6)).copy()}})
        velocities = []
        for _ in range(6):
            world.step()
            velocities.append(host(world.state()['impact']['root_twist'])[:, :3].copy())
        velocities = np.stack(velocities)
        assert np.isfinite(velocities).all()
        if backend != 'mujoco':
            decision, = [item for item in world.build_report()['decisions'] if item['feature'] == 'physics.restitution']
            assert decision['category'] == ('approximated' if cone == 'pyramidal' else 'mapped')
        if cone == 'pyramidal':
            assert np.abs(velocities).max() < 1.05
        elif geometry == 'edge':
            # Oblique edge contact can transfer normal energy into spin. It
            # must still rebound more at high e without gaining COM energy.
            along = (velocities @ normal).max(axis=0)
            assert along[-1] > along[0] + .15, along
            assert np.abs(along).max() < 1.05, along
        else:
            actual = (velocities @ normal).max(axis=0)
            np.testing.assert_allclose(actual, coefficients, atol=.055)
            np.testing.assert_allclose(velocities - (velocities @ normal)[..., None] * normal, 0., atol=.045)
    finally:
        world.close()


def test_authored_restitution_retimes_with_enclosing_world():
    ground = _body('ground', Plane((2., 2.)), fixed=True, authored=.2)
    sphere = _body('impact', Sphere(.1), authored=.8)
    scene = SceneSpec(.020, objects=[ground, sphere])
    for dt, stiffness in ((.001, 25000.), (.002, 6250.), (.004, 1562.5), (.005, 1000.)):
        world = initialize(make_world(scene, physics='mujoco', options={"timestep": dt}))
        try:
            props = resolve_component('mujoco', 'BodyProperties')(world, 'restitution')
            np.testing.assert_allclose(props.get('ground', 'restitution'), [[.2]])
            np.testing.assert_allclose(props.get('impact', 'restitution'), [[.8]])
            m = world.native_model(0)
            mask = m.geom_contype != 0
            np.testing.assert_allclose(m.geom_solref[mask], [[-stiffness, -1.2/dt], [-stiffness, -1.8/dt]])
            np.testing.assert_allclose(m.geom_solimp[mask, :3], [[.995, .995, .001]] * 2)
        finally:
            world.close()


@pytest.mark.parametrize("source_stiffness", [100, 1000])
def test_exported_restitution_retimes_without_matching_current_stiffness(tmp_path, source_stiffness):
    path = tmp_path / "impact.xml"
    path.write_text(f"""<mujoco><option timestep="0.005"/><worldbody>
        <body name="impact"><freejoint/><geom type="sphere" size="0.1" mass="1"
          solref="-{source_stiffness} -300" solimp=".995 .995 .001 .5 2"/></body>
        </worldbody></mujoco>""")
    obj = ObjectSpec('impact', Asset.load(path), fixed=False)
    world = initialize(make_world(SceneSpec(.008, objects=[obj]), physics='mujoco', options={'timestep': .002}))
    try:
        model = world.native_model(0)
        np.testing.assert_allclose(model.geom_solref[model.geom_contype != 0], [[-6250., -750.]])
        props = resolve_component('mujoco', 'BodyProperties')(world, 'restitution')
        np.testing.assert_allclose(props.get('impact', 'restitution'), [[.5]])
    finally:
        world.close()


def test_composition_restitution_override_uses_source_timestep():
    import mujoco
    from unienv_sim.assets.overrides import AssetOverrides, GeomOverride, apply_overrides
    from unienv_sim_mujoco.composition_overrides import apply_composition_overrides

    spec = mujoco.MjSpec()
    spec.option.timestep = .005
    geom = spec.worldbody.add_body(name='impact').add_geom(name='impact', size=(.1, 0., 0.))
    ir = _body('impact', Sphere(.1)).asset.ir
    overrides = AssetOverrides(collision_geoms={'impact/impact': GeomOverride(restitution=0.)})
    after, _ = apply_overrides(ir, overrides)
    apply_composition_overrides(spec, ir, after, overrides)
    np.testing.assert_allclose(geom.solref, [-1000., -200.])
    np.testing.assert_allclose(geom.solimp, [.995, .995, .001, .5, 2.])


def test_native_solref_is_not_retimed_or_overwritten():
    from dataclasses import replace

    sphere = _body('impact', Sphere(.1), authored=.8)
    link = sphere.asset.ir.links[0]
    params = ContactParams(restitution=.8, backends={'mujoco': {
        'solref': (-450., -60.), 'solimp': (.995, .995, .001, .5, 2.)}})
    ir = replace(sphere.asset.ir, links=(replace(link, collisions=(replace(link.collisions[0], contact=params),)),))
    world = initialize(make_world(SceneSpec(.008, objects=[replace(sphere, asset=Asset(ir))]),
                                  physics='mujoco', options={"timestep": .001}))
    try:
        native = world.native_model(0)
        np.testing.assert_allclose(native.geom_solref[native.geom_contype != 0], [[-450., -60.]])
        props = resolve_component('mujoco', 'BodyProperties')(world, 'restitution')
        with pytest.raises(ValueError, match="authored direct-format"):
            props.set('impact', 'restitution', [[.5]])
    finally:
        world.close()


@pytest.mark.parametrize('floor_e,ball_e', [(.8, .2), (.2, .8), (0., .9)])
def test_unequal_portable_restitution_mixes_max(floor_e, ball_e):
    scene = SceneSpec(.008, physics=PhysicsSpec(gravity=(0., 0., 0.)), objects=[
        _body('ground', Plane((2., 2.)), fixed=True, authored=floor_e),
        _body('impact', Sphere(.1), authored=ball_e)])
    world = initialize(make_world(scene, physics='mujoco', options={'timestep': .002, 'cone': 'elliptic'}))
    try:
        world.write_state({'impact': {'root_pose': [[0., 0., .101, 1., 0., 0., 0.]],
                                      'root_twist': [[0., 0., -1., 0., 0., 0.]]}})
        for _ in range(2):
            world.step()
        assert world.state()['impact']['root_twist'][0, 2] == pytest.approx(max(floor_e, ball_e), abs=.025)
    finally:
        world.close()


def test_mjcf_export_reports_replacement_of_authored_impedance(tmp_path):
    from dataclasses import replace
    import mujoco

    ir = _body('impact', Sphere(.1), authored=.8).asset.ir
    link, = ir.links
    geom, = link.collisions
    contact = replace(geom.contact, backends={'mujoco': {'solimp': (.9, .95, .01, .5, 2.)}})
    ir = replace(ir, links=(replace(link, collisions=(replace(geom, contact=contact),)),))
    exported = Asset(ir).export('mjcf', tmp_path, role='physics')
    assert any(e.feature == 'contact_parameter' and 'mujoco.solimp replaced' in e.detail
               for e in exported.loss.entries)
    native = mujoco.MjModel.from_xml_path(str(exported.path))
    np.testing.assert_allclose(native.geom_solimp[0], [.995, .995, .001, .5, 2.])


@pytest.mark.parametrize(('fricmix', 'floor_mu', 'priority', 'pair', 'expected'), [
    ('max', .5, 0, '', None), ('max', .5, 2, '', .01),
    ('min', .5, 0, '', .01), ('min', .5, -1, '', None),
    ('geometric', .5, 0, '', None), ('geometric', .04, 0, '', .02),
    ('geometric', .5, 0, '<pair geom1="floor" geom2="box" friction=".01 .01 .005 .0001 .0001"/>', .01),
    ('min', .5, 2, '<pair geom1="floor" geom2="box" condim="1"/>', None),
])
def test_warp_conditioning_warning_uses_mixed_pair_friction(fricmix, floor_mu, priority, pair, expected):
    import warnings

    import mujoco as mj
    from unienv_sim_mujoco.contacts import warn_warp_contact_conditioning

    model = mj.MjModel.from_xml_string(f"""<mujoco><option fricmix="{fricmix}"/><worldbody>
      <geom name="floor" type="plane" size="1 1 .1" friction="{floor_mu}"/>
      <body pos="0 0 .4"><freejoint/>
      <geom name="box" type="box" size=".2 .2 .2" friction=".01" priority="{priority}"/>
      </body></worldbody><contact>{pair}</contact></mujoco>""")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        warn_warp_contact_conditioning(model, 'warp')
    assert len(caught) == int(expected is not None)
    if expected is not None:
        assert f'mix to sliding friction {expected:g}' in str(caught[0].message)
        assert 'elliptic' in str(caught[0].message)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        model.opt.cone = mj.mjtCone.mjCONE_ELLIPTIC
        warn_warp_contact_conditioning(model, 'warp')
    assert not caught


def check_debug_state(backend, debug):
    from unienv_sim.errors import UnienvSimError

    scene = SceneSpec(.008, objects=[_body('impact', Box((.2, .2, .2)), inertia=1./150.)])
    options = {'debug_checks': debug}
    if backend == 'mjx':
        options['impl'] = 'warp'
    world = initialize(make_world(scene, physics=backend, num_envs=2, options={'option': {'cone': 'elliptic'}, 'adapter': options}))
    try:
        world.step()
        if backend == 'mjx':
            state = world.world_state
            world.world_state = state._replace(data=state.data.replace(qvel=state.data.qvel.at[0, 0].set(np.nan)))
        else:
            world.tensor('qvel')[0, 0] = float('nan')
        if debug:
            with pytest.raises(UnienvSimError, match='non-finite physics state') as error:
                world.state()
            assert 'pyramidal' not in str(error.value)
        else:
            assert not np.isfinite(host(world.state()['impact']['root_twist'])[0]).all()
    finally:
        world.close()
