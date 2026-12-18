from contextlib import closing

import pytest

from unienv_sim import make_world
from unienv_sim.conformance.helpers import cabinet_scene, check_cabinet
from unienv_sim.conformance.scenes import initialize


@pytest.mark.parametrize('frozen', [(), ('hinge',), ('hinge', 'slide')])
def test_mujoco_frozen_cabinet(frozen):
    pytest.importorskip("mujoco")
    with closing(make_world(cabinet_scene(frozen), physics='mujoco', num_envs=1, render=False)) as world:
        initialize(world)
        assert world.native[0].nv == 8 - len(frozen)
        check_cabinet(world, frozen)


def test_exported_visual_poses(tmp_path):
    import numpy as np

    mj = pytest.importorskip('mujoco')

    def poses(frozen):
        spec = cabinet_scene(frozen).robots[0]
        asset = spec.asset.with_overrides(spec.overrides)
        path = asset.export('mjcf', tmp_path / str(len(frozen))).path
        m = mj.MjModel.from_xml_path(str(path))
        d = mj.MjData(m)
        for name, q in spec.initial_joint_positions.items():
            d.joint(name).qpos[0] = q
        mj.mj_forward(m, d)
        visual = m.geom_group == 0
        assert visual.sum() == 3
        return d.geom_xpos[visual], d.geom_xmat[visual].reshape(-1, 3, 3)

    live, rot = poses(())
    fixed, baked = poses(('hinge', 'slide'))
    # MjSpec.to_xml serializes body transforms to six significant digits.
    assert np.max(np.linalg.norm(live - fixed, axis=1)) < 1e-6
    cos_angle = (np.sum(rot * baked, axis=(1, 2)) - 1.) / 2.
    assert np.max(np.arccos(np.clip(cos_angle, -1., 1.))) < 1e-6


def test_native_object_override_freezes_internal_joints(tmp_path):
    pytest.importorskip('mujoco')
    from unienv_sim import ObjectSpec, SceneSpec

    cabinet = cabinet_scene(('hinge', 'slide')).robots[0]
    path = cabinet.asset.export('mjcf', tmp_path).path
    obj = ObjectSpec('fixture', str(path), fixed=True, overrides=cabinet.overrides)
    with closing(make_world(SceneSpec(.002, objects=[obj]), physics='mujoco', render=False)) as world:
        initialize(world)
        assert world.native[0].nv == 0
        assert world.asset_ir('fixture').frozen_joints == {'hinge': .32, 'slide': .024}
