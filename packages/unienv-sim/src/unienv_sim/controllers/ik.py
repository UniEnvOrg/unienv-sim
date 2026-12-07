"""Portable bounded pose IK: JAX/PyRoki, with a dependency-free NumPy implementation."""

from dataclasses import replace
from importlib.util import find_spec
from tempfile import TemporaryDirectory

import numpy as np

from unienv_interface.backends import NumpyComputeBackend

from ..state.kinematics import _joint_motion, body_poses_from_joints, compose_pose
from ._ik_model import IDENTITY, SCALAR, IKModel


def _residual(actual, target, xp, rotation_weight):
    # Shortest-arc spatial rotation log: target * conjugate(actual), in base coordinates.
    w, v = target[..., 3:4], target[..., 4:]
    a, b = actual[..., 3:4], actual[..., 4:]
    positive = w * a + xp.sum(v * b, axis=-1, keepdims=True) >= 0
    vec = xp.where(positive, 1., -1.) * (a * v - w * b - xp.cross(v, b))
    norm = xp.sqrt(xp.sum(vec * vec, axis=-1, keepdims=True) + 1e-16)
    scalar = xp.abs(w * a + xp.sum(v * b, axis=-1, keepdims=True))
    angular = vec * (2 * xp.arctan2(norm, scalar) / norm)
    return xp.concatenate((actual[..., :3] - target[..., :3], rotation_weight * angular), axis=-1)


def _sq(x, xp):
    return xp.sum(x * x, axis=-1)


def _iterate(q, cost, damping, lo, hi, residual_jacobian, residual, xp):
    """Projected LM. Bound-active coordinates with an outward gradient are held fixed."""
    r, jac = residual_jacobian(q)
    jt = xp.swapaxes(jac, -1, -2)
    gradient = (jt @ r[..., None])[..., 0]
    free = ~(((q <= lo) & (gradient > 0)) | ((q >= hi) & (gradient < 0)))
    jac = jac * free[..., None, :]
    jt = xp.swapaxes(jac, -1, -2)
    hessian = jt @ jac + damping[..., None, None] * xp.eye(q.shape[-1], dtype=q.dtype)
    step = xp.linalg.solve(hessian, -(gradient * free)[..., None])[..., 0]
    trial = xp.clip(q + xp.clip(step, -0.35, 0.35), lo, hi)
    trial_cost = _sq(residual(trial), xp)
    accept = trial_cost < cost
    move = xp.max(xp.abs(trial - q), axis=-1)
    done = (cost < 1e-12) | (move < 1e-7)
    return (xp.where(accept[..., None], trial, q), xp.where(accept, trial_cost, cost),
            xp.where(accept, xp.maximum(damping * 0.4, 1e-6), xp.minimum(damping * 4, 1e4)), done)


class _BoundedIK:
    def __init__(self, *, max_iterations=40, rotation_weight=0.25):
        if not isinstance(max_iterations, int) or max_iterations < 1 or not np.isfinite(rotation_weight) or rotation_weight <= 0:
            raise ValueError("IK max_iterations and rotation_weight must be positive")
        self.max_iterations = max_iterations
        self.rotation_weight = rotation_weight

    def setup(self, ir, links, joints):
        self.model = IKModel(ir, links, joints)

    def solve(self, target_poses, q_init, mask=None, *, joint_pos=None, warm_start=None):
        """Return IK targets for the selected rows (all inputs are full batches).

        ``joint_pos`` optionally holds live full canonical q for joints outside the solve set;
        otherwise their authored reference coordinates are used. ``warm_start`` is an optional
        cached solution, considered only if the initial task residual improves over ``q_init``.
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
        if len(q) == 0:
            return q.copy()
        fixed = (np.broadcast_to(model.default, (len(q), len(model.default))) if joint_pos is None else
                 np.asarray(joint_pos)[:, model.full_ids])
        dtype = np.result_type(q.dtype, np.float32)
        q = np.clip(q, model.lo, model.hi).astype(dtype, copy=False)
        saved = q if warm_start is None else np.clip(warm_start, model.lo, model.hi).astype(dtype, copy=False)
        target, fixed = target.astype(dtype, copy=True), fixed.astype(dtype, copy=False)
        if not all(np.isfinite(x).all() for x in (q, saved, target, fixed)):
            raise ValueError("IK inputs must be finite")
        scale = np.max(np.abs(target[..., 3:]), axis=-1, keepdims=True)
        if np.any(scale == 0):
            raise ValueError("IK target quaternion must be nonzero")
        unit = target[..., 3:] / scale
        target[..., 3:] = unit / np.linalg.norm(unit, axis=-1, keepdims=True)
        return self._solve(target, q, fixed, saved)


class NumpyDampedLeastSquaresIK(_BoundedIK):
    """Batched CPU solver using canonical FK and a finite-difference Jacobian."""

    name = "numpy_dls"

    def _solve(self, target, q, fixed, saved):
        model = self.model
        ids = [next(i for i, link in enumerate(model.ir.links) if link.name == name) for name in model.bodies]
        n, width = q.shape
        q = q.astype(float)
        delta = 1e-5 * np.eye(width)

        def residual(q):
            # The second axis holds the unperturbed and finite-difference samples.
            n, samples, _ = q.shape
            full = np.broadcast_to(fixed[:, None, :], (n, samples, fixed.shape[-1])).astype(float, copy=True)
            full[..., model.selected] = q
            poses = body_poses_from_joints(model.ir, np.broadcast_to(IDENTITY, (n * samples, 7)),
                                           full.reshape(n * samples, -1))[:, ids]
            poses = compose_pose(poses, model.offsets).reshape(n, samples, len(ids), 7)
            return _residual(poses, target[:, None], np, self.rotation_weight).reshape(n, samples, -1)

        def one(q):
            return residual(q[:, None])[:, 0]

        def jacobian(q):
            values = residual(np.concatenate((q[:, None], q[:, None] + delta), axis=1))
            return values[:, 0], (values[:, 1:] - values[:, :1]).swapaxes(1, 2) / 1e-5

        cost, saved_cost = _sq(one(q), np), _sq(one(saved), np)
        q = np.where((saved_cost < cost)[:, None], saved, q)
        cost = np.minimum(cost, saved_cost)
        damping = np.full(n, 1e-4)
        done = np.zeros(n, dtype=bool)
        for _ in range(self.max_iterations):
            if done.all():
                break
            trial, new_cost, new_damping, converged = _iterate(q, cost, damping, model.lo, model.hi, jacobian, one, np)
            q = np.where(done[:, None], q, trial)
            cost, damping = np.where(done, cost, new_cost), np.where(done, damping, new_damping)
            done |= converged
        return q.astype(target.dtype, copy=False)


class PyRokiIK(_BoundedIK):
    """PyRoki robot kinematics, autodifferentiated in JAX with one bounded solve per env."""

    name = "pyroki"

    def setup(self, ir, links, joints):
        super().setup(ir, links, joints)
        import jax
        import jax.numpy as jnp
        import jaxlie
        import pyroki
        from yourdfpy import URDF

        from ..assets.exporters.urdf import URDFExporter

        model = self.model
        # Generalized uncommanded coordinates (e.g. a free pelvis) are supplied as live
        # per-row joint transforms. Only scalar coordinates are optimized by the controller.
        self._frozen = tuple(j for j in model.ir.movable_joints if j.type not in SCALAR)
        fixed_names = {j.name for j in self._frozen}
        urdf_ir = replace(model.ir, joints=tuple(replace(j, type="fixed") if j.name in fixed_names else j
                                                 for j in model.ir.joints))
        with TemporaryDirectory(prefix="unienv-sim-ik-") as folder:
            exported = URDFExporter().export(urdf_ir, folder, role="physics")
            urdf = URDF.load(exported.path, load_meshes=False)
            # The exporter preserves canonical coordinates, including nonzero references and pivots.
            robot = pyroki.Robot.from_urdf(urdf, np.zeros(len(urdf.actuated_joints)))
        order = jnp.asarray([model.slices[name][0] for name in robot.joints.actuated_names])
        frozen_ids = jnp.asarray([robot.joints.names.index(j.name) for j in self._frozen], dtype=jnp.int32)
        selected = jnp.asarray(model.selected)
        ids = jnp.asarray([robot.links.names.index(name) for name in model.bodies])
        offsets = jnp.asarray(model.offsets[:, [3, 4, 5, 6, 0, 1, 2]])

        def solve_one(target, q, fixed, saved, frozen_transforms):
            active_robot = robot
            if len(frozen_ids):
                origins = robot.joints.parent_transforms.at[frozen_ids].set(frozen_transforms)
                active_robot = replace(robot, joints=replace(robot.joints, parent_transforms=origins))
            lo = jnp.asarray(model.lo, dtype=q.dtype)
            hi = jnp.asarray(model.hi, dtype=q.dtype)

            def residual(q):
                full = fixed.at[selected].set(q)[order]
                base = active_robot.forward_kinematics(full, unroll_fk=True)[ids]
                tcp = (jaxlie.SE3(base) @ jaxlie.SE3(offsets.astype(q.dtype))).wxyz_xyz
                actual = tcp[:, jnp.array([4, 5, 6, 0, 1, 2, 3])]
                r = _residual(actual, target, jnp, self.rotation_weight).reshape(-1)
                return r, r

            diff = jax.jacfwd(residual, has_aux=True)

            def jacobian(q):
                jac, value = diff(q)
                return value, jac

            def fun(q):
                return residual(q)[0]

            cost, saved_cost = _sq(fun(q), jnp), _sq(fun(saved), jnp)
            q = jnp.where(saved_cost < cost, saved, q)
            cost = jnp.minimum(cost, saved_cost)

            def cond(carry):
                i, _, cost, _, done = carry
                return (i < self.max_iterations) & (cost >= 1e-12) & ~done

            def step(carry):
                i, q, cost, damping, _ = carry
                return (i + 1, *_iterate(q, cost, damping, lo, hi, jacobian, fun, jnp))

            return jax.lax.while_loop(cond, step, (0, q, cost, jnp.asarray(1e-4, q.dtype), False))[1]

        self._compiled = jax.jit(jax.vmap(solve_one))

    def _solve(self, target, q, fixed, saved):
        transforms = []
        for j in self._frozen:
            start, width, _, _ = self.model.slices[j.name]
            motion = _joint_motion(j, fixed[:, start:start + width], NumpyComputeBackend, None)
            origin = np.asarray((*j.origin.position, *j.origin.quat), dtype=q.dtype)
            transforms.append(compose_pose(origin, motion)[:, [3, 4, 5, 6, 0, 1, 2]])
        frozen = np.stack(transforms, axis=1) if transforms else np.empty((len(q), 0, 7), dtype=q.dtype)
        return np.asarray(self._compiled(target, q, fixed, saved, frozen), dtype=q.dtype)


class PortableIK:
    """Select PyRoki if installed, otherwise NumPy DLS. Optional heavy imports happen in setup."""

    def __init__(self, **kwargs):
        implementation = PyRokiIK if find_spec("pyroki") is not None else NumpyDampedLeastSquaresIK
        self._solver = implementation(**kwargs)
        self.name = self._solver.name

    def setup(self, ir, links, joints):
        self._solver.setup(ir, links, joints)

    def solve(self, target_poses, q_init, mask=None, *, joint_pos=None, warm_start=None):
        return self._solver.solve(target_poses, q_init, mask, joint_pos=joint_pos, warm_start=warm_start)
