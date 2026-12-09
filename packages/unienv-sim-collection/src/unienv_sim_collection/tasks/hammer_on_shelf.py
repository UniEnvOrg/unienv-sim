"""Place the YCB hammer on the fixed tabletop shelf."""
from math import cos, radians, sin

from unienv_sim import Asset, ObjectSpec, Pose
from unienv_sim.assets import Box, PBRMaterial
from unienv_sim.scene import Fixed
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import rotate

from ..state import Leaf
from . import TaskSignals
from ._fixtures import ToolTask, bounds, corners, fixture
from .predicates import at_rest, dist, upright

SHELF_DECK_SIZE = (.30, .20, .02)
SHELF_CENTER_XY = (.50, -.35)
HAMMER_SPAWN_XY = (.45, .20)
_SPAWN_QUAT = (cos(radians(22.5)), 0., 0., sin(radians(22.5)))


class HammerOnShelfTask(ToolTask):
    """Leave the hammer resting on the raised deck, at the legacy fixed layout.

    The task's XY coordinates are in the world/robot-base frame; ``table``
    supplies the support height. ``hammer`` can point at a local staged YCB
    package. Success uses the legacy AABB centre and bottom tolerances, but
    computes bounds from collision hulls rather than the legacy textured
    scan. The port also requires upright (+Z within 15°) and rest
    (<0.02 m/s and <0.10 rad/s).
    """

    def __init__(self, world, table, hammer='local://objects/ycb/hammer@0.1.0', *, robot=None, side=None,
                 reward_type='sparse', name='task', **episode):
        super().__init__(world, name, reward_type=reward_type, robot=robot, side=side, **episode)
        hammer = hammer if isinstance(hammer, Asset) else Asset.load(hammer)
        self.hammer, self.shelf = f'{name}_hammer', f'{name}_shelf'
        self._table_z = table.top.pose.position[2]
        self.deck_top = self._table_z + .16
        lo, hi = bounds(hammer)
        self._box = corners(lo, hi)
        self.params = {'goal': Fixed((*SHELF_CENTER_XY, self.deck_top - lo[2]))}
        fixture(world, self.shelf, Pose((*SHELF_CENTER_XY, self._table_z)), (
            ('deck', Box(SHELF_DECK_SIZE), Pose((0., 0., .15))),
            ('left', Box((.02, .20, .15)), Pose((-.14, 0., .075))),
            ('right', Box((.02, .20, .15)), Pose((.14, 0., .075))),
        ), PBRMaterial(base_color=(.58, .60, .57, 1.)))
        world.scene.add_object(ObjectSpec(self.hammer, hammer, Pose((*HAMMER_SPAWN_XY, self._table_z - lo[2]), _SPAWN_QUAT)))

    def leaves(self):
        return {**super().leaves(), 'hammer': Leaf(self.hammer, f.ROOT_POSE), 'twist': Leaf(self.hammer, f.ROOT_TWIST)}

    def evaluate(self, state):
        xp, pose = self.backend, state['hammer']
        pos, quat = pose[:, :3], pose[:, 3:]
        box = xp.asarray(self._box, dtype=pose.dtype, device=self.device)
        points = pos[:, None] + rotate(quat[:, None], box, xp)
        lo, hi = xp.min(points, axis=1), xp.max(points, axis=1)
        goal = self.parameters['goal']
        half = xp.asarray(SHELF_DECK_SIZE[:2], dtype=pose.dtype, device=self.device) / 2.
        within_deck = xp.all(xp.abs((lo[:, :2] + hi[:, :2]) / 2. - goal[:, :2]) <= half, axis=-1)
        on_deck = (lo[:, 2] >= self.deck_top - .012) & (lo[:, 2] <= self.deck_top + .035)
        success = within_deck & on_deck & upright(xp, quat, radians(15)) & at_rest(xp, state['twist'], .02, .10)
        if self._dense:
            lift = xp.clip((lo[:, 2] - self._table_z) / .10, 0., 1.)
            reward = .2 * xp.exp(-10. * self._reach(state, pos)) + .3 * lift + .5 * xp.exp(-12. * dist(xp, pos, goal))
            reward = xp.where(success, 1., reward)
        else:
            reward = xp.astype(success, xp.default_floating_dtype)
        return TaskSignals(reward, xp.zeros_like(success), success)
