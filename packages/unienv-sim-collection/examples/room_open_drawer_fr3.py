"""Open the drawer in the public room layout using joint feedback and contact."""

from dataclasses import replace
from math import asin, cos, sin, sqrt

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
from unienv_sim_collection.policies import GraspCache, GraspSet, ReachScorer, open_joint
from unienv_sim_collection.scenes import build_room
from unienv_sim_collection.tasks import OpenArticulatedJointTask

ROOM = 'hf://UniEnvOrg/unienv-sim-assets/layouts/drawer_room@0.1.0'
STEPS = 900
PREGRASP = .075


class HandleGrasp:
    """Side-on grasps of the horizontal cylinder in the authored handle frame."""

    key = 'drawer-handle-side-on-v2'

    def candidates(self, asset, scale, gripper, *, entry=None):
        tray = next(link for link in asset.ir.links if link.name == 'tray')
        geoms = {geom.name: geom for geom in tray.collisions}
        bar, front = geoms['handle_bar'], geoms['front']
        gap = bar.origin.position[0] - front.origin.position[0] - front.geometry.size[0] / 2
        # Keep the open pad's inward projection within the bar-to-panel gap.
        # finger_thickness is the Robotiq pad box half-thickness. The TCP
        # stands 10 mm off the bar centre, behind the open fingertips.
        span = gripper.width / 2 + 2 * gripper.finger_thickness
        tilt = asin(min(1., gap / span))
        grasps = []
        for angle in (0., tilt):
            approach = np.array((-cos(angle), 0., -sin(angle)))
            opening = np.array((sin(angle), 0., -cos(angle)))
            for sign in (1, -1):
                grasps.append((-.010 * approach, approach, sign * opening, 2 * bar.geometry.radius, 1.))
        return GraspSet(*(np.asarray(column, np.float32) for column in zip(*grasps)))


def pregrasp_cost(env, embodiment):
    """Prefer a reachable pregrasp with room to move away from the joint limits."""
    scorer = ReachScorer.from_embodiment(embodiment, xp=env.backend, device=env.device)
    ir = embodiment.asset.ir
    home = env.backend.asarray([ir.keyframes['home'][j.name] for j in ir.movable_joints],
                               dtype=env.backend.float32, device=env.device)

    def cost(xp, view):
        pos = view.tcp[..., :3] - PREGRASP * view.candidates.approach
        targets = xp.concat((pos, view.tcp[..., 3:]), axis=-1)
        seeds = xp.broadcast_to(home, (len(pos), len(home)))
        residual, q = scorer.solve(xp, targets, joint_pos=seeds)
        margin = xp.min(xp.minimum(q - scorer.lo, scorer.hi - q), axis=-1)
        return residual - margin

    return cost


def build(*, backend='mujoco', seed=83, num_envs=1, directory=None, preview=False,
          robot_ref=FR3_ROBOTIQ, room_ref=ROOM):
    sim = world(backend, seed, num_envs, preview)
    try:
        robot = mounted(sim, robot_ref)
        layout = resolve(room_ref, policy=PUBLIC)
        room = build_room(sim, layout.ref, offset=Pose((.275, -.70, 0.), (sqrt(.5), 0., 0., -sqrt(.5))))
        drawer = room.fixtures['drawer']
        # Raise the work surface on a small analytic plinth, so that the
        # side-on approach has clearance above the room's floor.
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
                              grasp_options={'attempts': 1, 'pregrasp': PREGRASP, 'close_seconds': .55,
                                             'cost': pregrasp_cost(env, robot.embodiment)})

        return make_demo(sim, robot, [pads, task], graph, name='room_open_drawer_fr3', directory=directory)
    except Exception:
        sim.close()
        raise


if __name__ == '__main__':
    run_cli(build, steps=STEPS, snapshot=snapshot, description=__doc__,
            extra=(('--robot-ref', FR3_ROBOTIQ, 'Public assembled FR3 × Robotiq package ref'),
                   ('--room-ref', ROOM, 'Public S5 drawer-room ref with the authored drawer and its pinned dependencies')))
