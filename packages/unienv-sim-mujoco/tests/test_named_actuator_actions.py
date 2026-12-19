"""Explicit public policy columns; multi-joint tendon is one physical drive."""
from contextlib import closing
import sys

import numpy as np
import pytest
from unienv_sim import Asset, HostConfig, PhysicsSpec, RobotSpec, SceneSpec, Uniform, make_world
from unienv_sim.assets import ActuatorOverride, AssetIR, AssetOverrides, validate_ir
from unienv_sim.conformance.scenes import initialize
from unienv_sim.errors import SelectionError, UnsupportedError
from unienv_sim.nodes import ActuatorTargetNode
from unienv_sim.state import fields as f
from unienv_sim_mujoco.model import mj


_BODY = '''<worldbody>
    {obstacle}
    <body name="blocked"><joint type="slide" axis="1 0 0" name="left" range="-1 1" damping="1"/>
      <geom name="left_ball" size=".04" mass="1"/></body>
    <body name="free" pos="0 1 0"><joint type="slide" axis="1 0 0" name="right" range="-1 1" damping="1"/>
      <geom size=".04" mass="1"/></body>
    <body name="wrist" pos="0 2 0"><joint type="slide" axis="1 0 0" name="base" damping="1"/>
      <geom size=".04" mass="1"/></body>
  </worldbody>'''


def fixture(tmp_path, *, obstacle=False, joint=False, gear=1., second=1., cap='ctrlrange="-1 1"'):
    body = _BODY.format(obstacle='<geom name="stop" type="box" pos=".14 0 0" size=".02 .1 .1"/>' if obstacle else '')
    actuator = ('<position name="wrist_drive" joint="base" gear="-2" kp="10" ctrlrange="-1 2"/>' if joint else '')
    if joint:
        actuator += '<motor name="effort_drive" joint="base"/><position name="unbounded" joint="right" kp="10"/>'
    # Keep a physical load pushing the left finger into the obstacle even
    # when the right finger has taken up the rest of the requested sum.
    if obstacle:
        body = body.replace('name="left" range="-1 1" damping="1"',
                            'name="left" range="-1 1" damping="1" stiffness="30" springref=".2"')
    path = tmp_path/'test.xml'
    path.write_text(f'''<mujoco><option gravity="0 0 0"/>{body}
      <tendon><fixed name="sum"><joint joint="left" coef="1"/><joint joint="right" coef="{second}"/></fixed></tendon>
      <actuator><position name="sum_drive" tendon="sum" kp="70" kv="15" gear="{gear}" {cap}/>{actuator}</actuator>
      </mujoco>''')
    return path


def make(asset, *, rows=1, hosted=False, physics='mujoco'):
    return make_world(SceneSpec(.002, robots=[RobotSpec('hand', asset, fixed_base=True)], physics=PhysicsSpec(gravity=(0,0,0))),
                      physics=physics, num_envs=rows, device='cpu', render=False,
                      physics_host=HostConfig(interpreter=sys.executable) if hosted else None)


def public_step(world, node, actions):
    node.set_next_action(actions)
    node.pre_environment_step(.002)
    world.step()


def test_discovery_preserves_across_ir_without_changing_legacy_layout(tmp_path, monkeypatch):
    path = fixture(tmp_path, joint=True, gear=-2., second=-.5)
    asset = Asset.load(path)
    before = Asset.actuators(path)
    def no_reload(*args, **kwargs):
        pytest.fail('Asset.actuators reloaded an already loaded asset')
    monkeypatch.setattr(Asset, 'load', no_reload)
    drives = Asset.actuators(asset)
    assert drives == before and not drives.omissions
    assert set(a.name for a in asset.ir.actuators) == {'wrist_drive','effort_drive','unbounded'}
    by_name = {a.name:a for a in drives}
    summed = by_name['sum_drive']
    assert (summed.kind, summed.transmission, summed.gear, summed.units, summed.target) == (
        'position','fixed_sum',-2.,'m','actuator_length')
    assert summed.joints == (('left',1.),('right',-.5)) and summed.physical_range == (-1.,1.)
    assert by_name['wrist_drive'].physical_range == (-1.,.5)  # signed actuator gear into joint units
    assert AssetIR.from_dict(asset.ir.to_dict()).fixed_sum_drives == asset.ir.fixed_sum_drives
    assert not validate_ir(asset.ir)
    result = asset.export('mjcf',tmp_path/'portable',role='physics')
    assert [(x.feature,x.item) for x in result.loss.entries if x.feature=='tendon_actuator'] == [('tendon_actuator','sum_drive')]
    assert mj.MjModel.from_xml_path(str(result.path)).nu == 3


@pytest.mark.parametrize('hosted', [False, pytest.param(True, marks=pytest.mark.hosting)])
def test_mixed_order_normalized_signed_gearing_and_batched_result(tmp_path, hosted):
    path = fixture(tmp_path, joint=True)
    with closing(make(path, rows=2, hosted=hosted)) as world:
        n = ActuatorTargetNode(world,'action','hand',actuators=['sum_drive','wrist_drive'],normalized=True)
        initialize(world); n.after_reload()
        assert n.action_space.shape == (2,2)
        assert tuple(f.name for f in n.action_fields) == ('sum_drive','wrist_drive')
        assert tuple(row.implementation for row in n.binding_report) == ('native_fixed_sum_servo','native_joint_servo')
        assert n.action_fields[1].physical_range == (-1.,.5) and n.action_fields[1].policy_range == (-1.,1.)
        assert n.binding().ordinary_action_columns == (1,) and n.binding().fixed_action_columns == (0,)
        for _ in range(6): public_step(world,n,[[2.,-1.],[-2.,1.]])
        q = world.state()['hand'][f.JOINT_POS]
        names = world.index['hand'].joint_names
        assert q[0,names.index('left')] > 0 > q[1,names.index('left')]
        assert q[0,names.index('right')] > 0 > q[1,names.index('right')]
        assert q[0,names.index('base')] < 0 < q[1,names.index('base')]
        if not hosted:
            m,d = world.native_snapshot(0)
            assert d.ctrl[m.actuator_ctrladr[m.actuator('__entity0:sum_drive').id]] == 1.
            assert d.ctrl[m.actuator_ctrladr[m.actuator('__entity0:wrist_drive').id]] == 2.
        with pytest.raises(ValueError, match='Expected finite'):
            public_step(world,n,[[0.,float('nan')],[0.,0.]])
        for wrong in ('missing','effort_drive'):
            bad = ActuatorTargetNode(world,'bad','hand',actuators=[wrong])
            with pytest.raises((UnsupportedError, ValueError)) as e:
                bad.after_reload()
            if wrong == 'missing': assert isinstance(e.value, UnsupportedError)
            assert bad.action_space is None


def test_blocked_contact_is_real_sum_not_split_joint_positions(tmp_path):
    path = fixture(tmp_path, obstacle=True)
    with closing(make(path)) as world:
        n = ActuatorTargetNode(world,'sum','hand',actuators=['sum_drive'])
        initialize(world); n.after_reload()
        for _ in range(750): public_step(world,n,[[.55]])
        by_name = dict(zip(world.index['hand'].joint_names,world.state()['hand'][f.JOINT_POS][0]))
        model,data = world.native_snapshot(0)
        assert data.ncon > 0
        assert by_name['left'] == pytest.approx(.08,abs=.01)
        assert by_name['right'] == pytest.approx(.47,abs=.02)
        assert by_name['left'] + by_name['right'] == pytest.approx(.55,abs=.01)
        assert abs(by_name['right']-.275) > .15  # equal split would never command this
        got = data.ten_length[model.tendon('__entity0:sum').id]
        assert got == pytest.approx(.55,abs=.01)


def test_no_fake_finite_bound_and_invalid_configuration(tmp_path):
    path = fixture(tmp_path, gear=-2., cap='')
    with closing(make(path)) as world:
        with pytest.raises(ValueError, match='not both'):
            ActuatorTargetNode(world,'bad','hand',joints=['left'],actuators=['sum_drive'])
        with pytest.raises(ValueError, match='unique'):
            ActuatorTargetNode(world,'bad','hand',actuators=['sum_drive','sum_drive'])
        with pytest.raises(ValueError, match='absolute'):
            ActuatorTargetNode(world,'bad','hand',actuators=['sum_drive'],mode='delta')
        initialize(world)
        n = ActuatorTargetNode(world,'action','hand',actuators=['sum_drive'])
        n.after_reload()
        assert n.action_fields[0].physical_range is None and n.action_fields[0].gear == -2.
        assert np.isneginf(n.action_space.low).all() and np.isposinf(n.action_space.high).all()
        no = ActuatorTargetNode(world,'bad','hand',actuators=['sum_drive'],normalized=True)
        with pytest.raises(ValueError, match='Cannot represent'): no.after_reload()
        for _ in range(40): public_step(world,n,[[.46]])
        assert (world.state()['hand'][f.JOINT_POS][0,:2] < 0).all()  # positive geared x, negative sum


def test_backend_and_generated_mjcf_do_not_claim_fixed_sum(tmp_path):
    asset = Asset.load(fixture(tmp_path))
    with closing(make(Asset(asset.ir))) as world:
        with pytest.raises(SelectionError, match='native MJCF') as err:
            initialize(world)
        assert err.value.items[0].category == 'refused'
    # Keep standalone portable layouts and other adapter behavior unchanged.
    from unienv_sim.world.sim_world import SimWorld
    from types import SimpleNamespace
    with pytest.raises(UnsupportedError, match='no compiled named actuator'):
        SimWorld.bind_actuator_actions(SimpleNamespace(backend_name='isaaclab'),'hand','position',['sum_drive'])


def test_separate_effort_group_and_no_action_fixed_hold(tmp_path):
    with closing(make(fixture(tmp_path, joint=True))) as world:
        initialize(world)
        tendon = ActuatorTargetNode(world, 'sum', 'hand', actuators=['sum_drive'])
        effort = ActuatorTargetNode(world, 'drive', 'hand', actuators=['effort_drive'], kind='effort')
        tendon.after_reload()
        effort.after_reload()
        assert effort.action_fields[0].units == 'N' and effort.action_fields[0].kind == 'effort'
        tendon.set_next_action([[.38]])
        effort.set_next_action([[-1.3]])
        tendon.pre_environment_step(.002)
        effort.pre_environment_step(.002)
        world.step()
        tendon.pre_environment_step(.002)
        effort.pre_environment_step(.002)
        model, data = world.native_snapshot(0)
        assert data.ctrl[model.actuator('__entity0:sum_drive').id] == np.float32(.38)
        assert data.ctrl[model.actuator('__entity0:effort_drive').id] == 0.


def test_discovery_reports_unsupported_native_motor_omission(tmp_path):
    path = fixture(tmp_path)
    path.write_text(path.read_text().replace('<position name="sum_drive" tendon="sum" kp="70" kv="15" gear="1.0" ctrlrange="-1 1"/>',
                                             '<motor name="sum_drive" tendon="sum" gear="1"/>'))
    drives = Asset.actuators(path)
    assert not drives and len(drives.omissions) == 1
    assert 'sum_drive' in drives.omissions[0].message


def _passive_urdf(tmp_path, extension=''):
    path = tmp_path / 'passive.urdf'
    path.write_text(f'''<robot name="arm"><link name="base"/><link name="tip">
      <inertial><mass value="1"/><inertia ixx="1" iyy="1" izz="1" ixy="0" ixz="0" iyz="0"/></inertial>
      <collision><geometry><box size=".1 .1 .1"/></geometry></collision></link>
      <joint name="hinge" type="revolute"><parent link="base"/><child link="tip"/>
        <limit lower="-1" upper="1" effort="10" velocity="2"/></joint>{extension}</robot>''')
    return path


def test_bare_urdf_limits_do_not_create_actions_but_passive_joint_state_remains(tmp_path):
    path = _passive_urdf(tmp_path)
    discovery = Asset.actuators(path)
    assert len(discovery) == 0 and not discovery.omissions
    with closing(make(path)) as world:
        initialize(world)
        assert world.index['hand'].joint_names == ('hinge',)
        assert world.native_model(0).nactuator == 0
        with pytest.raises(UnsupportedError, match='no authored'):
            ActuatorTargetNode(world, 'named', 'hand', actuators=['hinge']).after_reload()
        with pytest.raises(ValueError, match='no matching position actuators'):
            ActuatorTargetNode(world, 'legacy', 'hand').after_reload()
        world.write_state({'hand': {f.JOINT_POS: [[.25]], f.JOINT_VEL: [[-.1]]}})
        world.step()
        state = world.state()['hand']
        assert state[f.JOINT_POS][0, 0] < .25
        assert state[f.JOINT_VEL][0, 0] == pytest.approx(-.1)

    # Intentional scene authoring is separate from selecting existing actuators.
    spec = RobotSpec('hand', path, overrides=AssetOverrides(actuators={
        'hinge': ActuatorOverride(kind='position', kp=20., kd=1.)}))
    with closing(make_world(SceneSpec(.002, robots=[spec]), physics='mujoco', device='cpu', render=False)) as world:
        initialize(world)
        drive, = world.asset_ir('hand').actuators
        assert drive.joint == 'hinge'
        node = ActuatorTargetNode(world, 'explicit', 'hand', actuators=[drive.name])
        node.after_reload()
        assert node.action_fields[0].units == 'rad'
        public_step(world, node, [[.3]])
        assert world.state()['hand'][f.JOINT_VEL][0, 0] > 0.
    assert not Asset.actuators(path)  # source asset is unchanged


def test_urdf_actuator_declaration_omissions_are_not_bare_urdf(tmp_path):
    path = _passive_urdf(tmp_path, '''<transmission name="hinge_motor"><joint name="hinge"/></transmission>
      <ros2_control name="robot" type="system"><joint name="hinge"><command_interface name="position"/></joint></ros2_control>
      <gazebo><unrelated/></gazebo>''')
    asset = Asset.load(path)
    discovery = Asset.actuators(asset)
    assert not discovery
    assert [d.code for d in discovery.omissions] == ['URDF_EXTENSION_IGNORED'] * 2
    assert [d.message.split()[0] for d in discovery.omissions] == ['<transmission>', '<ros2_control>']
    assert all(d.line is not None and d.file == str(path) for d in discovery.omissions)
    assert any('<gazebo>' in d.message for d in asset.diagnostics)


@pytest.mark.parametrize('rows,hosted', [(1, False), (2, False), pytest.param(2, True, marks=pytest.mark.hosting)])
def test_packed_native_control_addresses_do_not_mutate_unselected_drives(tmp_path, rows, hosted):
    path = fixture(tmp_path, joint=True)
    path.write_text(path.read_text().replace('<actuator>', '<actuator>'
        '<dcmotor name="passive_motor" joint="base" input="none" resistance="1" motorconst="0 0"/>')
        .replace('</actuator>', '<motor name="final_aux" joint="left"/></actuator>'))
    asset = Asset.load(path)
    observed = Asset.actuators(asset)
    assert {row.name for row in observed} == {'wrist_drive', 'sum_drive', 'effort_drive', 'unbounded', 'final_aux'}
    assert any('passive_motor' in d.message for d in observed.omissions)
    assert next(x for x in observed if x.name == 'wrist_drive').native_control_range == (-1., 2.)
    # Reference prepared independently: target addresses are deliberately not IDs.
    original = mj.MjModel.from_xml_path(str(path))
    original.opt.integrator = mj.mjtIntegrator.mjINT_IMPLICITFAST
    assert original.nactuator == original.nu + 1
    names = ('wrist_drive', 'sum_drive', 'effort_drive', 'unbounded', 'final_aux')
    addr = {name: int(original.actuator_ctrladr[original.actuator(name).id]) for name in names}
    assert all(original.actuator(name).id == addr[name] + 1 for name in names)
    with closing(make(asset, rows=rows, hosted=hosted)) as world:
        initialize(world)
        group = ActuatorTargetNode(world, 'cmd', 'hand', actuators=['wrist_drive', 'sum_drive'])
        aux = ActuatorTargetNode(world, 'aux', 'hand', actuators=['final_aux', 'effort_drive'], kind='effort')
        group.after_reload()
        aux.after_reload()
        reference = [mj.MjData(original) for _ in range(rows)]
        u = np.tile([.25, .40], (rows, 1)).astype('float32')
        e = np.tile([.13, -.17], (rows, 1)).astype('float32')
        if rows > 1:
            u[1] *= -1
            e[1] *= -1
        aux.set_next_action(e)
        aux.pre_environment_step(.002)
        for row, data in enumerate(reference):
            data.ctrl[addr['final_aux']], data.ctrl[addr['effort_drive']] = e[row]
            data.ctrl[addr['wrist_drive']] = -2 * u[row, 0]
            data.ctrl[addr['sum_drive']] = u[row, 1]
        for _ in range(15):
            public_step(world, group, u)
            for data in reference:
                mj.mj_step(original, data)
        state = world.state()['hand']
        for cols, name in enumerate(('joint_pos', 'joint_vel')):
            ref = np.stack([d.qpos if cols == 0 else d.qvel for d in reference]).astype('float32')
            np.testing.assert_allclose(state[name], ref, atol=1e-9, rtol=1e-7)
        slots = {drive.name: i for i, drive in enumerate(asset.ir.actuators)}
        np.testing.assert_array_equal(state[f.ACTUATOR_EFFORT][:, [slots['final_aux'], slots['effort_drive']]], e)
        if not hosted:
            for row in range(rows):
                model, data = world.native_snapshot(row)
                for name in names:
                    address = model.actuator_ctrladr[model.actuator('__entity0:'+name).id]
                    assert data.ctrl[address] == reference[row].ctrl[addr[name]]
        # Unsupported input is not admitted on either side of RPC.
        bad = ActuatorTargetNode(world, 'passive', 'hand', actuators=['passive_motor'], kind='effort')
        with pytest.raises(UnsupportedError, match='no authored'):
            bad.after_reload()


@pytest.mark.parametrize('rows,hosted', [(1, False), (2, False), pytest.param(2, True, marks=pytest.mark.hosting)])
def test_named_refuses_sampled_ctrl_range_without_affecting_legacy_or_static_drive(tmp_path, rows, hosted):
    path = tmp_path / 'joint-drives.xml'
    path.write_text(f'''<mujoco>{_BODY.format(obstacle='')}
      <actuator><position name="sampled_drive" joint="base" kp="10"/>
      <position name="static_drive" joint="right" kp="10" ctrlrange="-1 1"/></actuator></mujoco>''')
    asset = Asset(Asset.load(path).ir)  # exercise the generated MJCF path
    assert next(a for a in asset.ir.actuators if a.name == 'sampled_drive').ctrl_range is None
    overrides = AssetOverrides(actuators={'base': ActuatorOverride(
        ctrl_range=Uniform((-.5, .3), (-.3, .6)))})
    scene = SceneSpec(.002, robots=[RobotSpec('hand', asset, overrides=overrides)],
                      physics=PhysicsSpec(gravity=(0, 0, 0)))
    with closing(make_world(scene, physics='mujoco', num_envs=rows, device='cpu', render=False, seed=42,
                            physics_host=HostConfig(interpreter=sys.executable) if hosted else None)) as world:
        initialize(world, seed=42)
        for normalized in (False, True):
            node = ActuatorTargetNode(world, 'named', 'hand', actuators=['sampled_drive'], normalized=normalized)
            with pytest.raises(UnsupportedError, match='sampled actuator ctrl_range') as error:
                node.after_reload()
            item, = error.value.items
            assert item.rule_id == 'world.actuator_action.unsupported'
            assert item.subject_id == 'entity/hand/actuator/sampled_drive'
            assert node.action_space is None

        static = ActuatorTargetNode(world, 'static', 'hand', actuators=['static_drive'], normalized=True)
        static.after_reload()
        assert static.action_fields[0].physical_range == (-1., 1.)
        assert static.action_fields[0].policy_range == (-1., 1.)
        legacy = ActuatorTargetNode(world, 'legacy', 'hand', joints=['base'])
        legacy.after_reload()
        legacy.set_next_action(np.ones((rows, 1), dtype=np.float32))
        legacy.pre_environment_step(.002)
        public_step(world, static, np.ones((rows, 1), dtype=np.float32))
        joints = world.index['hand'].joint_names
        state = world.state()['hand']
        velocity = state[f.JOINT_VEL]
        upper = world.sampled_scene().values['hand']['overrides']['actuators']['base']['ctrl_range'][:, 1]
        if rows > 1:
            assert upper[0] != upper[1]
        np.testing.assert_allclose(velocity[:, joints.index('base')], (.002 * 10 / 1.002) * upper, rtol=1e-5)
        np.testing.assert_allclose(velocity[:, joints.index('right')], .002 * 10 / 1.002, rtol=1e-5)


@pytest.mark.parametrize('hosted', [False, pytest.param(True, marks=pytest.mark.hosting)])
def test_explicit_incompatible_native_signature_omitted_and_refused(tmp_path, hosted):
    path = fixture(tmp_path, joint=True)
    path.write_text(path.read_text().replace('<position name="sum_drive" tendon="sum" kp="70" kv="15" gear="1.0" ctrlrange="-1 1"/>',
        '<general name="sum_drive" tendon="sum" input="vel" gaintype="fixed" biastype="affine" '
        'gainprm="70" biasprm="0 -70 -15" ctrlrange="-1 1"/>').replace('<actuator>', '<actuator>'
        '<general name="pressure_input" joint="base" input="pressure" gainprm="3" ctrlrange="0 1"/>'))
    asset = Asset.load(path)
    drives = Asset.actuators(asset)
    assert {a.name for a in drives} == {'wrist_drive', 'effort_drive', 'unbounded'}
    assert len(drives.omissions) == 2
    assert any("'pressure'" in d.message and 'pressure_input' in d.message for d in drives.omissions)
    assert any("'vel'" in d.message and 'sum_drive' in d.message for d in drives.omissions)
    with closing(make(asset, rows=2, hosted=hosted)) as world:
        initialize(world)
        for name, kind in [('sum_drive', 'position'), ('pressure_input', 'effort')]:
            node = ActuatorTargetNode(world, name, 'hand', actuators=[name], kind=kind)
            with pytest.raises(UnsupportedError, match='no authored') as error:
                node.after_reload()
            assert error.value.items[0].category == 'refused'


def test_unlabelled_bundled_pid_uses_verified_native_law(tmp_path):
    path = fixture(tmp_path, joint=True)
    path.write_text(path.read_text().replace('<mujoco>', '''<mujoco><extension><plugin plugin="mujoco.pid">
        <instance name="pilot"><config key="kp" value="3"/><config key="ki" value=".4"/>
        <config key="kd" value=".08"/><config key="imax" value=".15"/></instance></plugin></extension>''')
        .replace('<actuator>', '<actuator><dcmotor name="passive_motor" joint="base" input="none" resistance="1" motorconst="0 0"/>'
          '<plugin name="pid" joint="base" instance="pilot" ctrlrange="-1 1" actdim="1"/>'))
    with closing(make(path)) as world:
        initialize(world)
        node = ActuatorTargetNode(world, 'pid', 'hand', actuators=['pid'])
        node.after_reload()
        assert node.binding_report[0].implementation == 'native_joint_pid'
        for _ in range(10):
            public_step(world, node, [[.5]])
        model, data = world.native_snapshot(0)
        drive = model.actuator('__entity0:pid').id
        adr = int(model.actuator_ctrladr[drive])
        assert adr != drive and mj.mj_actuatorInputName(model, drive, 0) is None
        assert data.ctrl[adr] == .5 and np.count_nonzero(data.ctrl) == 1
        assert data.act[model.actuator_actadr[drive]] != 0.
        assert data.qvel[model.jnt_dofadr[model.joint('__entity0:base').id]] > 0.


def test_named_position_interpolation_and_tendon_policy(tmp_path):
    from unienv_sim import make_env

    robot = RobotSpec('hand', fixture(tmp_path, joint=True), fixed_base=True, target_interpolation='linear')
    scene = SceneSpec(.02, robots=[robot])
    with pytest.raises(UnsupportedError, match='hand.*sum_drive'):
        with make_env(make_world(scene, physics='mujoco'), []) as env:
            env.reset()
    policy = {'*': {'actuator.target_interpolation': ['step_hold']}}
    w = make_world(scene, physics='mujoco', fallback_policy=policy, options={'timestep': .002})
    node = ActuatorTargetNode(w, 'action', 'hand', actuators=['sum_drive', 'wrist_drive'], normalized=True)
    with make_env(w, [node]) as env:
        env.reset()
        rows = [row for row in w.build_report()['fallbacks'] if row['feature'] == 'actuator.target_interpolation']
        assert len(rows) == 1 and rows[0]['category'] == 'approximated' and 'sum_drive' in str(rows[0])
        step = w.step
        trace = []

        def read():
            dt = step()
            m, d = w.native_snapshot(0)
            trace.append([d.ctrl[m.actuator_ctrladr[m.actuator('__entity0:' + name).id]]
                          for name in ('sum_drive', 'wrist_drive')])
            return dt

        w.step = read
        env.step(np.array([[2., -1.]], np.float32))
        np.testing.assert_allclose(trace, np.column_stack([np.ones(10), .2 * np.arange(1, 11)]), atol=1e-6)
