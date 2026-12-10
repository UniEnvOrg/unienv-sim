"""Explicit public policy columns; multi-joint tendon is one physical drive."""
from contextlib import closing
import sys

import numpy as np
import pytest
from unienv_sim import Asset, HostConfig, PhysicsSpec, RobotSpec, SceneSpec, make_world
from unienv_sim.assets import AssetIR, validate_ir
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
