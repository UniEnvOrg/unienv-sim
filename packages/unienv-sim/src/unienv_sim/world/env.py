"""Build UniEnv node spaces and sequence simulator lifecycle hooks."""
from __future__ import annotations

from collections.abc import Iterable, Mapping

from unienv_interface.world import CombinedWorldNode, WorldEnv, WorldNode

from .build_report import WORLD_RULES
from ._compose import _refuse
from ._composed import _ComposedWorld
from .sim_world import SimWorld


class _ControlBoundaryNode(CombinedWorldNode):
    """Flush mapped commands before physics and finish an opted-in task after the final sub-update."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        pre = super().get_priority_order("pre_step")
        self._flush_priority = pre[-1] - 1 if pre else 0
        self._pre_order = [*pre, self._flush_priority]
        self.latencies = ()
        post = super().get_priority_order("post_step")
        # Append a separate marker without changing child priorities or their
        # update-frequency counters. WorldEnv dispatches it after every update.
        self._boundary_priority = post[-1] - 1 if post else 0
        self._post_order = [*post, self._boundary_priority]
        self._finish_task = None
        self._updates_left = 0

    def after_reload(self, *, priority=0, mask=None):
        # Resolve scopes together before CommandLatency.after_reload draws jitter.
        if mask is None:
            for group in self.latencies:
                if priority in group.nodes[0].after_reload_priorities:
                    group.bind()
        super().after_reload(priority=priority, mask=mask)

    def pre_environment_step(self, dt, *, priority=0):
        if priority != self._flush_priority:
            return super().pre_environment_step(dt, priority=priority)
        for latency in self.latencies:
            latency.flush()

    def get_priority_order(self, phase):
        if phase == "pre_step" and self.latencies:
            return self._pre_order
        return self._post_order if phase == "post_step" else super().get_priority_order(phase)

    def post_environment_step(self, dt, *, priority=0):
        if priority != self._boundary_priority:
            return super().post_environment_step(dt, priority=priority)
        if self._finish_task is not None:
            self._updates_left -= 1
            if self._updates_left == 0:
                finish, self._finish_task = self._finish_task, None
                finish()


class _SimWorldEnv(WorldEnv):
    def __init__(self, world, node, recorders=(), *, defer_targets=False, return_state=False, finish_task=None,
                 remote_batching=True):
        super().__init__(world, node, remote_batching=remote_batching)
        self._latencies = tuple(world._command_latency.values())
        self._recorders = recorders
        self._finish_task = finish_task
        self._defer_targets, self._return_state = defer_targets, return_state
        self._inside_reset = False
        self._initializing_spaces = True
        self._first_observation = True
        self._initial_observation_mask = None
        try:
            if self._latencies and self._n_update_substeps != 1:
                raise ValueError("CommandLatency requires one update per control interval")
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

    def reset(self, *, mask=None, seed=None, reload=False, **kwargs):
        rebuilt = reload and mask is None
        first_rebuild = self._first_observation and (seed is not None or reload or bool(kwargs))
        for recorder in self._recorders:
            recorder.before_reset(None if first_rebuild else mask)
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
        from ..nodes._link_poses import share_link_fk

        if not self._initializing_spaces and not self._inside_reset:
            for recorder in self._recorders:
                recorder.before_reset(kwargs.get("mask"))
        try:
            result = super().reload(**kwargs)
            self._link_fk = share_link_fk(self.node)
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
        with self.world.control_interval(self._n_world_substeps, self._update_dt, fold=True,
                                         defer_targets=self._defer_targets, return_state=self._return_state):
            for latency in self._latencies:
                latency.begin()
            if self._finish_task is not None:
                self.node._updates_left = self._n_update_substeps
                self.node._finish_task = self._finish_task
            # Only share fallback FK within this step. Standalone observations
            # may receive mutable, user-constructed snapshots.
            for fk in self._link_fk:
                fk.cache = ()
            try:
                result = super().step(action)
            finally:
                for fk in self._link_fk:
                    fk.cache = None
                if self._finish_task is not None:
                    self.node._finish_task = None
                for latency in self._latencies:
                    latency.collecting = False
        for recorder, recorded_action in zip(self._recorders, copies):
            recorder.after_step(recorded_action, result)
        return result

    def close(self):
        try:
            for recorder in self._recorders:
                recorder.close_recordings()
        finally:
            super().close()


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
    from ..nodes.latency import CommandLatency, _LatencyGroup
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
    latencies = tuple(delay for node in accepted for delay in node.get_nodes_by_type(CommandLatency))
    by_entity = {}
    by_name = {}
    for delay in latencies:
        if delay.name in by_name:
            raise ValueError(f"Duplicate CommandLatency node name {delay.name!r}; pass a unique name= to each node")
        by_name[delay.name] = delay
        by_entity.setdefault(delay.entity, []).append(delay)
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
    node_type = _ControlBoundaryNode if latencies or finish_task is not None else CombinedWorldNode
    if accepted:
        combined = node_type("combined", accepted, direct_return=direct_return, render_mode=render_mode, root_node=clock,
                                     promote_keys={"info": ["success"]})
    else:
        combined = CombinedWorldNode("combined", [clock], direct_return=direct_return, render_mode=render_mode,
                                     promote_keys={"info": ["success"]})
    from ..nodes.recording import RecordingNode

    world._latency_nodes = by_name
    world._command_latency = {key: _LatencyGroup(world, key, members) for key, members in by_entity.items()}
    if latencies:
        combined.latencies = tuple(world._command_latency.values())
    recorders = tuple(combined.get_nodes_by_type(RecordingNode))
    from ..nodes.fusion import fusion_policy

    policies = tuple(map(fusion_policy, accepted))
    defer = all(policy.defer_targets for policy in policies)
    snapshot = bool(recorders) or finish_task is not None or any(policy.reads_state_after_step for policy in policies)
    return _SimWorldEnv(world, combined, recorders, defer_targets=defer, return_state=snapshot,
                        finish_task=finish_task, remote_batching=remote_batching)
