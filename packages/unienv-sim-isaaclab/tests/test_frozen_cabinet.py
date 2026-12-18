"""Freezing the final DOF must not turn the cabinet into a free kinematic body."""
import pytest

from unienv_sim.conformance.helpers import cabinet_scene, check_cabinet
from unienv_sim.conformance.scenes import initialize
from unienv_sim.scene.alternatives import SelectionError


@pytest.mark.gpu
@pytest.mark.parametrize('frozen', [(), ('hinge',), ('hinge', 'slide')])
def test_frozen_cabinet(isaac_backend, isaac_world, frozen):
    world = isaac_world(cabinet_scene(frozen), physics=isaac_backend, num_envs=1, render=False)
    if isaac_backend == 'ovphysx' and len(frozen) == 2:
        with pytest.raises(SelectionError, match='_pin_proxy_arrays') as exc:
            initialize(world)
        assert exc.value.items[0].rule_id == 'physics.isaac.zero_dof_articulation.unsupported'
        return
    initialize(world)
    if isaac_backend == 'isaaclab-newton':
        from unienv_sim_isaaclab._identity import mjwarp_solver

        assert mjwarp_solver(world).mjw_model.nv == 8 - len(frozen)
    assert 'body_pose' in world.state()['fixture']
    check_cabinet(world, frozen)


@pytest.mark.gpu
@pytest.mark.newton
def test_frozen_usd_fixture_preserves_pinned_placement(isaac_backend, isaac_world, tmp_path):
    """Like the kitchen assets: a standalone free placement joint plus a passive hinge."""
    from pathlib import Path
    from shutil import copyfile

    import numpy as np
    from unienv_sim import Asset, RobotSpec, SceneSpec
    from unienv_sim.assets import AssetOverrides, JointOverride
    from unienv_sim.conformance.scenes import host
    from unienv_sim_isaaclab._identity import mjwarp_solver

    source = Path(__file__).resolve().parents[2] / 'unienv-sim/tests/fixtures/free_articulation.usda'
    copyfile(source, tmp_path / 'tool.usda')
    (tmp_path / 'manifest.json').write_text('{"version": 1, "sources": {"*": "tool.usda"}}')
    (tmp_path / 'package.json').write_text('{"kind": "fixture"}')
    asset = Asset.load(tmp_path)
    assert asset.ir.standalone_scene_base.child == 'Handle'
    patch = AssetOverrides(joints={'Hinge': JointOverride(fixed=True, default_position=.4)})
    scene = SceneSpec(.002, robots=[RobotSpec('fixture', asset, overrides=patch)], objects=cabinet_scene(()).objects)
    world = initialize(isaac_world(scene, physics=isaac_backend, num_envs=2, render=False))
    assert not world.asset_ir('fixture').movable_joints
    assert mjwarp_solver(world).mjw_model.nv == 6  # payload only
    before = host(world.body_poses('fixture')).copy()
    assert before[0, -1, 1] == pytest.approx(.1 * np.sin(.4), abs=1e-6)
    mask = [False, True]
    world.write_state({'fixture': {'root_pose': [[.4, 0., 0., 1., 0., 0., 0.]]}}, mask=mask)
    world.step()
    expected = before.copy()
    expected[1, :, 0] += .4
    np.testing.assert_allclose(host(world.body_poses('fixture')), expected, atol=1e-6)
    world.reset(mask=mask)
    np.testing.assert_allclose(host(world.body_poses('fixture')), before, atol=1e-6)
