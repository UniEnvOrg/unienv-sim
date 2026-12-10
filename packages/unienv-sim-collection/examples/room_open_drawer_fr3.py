"""Open the drawer in the public room layout using joint feedback and contact."""

from dataclasses import replace
from math import sqrt

import numpy as np
from _robot import FR3_ROBOTIQ, PUBLIC, make_demo, mounted, snapshot, world
from _rollout import run_cli
from unienv_interface.backends import NumpyComputeBackend
from unienv_sim import Asset, ObjectSpec, Pose
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Link, PBRMaterial, VisualGeom
from unienv_sim.plugins import resolve_component
from unienv_sim.scene import Fixed
from unienv_sim.state.kinematics import quaternion_product, rotate
from unienv_sim_assets import resolve
from unienv_sim_collection.policies import GraspCache, GraspSet, open_joint
from unienv_sim_collection.scenes import build_room
from unienv_sim_collection.tasks import OpenArticulatedJointTask

ROOM = 'hf://UniEnvOrg/unienv-sim-assets/layouts/drawer_room@0.1.0'
STEPS = 900


class HandleGrasp:
    """A side-on grasp in the public drawer's authored handle frame."""

    key = 'drawer-handle-side-on-v1'

    def candidates(self, asset, scale, gripper, *, entry=None):
        return GraspSet(*(np.asarray([v], np.float32) for v in ((.010, 0., 0.), (-1., 0., 0.), (0., 0., -1.), .018, 1.)))


def build(*, backend='mujoco', seed=83, num_envs=1, directory=None, preview=False,
          robot_ref=FR3_ROBOTIQ, room_ref=ROOM):
    sim = world(backend, seed, num_envs, preview)
    try:
        robot = mounted(sim, robot_ref)
        layout = resolve(room_ref, policy=PUBLIC)
        room = build_room(sim, layout.ref, offset=Pose((.275, -.70, 0.), (sqrt(.5), 0., 0., -sqrt(.5))))
        drawer = room.fixtures['drawer']
        # Raise the work surface on a small analytic plinth, so that the
        # horizontal approach has clearance above the room's floor.
        spec = next(spec for spec in sim.scene.robots if spec.name == drawer)
        x, y, z = spec.base_pose.position
        sim.scene.replace(replace(spec, base_pose=Pose((x, y, z + .12), spec.base_pose.quat)), owner='demo')
        shape = Box((.45, .43, .12))
        plinth = Asset(AssetIR('plinth', 'base', (Link('base', collisions=(CollisionGeom('box', shape),),
                            visuals=(VisualGeom('box', shape, material=PBRMaterial((.24, .22, .20, 1.))),)),)))
        sim.scene.add_object(ObjectSpec('plinth', plinth, Pose((x, y, z + .06)), fixed=True))
        gripper = robot.embodiment.eefs['arm'].gripper
        pads = resolve_component(sim, 'Contact')(sim, 'drawer_pad', robot.entity, gripper.pads, partner=(drawer, ('tray',)))
        task = OpenArticulatedJointTask(sim, robot, drawer, 'drawer_slide', 'handle',
                                       initial=Fixed(.36), target=Fixed(.68), success_hold=2, success_terminates=False)

        def graph(env):
            ir = sim.asset_ir(drawer)
            joint = next(j for j in ir.movable_joints if j.name == 'drawer_slide')
            asset = Asset(ir)  # the authored candidate only needs the canonical fixture
            candidates = GraspCache(HandleGrasp(), gripper).table([asset], xp=env.backend, device=env.device)
            q = quaternion_product(np.asarray(spec.base_pose.quat), np.asarray(joint.origin.quat), NumpyComputeBackend)
            axis = rotate(q, np.asarray(joint.axis), NumpyComputeBackend)
            return open_joint(joint, tuple(axis), candidates, gripper=gripper, pad_force=('drawer_pad', 'net_force'),
                              max_lin=.18, max_ang=1.8, pos_tol=.009, rot_tol=.13, settle=.06, timeout=6.,
                              grasp_options={'attempts': 1, 'pregrasp': .075, 'close_seconds': .55})

        return make_demo(sim, robot, [pads, task], graph, name='room_open_drawer_fr3', directory=directory)
    except Exception:
        sim.close()
        raise


if __name__ == '__main__':
    run_cli(build, steps=STEPS, snapshot=snapshot, description=__doc__,
            extra=(('--robot-ref', FR3_ROBOTIQ, 'Public assembled FR3 × Robotiq package ref'),
                   ('--room-ref', ROOM, 'Public S5 drawer-room ref with the authored drawer and its pinned dependencies')))
