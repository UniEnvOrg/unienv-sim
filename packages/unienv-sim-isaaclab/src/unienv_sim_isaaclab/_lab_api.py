"""Evaluation-only Lab compatibility boundary. Keep registration simulator-free."""
from importlib.metadata import PackageNotFoundError, version

from unienv_sim.plugins._metadata import installed_version
from unienv_sim.plugins.upstream import satisfies

LAB31 = satisfies(installed_version('isaaclab') or '0', '>=3.1')
STICKY_OVERFLOW = not LAB31  # Newton 1.9 clears MJWarp flags before every solve
GEOM_SOLMIX = not LAB31
RUNTIME = ({'isaaclab': '3.1.0', 'newton': '1.9.0', 'mujoco-warp': '4.1.0', 'warp-lang': '1.20.1'} if LAB31 else
           {'isaaclab': '3.0.0', 'newton': '1.6.1', 'mujoco-warp': '3.12.0', 'warp-lang': '1.17.0'})


def verified_runtime(*, checkpoint=False):
    try:
        return all(version(k) == v for k, v in RUNTIME.items() if not checkpoint or k != 'warp-lang')
    except PackageNotFoundError:
        return False


def manager(world):
    return world.native.backend_manager if LAB31 else world.native.physics_manager


def newton_solver(world):
    # Lab 3.0 documents _solver as the manager subclass contract; Lab 3.1
    # exposes the native solver separately from the backend's solver_ops.
    m = manager(world)
    return m.backend.solver if LAB31 else getattr(m, '_solver', None)


def newton_model(world):
    m = manager(world)
    return m.backend.model if LAB31 else m.get_model()


def state_0(world):
    # Do not hold state handles across substeps: the backend swaps buffers.
    m = manager(world)
    return m.backend.state_0 if LAB31 else m.get_state_0()


def state_1(world):
    m = manager(world)
    return m.backend.state_1 if LAB31 else m.get_state_1()


def control(world):
    m = manager(world)
    return m.backend.control if LAB31 else m.get_control()


def solver_dt(world):
    m = manager(world)
    return m.backend.solver_dt if LAB31 else m.get_solver_dt()


def contacts(world):
    m = manager(world)
    return m.backend.contacts if LAB31 else m.get_contacts()


def reinit_solver(world):
    manager(world).initialize_solver()


def invalidate_rows(world, rows):
    import warp as wp

    m = manager(world)
    if LAB31:
        import torch

        mask = torch.zeros(world.batch_size, dtype=torch.bool, device=rows.device)
        mask[rows] = True
        m.invalidate_body_state(env_mask=wp.from_torch(mask))
    else:
        m.invalidate_body_state(env_ids=wp.from_torch(rows.int()))
    m.forward()


def configured_interval_ok(cfg):
    # 3.1 dropped the config field. Verify the native value at bind instead.
    return LAB31 or cfg.update_data_interval == 1


def step_hooks(world, before, after, *, binding):
    # 3.1 callbacks belong to the backend, which doesn't exist before reset.
    # Preserve pre-reset registration (and publication order) on 3.0.
    if binding != LAB31:
        return
    if LAB31 and solver_interval(newton_solver(world)) != 1:
        raise RuntimeError('Newton callbacks require native update_data_interval=1')
    m = manager(world)
    if before is not None:
        m.register_state_force_callback(before)
    m.register_post_step_callback(after)


def coupling():
    if LAB31:
        from isaaclab_newton.physics import coupling
    else:
        from isaaclab_contrib import coupling
    return coupling


def check_cable_root(backend, spec, order):
    # One hard point-to-xform attachment at either endpoint becomes a BALL
    # root in Newton 1.9. Multiple attachments/points and interior pins do not.
    if LAB31 and len(spec.attachments) == 1:
        vertices = spec.attachments[0].vertex_ids
        if len(vertices) == 1 and vertices[0] in (order[0], order[-1]):
            from ._deformables import refuse

            refuse(backend, spec, 'attachment', 'a single endpoint pin creates a BALL root in Newton 1.9; '
                   'Lab 3.1 CableObject requires a FREE root followed by ROD joints')


def ray_mount():
    return {} if LAB31 else {'spawn': None}


def request_joint_effort(world, entity):
    if LAB31:
        from .sensors import _unavailable

        raise _unavailable(world, entity, 'JointTorque is unsupported on Lab 3.1: solver observable DOF mapping '
                           'and ownership are not verified')
    manager(world).request_extended_state_attribute('mujoco:qfrc_actuator')


def loaded_contacts(world):
    if LAB31:
        from unienv_sim.assets._probe_configurations import ProbeUnavailable

        raise ProbeUnavailable('loaded-force probe unsupported on Lab 3.1: contact_f observable '
                               'ownership and alignment have not been verified')
    return contacts(world)


def contact_limitations():
    return {} if GEOM_SOLMIX else {'geom_solmix': 'unsupported'}


def invalidate_rays(world, rows):
    # 3.1 update(0, force_recompute=True) only samples *due* sensors. A
    # teleport doesn't advance the clock. Public RayCaster.reset invalidates
    # exactly these rows; our authored range mounts use no stochastic drift.
    if LAB31 and world._native_sensors:
        from isaaclab_newton.sensors.ray_caster.newton_raycast_sensor import NewtonRaycastSensor

        for sensor in world._native_sensors:
            if isinstance(sensor, NewtonRaycastSensor):
                sensor.reset(env_ids=rows)


def solver_interval(solver):
    if not LAB31:
        return solver.update_data_interval
    import warnings
    from newton import NewtonDeprecationWarning

    # The removed cfg field leaves only this deprecated public native getter.
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', 'SolverMuJoCo update_data_interval is deprecated', NewtonDeprecationWarning)
        return solver.update_data_interval


def newton_pins(mujoco_pin):
    return {
        "isaaclab": "==3.1.0", "newton": "==1.9.0", "newton-usd-schemas": "0.9.0",
        "mujoco": "==4.1.0", "mujoco-warp": "==4.1.0", "warp-lang": "==1.20.1", "open3d": "0.20.0",
        "ovrtx": "0.7.0.1794596436", "ovstage": "0.4.0.1794520352",
    } if LAB31 else {
        "isaaclab": "==3.0.0", "newton": "==1.6.1", "newton-usd-schemas": "0.8.0",
        "mujoco": mujoco_pin, "mujoco-warp": mujoco_pin, "warp-lang": "==1.17.0", "open3d": "0.20.0",
        "ovrtx": "0.5.1.385782", "ovstage": "0.2.1.385922",
    }
