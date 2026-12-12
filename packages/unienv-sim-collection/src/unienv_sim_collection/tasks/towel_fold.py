"""Friction-only half fold with a floating, parallel-jaw gripper."""
from math import cos, pi, sin

import numpy as np

from unienv_sim import (Asset, ClothGrid, DeformableMaterial, DeformableSpec, ObjectSpec,
                        PhysicsSpec, Pose, SceneSpec)
from unienv_sim.assets import AssetIR, Box, CollisionGeom, ContactParams, Inertial, Link, PBRMaterial, VisualGeom
from unienv_sim.state import fields as f

from ..state import Leaf
from . import Task, TaskSignals

LENGTH, WIDTH = .20, .10
RADIUS = .004
TOP = .1
JAW = (.034, .115, .008)
ENDS = (.10, .44, .78, .87, 1.04, 1.32)


def _ramp(t, a, b):
    u = min(1, max(0, (t-a)/(b-a)))
    return u*u*(3-2*u)


def jaw_poses(t):
    """Close on the overhang, turn the edge over, release and withdraw above the stack."""
    pinch, _, place, release, retreat, _ = ENDS
    close = _ramp(t, .01, pinch)
    progress = _ramp(t, pinch, place)
    angle = pi * progress
    opening = _ramp(t, place, release)
    out = _ramp(t, release, retreat)
    # A 0.2 mm squeeze across the collision envelope. Keep the lower jaw just
    # clear at spawn: an initial overlap can eject the hem on the first step.
    gap = 2*RADIUS - .0002 + .016*(1-close) + .008*opening
    x = -.5*LENGTH*cos(angle) - .005*progress + .064*out
    z = TOP + RADIUS + .00775*(1-close) + .082*sin(angle) + .021*progress
    offset = (gap + JAW[2])/2
    return {name: np.array([x + s*offset*sin(angle), 0., z + s*offset*cos(angle),
                            cos(angle/2), 0., sin(angle/2), 0.])
            for name, s in (("upper", 1), ("lower", -1))}


def drive(world, t):
    """Prescribe both free jaws for one world step; never write any towel state."""
    dt = world.world_timestep
    current, target = jaw_poses(t), jaw_poses(t + dt)
    fields = {}
    for name, p in current.items():
        q = target[name]
        omega = 2*(p[3]*q[5] - p[5]*q[3])/dt
        twist = np.r_[(q[:3]-p[:3])/dt, 0., omega, 0.]
        fields[name] = {key: np.tile(value, (world.batch_size, 1))
                        for key, value in ((f.ROOT_POSE, p), (f.ROOT_TWIST, twist))}
    world.write_state(fields)


def _block(name, size, pose, friction, fixed=False):
    shape = Box(size)
    contact = ContactParams(friction=friction, backends={'mujoco': {'solref': [.004, 1.]}})
    color = (.38, .30, .22, 1.) if fixed else (.2, .3, .44, 1.)
    visual = VisualGeom('box', shape, material=PBRMaterial(base_color=color))
    x, y, z = np.square(size)
    inertia = Inertial(1., inertia=((y+z)/12, (x+z)/12, (x+y)/12, 0., 0., 0.))
    link = Link('body', inertia, visuals=(visual,), collisions=(CollisionGeom('box', shape, contact=contact),))
    return ObjectSpec(name, Asset(AssetIR(name, 'body', (link,))), pose=pose, fixed=fixed)


def towel_scene():
    """A 20 × 10 cm towel with 2 cm hanging over the table, and two open jaws."""
    table = _block('table', (.26, .26, .04), Pose((.05, 0., TOP-.02)), .8, True)
    jaws = [_block(name, JAW, Pose(tuple(p[:3]), tuple(p[3:])), 2.) for name, p in jaw_poses(0.).items()]
    material = DeformableMaterial(density=200., thickness=.002, contact_thickness=2*RADIUS, damping=.002,
                                  stretch_stiffness=100., bend_stiffness=2e-5,
                                  overrides={'mujoco': {'contact_time_constant': .004}})
    towel = DeformableSpec('towel', 'cloth', ClothGrid((LENGTH, WIDTH), (17, 9)), material,
                           pose=Pose((0., 0., TOP+RADIUS+.0001)), self_collision=True, friction=1.)
    return SceneSpec(.002, objects=[table, *jaws], deformables=[towel], physics=PhysicsSpec(backends={
        'mujoco': {'option': {'cone': 'elliptic', 'impratio': 5.}},
    }))


def folded_reference(vertices):
    """Ideal half fold, reflecting the negative-X panel over the other panel."""
    points = vertices.copy()
    points[:, 0] = np.abs(vertices[:, 0])
    points[:, 2] = TOP + RADIUS * (2 - np.sign(vertices[:, 0]))
    return points


class TowelFoldTask(Task):
    """Score the settled half fold in ``towel_scene``, independent of how it was made."""

    def leaves(self):
        return {'points': Leaf('towel', f.VERTEX_POS), 'velocity': Leaf('towel', f.VERTEX_VEL)}

    def after_reload(self, *, priority=-1, mask=None):
        vertices = self.world.rest_geometry('towel').vertices
        self.panel_size = int(np.count_nonzero(vertices[:, 0] < 0.))
        reference = folded_reference(vertices)
        self.target = self.backend.asarray(reference, dtype=self.backend.default_floating_dtype, device=self.device)
        super().after_reload(priority=priority, mask=mask)

    def evaluate(self, state):
        xp = self.backend

        def rms(x):
            return xp.sqrt(xp.mean(xp.sum(x*x, axis=-1), axis=1))

        error = rms(state['points'] - self.target)
        speed = rms(state['velocity'])
        # ClothGrid is X-major. A flat stack in the wrong order can still
        # score well on distance alone. Exclude the central hinge row.
        n = self.panel_size
        z = state['points'][..., 2]
        ordered = xp.mean(z[:, :n], axis=1) > xp.mean(z[:, -n:], axis=1)
        success = ordered & (error < .015) & (speed < .05)
        return TaskSignals(xp.exp(-error/.025), xp.zeros_like(success), success,
                           {'fold_rmse_m': error, 'rms_speed_m_s': speed})
