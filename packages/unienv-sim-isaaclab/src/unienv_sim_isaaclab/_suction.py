"""Register welds inside Lab's world scopes and update Newton constraint properties."""

import numpy as np
import warp as wp
from newton import ModelFlags
from newton.solvers import mujoco
from unienv_sim.components._suction import FamilySuction, WarpSolution

from ._identity import mjwarp_solver


def replicate_with_welds(world, replicate):
    from isaaclab_newton.cloner import newton_builder_world_hook

    cfg = world.native.cfg.physics.solver_cfg
    if world.scene.deformables or cfg.use_mujoco_cpu or not cfg.use_mujoco_contacts or cfg.disable_contacts:
        world._suctions[0]._refuse('requires rigid Newton with MJWarp and MuJoCo contacts')
    for cup in world._suctions:
        cup._prepare()
        cup._welds = []
        cup._native_bodies = []

    def declare(builder, row, position, rotation):
        # Only the just-appended world's bodies can be endpoints. Avoid a
        # scan of previous clones when declaring a large candidate bank.
        indices = {}
        for i in reversed(range(builder.body_count)):
            if builder.body_world[i] != row:
                break
            indices[builder.body_label[i]] = i
        for cup in world._suctions:
            paths = [world._sensor_paths[key][world._entries[key].ir.root] for key in cup.keys]
            paths.append(world._sensor_paths[cup.entity][cup.body])
            try:
                bodies = [indices[world.numbered_path(path, row)] for path in paths]
            except KeyError as exc:
                cup._refuse(f'needs a distinct Newton body for {exc.args[0]}; got {list(indices)[:6]}')
            cup._native_bodies.append(bodies)
            cup._welds.append([mujoco.add_equality_weld(builder, bodies[-1], body, enabled=False,
                               relpose=wp.transform_identity(), label=f'suction:{cup.name}:{j}')
                               for j, body in enumerate(bodies[:-1])])

    with newton_builder_world_hook(declare):
        replicate(world._clone_plan)


@wp.kernel
def _gather(bodies: wp.array2d(dtype=int), current: wp.array(dtype=wp.transform), poses: wp.array3d(dtype=float)):
    i, j = wp.tid()
    pose = current[bodies[i, j]]
    q = wp.transform_get_rotation(pose)
    for k in range(3):
        poses[i, j, k] = wp.transform_get_translation(pose)[k]
        poses[i, j, 4+k] = q[k]
    poses[i, j, 3] = q[3]


@wp.kernel
def _update(eq: wp.array2d(dtype=int), active: wp.array(dtype=int), target: wp.array2d(dtype=float),
            enabled: wp.array(dtype=bool), anchor: wp.array(dtype=wp.vec3), relpose: wp.array(dtype=wp.transform)):
    i, j = wp.tid()
    k = eq[i, j]
    enabled[k] = active[i] == j
    if active[i] == j:
        anchor[k] = wp.vec3(target[i, 0], target[i, 1], target[i, 2])
        relpose[k] = wp.transform(wp.vec3(target[i, 3], target[i, 4], target[i, 5]),
                                  wp.quat(target[i, 7], target[i, 8], target[i, 9], target[i, 6]))


class Suction(FamilySuction):
    def bind(self):
        self._manager = self.world.native.backend_manager
        solver = self._solver = mjwarp_solver(self.world)
        host = solver.mj_model
        mapping = solver.mjc_eq_to_newton_eq.numpy()
        indices = {k: i for i, k in enumerate(mapping[0]) if k >= 0}
        eq = [indices[k] for k in self._welds[0]]
        bodies = [*host.eq_obj2id[eq], host.eq_obj1id[eq[0]]]
        dof = host.jnt_dofadr[host.body_jntadr[bodies[:-1]]]
        # Validate both ends of every weld in every clone, not just world zero.
        if (not np.array_equal(mapping[:, eq], self._welds)
                or not np.array_equal(solver.mjc_body_to_newton.numpy()[:, bodies], self._native_bodies)
                or not np.all(host.eq_obj1id[eq] == bodies[-1])):
            self._refuse('cannot map replicated welds or free payloads to the MJWarp model')
        self._solution = WarpSolution(self, bodies, eq, dof)
        self._eq = wp.array(self._welds, dtype=int, device=self._device)
        self._bodies = wp.array(self._native_bodies, dtype=int, device=self._device)

    def _publish(self):
        attrs = self._solver.model.mujoco
        wp.launch(_update, self._eq.shape, inputs=[self._eq, self._active, self._target,
                  attrs.equality_constraint_enabled, attrs.equality_constraint_anchor,
                  attrs.equality_constraint_relpose], device=self._device)
        # Coalesce cups on the same tool into one refresh before the next solve.
        self._manager.add_model_change(ModelFlags.CONSTRAINT_PROPERTIES)

    def _before(self):
        # A teleport may have changed joint_q but not body_q. Forward only
        # dirty kinematics; forwarding a clean world would flush pending
        # constraint changes once per cup rather than once before the step.
        if self._manager.backend.kinematics_dirty:
            self._manager.forward()
        wp.launch(_gather, self._bodies.shape, inputs=[self._bodies, self._manager.backend.state_0.body_q,
                  self._poses], device=self._device)
        for j, name in enumerate(self._slots):
            wp.to_torch(self._choices)[:, j] = self.world._choices[name]
        self._seal()

    def _after(self):
        self._solution.frames(self._solver.mjw_data)
        self._solution.measure(self._solver.mjw_model, self._solver.mjw_data)
