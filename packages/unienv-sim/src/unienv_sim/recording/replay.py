"""State playback, action re-simulation, and the task demonstration gate."""
from __future__ import annotations

from collections.abc import Mapping
from contextlib import nullcontext
from dataclasses import dataclass
import logging

import numpy as np
from unienv_interface.backends import serialize_dtype
from unienv_interface.space import DictSpace, TupleSpace

from ..errors import NativeStateMismatch
from ..scene.contributions import SceneOpenError
from ..state import fields as f
from ..state.compat import check_compatible
from .episode import NP, Episode, EpisodeRef, numpy_tree, singleton_space


def _array_tree(value, backend, device, *, batch):
    if isinstance(value, Mapping):
        return {k: _array_tree(v, backend, device, batch=batch) for k, v in value.items()}
    if isinstance(value, tuple):
        return tuple(_array_tree(v, backend, device, batch=batch) for v in value)
    if value is None or isinstance(value, str):
        return value
    array = np.asarray(value)
    return backend.asarray(array[None, ...] if batch else array, device=device)


def _compatible(source, target):
    report = check_compatible(source, target)
    if not report.ok:
        raise ValueError("Incompatible replay state: " + "; ".join(f"{e.key}: {e.detail}" for e in report.mismatches))


def _writeable(fields, space):
    data = {}
    for entity, values in fields.items():
        if entity not in space.keys():
            continue
        target = space[entity]
        # Even without a target leaf the writer must see deactivated equalities
        # so that it can refuse the frame rather than silently re-engage them.
        data[entity] = {k: v for k, v in values.items() if k == f.COUPLING_ACTIVE or
                        (k in target.keys() and k not in {f.BODY_POSE, f.BODY_TWIST})}
        if f.CONTROLLER in data[entity]:
            controller = {k: v for k, v in values[f.CONTROLLER].items() if k in target[f.CONTROLLER].keys()}
            data[entity][f.CONTROLLER] = controller
    return data


class StateReplay:
    """Write one episode row into a compiled world, without stepping physics.

    Compatibility is checked before the first write and again after any target
    rebuild. The recorded batch size and the target batch size may differ.
    """

    def __init__(self, world, episode, *, env_index=0, restore_render=True, verify_assets=True):
        if not 0 <= env_index < world.batch_size:
            raise IndexError(env_index)
        self._owns_episode = isinstance(episode, EpisodeRef)
        self.episode = Episode(episode) if self._owns_episode else episode
        self.world, self.restore_render = world, restore_render
        mask = np.arange(world.batch_size) == env_index
        self.mask = None if world.batch_size == 1 else world.backend.asarray(mask, device=world.device)
        self._verify_assets, self._checked_handles = verify_assets, None
        try:
            self.preflight()
        except BaseException:
            self.close()
            raise

    def close(self):
        if self._owns_episode:
            self.episode.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def preflight(self):
        if self.episode.metadata.get("canonical") is False:
            raise ValueError("Native-only episode requires NativeReplay with a compiled same-backend world")
        _compatible(self.episode.state_space, singleton_space(self.world.state_space))
        self._check_sources()

    def _check_sources(self):
        if self._verify_assets and self._checked_handles is not self.world.physics_assets:
            from ._asset_fingerprint import physics_mismatches

            for name, detail in physics_mismatches(self.world.physics_assets, self.episode.metadata):
                # The state space was already checked; a different asset is worth a warning, not a refusal.
                logging.getLogger(__name__).warning(
                    "Replay asset %r differs from the recording (canonical content hash): %s", name, detail)
            self._checked_handles = self.world.physics_assets
        self._check_render()

    def _check_render(self):
        snapshot = self.episode.initial
        if self.restore_render and "render" in snapshot:
            packet = _array_tree(snapshot["render"], NP, None, batch=True)
            if self.world.render_pipeline is None:
                self.world._record_masks(packet, self.mask)
                return
            self.world.render_pipeline.validate_render_state(packet, mask=self.mask)

    def seek(self, index):
        self.preflight()
        frame = None if index is None else self.episode.frame(index)
        packet = self.episode.initial if frame is None else frame["state"]
        w = self.world
        physics = _writeable(packet["physics"], w.state_space)
        target = {"physics": _array_tree(physics, w.backend, w.device, batch=True)}
        if self.restore_render and "render" in packet:
            target["render"] = _array_tree(packet["render"], NP, None, batch=True)
        w.write_record_state(target, mask=self.mask)
        return frame


def _check_native_schema(source, target, path="_native"):
    """Unlike portable replay, native state may not omit optional or unknown leaves."""
    if isinstance(source, DictSpace) and isinstance(target, DictSpace):
        if source.keys() == target.keys():
            for key in source.keys():
                _check_native_schema(source[key], target[key], f"{path}.{key}")
            return
    elif not isinstance(source, DictSpace) and not isinstance(target, DictSpace):
        src_dtype, dst_dtype = (serialize_dtype(x.backend, x.dtype) or str(x.dtype) for x in (source, target))
        if source.shape == target.shape and src_dtype == dst_dtype:
            return
    raise NativeStateMismatch("schema", f"Incompatible native replay schema at {path}", path=path)


class NativeReplay(StateReplay):
    """Seek native arrays in a caller-supplied world without stepping or checking scene identity."""

    def preflight(self):
        world = self.world
        try:
            key = (getattr(world, "_native_build_generation", None),
                   getattr(getattr(world, "_controller_state", None), "revision", None))
        except SceneOpenError:
            key = (None, None)  # native_state_space supplies the typed refusal
        if key[0] is not None and world.is_built and getattr(self, "_native_preflight", None) == key:
            return self._native_space
        source = self.episode.buffer.single_space["state"]
        if "native" not in source.keys() or f.NATIVE not in source["native"].keys():
            raise NativeStateMismatch("schema", "Episode has no native L2 recording")
        space = world.native_state_space
        _check_native_schema(source["native"][f.NATIVE], singleton_space(space)[f.NATIVE])
        recorded = self.episode.metadata.get("native_state", {}).get("engine_versions")
        destination = space.metadata.to_dict().get("engine_versions")
        if recorded is not None and recorded != destination:
            logging.getLogger(__name__).warning("Native replay engine versions differ: recorded %s, destination %s",
                                                recorded, destination)
        self._check_render()
        self._native_space, self._native_preflight = space, key
        return space

    def seek(self, index):
        frame = None if index is None else self.episode.frame(index)
        self._restore_packet(self.episode.initial if frame is None else frame["state"])
        return frame

    def _restore_packet(self, packet):
        world = self.world
        space = self.preflight()

        def groups(value, space):
            # HDF5 may omit empty groups. Only restore those declared by the schema.
            if not isinstance(space, DictSpace):
                return _array_tree(value, world.backend, space.device, batch=True)
            if (not isinstance(value, Mapping) or value.keys() - space.keys()
                    or any(k not in value and not isinstance(space[k], DictSpace) for k in space.keys())):
                raise NativeStateMismatch("schema", "Native episode packet does not match its declared schema")
            return {k: groups(value.get(k, {}) if isinstance(space[k], DictSpace) else value[k], space[k])
                    for k in space.keys()}

        target = {"native": groups(packet["native"], space)}
        if self.restore_render and "render" in packet:
            target["render"] = _array_tree(packet["render"], NP, None, batch=True)
        world.write_record_state(target, mask=self.mask)

    def state(self):
        """The selected row's derived portable state on the physics device."""
        return self.world.state(self.mask)


def _action_check(episode, env):
    source = episode.buffer.single_space
    src = source["action"] if "action" in source.keys() else None
    dst = None if env.action_space is None else singleton_space(env.action_space)
    if (src is None) != (dst is None):
        raise ValueError("Episode and target do not both have an action space")
    if src is None:
        return
    if isinstance(src, DictSpace) and isinstance(dst, DictSpace):
        _compatible(src, dst)
    if src != dst:
        # Space equality also checks action semantics (e.g. delta vs absolute),
        # not just the tensor shape. Never silently replay against a new action.
        raise ValueError("Episode action space differs from the target action space")


def _noop(space):
    if space is None:
        return None
    if isinstance(space, DictSpace):
        return {k: _noop(space[k]) for k in space.keys()}
    if isinstance(space, TupleSpace):
        return tuple(_noop(s) for s in space.spaces)
    return space.backend.zeros(space.shape, dtype=space.dtype, device=space.device)


@dataclass(frozen=True)
class ReplayResult:
    success: bool
    steps: int
    terminated: bool
    truncated: bool
    rewards: tuple[float, ...]
    success_trace: tuple[bool, ...]
    state_trace: tuple


def action_replay(env, episode, *, noop=False, noop_action=None, seed=None, restore_render=True):
    """Reset and re-simulate an episode in a one-row task env from its initial packet.

    If zero actions are not a no-op (e.g. absolute joint targets), provide
    ``noop_action(env)`` returning that task's neutral command for each step.
    The caller's factory must reproduce any non-state randomized properties.
    """
    if env.world.batch_size != 1:
        raise ValueError("Action replay requires a one-environment task factory")
    if isinstance(episode, EpisodeRef):
        with Episode(episode) as opened:
            return action_replay(env, opened, noop=noop, noop_action=noop_action, seed=seed, restore_render=restore_render)
    _action_check(episode, env)
    StateReplay(env.world, episode, restore_render=restore_render)  # fail on incompatible spaces before reset
    if seed is None:
        seeds = episode.metadata["seed"]
        seed = seeds.get("reset") if seeds.get("reset") is not None else seeds["world"]
    env.reset(seed=seed)
    StateReplay(env.world, episode, restore_render=restore_render).seek(None)
    if len(episode):
        # The recording can be from a different batch lane or a masked reset.
        saved = episode.frame(0).get("command_latency", {})
        nodes = getattr(env.world, "_latency_nodes", {})
        reports = episode.metadata.get("build_report", {}).get("command_latency", {})
        if reports and all("entity" not in report for report in reports.values()):
            # Legacy streams were keyed by entity and covered every actuator.
            groups = env.world._command_latency
            if any(len(group.nodes) != 1 for group in groups.values()):
                raise ValueError("Legacy command latency replay requires one node per entity")
            nodes = {key: group.nodes[0] for key, group in groups.items()}
        if saved.keys() != nodes.keys() or reports.keys() != nodes.keys():
            raise ValueError("Action replay requires matching CommandLatency nodes")
        for key, node in nodes.items():
            node.replay(saved[key], reports[key], episode.metadata["env_index"])
    rewards, success_trace, states = [], [], []
    terminated = truncated = False
    w = env.world
    for i in range(len(episode)):
        if noop:
            action = noop_action(env) if noop_action is not None else _noop(env.action_space)
        else:
            action = _array_tree(episode.frame(i).get("action"), w.backend, w.device, batch=True)
        _, reward, end, timeout, info = numpy_tree(env.step(action), w.backend)
        if "success" not in info:
            raise ValueError("Task action replay requires info['success']")
        rewards.append(float(reward[0]))
        success_trace.append(bool(info["success"][0]))
        states.append(numpy_tree(w.record_state(level="L0", include_render=False)["physics"], w.backend))
        terminated, truncated = bool(end[0]), bool(timeout[0])
        if terminated or truncated:
            break
    return ReplayResult(any(success_trace), len(rewards), terminated, truncated, tuple(rewards),
                        tuple(success_trace), tuple(states))


def _agree(a, b, *, atol, rtol):
    def close(x, y):
        if isinstance(x, Mapping):
            return x.keys() == y.keys() and all(close(x[k], y[k]) for k in x)
        if isinstance(x, tuple):
            return len(x) == len(y) and all(close(u, v) for u, v in zip(x, y))
        return bool(np.allclose(x, y, atol=atol, rtol=rtol, equal_nan=True))

    return (a.terminated, a.truncated, a.success_trace) == (b.terminated, b.truncated, b.success_trace) and close(
        (a.rewards, a.state_trace), (b.rewards, b.state_trace))


@dataclass(frozen=True)
class ReplayGateResult:
    passed: bool
    demonstrations: int
    success_rate: float
    noop_success_rate: float
    repeated_agreement: bool
    threshold: float


def replay_gate(make_task_env, episodes, *, threshold=.8, noop_action=None, atol=1e-6, rtol=1e-5):
    """Evaluate independent replay/replay/no-op runs per demo on its source backend.

    ``make_task_env(episode)`` must create a fresh, unrecorded task env. Both
    demo runs must agree; the no-op policy must not achieve success on any demo.
    """
    episodes = list(episodes)
    if not episodes or not 0 < threshold <= 1 or not np.isfinite([atol, rtol]).all() or min(atol, rtol) < 0:
        raise ValueError("Need demonstrations, 0 < threshold <= 1 and finite nonnegative tolerances")

    def run(ep, noop):
        env = make_task_env(ep)
        try:
            if env.world.backend_name != ep.metadata["backends"]["physics"]:
                raise ValueError("Replay gate must run on the demonstrations' source physics backend")
            if noop and env.action_space is not None and noop_action is None:
                raise ValueError("Provide noop_action(env) for an actionful task; a zero action may change the task")
            return action_replay(env, ep, noop=noop, noop_action=noop_action)
        finally:
            env.close()

    success = negative = 0
    agreement = True
    for source in episodes:
        with Episode(source) if isinstance(source, EpisodeRef) else nullcontext(source) as ep:
            a, b, no_op = run(ep, False), run(ep, False), run(ep, True)
        success += a.success
        negative += no_op.success
        agreement &= _agree(a, b, atol=atol, rtol=rtol)
    rate, noop_rate = success / len(episodes), negative / len(episodes)
    return ReplayGateResult(rate >= threshold and not negative and agreement, len(episodes), rate, noop_rate,
                            agreement, threshold)
