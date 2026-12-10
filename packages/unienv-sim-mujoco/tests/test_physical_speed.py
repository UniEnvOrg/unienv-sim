"""CPU physical joint speed, distinct from actuator/command limits."""
from contextlib import closing
from dataclasses import replace
import sys

import numpy as np
import pytest

from unienv_sim import Asset, NativeElement, ObjectSlot, ObjectSpec, PhysicsSpec, SceneSpec, make_world
from unienv_sim.assets.ir import JointCoupling, JointLimits
from unienv_sim.conformance.scenes import initialize
from unienv_sim.plugins import resolve_component
from unienv_sim.scene.alternatives import SelectionError
from unienv_sim.state import fields as f
from unienv_sim_mujoco.model import mj

_XML = '''<mujoco><worldbody>
  <body name="slider"><joint name="z" type="slide" axis="0 0 1"/>
    <geom size=".05" mass="1"/></body>
  <body name="pendulum" pos=".4 0 .1"><joint name="turn" axis="0 1 0"/>
    <geom pos=".25 0 0" size=".04" mass=".5"/></body>
</worldbody></mujoco>'''
_CAPS = {'z': .05, 'turn': .09}


def _asset(tmp_path, *, caps=_CAPS, coupled=False):
    path = tmp_path/'synthetic.xml'
    path.write_text(_XML)
    original = Asset.load(path).ir
    joints = tuple(replace(j, type='revolute' if j.name == 'turn' else j.type,
                           limits=JointLimits(-1., 1., velocity=caps.get(j.name))) if j.name in _CAPS else j
                   for j in original.joints)
    return Asset(replace(original, joints=joints, couplings=(JointCoupling('turn','z'),) if coupled else ()))


def _world(tmp_path, rows, *, caps=_CAPS, contacts=False, policy=None, coupled=False, integrator='implicitfast', hosted=False,
           native_elements=()):
    objects = [ObjectSpec('passive', _asset(tmp_path, caps=caps, coupled=coupled), fixed=True)]
    if contacts:
        path = tmp_path/'plane.xml'
        path.write_text('<mujoco><worldbody><geom type="plane" size="1 1 .1"/></worldbody></mujoco>')
        objects.append(ObjectSpec('plane', path, fixed=True))
    scene = SceneSpec(.008, objects=objects, physics=PhysicsSpec(gravity=(0, 0, -9.81)),
                      fallback_policy=policy,
                      native_elements=[
                          NativeElement('v_z', 'mujoco:physics', 'sensor', {'type':'jointvel', 'joint':['passive','z']}),
                          NativeElement('accel','mujoco:physics','sensor',
                                        {'type':'accelerometer','mount':['passive','slider']}),
                          *native_elements])
    from unienv_sim import HostConfig

    return make_world(scene, physics='mujoco', render=False, num_envs=rows,
                      physics_host=HostConfig(interpreter=sys.executable) if hosted else None, options={'substeps': 4, 'option': {'integrator': integrator}})


def _reference(world, row):
    model, data = world.native_snapshot(row)
    return model, data


def _step_reference(model, data, indices, bounds, count):
    vel = data.qvel
    raw = []
    for _ in range(count):
        vel[indices] = np.clip(vel[indices], -bounds, bounds)
        mj.mj_step(model, data)
        raw.append(vel[indices].copy())
        vel[indices] = np.clip(vel[indices], -bounds, bounds)
    return np.stack(raw)


@pytest.mark.parametrize('rows,legacy', [(1, False), (3, False), (3, True)])
@pytest.mark.parametrize('integrator',['euler','implicitfast','rk4'])
def test_resident_speed_clips_passive_scalar_loads_at_every_boundary(tmp_path, rows, legacy, integrator):
    with closing(initialize(_world(tmp_path, rows, integrator=integrator))) as world:
        if legacy:
            with pytest.warns(RuntimeWarning, match='switches to per-row'):
                world.native
        assert (world.native_batch is not None) == (rows > 1 and not legacy)
        assert world.world_subtimestep == .002
        indices = np.array([world.native_model(0).jnt_dofadr[i]
                            for i in world.index['passive'].native_joint_ids])
        authored = np.array([_CAPS[j] for j in world.index['passive'].joint_names])
        rounded = authored.astype(np.float32)
        bounds = np.where(rounded > authored, np.nextafter(rounded, np.float32(0)), rounded)
        world.write_state({'passive': {f.JOINT_VEL: np.resize([[.3, -.7], [.4, .9], [-.5, .5]], (rows,2))}})
        loads = np.resize([[0., 0.], [19., 5.], [-23., -6.]], (rows, 2))
        if world.native_batch is not None:
            world.native_batch.bind('qfrc_applied')[:, indices] = loads
        else:
            for data, force in zip(world.native[1], loads):
                data.qfrc_applied[indices] = force
        refs = [_reference(world, row) for row in range(rows)]
        all_raw = []
        for _ in range(5):
            assert world.step() == .008
            current = world.state()['passive']
            for row, (model, ref) in enumerate(refs):
                all_raw.append(_step_reference(model, ref, indices, bounds, 4))
                _, seen = world.native_snapshot(row)
                np.testing.assert_allclose(seen.qpos, ref.qpos, atol=2e-12, rtol=0)
                np.testing.assert_allclose(seen.qvel, ref.qvel, atol=2e-12, rtol=0)
                assert np.all(np.abs(seen.qvel[indices]) <= authored)
                assert np.all(np.abs(current[f.JOINT_VEL][row].astype(float)) <= authored)
                np.testing.assert_allclose(current[f.JOINT_VEL][row], ref.qvel[indices], atol=1e-7, rtol=0)
            np.testing.assert_allclose(world.sensor_field('sensordata')[:, 0], current[f.JOINT_VEL][:,0], atol=1e-7, rtol=0)
            bid = world.native_model(0).body('__entity0:slider').id
            np.testing.assert_allclose(world.sensor_field('cvel')[:, bid, 5], current[f.JOINT_VEL][:,0], atol=1e-7, rtol=0)
        assert np.any(np.concatenate(all_raw) < -bounds)
        if rows > 1:
            assert np.any(np.concatenate(all_raw) > bounds)
        assert all(row['category']=='approximated' for row in world.build_report()['fallbacks']
                   if row['rule_id']=='physics.mujoco.speed.device_substep_clamp')
        assert sum(row['rule_id']=='physics.mujoco.speed.device_substep_clamp' for row in world.build_report()['fallbacks'])==2
        save = world.native_state()
        world.step()
        end = world.state()['passive'][f.JOINT_VEL].copy()
        world.write_native_state(save)
        world.step()
        np.testing.assert_array_equal(world.state()['passive'][f.JOINT_VEL],end)


@pytest.mark.parametrize('rows', [1, 2])
def test_capped_velocity_observation_does_not_replace_last_solve_contacts(tmp_path, rows):
    with closing(initialize(_world(tmp_path,rows,caps={'z':0.},contacts=True))) as world:
        Contact=resolve_component('mujoco','Contact')
        observation=Contact(world,'passive_contact','passive')
        observation.after_reload()
        world.write_state({'passive':{f.JOINT_POS: np.tile([.045,0.],(rows,1))}})
        refs=[_reference(world,row) for row in range(rows)]
        assert world.step() == .008
        force=observation.get_observation()['net_force'].copy()
        velocity=world.sensor_field('sensordata').copy()
        np.testing.assert_array_equal(velocity[:,0],0.)
        bid = world.native_model(0).body('__entity0:slider').id
        np.testing.assert_array_equal(world.sensor_field('cvel')[:,bid,5],0.)
        np.testing.assert_array_equal(observation.get_observation()['net_force'],force)
        for row,(model,ref) in enumerate(refs):
            j=model.joint('__entity0:z').id; dof=model.jnt_dofadr[j]
            _step_reference(model,ref,np.array([dof]),np.array([0.]),4)
            _,actual=world.native_snapshot(row)
            assert ref.ncon > 0 and actual.ncon==ref.ncon
            assert np.linalg.norm(force[row]) > 0
            np.testing.assert_array_equal(actual.contact.geom,ref.contact.geom)
            np.testing.assert_allclose(actual.efc_force,ref.efc_force,rtol=0,atol=1e-10)
            solved = world.native_element('accel').slice
            np.testing.assert_array_equal(velocity[row,solved],ref.sensordata[solved])


@pytest.mark.parametrize('policy', [{'mujoco': {'joint.velocity_limit':['reject']}},
                                   {'mujoco': {'joint.velocity_limit':['host_substep_clamp','reject']}}])
def test_policy_refuses_without_resident_option(tmp_path,policy):
    with closing(_world(tmp_path,1,policy=policy)) as world:
        with pytest.raises(SelectionError,match='no implemented fallback'):
            world.freeze_scene()


def test_rejects_coupled_coordinate(tmp_path):
    with closing(_world(tmp_path,1,coupled=True)) as world:
        with pytest.raises(SelectionError,match='coupled/tendon coordinates'):
            world.freeze_scene()


@pytest.mark.parametrize('rows',[1,3])
def test_uncapped_keeps_single_multistep_dispatch(tmp_path,rows,monkeypatch):
    with closing(initialize(_world(tmp_path,rows,caps={}))) as world:
        def forbidden(*_a,**_k):
            pytest.fail('uncapped world used the clamped path')
        monkeypatch.setattr(world._sim,'step_clamped',forbidden)
        step=world._sim.step
        calls=[]
        def observed(substeps,**kw):
            calls.append(substeps)
            return step(substeps,**kw)
        monkeypatch.setattr(world._sim,'step',observed)
        world.step()
        assert calls==[4]


def test_speed_limits_follow_active_variant_and_linear_scale(tmp_path):
    a = _asset(tmp_path, caps={'z': .01})
    b = _asset(tmp_path, caps={'z': .03})
    slot = ObjectSlot('tool', [ObjectSpec('a',a,fixed=True,scale=2.), ObjectSpec('b',b,fixed=True)],
                      mode='park', p=[1,0])
    scene = SceneSpec(.008, slots=[slot])
    with closing(initialize(make_world(scene, physics='mujoco', render=False, num_envs=2,
                                      options={'substeps':4}))) as world:
        world.write_state({'tool':{f.SLOT_CHOICE:[1]}}, [False,True])
        for _ in range(3):
            world.step()
        result = world.state()['tool'][f.JOINT_VEL]
        for row, (key, expected) in enumerate((('tool/a',-.02), ('tool/b',-.03))):
            model, data = world.native_snapshot(row)
            jid = world.index[key].native_joint_ids[0]
            assert data.qvel[model.jnt_dofadr[jid]] == pytest.approx(expected,abs=2e-9)
            assert result[row,0] == pytest.approx(expected,abs=1e-7)


def test_ranked_transport_retains_cap_for_runtime_not_mjcf(tmp_path):
    from unienv_sim import Alternative, Alternatives

    path = tmp_path/'simple.urdf'
    path.write_text('''<robot name="arm"><link name="base"/><link name="tip">
      <inertial><mass value="1"/><inertia ixx="1" iyy="1" izz="1" ixy="0" ixz="0" iyz="0"/></inertial>
      <collision><geometry><box size=".1 .1 .1"/></geometry></collision></link>
      <joint name="turn" type="revolute"><parent link="base"/><child link="tip"/>
      <limit lower="-1" upper="1" effort="10" velocity=".2"/></joint></robot>''')
    asset = Asset.load({'*': path, 'mujoco:physics': Alternatives(Alternative(1,path), fallback='strict')})
    scene = SceneSpec(.002, objects=[ObjectSpec('arm',asset,fixed=True)])
    with closing(initialize(make_world(scene, physics='mujoco',render=False))) as world:
        assert 'joint_velocity_limit' in world.physics_assets['arm'].loss('mjcf').features()
        world.write_state({'arm': {f.JOINT_VEL:[[.9]]}})
        world.step()
        assert abs(float(world.state()['arm'][f.JOINT_VEL][0,0])) <= .2
        assert any(row['rule_id']=='physics.mujoco.speed.device_substep_clamp'
                   and row['category']=='approximated' for row in world.build_report()['fallbacks'])


@pytest.mark.hosting
def test_hosted_cpu_receives_authoritative_speed_ir(tmp_path):
    # Hosted FileHandle carries the client's checked IR, not a second parse of
    # the emitted MJCF (which cannot express the physical speed limit).
    with closing(initialize(_world(tmp_path,2,hosted=True))) as world:
        world.write_state({'passive':{f.JOINT_VEL:[[.8, .7],[-.8,-.7]]}})
        world.step()
        velocity = np.asarray(world.state()['passive'][f.JOINT_VEL], dtype=float)
        assert np.all(np.abs(velocity) <= [.05,.09])
        assert np.all(np.abs(velocity) > 0)
        assert any(r['rule_id']=='physics.mujoco.speed.device_substep_clamp' for r in world.build_report()['fallbacks'])


@pytest.mark.parametrize('callback', ['passive', 'contactfilter', 'sensor', 'time'])
@pytest.mark.parametrize('rows', [1, 2])
def test_capped_world_refuses_forward_callbacks_at_build_and_after_late_registration(tmp_path, rows, callback):
    from unienv_sim.errors import UnsupportedError

    setter = getattr(mj, f'set_mjcb_{callback}')
    getter = getattr(mj, f'get_mjcb_{callback}')
    old = getter()
    calls = []

    def installed(*args):
        calls.append(args[-1] if len(args) == 1 else None)
        return 0. if callback == 'time' else 0 if callback == 'contactfilter' else None

    try:
        with closing(_world(tmp_path, rows)) as world:
            world.freeze_scene()  # isolated asset import/selection is not the built world
            setter(installed)
            with pytest.raises(UnsupportedError, match=f'mjcb_{callback}') as raised:
                world.reload()
            assert raised.value.items[0].rule_id == 'physics.mujoco.speed.unsupported'
        # No added MuJoCo forward operation ran or changed the callback.
        assert not calls and getter() is installed
        setter(None)
        with closing(initialize(_world(tmp_path, rows))) as world:
            world.step()
            initial = np.stack([world.native_snapshot(row)[1].qvel for row in range(rows)])
            time_before = np.array([world.native_snapshot(row)[1].time for row in range(rows)])
            pre = world.sensor_field('sensordata').copy()
            setter(installed)
            for _ in range(3):
                with pytest.raises(UnsupportedError, match=f'mjcb_{callback}'):
                    world.sensor_field('sensordata')
                # Pure queries remain useful; no callbacks or hidden stepping.
                world.sensor_field('cvel')
                world.sensor_field('xpos')
                world.state()
            with pytest.raises(UnsupportedError, match=f'mjcb_{callback}'):
                world.step()
            assert not calls and getter() is installed
            np.testing.assert_array_equal([world.native_snapshot(row)[1].qvel for row in range(rows)], initial)
            np.testing.assert_array_equal([world.native_snapshot(row)[1].time for row in range(rows)], time_before)
            setter(None)
            for _ in range(3):
                np.testing.assert_array_equal(world.sensor_field('sensordata'), pre)
            world.step()
    finally:
        setter(old)


@pytest.mark.parametrize('rows', [1, 2])
@pytest.mark.parametrize('declare_reader', [False, True])
def test_capped_native_snapshot_keeps_previous_manifold_at_contact_onset(tmp_path, rows, declare_reader):
    with closing(initialize(_world(tmp_path, rows, caps={'z':.25}, contacts=True))) as world:
        if declare_reader:
            Contact = resolve_component('mujoco', 'Contact')
            reader = Contact(world, 'passive_contact', 'passive')
            reader.after_reload()
        # Last pre-integration pose clears the floor; final pose penetrates.
        world.write_state({'passive': {f.JOINT_POS: np.tile([.052,0.], (rows,1)),
                                      f.JOINT_VEL: np.tile([-.249,0.], (rows,1))}})
        refs = [_reference(world, row) for row in range(rows)]
        world.step()
        for row, (model, ref) in enumerate(refs):
            dof = model.jnt_dofadr[model.joint('__entity0:z').id]
            _step_reference(model, ref, np.array([dof]), np.array([.25]), 4)
            assert ref.qpos[model.jnt_qposadr[model.joint('__entity0:z').id]] < .05
            assert ref.ncon == 0
            for _ in range(3):
                np.testing.assert_allclose(world.sensor_field('sensordata')[row,0], ref.qvel[dof], atol=1e-9)
                _, actual = world.native_snapshot(row)
                assert actual.ncon == 0 and actual.nefc == ref.nefc
                np.testing.assert_allclose(actual.qpos, ref.qpos, rtol=0, atol=1e-12)
                np.testing.assert_array_equal(actual.efc_force, ref.efc_force)


def test_uncapped_classic_passive_callback_schedule_is_unchanged(tmp_path):
    calls = []
    prior = mj.get_mjcb_passive()
    with closing(initialize(_world(tmp_path, 1, caps={}))) as world:
        try:
            mj.set_mjcb_passive(lambda _, data: calls.append(data.time))
            world.step()
            world.sensor_field('sensordata')
            world.sensor_field('cvel')
            world.sensor_field('sensordata')
            np.testing.assert_allclose(calls, [0., .002, .004, .006], rtol=0, atol=1e-12)
        finally:
            mj.set_mjcb_passive(prior)


def test_capped_world_detects_native_callback_registered_through_public_python_binding(tmp_path):
    import ctypes

    from unienv_sim.errors import UnsupportedError

    calls = []
    native = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)(lambda *_: calls.append(1))
    prior = mj.get_mjcb_passive()
    with closing(initialize(_world(tmp_path, 2))) as world:
        try:
            mj.set_mjcb_passive(native)
            with pytest.raises(UnsupportedError, match='mjcb_passive'):
                world.step()
            assert mj.get_mjcb_passive() is native
            assert not calls
        finally:
            mj.set_mjcb_passive(prior)


def test_capped_batched_first_substep_after_velocity_stage_matches_scalar_reference(tmp_path):
    with closing(initialize(_world(tmp_path, 2))) as world:
        world.step()
        np.testing.assert_allclose(world.sensor_field('sensordata')[:,0], world.state()['passive'][f.JOINT_VEL][:,0],
                                   atol=1e-7, rtol=0)
        batch = world.native_batch
        qvel = batch.bind('qvel')
        qvel[:] = [[.8,-.9],[-.8,.9]]
        batch.forward(stage=mj.mjtStage.mjSTAGE_VEL)
        # High opposite-sign input has now been cached in a public Batch VEL
        # stage. Correct clamping refreshes it before integrating the next step.
        refs = [_reference(world,row) for row in range(2)]
        world.step()
        for row, (model,data) in enumerate(refs):
            indices = np.array([model.jnt_dofadr[i] for i in world.index['passive'].native_joint_ids])
            authored = np.array([_CAPS[j] for j in world.index['passive'].joint_names])
            rounded = authored.astype(np.float32)
            bounds = np.where(rounded > authored, np.nextafter(rounded,np.float32(0)),rounded)
            _step_reference(model,data,indices,bounds,4)
            actual = world.native_snapshot(row)[1]
            np.testing.assert_allclose(actual.qpos,data.qpos,rtol=0,atol=1e-12)
            np.testing.assert_allclose(actual.qvel,data.qvel,rtol=0,atol=1e-12)


@pytest.mark.parametrize('rows', [1, 2])
def test_native_plugin_cap_refused_before_simulation_rows(tmp_path, monkeypatch, rows):
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_mujoco import world as adapter

    def pid(ctx, _):
        spec = ctx.builder
        spec.activate_plugin('mujoco.pid')
        plugin = spec.add_plugin(name='test_pid', plugin_name='mujoco.pid', active=1)
        plugin.config = {'kp': '1'}
        drive = spec.add_actuator(name='pid_drive', target='__entity0:z', trntype=mj.mjtTrn.mjTRN_JOINT)
        drive.plugin = plugin
        return drive

    element = NativeElement('pid_drive', 'mujoco:physics', 'actuator', callback=pid)
    original = adapter.simulation_rows
    allocated = []

    def track(model, *args):
        allocated.append(model.nplugin)
        return original(model, *args)

    monkeypatch.setattr(adapter, 'simulation_rows', track)
    with closing(_world(tmp_path, rows, native_elements=[element])) as capped:
        with pytest.raises(UnsupportedError, match='capped models with native plugins') as error:
            initialize(capped)
        assert error.value.items[0].rule_id == 'physics.mujoco.speed.unsupported'
        assert not allocated
    with closing(initialize(_world(tmp_path, rows, caps={}, native_elements=[element]))) as uncapped:
        uncapped.step()
    assert allocated == [1]
