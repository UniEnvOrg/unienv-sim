"""Offline integration with published arms, tools, materials and the UCMA parks."""

from contextlib import closing
from math import cos, sin
import os
from types import SimpleNamespace

import numpy as np
import pytest
from unienv_sim import Pose, RobotSpec, SceneSpec, make_world
from unienv_sim.conformance.scenes import initialize
from unienv_sim.scene.contributions import SceneContributions
from unienv_sim_collection import embodiments
from unienv_sim_collection.scenes import workstation_stand
from unienv_sim_procgen.workstation import ucma_zed_rail


def _stands(mounts, options):
    # Place the arm datum at zero. Both fixed stands can share the same scene:
    # we query distances against their cylinders independently, never step.
    world = SimpleNamespace(scene=SceneContributions(SceneSpec(.002)))
    for i, h in enumerate(options['height_range']):
        ws = SimpleNamespace(base=SimpleNamespace(z=0., pose=Pose()), floor_z=-h, mounts=mounts)
        workstation_stand(world, ws, name=f'stand{i}', **options)
    return world.scene.objects


@pytest.mark.skipif(not os.getenv('UNIENV_TEST_KEEP_OUT'), reason='requires cached station, arm and tool packages')
@pytest.mark.parametrize('family', ['ur5e', 'xarm7', 'gen3', 'iiwa14'])
@pytest.mark.parametrize('dual', [False, True])
def test_lift_clearance(family, dual):
    from unienv_sim_procgen._station_model import ARMS, equipped, load, package, station_geometry, tools_for

    factory = getattr(embodiments, family + '_workstation')
    pair = factory(dual=True, keep_out=ucma_zed_rail(family))
    station = pair if dual else factory()
    mounts = [SimpleNamespace(name=p.name, pose=Pose((*p.xy, 0.), (cos(p.yaw/2), 0., 0., sin(p.yaw/2))))
              for p in station.mounts]
    options = getattr(embodiments, family.upper() + '_STAND')
    assert options['style'] == 'lift'
    stands = _stands(mounts, options)
    poses = [p.pose for p in mounts] or [Pose()]
    names, _ = station_geometry(family)
    arm = load(package('robots/parts/arms/' + ARMS[family]).ref)
    home = [arm.ir.keyframes['home'][j] for j in names]
    parks = [p.park_q for p in pair.mounts]
    minima = {}
    for hand, ref in {None: None, **tools_for(family)}.items():
        body = equipped(arm, ref) if hand else arm
        with closing(make_world(SceneSpec(.002), physics='mujoco', render=False, device='cpu', seed=1)) as world:
            for i, pose in enumerate(poses):
                world.scene.add_robot(RobotSpec(f'arm{i}', body, base_pose=pose,
                                               initial_joint_positions=body.ir.keyframes['home']))
            for stand in stands:
                world.scene.add_object(stand)
            initialize(world)
            m, (d,) = world.native
            for h, part, gap, witness in _gaps(m, d, hand, names, home, parks, len(poses), options['height_range']):
                key = h, part
                minima[key] = min(minima.get(key, 3.), gap)
                assert gap >= .010, (family, dual, h, hand, gap, witness)
    print(family, dual, minima)


def _gaps(m, d, hand, names, home, parks, count, heights):
    import mujoco as mj
    from unienv_sim_procgen._station_model import _closed

    # The compiler namespaces each entity, as in _station_model.Model.
    groups = {}
    for g in np.flatnonzero(m.geom_contype | m.geom_conaffinity).tolist():
        groups.setdefault(m.body(m.geom_bodyid[g]).name.split(':')[0], []).append(g)
    assert len(groups) == count + len(heights)
    fixtures = list(groups.values())[count:]
    for closed in ([False, True] if hand else [False]):
        if closed:
            for j in range(m.njnt):
                name = m.joint(j).name.split(':')[-1]
                if name.startswith('g_'):
                    d.qpos[m.jnt_qposadr[j]] = _closed(hand, name[2:], *m.jnt_range[j])
        for i, prefix in enumerate(list(groups)[:count]):
            joints = [m.joint(prefix + ':' + j).id for j in names]
            first = m.jnt_bodyid[joints[0]]
            # The single has no park; exercise both borrowed dual poses.
            for q in [home, parks[i]] if count == 2 else [home, *parks]:
                d.qpos[m.jnt_qposadr[joints]] = q
                mj.mj_forward(m, d)
                for h, targets in zip(heights, fixtures, strict=True):
                    assert len(targets) == 4 * count
                    for k, b in enumerate(targets):
                        # Only the existing own column omits the bolted
                        # base and first moving link (_station_park).
                        column = k % 4 == 1
                        assert column == ('_column' in m.geom(b).name)
                        own = column and k // 4 == i
                        gap, a = min((mj.mj_geomDistance(m, d, a, b, 3., None), a) for a in groups[prefix]
                                     if not own or m.geom_bodyid[a] > first)
                        yield h, 'column' if column else 'foot/sleeve/collar', gap, (
                            closed, q, m.geom(a).name, m.geom(b).name)
