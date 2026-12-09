"""Touch a sampled board hole with the YCB drill bit."""
from math import atan2, cos, pi, sin, sqrt

import numpy as np
from unienv_interface.backends import NumpyComputeBackend
from unienv_sim import Asset, ObjectSpec, Pose
from unienv_sim.assets import Box, PBRMaterial, TriangleMesh
from unienv_sim.scene import Choice
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import rotate

from ..state import Leaf
from . import TaskSignals
from ._fixtures import ToolTask, bounds, fixture
from .predicates import dist

BOARD_SIZE = (.30, .015, .24)
HOLE_DIAMETER = .010
HOLES = tuple((x, BOARD_SIZE[1] / 2., z) for z in (-.07, 0., .07) for x in (-.09, 0., .09))
BOARD_XY = (.55, .09)
_BOARD_QUAT = (0., 0., 0., 1.)
_DRILL_QUAT = (.5, .5, -.5, -.5)
# Minimum-X vertex of the YCB scan, translated by the collection wrapper's
# documented base-datum offset. A different drill can supply its own tip.
DRILL_BIT_TIP_LOCAL = tuple(np.add((-.10603772, .05767768, -.00162063),
                                   (.013533990830, .013446442783, .027663856745)))


def _board_visual():
    # Tessellate each board cell as an annulus between a circular rim and
    # its rectangle. Adjacent coplanar cells meet; only the outside and the
    # through-hole walls get depth faces. No OBJ or boolean engine is needed.
    xcuts, zcuts = (-.15, -.045, .045, .15), (-.12, -.035, .035, .12)
    vertices, faces = [], []

    def quad(*points):
        n = len(vertices)
        vertices.extend(points)
        faces.extend(((n, n + 1, n + 2), (n, n + 2, n + 3)))

    for i, (x, depth, z) in enumerate(HOLES):
        col, row = i % 3, i // 3
        x0, x1 = xcuts[col] - x, xcuts[col + 1] - x
        z0, z1 = zcuts[row] - z, zcuts[row + 1] - z
        angles = sorted([2. * pi * j / 24 for j in range(24)] +
                        [atan2(dz, dx) % (2. * pi) for dx in (x0, x1) for dz in (z0, z1)])
        rings = []
        for angle in angles:
            c, s = cos(angle), sin(angle)
            r = min((x1 / c if c > 0. else x0 / c) if c else float('inf'),
                    (z1 / s if s > 0. else z0 / s) if s else float('inf'))
            rings.append(((x + c * r, z + s * r), (x + c * HOLE_DIAMETER / 2, z + s * HOLE_DIAMETER / 2)))

        def vertex(point, y):
            return (point[0], y, point[1])

        for (a, h), (b, k) in zip(rings, (*rings[1:], rings[0])):
            ap, bp, hp, kp = (vertex(p, depth) for p in (a, b, h, k))
            am, bm, hm, km = (vertex(p, -depth) for p in (a, b, h, k))
            quad(bp, ap, hp, kp)  # front (+Y), rear (-Y), hole (towards the bore)
            quad(am, bm, km, hm)
            quad(kp, hp, hm, km)
            if any(abs(a[axis] - edge) < 1e-10 and abs(b[axis] - edge) < 1e-10
                   for axis, edges in enumerate((xcuts, zcuts)) for edge in (edges[0], edges[-1])):
                quad(ap, bp, bm, am)
    return TriangleMesh(tuple(vertices), tuple(faces))


class DrillBoardTask(ToolTask):
    """Touch (do not insert) the bit tip within 18 mm of the sampled hole.

    The generated fixture has nine 10 mm visual through-holes and a solid
    safety collider, as the legacy touch task. XY is in the world/robot-base
    frame and ``table`` supplies the support height. ``drill`` can refer to a
    local staged YCB package. An optional pegboard asset sits behind the board.
    """

    success_threshold = .018

    def __init__(self, world, table, drill='local://objects/ycb/power_drill@0.1.0', *,
                 bit_tip=DRILL_BIT_TIP_LOCAL, pegboard=None, robot=None, side=None,
                 reward_type='sparse', name='task', **episode):
        super().__init__(world, name, reward_type=reward_type, robot=robot, side=side, **episode)
        if np.shape(bit_tip) != (3,) or not np.isfinite(bit_tip).all():
            raise ValueError('bit_tip needs three finite drill-local coordinates')
        self.bit_tip = tuple(bit_tip)
        self.drill, self.board = f'{name}_drill', f'{name}_board'
        z = table.top.pose.position[2]
        self.board_pose = Pose((*BOARD_XY, z + BOARD_SIZE[2] / 2), _BOARD_QUAT)
        holes = rotate(np.asarray(_BOARD_QUAT), np.asarray(HOLES), NumpyComputeBackend)
        self.hole_positions = tuple(map(tuple, holes + self.board_pose.position))
        self.params = {'active_hole_index': Choice(tuple(range(len(HOLES))))}
        drill = drill if isinstance(drill, Asset) else Asset.load(drill)
        low, _ = bounds(drill, _DRILL_QUAT)
        world.scene.add_object(ObjectSpec(self.drill, drill, Pose((BOARD_XY[0], -.35, z - low[2]), _DRILL_QUAT)))
        fixture(world, self.board, self.board_pose, (('panel', Box(BOARD_SIZE), Pose()),),
                PBRMaterial(base_color=(.22, .36, .46, 1.)), visual=_board_visual())
        if pegboard is not None:
            pegboard = pegboard if isinstance(pegboard, Asset) else Asset.load(pegboard)
            quat, scale = (sqrt(.5), sqrt(.5), 0., 0.), 1.3
            low, _ = bounds(pegboard, quat)
            back = BOARD_XY[1] + BOARD_SIZE[1] / 2 + .002
            world.scene.add_object(ObjectSpec(f'{name}_pegboard', pegboard, fixed=True, scale=scale,
                                             pose=Pose((BOARD_XY[0], back - low[1] * scale, z - low[2] * scale), quat)))

    def leaves(self):
        return {**super().leaves(), 'drill': Leaf(self.drill, f.ROOT_POSE)}

    def evaluate(self, state):
        xp, pose = self.backend, state['drill']
        holes = xp.asarray(self.hole_positions, dtype=pose.dtype, device=self.device)
        index = self.parameters['active_hole_index']
        goal = holes[index]
        tip = pose[:, :3] + rotate(pose[:, 3:], xp.asarray(self.bit_tip, dtype=pose.dtype, device=self.device), xp)
        error = dist(xp, tip, goal)
        success = error <= self.success_threshold
        if self._dense:
            reward = .35 * xp.exp(-10. * self._reach(state, pose[:, :3])) + .65 * xp.exp(-25. * error)
            reward = xp.where(success, 1., reward)
        else:
            reward = xp.astype(success, xp.default_floating_dtype)
        return TaskSignals(reward, xp.zeros_like(success), success,
                           {'active_hole_index': index, 'hole_position': goal, 'bit_tip_position': tip})
