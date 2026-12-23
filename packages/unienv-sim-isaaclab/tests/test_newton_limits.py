"""Newton's USD bridge must not synthesize inertia-dependent joint stops."""
from dataclasses import replace
import json
import os
from types import SimpleNamespace

import numpy as np
import pytest


def test_scalar_limits_and_authored_usd():
    Usd = pytest.importorskip('pxr.Usd')
    from pxr import Sdf, Vt
    from unienv_sim.assets import Joint, JointLimits
    from unienv_sim_isaaclab._newton_limits import author_limits

    finite = JointLimits(-1., 1.)
    joints = [Joint(name, kind, 'base', name, limits=limits) for name, kind, limits in (
        ('hinge', 'revolute', finite), ('slide', 'prismatic', finite), ('native', 'revolute', finite),
        ('spin', 'continuous', None), ('half', 'prismatic', JointLimits(0., float('inf'))),
        ('ball', 'spherical', finite))]
    handle = SimpleNamespace(ir=SimpleNamespace(movable_joints=joints), composition=None, source_path=None, joint_map={})
    stage = Usd.Stage.CreateInMemory()
    prims = {joint.name: stage.DefinePrim('/' + joint.name) for joint in joints}
    prims['native'].CreateAttribute('newton:limitStiffness', Sdf.ValueTypeNames.Float).Set(25.)
    prims['slide'].CreateAttribute('mjc:solreflimit', Sdf.ValueTypeNames.DoubleArray).Set(Vt.DoubleArray((.05, .8)))
    assert author_limits(handle, prims) == 2
    assert author_limits(handle, prims) == 0
    assert tuple(prims['hinge'].GetAttribute('mjc:solreflimit').Get()) == (.02, 1.)
    assert tuple(prims['slide'].GetAttribute('mjc:solreflimit').Get()) == (.05, .8)
    assert tuple(prims['slide'].GetAttribute('mjc:solimplimit').Get()) == (.9, .95, .001, .5, 2.)
    for name in ('native', 'spin', 'half', 'ball'):
        assert not prims[name].GetAttribute('mjc:solreflimit')
        assert not prims[name].GetAttribute('mjc:solimplimit')


def test_part_inherits_mjcf_limits(tmp_path, monkeypatch):
    Usd = pytest.importorskip('pxr.Usd')
    pytest.importorskip('mujoco')
    from unienv_sim import Asset
    from unienv_sim.assets import Assets
    from unienv_sim.plugins import get_backend
    from unienv_sim.remote.documents import archive_assets, open_assets
    from unienv_sim_isaaclab._scale import scaled
    from unienv_sim_isaaclab._newton_limits import author_limits

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))
    path = tmp_path / 'arm.xml'
    path.write_text('''<mujoco>
      <default><default class="stop"><joint solreflimit=".005 1" solimplimit=".95 .99 .001"/></default></default>
      <worldbody><body name="arm"><geom size=".02"/><joint name="hinge" class="stop" range="-90 0"/></body></worldbody>
    </mujoco>''')
    handle = Asset.load(path).handle('isaaclab-newton', 'physics')
    stage = Usd.Stage.CreateInMemory()
    prim = stage.DefinePrim('/Hinge')
    assert author_limits(handle, {'hinge': prim}) == 1

    joint, = handle.ir.movable_joints
    composition = SimpleNamespace(names={'g_hinge': ('hand', 'hinge')}, parts={'hand': handle})
    assembly = SimpleNamespace(composition=composition, ir=SimpleNamespace(movable_joints=[replace(joint, name='g_hinge')]))
    graft = stage.DefinePrim('/Graft')
    assert author_limits(assembly, {'g_hinge': graft}) == 1
    archive = archive_assets(get_backend('isaaclab-newton'), Assets({'arm': handle}, 'physics'),
                             Assets({}, 'render'), {'physics'})
    hosted = open_assets(json.loads(json.dumps(archive)))[0]['arm']
    remote = stage.DefinePrim('/Remote')
    assert author_limits(hosted, {'hinge': remote}) == 1
    resized = stage.DefinePrim('/Resized')
    assert author_limits(scaled(hosted, 2., 'arm', 'isaaclab-newton:physics'), {'hinge': resized}) == 1
    for p in (prim, graft, remote, resized):
        assert tuple(p.GetAttribute('mjc:solreflimit').Get()) == (.005, 1.)
        assert tuple(p.GetAttribute('mjc:solimplimit').Get()) == (.95, .99, .001, .5, 2.)


@pytest.mark.gpu
@pytest.mark.newton
def test_dishdryer_cover_at_upper_limit(isaac_backend, isaac_world):
    if not os.getenv('UNIENV_TEST_NEWTON_DISHDRYER'):
        pytest.skip('Set UNIENV_TEST_NEWTON_DISHDRYER=1 with appliance_dishdryer_vintage_a01@0.1.0 cached')
    from unienv_sim import Asset, PhysicsSpec, RobotSpec, SceneSpec
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim_assets import load
    from unienv_sim_isaaclab._runtime import prepare_newton_assets

    prepare_newton_assets()
    ref = ('hf://UniEnvOrg/unienv-sim-assets/fixtures/simready/appliance_dishdryer_vintage_a01@0.1.0'
           '#sha256:abde846e4ec171a4b1cdecba9d9cc41cfbd27149aaaa2e56aa88d2985b365395')
    ir = load(ref, strict=True, offline=True).ir.with_pinned_scene_base()
    cover = [joint.name for joint in ir.movable_joints].index('joint_topcovercap_01_joint_00')
    scene = SceneSpec(.005, robots=[RobotSpec('dryer', Asset(ir), fixed_base=True)],
                      physics=PhysicsSpec(gravity=(0., 0., -9.81)))
    world = isaac_world(scene, physics=isaac_backend, device='cuda', render=False, num_envs=2)
    initialize(world, seed=0)
    opts = world.build_report()['native_options']['physics']['effective']
    assert opts['newton_mjcf_limit_count'] == 2  # cover and drawer, not the continuous knob or clones
    trace = []
    for _ in range(2000):
        world.step()
        trace.append(host(world.state()['dryer']['joint_pos'])[:, cover].copy())
    # Both rows previously crossed 1,000 rad. Compare peak and rest to the MJCF reference.
    np.testing.assert_allclose(np.max(np.abs(trace), axis=0), .00292437, atol=1e-5)
    np.testing.assert_allclose(trace[-1], .00135122, atol=1e-5)


@pytest.mark.parametrize('role', ['physics', 'render'])
def test_supplied_wildcard_mjcf_scales_through_ir(tmp_path, monkeypatch, role):
    pytest.importorskip('mujoco')
    from unienv_sim import Asset
    from unienv_sim_isaaclab._scale import ScaledAsset, scaled

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))
    path = tmp_path / 'can.xml'
    path.write_text('<mujoco><worldbody><body name="can"><freejoint/>'
                    '<geom type="cylinder" size=".03 .05" mass=".1"/></body></worldbody></mujoco>')
    handle = Asset.load({'*': path}).handle('isaaclab-newton', role)
    assert handle.supplied and not handle.native
    result = scaled(handle, .6, 'can', f'isaaclab-newton:{role}')
    assert isinstance(result, ScaledAsset)
    geom = next(g for link in result.ir.links for g in (link.collisions or link.visuals))
    assert geom.geometry.radius == pytest.approx(.018)


@pytest.mark.parametrize('backend', ['ovphysx', 'isaaclab-newton'])
def test_scaled_wildcard_keeps_unranked_contact_policy(tmp_path, monkeypatch, backend):
    pytest.importorskip('mujoco')
    pytest.importorskip('pxr.Usd')
    from unienv_sim import Asset
    from unienv_sim.assets import Assets
    from unienv_sim.plugins import get_backend
    from unienv_sim.remote.documents import archive_assets, open_assets
    from unienv_sim.scene.alternatives import SelectionError
    from unienv_sim_isaaclab._scale import scaled

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))
    path = tmp_path / 'box.xml'
    path.write_text('<mujoco><worldbody><body name="box"><geom type="box" size=".02 .02 .02" '
                    'friction=".9 .01 .001" mass="1"/></body></worldbody></mujoco>')
    handle = Asset.load({'*': path}).handle(backend, 'physics')
    archive = archive_assets(get_backend(backend), Assets({'box': handle}, 'physics'), Assets({}, 'render'), {'physics'})
    remote = open_assets(json.loads(json.dumps(archive)))[0]['box']
    for source in handle, remote:
        resized = scaled(source, .5, 'box', f'{backend}:physics')
        assert resized.file('usd').is_file()
        assert any(i.feature == 'asset.contact_parameter' and i.category == 'approximated'
                   for i in resized.decisions['usd'][1])
        # Non-default torsional and rolling friction now survive via mjc:*.
        # Default solver parameters still exercise the ranked loss refusal.
        with pytest.raises(SelectionError, match=r'asset\.contact_parameter.*mujoco\.solref'):
            replace(resized, ranked=True, decisions={}).file('usd')
