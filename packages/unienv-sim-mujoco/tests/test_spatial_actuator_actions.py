"""Named commands to the exact native cable, not an inferred joint split."""
from contextlib import closing
import sys

import numpy as np
import pytest
from unienv_sim import Asset, HostConfig, ObjectSpec, PhysicsSpec, RobotSpec, SceneSpec, make_world
from unienv_sim.assets import AssetIR, SpatialTendonWrap, validate_ir
from unienv_sim.conformance.scenes import initialize
from unienv_sim.errors import SelectionError, UnsupportedError
from unienv_sim.nodes import ActuatorTargetNode
from unienv_sim.state import fields as f
from unienv_sim_mujoco.model import mj


def _fixture(tmp_path, *, route=None, control='-2.5 -2', element=None, name='native'):
    route = route or '<site site="start"/><geom geom="guide" sidesite="side"/><site site="end"/>'
    clamped = f'ctrlrange="{control}"' if control else ''
    element = element or f'<position name="cable" tendon="routed" gear="-2" kp="30" kv=".3" {clamped}/>'
    path = tmp_path / f'{name}.xml'
    path.write_text(f'''<mujoco><option gravity="0 0 0" integrator="implicitfast"/>
      <worldbody><body name="base">
        <site name="start" pos="-.5 0 0"/><site name="second_start" pos="-.5 .1 0"/>
        <site name="side" pos="0 .25 0"/>
        <geom type="cylinder" name="guide" size=".08 .1" contype="0" conaffinity="0"/>
        <body name="tip" pos=".5 0 0">
          <joint name="slide" type="slide" axis="1 0 0" damping=".1"/>
          <geom size=".04" mass=".2" contype="0" conaffinity="0"/><site name="end"/>
        </body>
      </body></worldbody>
      <tendon><spatial name="routed">{route}</spatial>
        <spatial name="spring" stiffness=".5" springlength="1.1">
          <site site="start"/><geom geom="guide" sidesite="side"/><site site="end"/>
        </spatial></tendon>
      <actuator>{element}</actuator></mujoco>''')
    return path


def _world(asset, *, rows=1, hosted=False, backend='mujoco'):
    scene = SceneSpec(.002, robots=[RobotSpec('arm', asset)], physics=PhysicsSpec(gravity=(0, 0, 0)))
    return make_world(scene, physics=backend, render=False, device='cpu', num_envs=rows,
                      physics_host=HostConfig(interpreter=sys.executable) if hosted else None)


@pytest.mark.parametrize('rows,hosted', [(1, False), (2, False), pytest.param(2, True, marks=pytest.mark.hosting)])
def test_spatial_actuator_native_signed_range_topology_and_passive_spring(tmp_path, rows, hosted):
    path = _fixture(tmp_path)
    asset = Asset.load(path)
    field, = Asset.actuators(asset)
    assert not Asset.actuators(asset).omissions
    assert field.transmission == 'spatial_tendon' and field.target == 'actuator_length' and field.units == 'm'
    assert field.gear == -2 and field.physical_range == field.native_control_range == (-2.5, -2.)
    assert not field.joints and not asset.ir.actuators and not asset.ir.tendons
    assert field.route == (SpatialTendonWrap('site', 'start'), SpatialTendonWrap('cylinder', 'guide', 'side'),
                           SpatialTendonWrap('site', 'end'))
    assert not validate_ir(asset.ir) and AssetIR.from_dict(asset.ir.to_dict()) == asset.ir
    native = mj.MjModel.from_xml_path(str(path))
    ad = native.actuator_ctrladr[native.actuator('cable').id]
    ref = [mj.MjData(native) for _ in range(rows)]
    with closing(_world(asset, rows=rows, hosted=hosted)) as world:
        initialize(world)
        node = ActuatorTargetNode(world, 'cmd', 'arm', actuators=['cable'])
        node.after_reload()
        assert node.action_fields[0].route == field.route
        assert node.binding_report[0].implementation == 'native_spatial_tendon_servo'
        u = np.array([-2.25, -2.125][:rows], dtype=np.float32)[:, None]
        for _ in range(18):
            node.set_next_action(u)
            node.pre_environment_step(.002)
            world.step()
            for i, data in enumerate(ref):
                data.ctrl[ad] = u[i, 0]
                mj.mj_step(native, data)
        obs = world.state()['arm']
        np.testing.assert_allclose(obs[f.JOINT_POS], np.stack([d.qpos for d in ref]), atol=1e-8)
        np.testing.assert_allclose(obs[f.JOINT_VEL], np.stack([d.qvel for d in ref]), atol=1e-8)
        assert obs[f.JOINT_POS][0, 0] != 0
        # No-action step must leave the non-joint control in place.
        node.pre_environment_step(.002)
        world.step()
        for data in ref:
            mj.mj_step(native, data)
        np.testing.assert_allclose(world.state()['arm'][f.JOINT_POS], np.stack([d.qpos for d in ref]), atol=1e-8)
        if not hosted:
            for i in range(rows):
                model, data = world.native_snapshot(i)
                aid = model.actuator('__entity0:cable').id
                assert data.ctrl[model.actuator_ctrladr[aid]] == u[i, 0]
                assert model.actuator_gear[aid, 0] == -2
                sid = model.tendon('__entity0:spring').id
                assert model.tendon_stiffness[sid] == .5
                np.testing.assert_array_equal(model.tendon_lengthspring[sid], [1.1, 1.1])
    bundle = asset.export('ir-json', tmp_path / 'bundle')
    assert not bundle.loss and Asset.load(bundle.path).ir.spatial_tendon_drives == asset.ir.spatial_tendon_drives
    export = asset.export('mjcf', tmp_path / 'exported', role='physics')
    assert any(x.feature == 'tendon_actuator' and x.item == 'cable' for x in export.loss.entries)
    assert mj.MjModel.from_xml_path(str(export.path)).nactuator == 0
    with closing(_world(Asset(asset.ir))) as world:
        with pytest.raises(SelectionError, match='cable'):
            initialize(world)


@pytest.mark.parametrize('case', ['pulley', 'wrong-signature', 'motor'])
def test_spatial_actuator_unsupported_routes_have_specific_omissions(tmp_path, case):
    if case == 'pulley':
        path = _fixture(tmp_path, route='<site site="start"/><site site="end"/><pulley divisor="2"/>'
                        '<site site="second_start"/><site site="end"/>')
        hint = 'mjWRAP_PULLEY'
    elif case == 'wrong-signature':
        path = _fixture(tmp_path, element='<general name="cable" tendon="routed" input="vel"'
                        ' gainprm="30" biastype="affine" biasprm="0 -30 -.3"/>')
        hint = "native input 'vel'"
    else:
        path = _fixture(tmp_path, element='<motor name="cable" tendon="routed"/>')
        hint = 'not an enabled stateless'
    discovery = Asset.actuators(path)
    assert not discovery and any('cable' in d.message and hint in d.message for d in discovery.omissions)
    with closing(_world(path)) as world:
        initialize(world)
        with pytest.raises(UnsupportedError, match='no authored'):
            ActuatorTargetNode(world, 'cmd', 'arm', actuators=['cable']).after_reload()


def test_spatial_actuator_unbounded_and_selected_source_change_fail_closed(tmp_path):
    unbounded = _fixture(tmp_path, control=None, name='unbounded')
    with closing(_world(unbounded)) as world:
        initialize(world)
        node = ActuatorTargetNode(world, 'absolute', 'arm', actuators=['cable'])
        node.after_reload()
        assert node.action_fields[0].physical_range is None
        assert node.action_fields[0].policy_range == (-np.inf, np.inf)
        with pytest.raises(ValueError, match='Cannot represent requested action range'):
            ActuatorTargetNode(world, 'normalized', 'arm', actuators=['cable'], normalized=True).after_reload()
        with pytest.raises(UnsupportedError, match='own .*position'):
            ActuatorTargetNode(world, 'wrong', 'arm', actuators=['cable'], kind='effort').after_reload()
    variant = _fixture(tmp_path, control=None, name='variant', route='<site site="second_start"/><site site="end"/>')
    for hosted in (False, True):
        with closing(_world(Asset.load({'*': unbounded, 'mujoco:physics': variant}), hosted=hosted)) as world:
            initialize(world)
            with pytest.raises(UnsupportedError, match='unscaled canonical native MJCF'):
                ActuatorTargetNode(world, 'cmd', 'arm', actuators=['cable']).after_reload()


def test_spatial_actuator_refuses_scaled_native_asset(tmp_path):
    spec = SceneSpec(.002, objects=[ObjectSpec('arm', _fixture(tmp_path), fixed=True, scale=2.)])
    with closing(make_world(spec, physics='mujoco', render=False, device='cpu')) as world:
        initialize(world)
        with pytest.raises(UnsupportedError, match='unscaled canonical native MJCF'):
            ActuatorTargetNode(world, 'cmd', 'arm', actuators=['cable']).after_reload()


def test_spatial_actuator_detects_live_route_change(tmp_path):
    with closing(_world(_fixture(tmp_path))) as world:
        initialize(world)
        model, _ = world.native  # scalar documented mutable native mode; inject a bad compiled route
        tid = model.tendon('__entity0:routed').id
        model.wrap_objid[model.tendon_adr[tid]] = model.site('__entity0:second_start').id
        with pytest.raises(UnsupportedError, match='compiled native routing'):
            ActuatorTargetNode(world, 'cmd', 'arm', actuators=['cable']).after_reload()
