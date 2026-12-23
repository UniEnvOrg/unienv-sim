"""Local reproducer, Lab 3.1 / OVRTX 0.7.0. Run separately with 'all' and 'isolated'."""
import argparse

import isaaclab.sim as su
import numpy as np
import torch
from isaaclab.assets import RigidObjectCfg
from isaaclab.scene import InteractiveSceneCfg
from isaaclab.utils import configclass, instantiate
from isaaclab_ov.physics import OvPhysxCfg
from isaaclab_ov.renderers import OVRTXLidarCfg
from ovrtx import FilterKind
from pxr import Sdf


@configclass
class Scene(InteractiveSceneCfg):
    target = RigidObjectCfg(
        prim_path='{ENV_REGEX_NS}/Target',
        spawn=su.CuboidCfg(size=(.2, 1., 1.), rigid_props=su.UsdPhysicsRigidBodyCfg(kinematic_enabled=True),
                           collision_props=su.UsdPhysicsCollisionCfg(), mass_props=su.MassCfg(mass=1.)),
        init_state=RigidObjectCfg.InitialStateCfg(pos=(1.1, 0., 0.)))
    # Rotate the USD sensor boresight (-Z) towards world +X.
    lidar = OVRTXLidarCfg(
        prim_path='{ENV_REGEX_NS}/Lidar', offset=OVRTXLidarCfg.OffsetCfg(rot=(.5, -.5, -.5, .5)),
        scan_type='solidState', instant_lidar=True, max_returns=1, far_range_m=40.,
        azimuth_deg=[0., 180.], elevation_deg=[0., 0.], fire_time_ns=[0, 0], channel_id=[0, 1])


def run(mode):
    with su.build_simulation_context(sim_cfg=su.SimulationCfg(physics=OvPhysxCfg())) as sim:
        scene = instantiate(Scene(num_envs=4, env_spacing=4.))
        sim.register_interactive_scene(scene)
        for p in su.find_matching_prims('/World/envs/env_.*/Lidar', sim.stage):
            p.CreateAttribute('omni:scenePartition', Sdf.ValueTypeNames.Token).Set(p.GetParent().GetName())
        sim.reset()
        sim.step()
        scene.update(sim.get_physics_dt())
        lidar = scene['lidar']
        r = sim.get_or_create_backend(lidar.cfg.renderer_cfg).backend.renderer

        def find(key):
            return list(r.query_prims(require_all=[(FilterKind.HAS_ATTRIBUTE, key)]))

        key = 'omni:rtx:scenePartitioning:showAllPartitionsByDefault'
        paths = find(key)
        if mode == 'isolated':
            r.write_attribute(paths, key, np.zeros(len(paths), dtype=np.bool_))
        print('PARTITIONS', find('omni:scenePartition'), find('primvars:omni:scenePartition'))
        print('SHOWALL', torch.from_dlpack(r.read_attribute(key, paths)))
        lidar.update(0., force_recompute=True)
        print('X', lidar.data.points.torch[:, :, 0])
        assert lidar.data.valid.torch.tolist() == [[True, False]] * 4


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['all', 'isolated'])
    run(parser.parse_args().mode)
