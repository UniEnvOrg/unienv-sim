"""Only tendon laws implemented by the standalone Warp wheel may reach its solver."""

import pytest

from unienv_sim.errors import UnsupportedError


def _xml(tendon, actuator='', option=''):
    return f'''<mujoco>{option}<worldbody>
      <site name="a" pos="-1.5 0 0"/><site name="mid" pos="0 .4 0"/>
      <geom name="left" type="cylinder" pos="-.5 0 0" size=".1 .02"/>
      <site name="left_side" pos="-.5 .2 0"/><site name="right_side" pos=".5 .2 0"/>
      <body pos=".5 0 0"><joint name="spin"/><geom name="right" type="cylinder" size=".1 .02"/>
        <site name="b" pos="1 0 0"/><site name="drum_anchor" pos=".1 0 .02"/>
      </body>
      </worldbody><tendon>{tendon}</tendon>{actuator}</mujoco>'''


def _model(*args, **kwargs):
    mj = pytest.importorskip('mujoco')
    return mj.MjModel.from_xml_string(_xml(*args, **kwargs))


def _cable(attributes='', *, stiffness='10'):
    return f'''<spatial name="rope" springlength="0 2" stiffness="{stiffness}" {attributes}>
      <site site="a"/><site site="b"/></spatial>'''


@pytest.mark.parametrize(('tendon', 'actuator', 'match'), [
    (_cable('damping="2"'), '', 'damped pull-only cables'),
    (_cable(stiffness='1 -3 1'), '', 'compressive stiffness region'),
    (_cable(), '<actuator><motor tendon="rope" damping="2"/></actuator>', 'damped pull-only cables'),
    ('''<spatial name="rope"><site site="a"/><geom geom="left" sidesite="left_side"/>
         <geom geom="right" sidesite="right_side"/><site site="b"/></spatial>''', '', 'consecutive cylinder idlers'),
    ('''<spatial name="rope"><site site="drum_anchor"/><geom geom="right" turns="1"/>
         <site site="a"/></spatial>''', '', 'spool wraps'),
])
def test_standalone_warp_refuses_unsupported_spatial_law(tendon, actuator, match):
    from unienv_sim_mjwarp.tendons import validate_spatial_tendons

    with pytest.raises(UnsupportedError, match=match) as exc:
        validate_spatial_tendons(_model(tendon, actuator))
    assert exc.value.items[0].subject_id == 'tendon/rope'
    assert exc.value.items[0].rule_id == 'physics.mjwarp.spatial_tendon.unsupported'


def test_standalone_warp_accepts_elastic_cable_and_idlers_with_intermediate_site():
    from unienv_sim_mjwarp.tendons import validate_spatial_tendons

    validate_spatial_tendons(_model(_cable()))
    validate_spatial_tendons(_model(_cable(stiffness='1 -2 1')))
    validate_spatial_tendons(_model(_cable('damping="2"'), option='<option><flag damper="disable"/></option>'))
    validate_spatial_tendons(_model('''<spatial name="rope">
      <site site="a"/><geom geom="left" sidesite="left_side"/><site site="mid"/>
      <geom geom="right" sidesite="right_side"/><site site="b"/></spatial>'''))


def test_world_refuses_damped_cable_before_building_warp_model(tmp_path, monkeypatch):
    torch = pytest.importorskip('torch')
    pytest.importorskip('mujoco_warp')
    if not torch.cuda.is_available():
        pytest.skip('requires standalone Warp with CUDA')
    from unienv_sim import Asset, ObjectSpec, SceneSpec, make_world
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim_mjwarp.world import MjWarpWorld

    path = tmp_path / 'cable.xml'
    path.write_text(_xml(_cable('damping="2"')))
    asset = Asset.load({'*': path, 'mujoco': path})
    scene = SceneSpec(.01, objects=[ObjectSpec('rig', asset, fixed=True)])

    def unexpected(*args, **kwargs):
        pytest.fail('translated unsupported tendon into standalone Warp')

    monkeypatch.setattr(MjWarpWorld, '_build_model_and_data', unexpected)
    world = make_world(scene, physics='mjwarp')
    try:
        with pytest.raises(UnsupportedError, match='damped pull-only cables'):
            initialize(world)
    finally:
        world.close()
