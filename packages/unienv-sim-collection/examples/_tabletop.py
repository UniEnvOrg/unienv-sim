"""Public tabletop scene, exact cube and portable P2 grasp setup."""

from _robot import sample_asset
from unienv_sim import ObjectSpec, Pose
from unienv_sim.scene import PlanarPose
from unienv_sim.state import fields as f
from unienv_sim_collection.policies import (
    GeometryGraspProvider,
    GraspCache,
    tabletop_filter,
)
from unienv_sim_collection.scenes import TableRecipe, table
from unienv_sim_collection.state import Leaf, PrivilegedStateNode

CUBE = 'cube'
MOTION = {'max_lin': .22, 'max_ang': 2., 'pos_tol': .009, 'rot_tol': .12, 'settle': .05, 'timeout': 6.}


def tabletop(world):
    support = table(world, 'table', TableRecipe((.68, .72, .67)), pose=Pose((.55, 0., -.67)))
    asset = sample_asset(CUBE)
    world.scene.add_object(ObjectSpec(CUBE, asset, pose=PlanarPose((.50, -.075, .021), (.008, .012), heading=0., yaw=0.)))
    obj = PrivilegedStateNode(world, 'object', {'pose': Leaf(CUBE, f.ROOT_POSE)})
    return support, asset, obj


def grasps(env, asset, gripper):
    provider = GraspCache(GeometryGraspProvider(), gripper).table([asset], xp=env.backend, device=env.device)
    options = {'filter': tabletop_filter(gripper, table_z=0., prefer_top_down=True), 'attempts': 2,
               'pregrasp': .08, 'close_seconds': .55}
    return provider, options
