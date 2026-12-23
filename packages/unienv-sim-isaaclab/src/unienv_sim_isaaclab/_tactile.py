"""Last-solve tactile pads on Newton's rigid MJWarp contact path."""
import mujoco_warp as mjw
import torch
import warp as wp
from unienv_sim.assets._kinematics import compose
from unienv_sim.nodes.sensors import tactile_key
from unienv_sim.state.kinematics import link_pose_map
from unienv_sim.world._mjwarp_tactile import PressureBatch

from ._identity import geom_identity, mjwarp_solver
from .sensors import _unavailable


class NewtonTactile(PressureBatch):
    """Decode all world-space forces once on demand, regardless of pad count."""

    def __init__(self, world, entity):
        self.world = world
        self.solver = mjwarp_solver(world, required=False)
        if (self.solver is None or world.scene.deformables or self.solver.enable_sleeping
                or not self.solver.mjw_model.opt.run_collision_detection):
            raise _unavailable(world, entity, 'Tactile requires the verified rigid CUDA MJWarp solver '
                               'without sleeping and newton_contact_pipeline="mujoco"')
        self.identity = geom_identity(world)
        n = self.solver.mjw_data.naconmax
        self.ids = wp.from_torch(torch.arange(n, dtype=torch.int32, device=world.device))
        force = wp.zeros(n, dtype=wp.spatial_vector, device=str(world.device))
        super().__init__(self.solver.mjw_data, force, origins=world._origins, decode=self._decode)

    def _decode(self):
        mjw.contact_force(self.solver.mjw_model, self.data, self.ids, True, self.force)

    def bind(self, entity, link, pose, size, shape, depth):
        world = self.world
        key = tactile_key(entity, link, pose, size, shape, depth)
        # Identical pads share a table entry and checkpoint leaf.
        if key not in world._checkpoint_sensors:
            project = self._project(entity, link, pose, size, shape, depth)
            world._checkpoint_sensors[key] = project, world._zeros(world.batch_size, *shape)
        project, saved = world._checkpoint_sensors[key]
        restored = world._checkpoint_contact_rows[:, None, None]
        valid = world._valid_contacts[:, None, None]

        def read():
            sample = torch.where(restored, saved, project())
            return torch.where(valid, sample, torch.nan)

        return read

    def _project(self, entity, link, pose, size, shape, depth):
        world = self.world
        binding = world._rigids[entity]
        mount = (entity, link)
        # Solver body IDs alone would include other links in a collapsed weld.
        owners = [int(g[:2] == mount) for g in self.identity.geom_identity]
        if any(g[0] in (entity, '?') for g in self.identity.unresolved):
            raise _unavailable(world, entity, f'Tactile cannot resolve collision identities for {mount}')
        bodies = {int(self.solver.mj_model.geom_bodyid[i]) for i, owned in enumerate(owners) if owned}
        # Analytic planes on fixed articulations belong to MuJoCo body
        # zero (the world). Prefer a real link frame if it has other geoms.
        if len(bodies - {0}) > 1:
            raise _unavailable(world, entity, f'Tactile mount {mount} spans multiple solver bodies')
        body = max(bodies, default=0)
        owner = wp.array(owners, dtype=int, device=str(world.device))
        if (binding.welded_static or not body) and link != binding.ir.root:
            pose = compose(link_pose_map(binding.ir)[link], pose)
        # SolverMuJoCo leaves xpos/xquat and contacts at the same solve,
        # unlike the integrated Newton state. Both include clone offsets.
        return self.add(owner, 1, pose, size, shape, depth, body=body, frame=None if body else binding.pose)
