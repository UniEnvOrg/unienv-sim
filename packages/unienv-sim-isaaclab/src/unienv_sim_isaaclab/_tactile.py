"""Last-solve tactile pads on Newton's rigid MJWarp contact path."""
import mujoco_warp as mjw
import torch
import warp as wp
from unienv_sim.assets._kinematics import compose
from unienv_sim.nodes.sensors import tactile_key
from unienv_sim.state.kinematics import link_pose_map
from unienv_sim.world._mjwarp_tactile import bind_pressure

from ._identity import geom_identity, mjwarp_solver
from .sensors import _unavailable


class NewtonTactile:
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
        self.force = wp.zeros(n, dtype=wp.spatial_vector, device=str(world.device))
        self.pending = False

    def bind(self, entity, link, pose, size, shape, depth):
        world = self.world
        key = tactile_key(entity, link, pose, size, shape, depth)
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
        d = self.solver.mjw_data
        project = bind_pressure(d, self.force, owner, 1, 0, pose, size, shape, depth)
        saved = world._zeros(world.batch_size, *shape)
        if body:
            xyz, quat = wp.to_torch(d.xpos)[:, body], wp.to_torch(d.xquat)[:, body]

        def solved(rows):
            out = torch.zeros_like(saved)
            if bodies and d.naconmax:
                # SolverMuJoCo leaves xpos/xquat and contacts at the same solve,
                # unlike the already integrated Newton state. Both include clone offsets.
                if body:
                    frame = torch.cat((xyz, quat), dim=-1)
                else:
                    frame = torch.cat((binding.pose[:, :3] + world._origins, binding.pose[:, 3:]), dim=-1)
                with wp.ScopedStream(wp.stream_from_torch(torch.cuda.current_stream(world.device))):
                    if self.pending:
                        mjw.contact_force(self.solver.mjw_model, d, self.ids, True, self.force)
                        self.pending = False
                    project(wp.from_torch(frame[:, None]), out)
            return out[rows]

        # Identical pads share a checkpoint leaf.
        solved, saved = world._checkpoint_sensors.setdefault(key, (solved, saved))

        def read():
            sample = torch.where(world._checkpoint_contact_rows[:, None, None], saved, solved(slice(None)))
            return torch.where(world._valid_contacts[:, None, None], sample, torch.nan)

        return read
