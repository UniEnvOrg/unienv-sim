from contextlib import closing

import pytest

from unienv_sim import make_world
from unienv_sim.conformance.helpers import cabinet_scene, check_cabinet
from unienv_sim.conformance.scenes import initialize


@pytest.mark.parametrize('frozen', [(), ('hinge',), ('hinge', 'slide')])
def test_mjwarp_frozen_cabinet(frozen):
    pytest.importorskip("mujoco_warp")
    if not pytest.importorskip("torch").cuda.is_available():
        pytest.skip("requires CUDA")
    with closing(make_world(cabinet_scene(frozen), physics='mjwarp', num_envs=1, render=False)) as world:
        initialize(world)
        assert world.native[0].nv == 8 - len(frozen)
        check_cabinet(world, frozen)
