"""CPU collision models for optional workstation diagnostics and park search."""

from contextlib import closing
from math import cos, hypot, sin

import mujoco as mj
import numpy as np
from unienv_sim import Asset, ObjectSpec, Pose, RobotSpec, SceneSpec, make_world
from unienv_sim.assets import ir
from unienv_sim.conformance.scenes import initialize
from unienv_sim_assets import PackageNotFound, load, resolve
from unienv_sim_collection import embodiments

from ._keep_out import Box, Capsule, PartKeepOut

ARMS = {
    'ur5e': 'universal_robots_ur5e@0.2.0',
    'xarm7': 'ufactory_xarm7@0.1.0',
    'gen3': 'kinova_gen3_7dof@0.1.0',
    'iiwa14': 'kuka_iiwa_14@0.2.0',
}


def package(ref):
    try:
        return resolve(ref)
    except PackageNotFound:
        if '://' in ref:
            raise
        return resolve('local://' + ref)


def _fixture(volume):
    source = volume.pose if isinstance(volume, PartKeepOut) else volume
    position = source.position if isinstance(source, Pose) else source.center
    pose = Pose(position, tuple(x / hypot(*source.quat) for x in source.quat))
    if isinstance(volume, PartKeepOut):
        return load(package(volume.ref).ref), pose
    if isinstance(volume, Box):
        shape = ir.Box(tuple(2*x for x in volume.half))
    else:
        kind = ir.Capsule if isinstance(volume, Capsule) else ir.Cylinder
        shape = kind(volume.radius, 2*volume.half_length)
    return _solid('solid', [ir.CollisionGeom('solid', shape)]), pose


def _solid(name, geoms):
    return Asset(ir.AssetIR(name, 'base', (ir.Link('base', collisions=tuple(geoms)),)))


def _station(spec, radius):
    x = spec.setback
    width, depth = spec.min_free
    geoms = [
        ir.CollisionGeom('table', ir.Box((3., 4., 3.)), Pose((x + 1.5, 0., -1.5))),
        ir.CollisionGeom('free', ir.Box((depth, width, 3.)), Pose((x + depth/2, 0., 1.5))),
    ]
    for mount in spec.mounts:
        geoms.append(ir.CollisionGeom(mount.name, ir.Cylinder(radius, .725), Pose((*mount.xy, -.3625))))
    return _solid('station', geoms)


def _closed(hand, joint, lo, hi):
    # Catalogue parts have a home but not a shared grasp key. Close flexion
    # joints to their stops, neutral spread; follow the 2F-85 four-bar linkage.
    if hand == 'franka_hand':
        return lo
    if hand == 'robotiq_2f85':
        return -.8 if 'follower' in joint or 'coupler' in joint else .8
    if hand == 'dex3_right' and joint in ('thumb_1', 'thumb_2'):
        return lo
    if joint.endswith(('_abd', '_AA', '_j4', '_mcps', '/J0', 'th_j3', 'th_j2', 'th_j5')) and joint != 'th_j4':
        return 0.
    return hi


class Model:
    """A bare or identically equipped pair, in pair coordinates. No stepping."""

    def __init__(self, family, spec, arm, hand=None):
        self.spec = spec
        self.hand = hand
        body = arm if hand is None else embodiments.assemble(arm, load(package('robots/parts/eefs/' + hand).ref)).asset
        radius = getattr(embodiments, family.upper() + '_STAND')['column_radius']
        poses = [Pose((*p.xy, 0.), (cos(p.yaw/2), 0., 0., sin(p.yaw/2))) for p in spec.mounts] or [Pose()]
        self.count = len(poses)
        with closing(make_world(SceneSpec(.002), physics='mujoco', render=False, num_envs=1, device='cpu', seed=1)) as w:
            for i, pose in enumerate(poses):
                w.scene.add_robot(RobotSpec(f'arm{i}', body, base_pose=pose,
                                            initial_joint_positions=body.ir.keyframes['home']))
            w.scene.add_object(ObjectSpec('station', _station(spec, radius), fixed=True))
            for i, volume in enumerate(spec.keep_out):
                obj, pose = _fixture(volume)
                w.scene.add_object(ObjectSpec(f'fixture{i}', obj, pose=pose, fixed=True))
            initialize(w)
            self.m, (state,) = w.native
            self.open = state.qpos.copy()
        m = self.m
        self.d = mj.MjData(m)
        self.closed = self.open.copy()
        self.joints = []
        self.flange = []
        self.arms, self.tools, self.distal, self.base = [], [], [], []
        # The native compiler namespaces each entity's joints/bodies together.
        groups = {}
        for g in np.flatnonzero(m.geom_contype | m.geom_conaffinity).tolist():
            name = m.body(m.geom_bodyid[g]).name
            groups.setdefault(name.split(':')[0], []).append(g)
        if len(groups) != self.count + 1 + len(spec.keep_out):
            raise ValueError('Each arm and keep-out part must provide collision geometry')
        entities = list(groups)
        self.table, self.free, *self.columns = groups[entities[self.count]]
        self.fixtures = [groups[key] for key in entities[self.count+1:]]
        self.solids = sum(self.fixtures, [])
        self.frame = arm.interface.frames['flange']
        for prefix in entities[:self.count]:
            self.flange.append(m.body(prefix + ':' + self.frame.link).id)
            indices = [m.joint(prefix + ':' + j).id for j in arm.ir.keyframes['home']]
            self.joints.append(m.jnt_qposadr[indices])
            if len(self.joints) == 1:
                self.low, self.high = m.jnt_range[indices].T
            first = m.jnt_bodyid[indices[0]]
            gs = groups[prefix]
            tools = [g for g in gs if m.body(m.geom_bodyid[g]).name.split(':')[-1].startswith(('g_', 'a_'))]
            links = [g for g in gs if g not in tools]
            self.tools.append(tools)
            self.arms.append(links)
            self.base.append([g for g in links if m.geom_bodyid[g] < first])
            self.distal.append([g for g in links if m.geom_bodyid[g] > first])
        for j in range(m.njnt):
            name = m.joint(j).name.split(':')[-1]
            if name.startswith('g_'):
                self.closed[m.jnt_qposadr[j]] = _closed(hand, name[2:], *m.jnt_range[j])
        self.home = np.array(list(arm.ir.keyframes['home'].values()))
        self.reset()

    def reset(self, closed=False):
        self.d.qpos[:] = self.closed if closed else self.open
        for idx in self.joints:
            self.d.qpos[idx] = self.home
        mj.mj_forward(self.m, self.d)

    def put(self, i, q):
        self.d.qpos[self.joints[i]] = q
        mj.mj_kinematics(self.m, self.d)
        mj.mj_comPos(self.m, self.d)

    def gap(self, a, b, cap=3.):
        return mj.mj_geomDistance(self.m, self.d, a, b, cap, None)

    def closest(self, group, targets, cap=3.):
        return min((self.gap(a, b, cap) for a in group for b in targets), default=cap)
