"""Portable pose IK: mink for one environment and PyRoki for batches."""

from dataclasses import replace
from tempfile import TemporaryDirectory

import numpy as np

from ..assets.ir import Joint, Link
from ..errors import IKUnavailableError
from ._jax import configure_jax_memory, warn_cpu_jax
from .ik_model import IKModel, retry_ik


def _missing(solver):
    return IKUnavailableError(f"{solver} IK dependencies are unavailable. Install 'unienv-sim[ik]'.")


class _BoundedIK:
    uses_joint_context = True

    def __init__(self, *, max_iterations=40, rotation_weight=0.25):
        if not isinstance(max_iterations, int) or max_iterations < 1 or not np.isfinite(rotation_weight) or rotation_weight <= 0:
            raise ValueError("IK max_iterations and rotation_weight must be positive")
        self.max_iterations = max_iterations
        self.rotation_weight = rotation_weight

    def setup(self, ir, links, joints):
        # Both PyRoki and mink's qpsolvers discovery can import JAX.
        configure_jax_memory()
        self.model = IKModel(ir, links, joints)
        self.home_retry_rows = None

    def solve(self, target_poses, q_init, mask=None, *, joint_pos=None, warm_start=None):
        """Return IK targets for the selected rows (all inputs are full batches).

        ``joint_pos`` optionally holds live full canonical q for joints outside the solve set;
        otherwise their authored reference coordinates are used. ``warm_start`` is an optional
        cached solution, kept only if both attempts fail and it has lower task residual.
        """
        q = np.asarray(q_init)
        target = np.asarray(target_poses)
        n = q.shape[0] if q.ndim > 0 else 0
        model = self.model
        if q.shape != (n, len(model.selected)) or target.shape != (n, len(model.bodies), 7):
            raise ValueError(f"Invalid target / initial joint shape: {target.shape} / {q.shape}")
        if warm_start is not None and np.shape(warm_start) != q.shape:
            raise ValueError("warm_start must have the same shape as q_init")
        if joint_pos is not None and np.shape(joint_pos) != (n, model.full_width):
            raise ValueError("joint_pos must contain the full canonical coordinates")
        if mask is not None:
            mask = np.asarray(mask)
            if mask.dtype != np.bool_ or mask.shape != (n,):
                raise ValueError(f"IK mask must be boolean with shape ({n},)")
            q, target = q[mask], target[mask]
            if warm_start is not None:
                warm_start = np.asarray(warm_start)[mask]
            if joint_pos is not None:
                joint_pos = np.asarray(joint_pos)[mask]
        self.home_retry_rows = np.zeros(len(q), dtype=bool)
        if len(q) == 0:
            return q.copy()
        fixed = (np.broadcast_to(model.default, (len(q), len(model.default))) if joint_pos is None else
                 np.asarray(joint_pos)[:, model.full_ids])
        dtype = np.result_type(q.dtype, np.float32)
        q = np.clip(q, model.lo, model.hi).astype(dtype, copy=False)
        saved = None if warm_start is None else np.clip(warm_start, model.lo, model.hi).astype(dtype, copy=False)
        target, fixed = target.astype(dtype, copy=True), fixed.astype(dtype, copy=False)
        if not all(np.isfinite(x).all() for x in (q, saved, target, fixed) if x is not None):
            raise ValueError("IK inputs must be finite")
        scale = np.max(np.abs(target[..., 3:]), axis=-1, keepdims=True)
        if np.any(scale == 0):
            raise ValueError("IK target quaternion must be nonzero")
        unit = target[..., 3:] / scale
        target[..., 3:] = unit / np.linalg.norm(unit, axis=-1, keepdims=True)

        def solve(seed, rows):
            return self._solve(target[rows], seed, fixed[rows])

        def errors(result, rows):
            return model.errors(target[rows], result, fixed[rows])

        result, self.home_retry_rows = retry_ik(
            solve, errors, q, model.home.astype(dtype), model.lo.astype(dtype), model.hi.astype(dtype),
            rotation_weight=self.rotation_weight, saved=saved)
        return result.astype(dtype, copy=False)


class MinkIK(_BoundedIK):
    """Differential IK with mink on a kinematics-only MJCF projection."""

    name = "mink"

    def setup(self, ir, links, joints):
        super().setup(ir, links, joints)
        try:
            import daqp  # noqa: F401 (mink's QP backend)
            import mink
            import mujoco
        except ImportError as exc:
            raise _missing(self.name) from exc

        from ..assets.exporters.mjcf import add_asset, new_spec
        from ..assets.exporters.primitives import Output

        model = self.model
        with TemporaryDirectory(prefix="unienv-sim-ik-") as folder:
            out = Output(replace(model.solver_ir, frames=model.tcp_frames), folder, "physics", False, "mjcf")
            spec = new_spec(out)
            add_asset(spec, out)
            mj = spec.compile()

        ids = [mj.joint(name).id for name in joints]
        self._qpos_ids = mj.jnt_qposadr[ids]
        self._frozen_bodies = [mj.body(j.child).id for j in model.frozen]
        # Supply exact ranges (including locked joints and one-sided ranges) to mink.
        # These need not satisfy MJCF's two-sided range validation: we only run FK.
        mj.jnt_limited[ids] = np.isfinite(model.lo) | np.isfinite(model.hi)
        mj.jnt_range[ids] = np.stack((np.where(np.isfinite(model.lo), model.lo, -mujoco.mjMAXVAL),
                                     np.where(np.isfinite(model.hi), model.hi, mujoco.mjMAXVAL)), axis=1)
        self._config = mink.Configuration(mj)
        self._limits = [mink.ConfigurationLimit(mj, gain=1.), mink.VelocityLimit(mj, dict.fromkeys(joints, .35))]
        self._tasks = [mink.FrameTask(frame.name, "site", position_cost=1., orientation_cost=self.rotation_weight,
                                      lm_damping=1.) for frame in model.tcp_frames]
        self._mink = mink

    def _solve(self, target, q, fixed):
        # The portable dispatcher uses this solver only for a one-env world;
        # still honor the batch interface when MinkIK is injected explicitly.
        cfg, mink = self._config, self._mink
        origins = self.model.frozen_poses(fixed)
        out = np.empty_like(q)
        for row, seed in enumerate(q):
            cfg.model.body_pos[self._frozen_bodies] = origins[row, :, :3]
            cfg.model.body_quat[self._frozen_bodies] = origins[row, :, 3:]
            for task, pose in zip(self._tasks, target[row]):
                task.set_target(mink.SE3(np.r_[pose[3:], pose[:3]].astype(float)))
            initial = cfg.model.qpos0.copy()
            initial[self._qpos_ids] = seed
            cfg.update(initial)
            best, best_cost = seed, np.inf
            for step in range(self.max_iterations + 1):
                err = np.array([task.compute_error(cfg) for task in self._tasks])
                cost = np.sum(err[:, :3] ** 2) + self.rotation_weight ** 2 * np.sum(err[:, 3:] ** 2)
                if cost < best_cost:
                    best, best_cost = cfg.q[self._qpos_ids], cost
                if cost < 1e-14 or step == self.max_iterations:
                    break
                try:
                    dq = mink.solve_ik(cfg, self._tasks, dt=1., solver="daqp", damping=1e-6,
                                       limits=self._limits)
                except mink.NoSolutionFound:
                    break
                if np.max(np.abs(dq)) < 1e-9:
                    break
                cfg.integrate_inplace(dq, dt=1.)
            out[row] = best
        return out


class PyRokiIK(_BoundedIK):
    """PyRoki pose and limit costs with jaxls, JIT-compiled and vmapped over envs."""

    name = "pyroki"

    def setup(self, ir, links, joints):
        super().setup(ir, links, joints)
        try:
            import jax
            import jax.numpy as jnp
            import jaxlie
            import jaxls
            import pyroki
            from yourdfpy import URDF
        except ImportError as exc:
            raise _missing(self.name) from exc

        from ..assets.exporters.urdf import URDFExporter

        model = self.model
        # PyRoki targets link frames; add geometry-free fixed links for the TCPs.
        tree = model.solver_ir
        tree = replace(tree, links=(*tree.links, *(Link(f.name) for f in model.tcp_frames)),
                       joints=(*tree.joints, *(Joint(f.name, "fixed", f.link, f.name, origin=f.origin)
                                               for f in model.tcp_frames)))
        with TemporaryDirectory(prefix="unienv-sim-ik-") as folder:
            exported = URDFExporter().export(tree, folder, role="physics")
            urdf = URDF.load(exported.path, load_meshes=False)
            robot = pyroki.Robot.from_urdf(urdf, np.zeros(len(urdf.actuated_joints)))
        # The IR's exact bounds include continuous joints with an actuator range
        # and one-sided limits that URDF cannot express on revolute joints.
        order = np.array([joints.index(name) for name in robot.joints.actuated_names])
        ids = jnp.array([robot.joints.names.index(name) for name in robot.joints.actuated_names])
        robot = replace(robot, joints=replace(
            robot.joints, lower_limits_all=robot.joints.lower_limits_all.at[ids].set(model.lo[order]),
            upper_limits_all=robot.joints.upper_limits_all.at[ids].set(model.hi[order])))
        frozen_ids = jnp.array([robot.joints.names.index(j.name) for j in model.frozen], dtype=jnp.int32)
        targets = tuple(jnp.int32(robot.links.names.index(f.name)) for f in model.tcp_frames)
        var = robot.joint_var_cls(0)
        termination = jaxls.TerminationConfig(max_iterations=self.max_iterations,
                                              gradient_tolerance=1e-6, parameter_tolerance=1e-7)

        def solve_one(target, q, frozen):
            active = robot
            if len(frozen_ids):
                origins = robot.joints.parent_transforms.astype(q.dtype).at[frozen_ids].set(frozen)
                active = replace(robot, joints=replace(robot.joints, parent_transforms=origins))
            costs = [pyroki.costs.pose_cost_analytic_jac(active, var, jaxlie.SE3(pose), idx, 1., self.rotation_weight)
                     for pose, idx in zip(target, targets)]
            costs.append(pyroki.costs.limit_constraint(active, var))
            problem = jaxls.LeastSquaresProblem(costs, [var]).analyze(schur_elimination="off")
            return problem.solve(initial_vals=jaxls.VarValues.make([var.with_value(q)]),
                                 termination=termination, linear_solver="dense_cholesky", verbose=False)[var]

        self._compiled = jax.jit(jax.vmap(solve_one))
        self._order = order
        self._inverse = np.argsort(order)

    def _solve(self, target, q, fixed):
        xyz_to_wxyz = [3, 4, 5, 6, 0, 1, 2]
        solved = self._compiled(target[..., xyz_to_wxyz], q[:, self._order],
                                self.model.frozen_poses(fixed)[..., xyz_to_wxyz])
        # JAX chooses its default device only after initializing the installed
        # plugins and finding usable devices. Inspect actual placement rather
        # than assuming a CUDA wheel means GPU or overriding the user's default.
        if solved.device.platform == "cpu":
            warn_cpu_jax()
        return np.asarray(solved, dtype=q.dtype)[:, self._inverse]


class PortableIK:
    """Dispatch by world size, not the number of rows in a masked solve."""

    uses_joint_context = True
    name = "portable"
    home_retry_rows = None

    def __init__(self, **kwargs):
        self._options = kwargs

    def setup(self, ir, links, joints, *, num_envs=None):
        self._args = ir, tuple(links), tuple(joints)
        self._num_envs = num_envs
        self._solvers = {}
        self.name = "portable"
        self.home_retry_rows = None
        if num_envs is not None:
            self._implementation(num_envs)

    def _implementation(self, n):
        cls = MinkIK if n == 1 else PyRokiIK
        if cls not in self._solvers:
            solver = cls(**self._options)
            solver.setup(*self._args)
            self._solvers[cls] = solver
        self.name = cls.name
        return self._solvers[cls]

    def solve(self, target_poses, q_init, mask=None, *, joint_pos=None, warm_start=None):
        # Direct use outside a world infers the size from the full seed batch.
        shape = np.shape(q_init)
        solver = self._implementation(self._num_envs if self._num_envs is not None else (shape[0] if shape else 1))
        out = solver.solve(target_poses, q_init, mask, joint_pos=joint_pos, warm_start=warm_start)
        self.home_retry_rows = solver.home_retry_rows
        return out
