"""Sweep one to three pieces of paper into a freely moving dustpan."""
from math import cos, isfinite, pi, radians, sin

import numpy as np
from unienv_sim import Asset, ObjectSpec, Pose
from unienv_sim.scene import Fixed, Uniform
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import rotate

from ..state import Leaf
from . import Task, TaskSignals
from ._fixtures import bounds
from .predicates import at_rest, dist, upright

BRUSH_XY = (.46, .10)
BRUSH_YAW = pi / 2 + radians(37.5)
PAPER_XY = (.60, 0.)
PAPER_OFFSETS = ((0., 0.), (.03, .035), (-.03, .04))
PAN_DEPTH = .20
PAN_HALF_WIDTH = .12
PAN_HEIGHT = .075


def _turn(xp, points, angle):
    x, y = points[..., 0], points[..., 1]
    c, s = xp.cos(angle), xp.sin(angle)
    return xp.stack((c * x - s * y, s * x + c * y), axis=-1)


class SweepTrashTask(Task):
    """Keep every paper centre inside the pan, with the paper at rest.

    The caller supplies the brush, pan and one to three paper variants. Use
    gated NC collection refs for Tianji-derived props; none are bundled.
    Pan-local +X is into the mouth, +Z rises from its floor. The legacy
    open-box interior test follows the current pan pose, not its spawn pose.
    The port also requires the pan to be upright (+Z within 15°) and each
    piece's world speed below 0.02 m/s and angular speed below 0.10 rad/s.
    """

    def __init__(self, world, table, *, brush, dustpan, paper, randomize_layout=True,
                 dustpan_tilt_from_y=radians(37.5), reward_type='sparse', name='task', **episode):
        super().__init__(world, name, **episode)
        if isinstance(paper, (str, Asset)) or not 1 <= len(paper) <= len(PAPER_OFFSETS):
            raise ValueError('Supply a sequence of one to three paper asset refs')
        if not isfinite(dustpan_tilt_from_y):
            raise ValueError('dustpan_tilt_from_y must be finite')
        if reward_type not in ('sparse', 'dense'):
            raise ValueError("reward_type must be 'sparse' or 'dense'")
        self._dense = reward_type == 'dense'
        self.brush, self.dustpan = f'{name}_brush', f'{name}_dustpan'
        self.paper = tuple(f'{name}_paper_{i}' for i in range(len(paper)))
        self._pan_yaw = -(pi / 2 + dustpan_tilt_from_y)
        self._pan_delta = (.12 * cos(self._pan_yaw), .12 * sin(self._pan_yaw))
        self._z, centres, props = {}, [], []
        z = table.top.pose.position[2] + .002
        xy = (BRUSH_XY, tuple(np.add(PAPER_XY, self._pan_delta)),
              *(tuple(np.add(PAPER_XY, offset)) for offset in PAPER_OFFSETS[:len(self.paper)]))
        yaw = (BRUSH_YAW, self._pan_yaw, *((0.,) * len(self.paper)))
        for entity, ref, pos, angle in zip((self.brush, self.dustpan, *self.paper), (brush, dustpan, *paper), xy, yaw):
            if isinstance(ref, Asset):
                asset = ref
            elif isinstance(ref, str) and ref.startswith(('hf://', 'local://')):
                asset = Asset.load(ref)
            else:
                raise ValueError('Sweep props need a package ref or a caller-supplied Asset')
            lo, hi = bounds(asset)
            self._z[entity] = z - lo[2]
            if entity in self.paper:
                centres.append(tuple((lo + hi) / 2.))
            quat = (cos(angle / 2), 0., 0., sin(angle / 2))
            props.append(ObjectSpec(entity, asset, Pose((*pos, self._z[entity]), quat)))
        # Do not place overlapping props in the built scene. The first task
        # hook writes the jittered layout before rollout when requested.
        for prop in props:
            world.scene.add_object(prop)
        self._paper_centres = tuple(centres)

        # Independent variations, followed by one coupled per-row transform
        # and state write. Record the exact draws through the T1 task params.
        limits = {'brush_xy': (.02, .03), 'brush_yaw': radians(7.5),
                  'pan_xy': (.03, .03), 'pan_yaw': radians(7.5), 'paper_xy': (.03, .03),
                  'paper_yaw': (pi,) * len(self.paper), 'shift': (.04, .05), 'turn': radians(10.)}
        self.params = {key: Uniform(-np.asarray(half), half) if randomize_layout else Fixed(np.zeros_like(half))
                       for key, half in limits.items()}

    def _apply_parameters(self, packed, mask):
        xp = self.backend
        turn = packed['turn']
        if not len(turn):
            return

        def vec(value):
            return xp.asarray(value, device=self.device, dtype=turn.dtype)

        def field(entity, xy, yaw):
            xy = _turn(xp, xy, turn) + packed['shift'] + vec(PAPER_XY)
            zero = xp.zeros_like(yaw)
            return {f.ROOT_POSE: xp.concat((xy, (zero + self._z[entity])[:, None],
                                           xp.stack((xp.cos(yaw / 2.), zero, zero, xp.sin(yaw / 2.)), axis=-1)), axis=-1)}

        pan_xy = packed['pan_xy']
        updates = {
            self.brush: field(self.brush, packed['brush_xy'] + vec(np.subtract(BRUSH_XY, PAPER_XY)),
                              packed['brush_yaw'] + BRUSH_YAW + turn),
            self.dustpan: field(self.dustpan, pan_xy + vec(self._pan_delta), packed['pan_yaw'] + self._pan_yaw + turn),
        }
        for i, entity in enumerate(self.paper):
            updates[entity] = field(entity, pan_xy + packed['paper_xy'] + vec(PAPER_OFFSETS[i]), packed['paper_yaw'][:, i])
        self.world.write_state(updates, mask=mask)

    def leaves(self):
        return {'pan': Leaf(self.dustpan, f.ROOT_POSE),
                **{key: Leaf(key, f.ROOT_POSE) for key in self.paper},
                **{f'{key}/twist': Leaf(key, f.ROOT_TWIST) for key in self.paper}}

    def evaluate(self, state):
        xp, pan = self.backend, state['pan']
        quat = pan[:, 3:]
        inverse = xp.concat((quat[:, :1], -quat[:, 1:]), axis=-1)
        poses = xp.stack(tuple(state[key] for key in self.paper), axis=1)
        centres = xp.asarray(self._paper_centres, device=self.device, dtype=pan.dtype)
        centres = poses[..., :3] + rotate(poses[..., 3:], centres, xp)
        local = rotate(inverse[:, None], centres - pan[:, None, :3], xp)
        x, y, z = local[..., 0], local[..., 1], local[..., 2]
        inside = (x > .015) & (x < PAN_DEPTH) & (xp.abs(y) < PAN_HALF_WIDTH) & (z > 0.) & (z < PAN_HEIGHT)
        twist = xp.stack(tuple(state[f'{key}/twist'] for key in self.paper), axis=1)
        settled = at_rest(xp, twist, .02, .10)
        success = upright(xp, quat, radians(15)) & xp.all(inside & settled, axis=-1)
        if self._dense:
            centre = pan[:, :3] + rotate(quat, xp.asarray((PAN_DEPTH / 2., 0., 0.), device=self.device, dtype=pan.dtype), xp)
            reward = xp.mean(xp.exp(-8. * dist(xp, poses[..., :3], centre[:, None])), axis=-1)
            reward = xp.where(success, 1., reward)
        else:
            reward = xp.astype(success, xp.default_floating_dtype)
        return TaskSignals(reward, xp.zeros_like(success), success, {'paper_in_pan': inside, 'paper_at_rest': settled})
