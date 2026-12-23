"""Repin all inactive Newton slot roots in the captured substep."""

import numpy as np
import torch
import warp as wp

from ._identity import mjwarp_solver


@wp.kernel
def _repin(parked: wp.array2d[wp.bool], pose: wp.array3d[float], origins: wp.array2d[float],
           roots: wp.array2d[wp.vec4i], q: wp.array[float], qd: wp.array[float],
           body_q: wp.array[wp.transform], body_qd: wp.array[wp.spatial_vector],
           warmstart: wp.array2d[float], linked: wp.array2d[int], fk: wp.array[wp.bool]):
    slot, row = wp.tid()
    if linked and linked[slot, row] >= 0:
        fk[linked[slot, row]] = parked[slot, row]
    if parked[slot, row]:
        root = roots[slot, row]
        start, velocity, body, column = root[0], root[1], root[2], root[3]
        xyz = wp.vec3()
        for j in range(3):
            xyz[j] = pose[slot, row, j] + origins[row, j]
            q[start + j] = xyz[j]
        rot = wp.quat(pose[slot, row, 4], pose[slot, row, 5], pose[slot, row, 6], pose[slot, row, 3])
        for j in range(4):
            q[start + 3 + j] = rot[j]
        for j in range(6):
            qd[velocity + j] = 0.0
            if column >= 0:
                warmstart[row, column + j] = 0.0
        body_q[body] = wp.transform(xyz, rot)
        body_qd[body] = wp.spatial_vector()


def bind_parking(world):
    """Share backing storage with state writes, mask changes and checkpoint restores."""
    import newton

    bindings = [b for b in world._rigids.values() if not b.fixed and b.parked is not None]
    if not bindings:
        return
    manager = world.native.backend_manager
    model = manager.backend.model
    poses = torch.stack([b.pose for b in bindings])
    masks = torch.stack([b.parked for b in bindings])
    for i, binding in enumerate(bindings):
        binding.pose, binding.parked = poses[i], masks[i]
    arts = np.stack([b.native.root_view.articulation_ids.numpy().reshape(world.batch_size) for b in bindings])
    starts = model.articulation_start.numpy()[arts]
    if not np.all(model.joint_type.numpy()[starts] == newton.JointType.FREE):
        raise ValueError("Newton park needs free roots for dynamic choices")
    q = model.joint_q_start.numpy()[starts]
    qd = model.joint_qd_start.numpy()[starts]
    body = model.joint_child.numpy()[starts]
    columns = np.full_like(qd, -1)
    warmstart = None
    solver = mjwarp_solver(world, required=False)
    if solver is not None:
        # Newton refreshes mjw_data.qpos/qvel on every solve, but not warm starts.
        warmstart = solver.mjw_data.qacc_warmstart
        mapping = solver.mjc_dof_to_newton_dof.numpy()
        reverse = np.full(model.joint_dof_count, -1, np.int32)
        rows, cols = np.nonzero(mapping >= 0)
        reverse[mapping[rows, cols]] = cols
        columns = reverse[qd]
    roots = wp.array(np.stack([q, qd, body, columns], axis=-1), dtype=wp.vec4i, device=world.device)
    inputs = [wp.from_torch(masks), wp.from_torch(poses), wp.from_torch(world._origins), roots]
    # A free rigid root is already in world coordinates. Only articulations
    # with descendants need an FK pass to carry the parked root to the links.
    children = model.articulation_end.numpy()[arts] > starts + 1
    linked = fk = None
    if children.any():
        linked = wp.array(np.where(children, arts, -1), dtype=int, device=world.device)
        fk = wp.zeros(model.articulation_count, dtype=wp.bool, device=world.device)

    def repin(contacts, observables, state, dt):
        wp.launch(_repin, dim=roots.shape, device=model.device,
                  inputs=[*inputs, state.joint_q, state.joint_qd, state.body_q, state.body_qd, warmstart, linked, fk])
        if linked is not None:
            newton.eval_fk(model, state.joint_q, state.joint_qd, state, mask=fk)

    manager.register_post_solver_substep_callback(repin)
    return repin
