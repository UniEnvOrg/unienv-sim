"""Approximate passive scalar speed caps on Newton's stock CUDA MJWarp solver."""

from importlib.metadata import PackageNotFoundError, version

from unienv_sim.scene.fallbacks import VELOCITY_LIMIT, fallback_choices

from ._drives import physical_speed_cap
from ._refusals import NEWTON_SPEED_CAP, refuse

DEVICE_CLAMP = "device_substep_clamp"
# Only the original combination has been measured for actual state mutation,
# callback ordering and stock CUDA graph replay. Native adapters are unaffected.
VERIFIED_RUNTIME = {"isaaclab": "3.0.0", "newton": "1.6.1", "mujoco-warp": "3.12.0", "warp-lang": "1.17.0"}

# Evaluation branch only; do not admit mixed stacks.
EVALUATION_RUNTIME = {"isaaclab": "3.1.0", "newton": "1.9.0", "mujoco-warp": "4.1.0", "warp-lang": "1.20.1"}


def _verified_runtime():
    try:
        return any(all(version(name) == expected for name, expected in runtime.items())
                   for runtime in (VERIFIED_RUNTIME, EVALUATION_RUNTIME))
    except PackageNotFoundError:
        return False


def selection(scene, ir):
    """Return the first available non-native option on the validated rigid path."""
    if scene.deformables or ir.couplings or ir.tendons or ir.loop_closures:
        return None
    for implementation in fallback_choices(scene.fallback_policy, "isaaclab-newton", VELOCITY_LIMIT):
        if implementation == "reject":
            break
        if implementation == DEVICE_CLAMP:
            return implementation
    return None


def reject(name, joint, detail):
    message = f"{NEWTON_SPEED_CAP}: {name}/{joint}; {detail}"
    refuse("isaaclab-newton", "physics.isaac.speed.unsupported", f"entity/{name}/joint/{joint}", message)


def capped(ir):
    return {j.name: value for j in ir.movable_joints if (value := physical_speed_cap(j)) is not None}


class DeviceClamp:
    """Install graph-safe boundary updates before Lab registers state publication."""

    def __init__(self, world, caps):
        from isaaclab_newton.physics import MJWarpSolverCfg

        entity, per_joint = next(iter(caps.items()))
        if not _verified_runtime():
            reject(entity, next(iter(per_joint)), "device clamp is not verified for the installed Newton runtime")
        cfg = world._sim.cfg.physics.solver_cfg
        self.manager = world._sim.physics_manager
        if (not isinstance(cfg, MJWarpSolverCfg) or cfg.use_mujoco_cpu or cfg.update_data_interval != 1
                or not callable(getattr(self.manager, "register_state_force_callback", None))
                or not callable(getattr(self.manager, "register_post_step_callback", None))):
            reject(entity, next(iter(per_joint)), "requires the CUDA MJWarp solver with synchronized state hooks")
        self.device = world.device
        self.indices = None
        self.manager.register_state_force_callback(self.before_substep)
        self.manager.register_post_step_callback(self.after_step)

    def bind(self, world, bindings):
        import numpy as np
        import warp as wp

        from ._speed_kernel import clamp_velocities

        self.kernel = clamp_velocities
        model = self.manager.get_model()
        starts = model.articulation_start.numpy()
        ends = model.articulation_end.numpy()
        dofs = model.joint_qd_start.numpy()
        indices, limits, arts = [], [], set()
        self.caps = {}
        for entity, bind in bindings.items():
            if not (limits_by_joint := capped(bind.ir)):
                continue
            self.caps[entity] = limits_by_joint
            view = bind.native.root_view
            art_ids = view.articulation_ids.numpy()
            first = next(iter(limits_by_joint))
            rows = set(map(int, art_ids.flat))
            if (art_ids.shape != (world.batch_size, 1) or len(rows) != world.batch_size
                    or arts & rows):
                reject(entity, first, "expected disjoint per-environment articulation views")
            native = tuple(bind.native.joint_names)
            expected = {name: native[bind.joints[name][0]] for name in limits_by_joint}
            for raw in art_ids.flat:
                a = int(raw)
                if not 0 <= a < len(ends):
                    reject(entity, first, "invalid articulation index")
                arts.add(a)
                labels = [model.joint_label[j].rsplit("/", 1)[-1] for j in range(starts[a], ends[a])]
                for name, speed in limits_by_joint.items():
                    label = expected[name]
                    if labels.count(label) != 1:
                        reject(entity, name, "joint did not map uniquely to the native model")
                    j = int(starts[a]) + labels.index(label)
                    if dofs[j + 1] - dofs[j] != 1 or not 0 <= dofs[j] < model.joint_dof_count:
                        reject(entity, name, "joint did not map to one native velocity coordinate")
                    indices.append(int(dofs[j]))
                    if not 0. <= speed <= np.finfo(np.float32).max or (speed > 0. and np.float32(speed) == 0.):
                        reject(entity, name, "speed is not representable by the native float32 state")
                    limits.append(speed)
        if not indices or len(indices) != len(set(indices)):
            entity = next(iter(self.caps), "asset")
            reject(entity, next(iter(self.caps.get(entity, {})), "joint"), "no disjoint native velocity coordinates")
        self.indices = wp.array(indices, dtype=wp.int32, device=self.device)
        self.limits = wp.array(limits, dtype=wp.float32, device=self.device)
        self.articulations = wp.array(sorted(arts), dtype=wp.int32, device=self.device)
        self.model = model

    def before_substep(self, state):
        if self.indices is not None:
            import warp as wp

            wp.launch(self.kernel, dim=len(self.indices), inputs=[state.joint_qd, self.indices, self.limits],
                      device=self.device)

    def after_step(self):
        if self.indices is not None:
            import newton

            state = self.manager.get_state_0()
            self.before_substep(state)
            # Keep public body twists consistent with the clamped generalized
            # velocities, before Lab publishes any reordered state or sensors.
            newton.eval_fk(self.model, state.joint_q, state.joint_qd, state, indices=self.articulations)
