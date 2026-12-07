"""Passive environment node recording complete per-environment episodes."""
from __future__ import annotations

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from uuid import uuid4

import numpy as np
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace, TextSpace
from unienv_interface.world import WorldNode

from ..recording.episode import (NP, SCHEMA_VERSION, Episode, json_text, numpy_tree, plain, recording_snapshot, row, row_info,
                                 singleton_space, storage_packet, storage_space)


def _asset_record(handle):
    from ..assets._resources import fingerprint
    from ..assets.ir import _file_hash

    ir = handle.ir
    selection = getattr(handle, "provenance", None)
    # Do not trigger new exports solely for a recording. Capture the paths and
    # hashes already resolved by this consumer, including ordinary single sources.
    artifacts = []
    for (target, proxy), entry in getattr(handle, "_results", {}).items():
        result = entry[0] if isinstance(entry, tuple) else entry
        artifacts.append({"target": target, "proxy": proxy, "path": result.path,
                          "files": [{"path": path, "sha256": _file_hash(path)} for path in result.files if path.is_file()]})
    source_path = getattr(handle, "source_path", None) or (Path(ir.provenance.source_path) if ir.provenance is not None else None)
    source_hash = _file_hash(source_path) if source_path is not None and source_path.is_file() else None
    return {"ir_hash": ir.content_hash(), "content_hash": fingerprint(ir), "source": plain(ir.provenance.__dict__)
            if ir.provenance is not None else None,
            "source_key": getattr(handle, "source_key", None), "source_path": source_path, "source_sha256": source_hash,
            "verbatim": getattr(handle, "_used_native", None), "artifacts": artifacts,
            "selection": selection.to_metadata() if selection is not None else None}


def _build_metadata(world):
    from .. import __version__
    from ..assets._cache import simulator_versions
    from ..plugins import backends

    pipe = world.render_pipeline
    renderers = pipe.renderers if pipe is not None else {}
    roles = {"physics": world.backend_name, "render": list(renderers)}
    installed = backends()
    versions = {}
    for key, instance in {**renderers, world.backend_name: world}.items():
        package = installed[key].distribution if key in installed else None
        try:
            plugin = version(package) if package else None
        except PackageNotFoundError:
            plugin = None
        versions[key] = {"plugin": package, "version": plugin,
                         "simulator": getattr(instance, "_target_versions", None) or simulator_versions(key),
                         "graphics": getattr(instance, "graphics_paths", {})}
    manifests = {"physics": {name: _asset_record(handle) for name, handle in world.physics_assets.items()}}
    if pipe is not None:
        manifests["render"] = {f"{backend}.{variant}": {name: _asset_record(h) for name, h in assets.items()}
                               for backend, variants in pipe._asset_variants.items() for variant, assets in variants.items()}
        for backend, (_, visual) in pipe._assets.items():
            if not any(key.startswith(f"{backend}.") for key in manifests["render"]):
                manifests["render"][backend] = {name: _asset_record(handle) for name, handle in visual.items()}
    build_report = world.build_report()
    scene = world.recorded_scene(build_report=build_report)
    return {"schema_version": SCHEMA_VERSION, "scene": scene.to_dict(), "core_version": __version__,
            "backends": roles, "backend_versions": versions, "build_report": build_report,
            "asset_selections": world.asset_report(), "assets": manifests, "slot_modes": world.slot_modes,
            "lighting": pipe.lighting_report() if pipe else {},
            "timing": {"control_dt": scene.control_dt, "world_dt": world.world_timestep}, "owners": scene.owners}


class RecordingNode(WorldNode):
    """Record post-action steps and the initial packet, one UniEnv buffer per env episode.

    ``observations`` selects non-image observations (all, none, or top-level
    keys); ``video`` selects RGB camera names. RGB is never requested otherwise.
    Use ``include_render=True`` when runtime edits will be made after reset even
    though none of the authored specs has ``runtime_control=True``.
    """

    def __init__(self, world, name="recording", *, directory, mask=None, level="L1", observations=False,
                 video=(), include_render=None, task="", background_io=False):
        if level not in {"L0", "L1"}:
            raise ValueError("Recording level must be L0 or L1")
        self.world, self.name = world, name
        self.directory, self.mask, self.level = Path(directory), mask, level
        self.video = (video,) if isinstance(video, str) else tuple(dict.fromkeys(video))
        self.observations, self.include_render, self.task = observations, include_render, task
        self.episodes = []
        self._active, self._finished = {}, set()
        self._metadata = None
        self.background_io = background_io
        self._writer, self._pending_writes = None, deque()

    def _observation_schema(self, env):
        def keep(space):
            if isinstance(space, DictSpace):
                fields = {key: child for key in space.keys() if (child := keep(space[key])) is not None}
                return DictSpace(NP, fields, metadata=space.metadata) if fields else None
            return None if space.metadata.get("kind") in {"image", "depth", "segmentation", "normals"} else space

        if not self.observations or env.observation_space is None:
            return None
        space = env.observation_space
        if self.observations is not True:
            keys = (self.observations,) if isinstance(self.observations, str) else self.observations
            if not isinstance(space, DictSpace) or set(keys) - set(space.keys()):
                raise ValueError("Recording observations must select existing top-level observation keys")
            space = DictSpace(space.backend, {k: space[k] for k in keys}, device=space.device)
        return None if (subset := keep(space)) is None else singleton_space(subset)

    def _begin(self, env, ids, *, reset_seed=None):
        if not ids:
            return
        w = self.world
        if self._metadata is None:
            self._metadata = _build_metadata(w)
        # Save sampled camera/light values even when static during a rollout:
        # per-row reset draws cannot be recovered from the world seed alone.
        include = w.render_pipeline is not None and bool(w.scene.cameras) if self.include_render is None else self.include_render
        packet = storage_packet(numpy_tree(w.record_state(level=self.level, include_render=include), w.backend))
        phase = w.sampled_scene().values
        state_space = singleton_space(storage_space(w.record_state_space(level=self.level, include_render=include)))
        step = {"state": state_space, "info": TextSpace(NP, 16384), "success": BinarySpace(NP, shape=()),
                "terminated": BinarySpace(NP, shape=()), "truncated": BinarySpace(NP, shape=()), "reward": BoxSpace(NP, shape=(), dtype=NP.float64, low=-np.inf, high=np.inf)}
        if env.action_space is not None:
            step["action"] = singleton_space(env.action_space)
        if (space := self._observation_schema(env)) is not None:
            step["observation"] = space
        if self.video:
            fps = round(1 / w.scene.control_dt)
            if fps < 1 or not np.isclose(fps * w.scene.control_dt, 1):
                raise ValueError("Recording video requires an integer control frame rate")
            cameras = {c.name: c for c in w.scene.cameras}
            for name in self.video:
                if name not in cameras or "rgb" not in cameras[name].outputs:
                    raise ValueError(f"Recording video camera {name!r} must request rgb")
                if any(size % 2 for size in cameras[name].resolution):
                    raise ValueError(f"Recording video camera {name!r} requires even resolution")
                allowed = w.render_pipeline.output_metadata(name, "rgb")["render_env_ids"]
                if set(ids) - set(allowed):
                    raise ValueError(f"Recording video camera {name!r} does not render all recorded rows")
            step["video"] = DictSpace(NP, {name: BoxSpace(NP, shape=(*cameras[name].resolution[::-1], 3), dtype=NP.uint8,
                                                        low=0, high=255, metadata={"kind": "image", "layout": "HWC"})
                                            for name in self.video})
        step_space = DictSpace(NP, step)
        for i in ids:
            path = self.directory / f"env-{i}-{uuid4().hex}"
            seeds = {"world": w.sampler.seed, "reset": reset_seed, "stream_key": int(w.sampler._seeds[i]),
                     "simulator_env": w.sampler.env_seed(i), "simulator_global": w.sampler.global_seed,
                     "phase_counters": w.sampler._counts[:, i].tolist()}
            sampled = row(phase, i)
            meta = {**self._metadata, "env_index": i, "source_batch_size": w.batch_size, "seed": seeds,
                    "sampled_scene": sampled, "level": self.level, "task": self.task, "video": list(self.video)}
            episode_space = DictSpace(NP, {"episode_index": BoxSpace(NP, shape=(), dtype=NP.int64, low=0, high=np.iinfo(np.int64).max),
                                           "manifest": TextSpace(NP, len(json_text(meta)) + 1024), "initial": state_space})
            self._active[i] = dict(buffer=None, path=path, metadata=meta, initial=row(packet, i),
                                   step_space=step_space, episode_space=episode_space, success=False, reward=0., render=include)

    def _before_step(self, env, action):
        ids = [int(i) for i in self.world._ids(self.mask) if i not in self._active and i not in self._finished]
        self._begin(env, ids)
        return numpy_tree(action, self.world.backend) if self._active else None

    def _reset(self, env, mask, *, rebuilt=False, seed=None):
        if rebuilt:
            self._metadata = None
        ids = sorted(set(self.world._ids(self.mask)) & set(self.world._ids(mask)))
        for i in ids:
            self._finish(i, "reload" if rebuilt else "reset")
            self._finished.discard(i)
        self._begin(env, list(map(int, ids)), reset_seed=seed)

    def _step(self, action, result):
        if not self._active:
            return
        w = self.world
        obs, reward, terminated, truncated, info = result

        def selected(space, value):
            if isinstance(space, DictSpace):
                return {key: selected(space[key], value[key]) for key in space.keys()}
            return value

        observation = next(iter(self._active.values()))["step_space"]
        obs = selected(observation["observation"], obs) if "observation" in observation.keys() else None
        ids = np.array(sorted(self._active), dtype=np.intp)
        valid = np.zeros(w.batch_size, dtype=bool)
        valid[ids] = True
        packets, positions = {}, {}
        for include in {a["render"] for a in self._active.values()}:
            selected_ids = [i for i in ids if self._active[i]["render"] == include]
            positions.update((i, j) for j, i in enumerate(selected_ids))
            mask = None
            if len(selected_ids) != w.batch_size:
                mask = np.zeros(w.batch_size, dtype=bool)
                mask[selected_ids] = True
            packets[include] = storage_packet(w.record_state(mask=mask, level=self.level, include_render=include))
        rgb = {}
        if self.video:
            frames, _ = w.render_pipeline._render({name: {"rgb"} for name in self.video}, mask=valid)
            rgb = {name: frames[name]["rgb"] for name in self.video}
        obs, reward, terminated, truncated, info, packets, rgb = recording_snapshot(
            (obs, reward, terminated, truncated, info, packets, rgb), w.backend)
        video_rows = {i: j for j, i in enumerate(ids)} if self.video else {}

        writes, finished = [], []
        for i, active in list(self._active.items()):
            event = row_info(info, i, w.batch_size)
            success = bool(event.get("success", False))
            end, timeout = bool(row(terminated, i)), bool(row(truncated, i))
            r = float(row(reward, i))
            text = json_text(event)
            if len(text) > 16384:
                raise ValueError("Recording step info exceeds 16384 JSON characters")
            frame = {"state": row(packets[active["render"]], positions[i]), "info": text, "success": success,
                     "reward": r, "terminated": end, "truncated": timeout}
            fields = active["step_space"].keys()
            if "action" in fields:
                frame["action"] = row(action, i)
            if "observation" in fields:
                frame["observation"] = row(obs, i)
            if self.video:
                frame["video"] = row(rgb, video_rows[i])
            writes.append((active, frame))
            active["success"] |= success
            active["reward"] += r
            if end or timeout:
                finished.append((i, "terminated" if end else "truncated"))
        if self.background_io:
            if self._writer is None:
                self._writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="unienv-record")
            # Retain at most two ready-to-write batches, even if storage is
            # slow or video makes each snapshot large.
            while self._pending_writes and (len(self._pending_writes) >= 2 or self._pending_writes[0].done()):
                self._pending_writes.popleft().result()
            self._pending_writes.append(self._writer.submit(self._append, writes))
        else:
            self._append(writes)
        for i, reason in finished:
            self._finish(i, reason)

    @classmethod
    def _append(cls, writes):
        for active, frame in writes:
            if active["buffer"] is None:
                active["buffer"] = cls._open_buffer(active)
            active["buffer"].append(frame)

    def _drain(self):
        while self._pending_writes:
            self._pending_writes.popleft().result()

    @staticmethod
    def _open_buffer(active):
        from unienv_data.replay_buffer import ReplayBuffer
        from unienv_data.storages.hdf5 import HDF5Storage

        return ReplayBuffer.create(HDF5Storage, active["step_space"], cache_path=active["path"], capacity=None,
                                   compression="lzf", episode_space=active["episode_space"],
                                   episode_storage_cls=HDF5Storage, episode_capacity=1)

    def _finish(self, i, reason):
        self._drain()
        active = self._active.pop(i, None)
        if active is None:
            return
        buffer = active["buffer"]
        self._finished.add(i)
        if buffer is None:
            return
        count = len(buffer)
        try:
            if count:
                outcome = {"reason": reason, "success": active["success"], "return": active["reward"], "steps": count}
                buffer.mark_segment_end(episode_data={"episode_index": i, "manifest": json_text({**active["metadata"], "outcome": outcome}),
                                                      "initial": active["initial"]})
                buffer.dumps(active["path"])
        finally:
            buffer.close()
        if count:
            self.episodes.append(active["path"])
            if self.video:
                from ..recording.episode import export_lerobot

                with Episode(active["path"]) as episode:
                    export_lerobot([episode], active["path"] / "video", features={f"observation.images.{name}": ("video", name)
                                                                                  for name in self.video})

    def _close_episodes(self):
        try:
            for i in list(self._active):
                self._finish(i, "closed")
        finally:
            if self._writer is not None:
                self._writer.shutdown(wait=True)
                self._writer = None
            # If a write failed, close (but do not publish) unfinished buffers.
            for active in self._active.values():
                if active["buffer"] is not None:
                    active["buffer"].close()
            self._pending_writes.clear()
            self._active.clear()
