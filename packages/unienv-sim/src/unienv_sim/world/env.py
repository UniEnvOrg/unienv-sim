"""Build UniEnv node spaces and sequence simulator lifecycle hooks."""
from __future__ import annotations

from collections.abc import Iterable, Mapping

from unienv_interface.world import CombinedWorldNode, WorldEnv, WorldNode

from ..errors import PhysicsFaultError
from .build_report import WORLD_RULES
from ._compose import _refuse
from ._composed import _ComposedWorld
from .sim_world import SimWorld


class _ControlBoundaryNode(CombinedWorldNode):
    """Finish an opted-in task after the final sub-update, before reading results."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        post = super().get_priority_order("post_step")
        # Append a separate marker without changing child priorities or their
        # update-frequency counters. WorldEnv dispatches it after every update.
        self._boundary_priority = post[-1] - 1 if post else 0
        self._post_order = [*post, self._boundary_priority]
        self._finish_task = None
        self._updates_left = 0

    def get_priority_order(self, phase):
        return self._post_order if phase == "post_step" else super().get_priority_order(phase)

    def post_environment_step(self, dt, *, priority=0):
        if priority != self._boundary_priority:
            return super().post_environment_step(dt, priority=priority)
        if self._finish_task is not None:
            self._updates_left -= 1
            if self._updates_left == 0:
                finish, self._finish_task = self._finish_task, None
                finish()


def _recording_boundary(calls, *, close_world=None):
    """Give all recorders the same boundary, even if an earlier one reports faults."""
    errors = []
    try:
        for name, method, args in calls:
            try:
                method(*args)
            except PhysicsFaultError as exc:
                errors.append((name, exc))
    finally:
        if close_world is not None:
            try:
                close_world()
            except PhysicsFaultError as exc:
                errors.append((None, exc))  # unrecorded lanes can fault too
    if len(errors) == 1:
        raise errors[0][1]
    if errors:
        faults = {}
        for _, error in errors:
            for lane, labels in error.faults.items():
                faults[lane] = tuple(dict.fromkeys(faults.get(lane, ()) + labels))
        combined = PhysicsFaultError(f"Physics faults at recording boundary: {faults}", faults=faults)
        combined.sources = tuple(errors)
        raise combined


class _SimWorldEnv(WorldEnv):
    def __init__(self, world, node, recorders=(), *, defer_targets=False, return_state=False, finish_task=None,
                 remote_batching=True):
        super().__init__(world, node, remote_batching=remote_batching)
        self._recorders = recorders
        self._finish_task = finish_task
        self._defer_targets, self._return_state = defer_targets, return_state
        self._inside_reset = False
        self._initializing_spaces = True
        self._first_observation = True
        self._initial_observation_mask = None
        try:
            self.reload()
        except Exception:
            self.close()
            raise
        finally:
            self._initializing_spaces = False

    def _read_reset_result(self, mask=None):
        if self._initializing_spaces:
            # Compile and run the node setup hooks, but do not render or read observations.
            return None, None, {}
        return super()._read_reset_result(mask if self._initial_observation_mask is None else
                                          self._initial_observation_mask)

    def _before_reset(self, mask, rebuilt):
        # Check every manual guard before committing any automatic decisions.
        ordered = sorted(self._recorders, key=lambda rec: rec.episode_decision != "manual")
        _recording_boundary((rec.name, rec.before_reset, (mask, rebuilt)) for rec in ordered)

    def reset(self, *, mask=None, seed=None, reload=False, **kwargs):
        rebuilt = reload and mask is None
        first_rebuild = self._first_observation and (seed is not None or reload or bool(kwargs))
        self._before_reset(None if first_rebuild else mask, first_rebuild or rebuilt)
        self._inside_reset = True
        try:
            if not self._first_observation:
                result = super().reset(mask=mask, seed=seed, reload=reload, **kwargs)
            elif seed is not None or reload or kwargs:
                # The first seeded reset rebuilds the full batch, then slices outputs.
                self._initial_observation_mask = mask
                try:
                    result = self.reload(seed=seed, **kwargs)
                    rebuilt = True
                finally:
                    self._initial_observation_mask = None
            else:
                result = self._read_reset_result(mask)
            self._first_observation = False
        finally:
            self._inside_reset = False
        for recorder in self._recorders:
            recorder.on_reset(self, None if rebuilt else mask, rebuilt=rebuilt, seed=seed)
        return result

    def reload(self, **kwargs):
        if not self._initializing_spaces and not self._inside_reset:
            self._before_reset(kwargs.get("mask"), kwargs.get("mask") is None)
        try:
            result = super().reload(**kwargs)
        except Exception as exc:
            concrete = self.world._composed_world if isinstance(self.world, _ComposedWorld) else self.world
            if concrete is not None and concrete._parity.status != "failed":
                concrete._parity.fail("node_setup", exc)
                exc.build_report = concrete.build_report()
            raise
        if not self._initializing_spaces:
            self._first_observation = False
            if not self._inside_reset:
                mask = kwargs.get("mask")
                for recorder in self._recorders:
                    recorder.on_reset(self, mask, rebuilt=mask is None, seed=kwargs.get("seed"))
        return result

    def step(self, action):
        if not self._recorders:
            return self._step(action)
        completed = False
        try:
            result = self._step(action)
            completed = True
            return result
        finally:
            if not completed:
                for recorder in self._recorders:
                    recorder.abort_step()

    def _step(self, action):
        if self.world.viz.enabled:
            self.world.viz.end_frame()
        copies = [recorder.before_step(self, action) for recorder in self._recorders]
        with self.world.control_interval(self._n_world_substeps, self._update_dt,
                                         defer_targets=self._defer_targets, return_state=self._return_state):
            if self._finish_task is None:
                result = super().step(action)
            else:
                self.node._updates_left = self._n_update_substeps
                self.node._finish_task = self._finish_task
                try:
                    result = super().step(action)
                finally:
                    self.node._finish_task = None
        if self._recorders:
            _recording_boundary((rec.name, rec.after_step, (copy, result)) for rec, copy in zip(self._recorders, copies))
        return result

    def close(self):
        calls = ((rec.name, rec.close_recordings, ()) for rec in self._recorders)
        _recording_boundary(calls, close_world=super().close)


def make_env(world: SimWorld, nodes: Iterable[WorldNode], *, render_mode: str | None = "auto",
             direct_return: bool = True, remote_batching: bool = True,
             fallback_policy: Mapping[str, Mapping[str, object]] | None = None) -> WorldEnv:
    """Build the world and node spaces at the scene control rate without reading observations.

    Following UniEnvPy, a single observation/action node's space and values are
    returned directly by default. Set ``direct_return=False`` to keep node names.
    Pass the initial seed to :func:`make_world` to avoid rebuilding on a seeded first reset.
    A task's ``success`` info remains promoted in either mode.
    Eligible UniEnv remote proxies batch adjacent calls by default. Set
    ``remote_batching=False`` to disable that optimization; simulator hosts
    still use their fused control-interval RPC.
    ``fallback_policy`` replaces the world policy before freeze; omit it to
    keep the policy supplied to :func:`make_world`.
    """
    from ..nodes.native import compose_nodes
    from ..nodes.task import TaskNode

    if fallback_policy is not None:
        if not isinstance(world, _ComposedWorld):
            raise ValueError("fallback_policy requires an open world from make_world")
        world._set_fallback_policy(fallback_policy)
    if isinstance(world, _ComposedWorld):
        matching = world._composed_backends()
    else:
        matching = (world.backend_name, *(world.render_pipeline.renderers if world.render_pipeline else ()))
    accepted, native_report, host_placements = compose_nodes(world, nodes, matching)
    if getattr(world, "hosted_physics", False):
        from ..components.base import Component
        from ..remote.components import is_hosted_safe

        for node in accepted:
            for component in node.get_nodes_by_type(Component):
                if component.role == "physics" and not is_hosted_safe(component):
                    _refuse(WORLD_RULES, "world.component.local_only", f"component/{component.kind}",
                            f"{world.backend_name}: {component.kind} provider is local-only; "
                            "resolve_component(world, kind) selects a hosted provider when available",
                            consumer=world.backend_name, role="physics")
    tasks = [task for node in accepted for task in node.get_nodes_by_type(TaskNode)]
    if len(tasks) > 1:
        raise ValueError("Exactly one TaskNode may own info['success']")
    if isinstance(world, _ComposedWorld):
        world.freeze_scene()
    if host_placements:
        from ..remote.nodes import place_nodes

        try:
            place_nodes(world, host_placements)
        except BaseException:
            world.close()
            raise
        world._host_node_report = [dict(declaration.document(), backend=backend, placement="host")
                                   for declaration, backend in host_placements]
    world._native_node_report = native_report if native_report["nodes"] else None

    # CombinedWorldNode chooses the largest requested period as its control rate.
    # A root clock sets that contract even for passive or empty user node lists.
    clock = WorldNode()
    clock.world, clock.name, clock.control_timestep = world, "_sim_clock", world.scene.control_dt
    for node in accepted:
        if node.control_timestep is not None and node.control_timestep > world.scene.control_dt:
            raise ValueError(f"Node {node.name!r} would change the scene control rate")
    finish_task = next((task.control_step_finished for task in tasks if task.evaluate_at_control_boundary), None)
    node_type = _ControlBoundaryNode if finish_task is not None else CombinedWorldNode
    if accepted:
        combined = node_type("combined", accepted, direct_return=direct_return, render_mode=render_mode, root_node=clock,
                                     promote_keys={"info": ["success"]})
    else:
        combined = CombinedWorldNode("combined", [clock], direct_return=direct_return, render_mode=render_mode,
                                     promote_keys={"info": ["success"]})
    from ..nodes.recording import RecordingNode

    recorders = tuple(combined.get_nodes_by_type(RecordingNode))
    from ..nodes.fusion import fusion_policy

    policies = tuple(map(fusion_policy, accepted))
    defer = all(policy.defer_targets for policy in policies)
    snapshot = bool(recorders) or finish_task is not None or any(policy.reads_state_after_step for policy in policies)
    return _SimWorldEnv(world, combined, recorders, defer_targets=defer, return_state=snapshot,
                        finish_task=finish_task, remote_batching=remote_batching)
