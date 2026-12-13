from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Asset, HostConfig, Pose, RobotSpec, SceneSpec, make_world
from unienv_sim.assets._fixed_root_probe import fixed_root_drop
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.state import fields


USD = Path(__file__).resolve().parents[2] / 'unienv-sim/tests/fixtures/free_articulation.usda'


@pytest.mark.parametrize('hosted', [False, pytest.param(True, marks=pytest.mark.hosting)])
def test_single_usd_actor_root_is_welded_when_placed_fixed(tmp_path, hosted):
    pytest.importorskip('pxr.Usd')
    pytest.importorskip('mujoco')
    import json
    from shutil import copyfile
    from unienv_sim.assets.loaded_parity import run_loaded

    copyfile(USD, tmp_path / 'fixture.usda')
    (tmp_path / 'manifest.json').write_text(json.dumps({'version': 1, 'sources': {'*': 'fixture.usda'}}))
    (tmp_path / 'package.json').write_text(json.dumps({'kind': 'fixture'}))
    asset = Asset.load(tmp_path)
    assert asset.ir.standalone_scene_base.child == 'Handle'
    config = HostConfig() if hosted else None
    result = fixed_root_drop(asset, 'mujoco', host=config)
    assert result['status'] == 'passed', result
    assert result['max_shift_m'] <= 1e-6
    audit = run_loaded(asset, 'mujoco', samples=1, host=config)
    assert audit['status'] == 'passed', audit['items']
    assert audit['checks']['fixed_root_drop'] == {'passed': 1}


def test_fixed_scene_keeps_contained_actor_free(tmp_path):
    pytest.importorskip('mujoco')
    path = tmp_path / 'scene.xml'
    path.write_text('''<mujoco model="scene"><worldbody>
      <geom type="plane" size="1 1 .01"/>
      <body name="base" pos="0 0 1"><freejoint name="actor_placement"/>
        <geom type="box" size=".1 .1 .1"/>
        <body name="arm" pos=".2 0 0"><joint name="hinge" axis="0 0 1"/>
          <geom type="box" size=".1 .05 .05"/>
        </body>
      </body>
    </worldbody></mujoco>''')
    asset = Asset.load(path)
    assert asset.ir.scene_base == 'actor_placement'
    assert asset.ir.standalone_scene_base is None
    scene = SceneSpec(.01, robots=[RobotSpec('scene', asset, base_pose=Pose((.1, -.2, .3)))])
    world = initialize(make_world(scene, physics='mujoco', render=False))
    try:
        start = host(world.body_poses('scene')).copy()
        assert world.asset_ir('scene').scene_base == 'actor_placement'
        assert host(world.state()['scene'][fields.JOINT_POS]).shape == (1, 8)
        for _ in range(40):
            world.step()
        end = host(world.body_poses('scene'))
        np.testing.assert_array_equal(end[:, 0], start[:, 0])
        assert end[0, 1, 2] < start[0, 1, 2] - .02
    finally:
        world.close()
