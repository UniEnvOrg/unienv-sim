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
    scene = SceneSpec(.008, objects=[ground, sphere])
    for dt in (.001, .004):
        world = initialize(make_world(scene, physics='mujoco', options={"timestep": dt}))
        try:
            props = resolve_component('mujoco', 'BodyProperties')(world, 'restitution')
            np.testing.assert_allclose(props.get('ground', 'restitution'), [[.2]])
            np.testing.assert_allclose(props.get('impact', 'restitution'), [[.8]])
            m = world.native_model(0)
            mask = m.geom_contype != 0
            np.testing.assert_allclose(m.geom_solref[mask],
                                       [[-3000., -1.2/dt + 1500*dt], [-3000., -1.8/dt + 1500*dt]])
            np.testing.assert_allclose(m.geom_solimp[mask, :3], [[.995, .995, .001]] * 2)
        finally:
            world.close()


def test_native_solref_is_not_retimed_or_overwritten():
    from dataclasses import replace

    sphere = _body('impact', Sphere(.1), authored=.8)
    link = sphere.asset.ir.links[0]
    params = ContactParams(restitution=.8, backends={'mujoco': {'solref': (-450., -60.)}})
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


@pytest.mark.parametrize('compiled', [False, True])
def test_retime_portable_restitution(compiled):
    import mujoco as mj
    from unienv_sim_mujoco.contacts import read_restitution, retime_portable_restitution

    spec = mj.MjSpec.from_string('''<mujoco><worldbody>
      <geom size=".01" solref="-100 -700" solimp=".995 .995 .001"/>
      <geom size=".01" solref="-3000 -977" solimp=".995 .995 .001"/>
      <geom size=".01" solref="-100 -700" solimp=".995 .995 .001 .6 2"/>
      <geom size=".01" solref="-100 -700" solimp=".995 .995 .001" priority="1"/>
      <geom size=".01" solref="-3000 -65" solimp=".995 .995 .001"/>
      <geom size=".01" solref="-9429 -199" solimp=".3 .3 .001" priority="2"/>
      <geom size=".01"/>
    </worldbody></mujoco>''')
    target = spec.compile() if compiled else spec

    def values():
        return (target if compiled else target.compile()).geom_solref.copy()

    before = values()
    dt = 1 / 1020
    assert retime_portable_restitution(target, dt) == 2
    after = values()
    np.testing.assert_allclose(after[:2, 0], -3000.)
    np.testing.assert_allclose(read_restitution(after[:2], dt, np), [.4, 1.])
    np.testing.assert_array_equal(after[2:], before[2:])
    assert retime_portable_restitution(target, dt, export_timestep=dt) == 0
    assert retime_portable_restitution(target, .004, export_timestep=dt) == 2
    np.testing.assert_allclose(read_restitution(values()[:2], .004, np), [.4, 1.])
    with pytest.raises(ValueError, match='timestep'):
        retime_portable_restitution(target, .03, export_timestep=.004)


@pytest.mark.parametrize('table', ['', 'solref=".004 1" solimp=".95 .99 .001" friction=".3"'])
def test_portable_gravity_rest(table):
    import mujoco as mj
    from unienv_sim_mujoco.contacts import retime_portable_restitution

    # SimReady-like 188 g collider, portable e=.5, equal-priority native tabletop.
    spec = mj.MjSpec.from_string(f'''<mujoco><option cone="elliptic" impratio="10" integrator="implicitfast"/>
      <worldbody>
        <geom type="box" size=".4 .4 .02" pos="0 0 -.02" {table}/>
        <body pos="0 0 .025"><freejoint/>
          <geom type="box" size=".04 .03 .025" mass=".188" friction=".5"
                solref="-100 -750" solimp=".995 .995 .001"/>
        </body>
      </worldbody></mujoco>''')
    assert retime_portable_restitution(spec, 1 / 1020) == 1
    spec.option.timestep = 1 / 1020
    m = spec.compile()
    d = mj.MjData(m)
    mj.mj_step(m, d, nstep=3060)
    assert d.ncon and 0 < -d.contact.dist.min() < .00015
    assert np.linalg.norm(d.qvel) < 1e-5
