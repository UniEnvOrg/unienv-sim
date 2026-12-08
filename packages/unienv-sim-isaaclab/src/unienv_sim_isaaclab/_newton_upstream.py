"""Version-checked Isaac Lab/Newton solver extension points used by checkpoints."""
from importlib.metadata import version

import warp as wp


def checkpoint_solver_arrays(manager, rows):
    """Persistent MJWarp arrays for the verified rigid, per-step sync path."""
    if any(version(package) != expected for package, expected in (
        ("isaaclab", "3.0.0"), ("newton", "1.6.1"), ("mujoco-warp", "3.12.0"),
    )):
        return {}, {}
    from newton.solvers import SolverMuJoCo

    # NewtonManager documents _solver as its subclass contract in _build_solver
    # and initialize_solver. SolverMuJoCo exposes mjw_data; do not traverse its
    # private collision pipeline or try to pack shared ragged contact storage.
    solver = getattr(manager, "_solver", None)
    if (not isinstance(solver, SolverMuJoCo) or solver.use_mujoco_cpu
            or solver.enable_sleeping or solver.update_data_interval != 1):
        return {}, {}
    data = solver.mjw_data
    if data is None or data.nworld != rows:
        return {}, {}
    result = {}
    # qpos/qvel are overwritten from Newton State each substep. ctrl and
    # applied forces are refreshed from State and Control by SolverMuJoCo.
    for name in ("qacc_warmstart", "time", "act", "history", "eq_active", "mocap_pos", "mocap_quat", "userdata"):
        array = getattr(data, name, None)
        if array is not None and array.size:
            if array.shape[0] != rows:
                return {}, {}
            result[name] = wp.to_torch(array)
    # Shared aggregate contact buffers can be batch-dependent. Hash authored
    # solver options in the manager and built per-world constraint capacities.
    capacities = {k: int(getattr(data, k)) for k in ("njmax", "njmax_nnz", "nconmax", "nccdmax")
                  if hasattr(data, k)}
    return (result, capacities) if "qacc_warmstart" in result else ({}, {})
