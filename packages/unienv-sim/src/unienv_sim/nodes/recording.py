"""Passive environment node recording complete per-environment episodes."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from time import monotonic
from uuid import uuid4
import warnings

import numpy as np
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace, TextSpace
from unienv_interface.space.space_utils.metadata_utils import spaces_equal_with_metadata
from unienv_interface.world import WorldNode

from ..errors import PhysicsFaultError
from ..recording.episode import (
    NP,
    SCHEMA_VERSION,
    EpisodeRef,
    Extras,
    json_text,
    numpy_tree,
    plain,
    row,
    row_info,
    singleton_space,
    storage_packet,
    storage_space,
)
from ..state.arrays import to_numpy


def _asset_record(handle, *, canonical=True, physics=False):
    from ..assets._resources import fingerprint, portable_fingerprint
    from ..assets.ir import file_hash

    # Backend-specific collision variants (including composed part sources)
    # describe a realization, not the portable identity of the physics asset.
    ir = handle.canonical_ir if canonical and physics else handle.ir
    selection = getattr(handle, "provenance", None)
    # Native-only provenance does not hash the source, canonical geometry, or
    # exported model. Preserve these checks for portable playback.
    def artifact_file(path):
        return {"path": path, **({"sha256": file_hash(path)} if canonical else {})}

    # Do not trigger new exports solely for a recording.
    artifacts = []
    for target, proxy, result in handle.cached_artifacts() if hasattr(handle, "cached_artifacts") else ():
        artifacts.append({"target": target, "proxy": proxy, "path": result.path,
                          "files": [artifact_file(path) for path in result.files if path.is_file()]})
    source_path = getattr(handle, "source_path", None) or (Path(ir.provenance.source_path) if ir.provenance is not None else None)
    hashes = {"ir_hash": ir.content_hash(), "content_hash": fingerprint(ir),
              "portable_hash": portable_fingerprint(ir),
              "source_sha256": file_hash(source_path) if source_path is not None and source_path.is_file() else None
              } if canonical else {}
    if canonical and physics:
        hashes["hash_basis"] = "canonical"
    return {**hashes, "source": plain(ir.provenance.__dict__) if ir.provenance is not None else None,
            "source_key": getattr(handle, "source_key", None), "source_path": source_path,
            "verbatim": getattr(handle, "used_native", None), "artifacts": artifacts,
            "selection": selection.to_metadata() if selection is not None else None}


def _build_metadata(world, *, canonical):
    from .. import __version__
    from ..assets.export_cache import simulator_versions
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
    def record_asset(handle):
        return _asset_record(handle, canonical=canonical)

    manifests = {"physics": {name: _asset_record(handle, canonical=canonical, physics=True)
                             for name, handle in world.physics_assets.items()}}
    if pipe is not None:
        manifests["render"] = pipe.asset_manifests(record_asset)
    build_report = world.build_report()
    scene = world.recorded_scene(build_report=build_report)
    return {"schema_version": SCHEMA_VERSION, "scene": scene.to_dict(), "core_version": __version__,
            "backends": roles, "backend_versions": versions, "build_report": build_report,
            "asset_selections": world.asset_report(), "assets": manifests, "slot_modes": world.slot_modes,
            "lighting": pipe.lighting_report() if pipe else {},
            "timing": {"control_dt": scene.control_dt, "world_dt": world.world_timestep}, "owners": scene.owners}


def _batch(space, values, *, lanes=None, ids=None):
    """Select declared fields and scatter packed world rows to permanent lanes."""
    if isinstance(space, DictSpace):
        return {key: _batch(space[key], values[key], lanes=lanes, ids=ids) for key in space.keys()}
    values = np.asarray(to_numpy(values), dtype=space.dtype)
    if ids is None or len(ids) == lanes:
        return values
    dense = np.zeros((lanes, *space.shape), dtype=space.dtype)
    dense[ids] = values
    return dense


def _zeros(space, n):
    if isinstance(space, DictSpace):
        return {key: _zeros(space[key], n) for key in space.keys()}
    if isinstance(space, TextSpace):
        return np.full(n, "", object)
    return np.zeros((n, *space.shape), space.dtype)


def _extras_batch(space, values, n, backend, path="extras"):
    """Validate before physics runs (or a lane is decided), and snapshot caller arrays."""
    if isinstance(space, DictSpace):
        if not isinstance(values, Mapping) or set(values) != set(space.keys()):
            raise ValueError(f"{path} requires keys {list(space.keys())}")
        return {key: _extras_batch(space[key], values[key], n, backend, f"{path}.{key}") for key in space.keys()}
    if isinstance(space, TextSpace):
        values = np.asarray(values, object)
        if values.shape != (n,) or not all(space.contains(v) and "\0" not in v for v in values):
            raise ValueError(f"{path} requires {n} strings within the declared TextSpace without embedded NULs")
    else:
        if backend.is_backendarray(values):
            values = to_numpy(values, backend=backend)
        elif hasattr(values, "__dlpack__"):
            # A policy can use a different backend than the world.
            values = to_numpy(values)
        if not isinstance(values, np.ndarray) or values.dtype != space.dtype or values.shape != (n, *space.shape):
            raise ValueError(f"{path} requires an array of shape {(n, *space.shape)} and dtype {space.dtype}")
    return values.copy()


def _update_initial(initial, packet, ids):
    for key, value in packet.items():
        if isinstance(value, dict):
            _update_initial(initial[key], value, ids)
        else:
            initial[key][ids] = value[ids]


class RecordingNode(WorldNode):
    """Record post-action steps and the initial packet, one dataset per step schema.

    ``observations`` selects non-image observations (all, none, or top-level
    keys); ``video`` selects RGB camera names. RGB is never requested otherwise.
    Use ``include_render=True`` when runtime edits will be made after reset even
    though none of the authored specs has ``runtime_control=True``. Ended
    episodes become readable at the next save or close. Set either save
    interval to ``None`` to disable that trigger. ``physics_faults`` checks
    each finishing lane: discard faulty episodes and raise (default), discard
    and warn ("discard"), or publish them with labels ("record").
    """

    interval_fusable = True

    def __init__(self, world, name="recording", *, directory, mask=None, level="L1", canonical=True, observations=False,
                 video=(), include_render=None, task="", save_steps=1000, save_seconds=60,
                 extras: Extras | None = None, strict=False, episode_decision="auto", physics_faults="raise"):
        self._writer = None
        if level not in {"L0", "L1", "L2"}:
            raise ValueError("Recording level must be L0, L1 or L2")
        if not canonical and level != "L2":
            raise ValueError("canonical=False requires recording level L2")
        self.world, self.name = world, name
        self.directory, self.mask, self.level = Path(directory), mask, level
        self.canonical = canonical
        self.video = (video,) if isinstance(video, str) else tuple(dict.fromkeys(video))
        self.observations, self.include_render, self.task = observations, include_render, task
        if save_steps is not None and (not isinstance(save_steps, int) or save_steps <= 0):
            raise ValueError("save_steps must be a positive integer or None")
        if save_seconds is not None and (not np.isfinite(save_seconds) or save_seconds <= 0):
            raise ValueError("save_seconds must be positive or None")
        self.save_steps, self.save_seconds = save_steps, save_seconds
        if episode_decision not in ("auto", "manual"):
            raise ValueError("episode_decision must be 'auto' or 'manual'")
        if extras is not None and not isinstance(extras, Extras):
            raise TypeError("extras must be an Extras schema")
        if physics_faults not in ("raise", "record", "discard"):
            raise ValueError("physics_faults must be 'raise', 'record' or 'discard'")
        self.physics_faults = physics_faults
        self.episode_decision = episode_decision
        self.extras, self.strict = extras or Extras(), strict
        self._staged = None
        self.episodes: list[EpisodeRef] = []
        self._metadata = None
        self._started = False

    def _observation_schema(self, env):
        def keep(space):
            if isinstance(space, DictSpace):
                fields = {key: child for key in space.keys() if (child := keep(space[key])) is not None}
                # Filtering does not change the backend of the surviving leaves.
                # Convert the finished subtree in singleton_space below.
                return DictSpace(space.backend, fields, device=space.device, metadata=space.metadata) if fields else None
            return None if space.metadata.get("kind") in {"image", "depth", "segmentation", "normals", "position"} else space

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
        if not len(ids):
            return
        w = self.world
        # Save sampled camera/light values even when static during a rollout:
        # per-row reset draws cannot be recovered from the world seed alone.
        include = w.render_pipeline is not None and bool(w.scene.cameras) if self.include_render is None else self.include_render
        schema = w.record_state_space(level=self.level, canonical=self.canonical, include_render=include)
        native_metadata = schema["native"].metadata.to_dict() if self.level == "L2" else None
        if native_metadata and native_metadata.get("whole_batch") and w.batch_size != 1:
            from ..errors import unsupported
            from ..world.build_report import WORLD_RULES

            raise unsupported(WORLD_RULES, "world.native.batch_checkpoint", "physics/native_batch_checkpoint",
                              f"{w.backend_name}: per-environment L2 recording cannot split a whole-batch checkpoint; "
                              "record one environment, use L1, or capture the batch with native_state()",
                              consumer=f"{w.backend_name}:physics", role="physics")
        if self._metadata is None:
            self._metadata = _build_metadata(w, canonical=self.canonical)
        packet = storage_packet(numpy_tree(w.record_state(level=self.level, canonical=self.canonical, include_render=include), w.backend))
        phase = w.sampled_scene().values
        state_space = singleton_space(storage_space(schema))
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
        if self.extras.step is not None:
            step["extras"] = self.extras.step
        step_space = DictSpace(NP, step)
        record = {
            "episode_index": BoxSpace(NP, shape=(), dtype=NP.int64, low=0, high=np.iinfo(np.int64).max),
            "manifest": TextSpace(NP, np.iinfo(np.int32).max), "initial": state_space,
        }
        if self.extras.episode is not None:
            record["extras"] = self.extras.episode
        episode_space = DictSpace(NP, record)
        if self._writer is not None and not spaces_equal_with_metadata(self._writer.single_space, step_space):
            self._close_dataset()
        packet = _batch(state_space, packet)
        if self._writer is None:
            self._open_dataset(step_space, episode_space)
            self._initial = packet
        else:
            _update_initial(self._initial, packet, ids)
        self._render = include
        self._active[ids] = True
        self._reasons[ids] = "accepted"
        for i in ids.tolist():
            seeds = {"world": w.sampler.seed, "reset": reset_seed, "stream_key": int(w.sampler._seeds[i]),
                     "simulator_env": w.sampler.env_seed(i), "simulator_global": w.sampler.global_seed,
                     "phase_counters": w.sampler._counts[:, i].tolist()}
            sampled = row(phase, i)
            meta = {**self._metadata, "env_index": i, "source_batch_size": w.batch_size, "seed": seeds,
                    "sampled_scene": sampled, "level": self.level, "task": self.task, "video": list(self.video)}
            if native_metadata is not None:
                meta["canonical"] = self.canonical
                meta["native_state"] = native_metadata
            self._manifests[i] = json_text(meta)

    def _open_dataset(self, step_space, episode_space):
        try:
            from unienv_data.replay_buffer import BatchedReplayBuffer
        except ImportError as exc:
            raise ImportError("RecordingNode requires UniEnvPy main 0cada555f or later (BatchedReplayBuffer)") from exc
        from unienv_data.storages.hdf5 import HDF5Storage

        n = self.world.batch_size
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = self.directory / f"run-{stamp}-{uuid4().hex[:8]}"
        self._writer = BatchedReplayBuffer.create(
            HDF5Storage, step_space, lanes=n, cache_path=path, text="vlen",
            episode_space=episode_space, episode_storage_cls=HDF5Storage, episode_storage_kwargs={"text": "vlen"},
        )
        self._active = np.zeros(n, bool)
        self._manifests = np.empty(n, object)
        self._reasons = np.empty(n, object)
        self._success = np.zeros(n, bool)
        self._returns = np.zeros(n, np.float64)
        self._lengths = np.zeros(n, np.int64)
        self._since_save, self._last_save = 0, monotonic()

    def stage(self, extras):
        """Supply a full-world batch of declared step extras for exactly the next step."""
        if self.extras.step is None:
            raise ValueError("Declare Extras(step=...) before staging")
        if self._staged is not None:
            raise RuntimeError("Step extras already staged; call clear_staged() to replace them")
        self._staged = _extras_batch(self.extras.step, extras, self.world.batch_size, self.world.backend)

    def clear_staged(self):
        """Cancel a pending step payload."""
        self._staged = None

    def abort_step(self):
        self.clear_staged()

    def before_reset(self, mask, rebuilt=False):
        """Decide open lanes while the world still has their fault flags."""
        if self._writer is None:
            return
        ids = self.world.env_ids(mask)
        if self.episode_decision == "manual":
            pending = ids[self._lengths[ids] > 0]
            if len(pending):
                raise RuntimeError(f"Accept or discard undecided lanes {pending.tolist()} before reset or reload")
        else:
            self._finish(ids, "reload" if rebuilt else "reset")

    def _decision_lanes(self, lanes):
        if self.episode_decision != "manual":
            raise RuntimeError("accept/discard require episode_decision='manual'")
        ids = np.asarray(list(lanes))
        if not ids.size:
            return np.empty(0, np.int64)
        if (ids.ndim != 1 or ids.dtype.kind not in "iu" or np.unique(ids).size != len(ids)
                or np.any(ids < 0) or np.any(ids >= self.world.batch_size)):
            raise ValueError("Expected distinct, in-range lane indices")
        if self._writer is None or np.any(self._lengths[ids] == 0):
            raise ValueError("Each lane must have an undecided episode with at least one step")
        return ids

    def accept(self, lanes, records=None):
        """End all requested episodes in lane-list order, even when a faulty subset raises."""
        ids = self._decision_lanes(lanes)
        if self.extras.episode is not None:
            records = _extras_batch(self.extras.episode, records, len(ids), self.world.backend)
        elif records is not None:
            raise ValueError("Declare Extras(episode=...) before supplying records")
        if len(ids):
            self._finish(ids, self._reasons[ids], records)

    def discard(self, lanes):
        """Drop undecided episodes without publishing their rows."""
        ids = self._decision_lanes(lanes)
        if len(ids):
            self._drop(ids)
            self.world.acknowledge_physics_faults(self._lane_mask(ids))

    def _lane_mask(self, ids):
        mask = np.zeros(self.world.batch_size, bool)
        mask[ids] = True
        return mask

    def _drop(self, ids):
        self._writer.discard_episodes(ids)
        self._clear_lanes(ids)

    def before_step(self, env, action):
        """Capture the action before the solver runs, even if the caller reuses it."""
        if self.strict and self.extras.step is not None and self._staged is None:
            raise RuntimeError("Missing step extras: call stage() before env.step()")
        if not self._started:
            self._begin(env, self.world.env_ids(self.mask))
            self._started = True
        if self._writer is not None and self._active.any():
            return numpy_tree(action, self.world.backend)

    def on_reset(self, env, mask, *, rebuilt=False, seed=None):
        """Sample the recording mask for episodes starting at this boundary."""
        if rebuilt:
            self._metadata = None
        ids = self.world.env_ids(mask)
        if self._writer is not None:
            self._active[ids] = False  # including zero-step lanes
        selected = self.world.env_ids(self.mask)
        # Before the first step even lanes outside a partial initial reset are at a boundary.
        starting = np.intersect1d(ids, selected, assume_unique=True) if self._started else selected
        self._begin(env, starting, reset_seed=seed)
        self._started = True

    def after_step(self, action, result):
        """Append one time-major batch, leaving holes for inactive slots."""
        staged, self._staged = self._staged, None
        if self._writer is None:
            return
        if self._active.any():
            finished = self._record_rows(action, result, staged)
        else:
            # No simulator read (in particular no rendering) for a step of holes.
            self._writer.append(_zeros(self._writer.single_space, self.world.batch_size), active=self._active)
            finished = None
        try:
            if finished is not None:
                self._finish(*finished)
        finally:
            # Count every successful append, including a step where some lanes
            # were discarded. Save clean decisions even if _finish raises.
            self._save_if_due()

    def _save_if_due(self):
        self._since_save += 1
        if ((self.save_steps is not None and self._since_save >= self.save_steps) or
                (self.save_seconds is not None and monotonic() - self._last_save >= self.save_seconds)):
            self._writer.dumps()
            self._since_save, self._last_save = 0, monotonic()

    def _record_rows(self, action, result, staged):
        w, active = self.world, self._active
        n = w.batch_size
        step = self._writer.single_space
        obs, reward, terminated, truncated, info = result
        ids = np.flatnonzero(active)
        mask = None if len(ids) == n else active
        packet = storage_packet(w.record_state(mask=mask, level=self.level, canonical=self.canonical,
                                                include_render=self._render))
        info = numpy_tree(info, w.backend)
        text = np.full(n, "", object)
        success = np.zeros(n, bool)
        for i in ids:
            event = row_info(info, i, n)
            success[i] = bool(event.get("success", False))
            text[i] = json_text(event)
            if len(text[i]) > 16384:
                raise ValueError("Recording step info exceeds 16384 JSON characters")
        rows = {"state": _batch(step["state"], packet, lanes=n, ids=ids), "info": text, "success": success,
                "reward": _batch(step["reward"], reward), "terminated": _batch(step["terminated"], terminated),
                "truncated": _batch(step["truncated"], truncated)}
        if "action" in step.keys():
            rows["action"] = _batch(step["action"], action)
        if "observation" in step.keys():
            rows["observation"] = _batch(step["observation"], obs)
        if self.video:
            frames, selected = w.render_pipeline.render_with_rows({name: {"rgb"} for name in self.video}, mask=active)
            rows["video"] = {name: _batch(step["video"][name], frames[name]["rgb"], lanes=n,
                                           ids=selected[name, "rgb"]) for name in self.video}
        if self.extras.step is not None:
            rows["extras"] = _zeros(self.extras.step, n) if staged is None else staged
        self._writer.append(rows, active=active)
        self._success |= success
        self._returns[active] += rows["reward"][active]
        self._lengths += active
        done = np.flatnonzero(active & (rows["terminated"] | rows["truncated"]))
        if len(done):
            reasons = np.where(rows["terminated"][done], "terminated", "truncated")
            if self.episode_decision == "manual":
                active[done] = False
                self._reasons[done] = reasons
            else:
                return done, reasons

    def _finish(self, ids, reason, extras=None):
        ids = ids[self._lengths[ids] > 0]
        if not len(ids):
            return
        # The world returns ascending lane order; manual accept and its extras
        # may be in any order. Keep the caller's order for publication.
        mask = self._lane_mask(ids)
        labels = self.world.physics_faults(mask)
        faults = {int(i): tags for i, tags in zip(np.flatnonzero(mask), labels, strict=True) if tags}
        reasons = np.broadcast_to(reason, ids.shape)
        if faults and self.physics_faults != "record":
            keep = np.array([i not in faults for i in ids])
            self._drop(ids[~keep])
            ids, reasons, extras = ids[keep], reasons[keep], row(extras, keep)
        if len(ids):
            self._publish(ids, reasons, extras, faults)
        if faults:
            self.world.acknowledge_physics_faults(self._lane_mask(list(faults)))
            if self.physics_faults == "record":
                return
            message = f"Discarded episodes with physics faults: {faults}"
            if self.physics_faults == "raise":
                raise PhysicsFaultError(message, faults=faults)
            warnings.warn(message, RuntimeWarning, stacklevel=3)

    def _publish(self, ids, reasons, extras, faults):
        manifests = []
        for i, why in zip(ids, reasons):
            outcome = {"reason": why, "success": self._success[i], "return": self._returns[i],
                       "steps": self._lengths[i], "faults": list(faults.get(i, ()))}
            manifests.append(self._manifests[i][:-1] + ',"outcome":' + json_text(outcome) + "}")
        records = {"episode_index": ids.astype(np.int64, copy=False), "manifest": manifests,
                   "initial": row(self._initial, ids)}
        if self.extras.episode is not None:
            records["extras"] = _zeros(self.extras.episode, len(ids)) if extras is None else extras
        assigned = self._writer.end_episodes(ids, records)
        self.episodes.extend(EpisodeRef(self._writer.cache_path, i) for i in assigned)
        self._clear_lanes(ids)

    def _clear_lanes(self, ids):
        self._active[ids] = False
        self._lengths[ids] = 0
        self._returns[ids] = 0
        self._success[ids] = False
        self._manifests[ids] = None

    def _close_dataset(self):
        writer = self._writer
        if writer is None:
            return
        error = None
        try:
            if self.episode_decision == "manual":
                self.discard(writer.open_lanes)
            else:
                try:
                    self._finish(np.flatnonzero(self._active), "closed")
                except PhysicsFaultError as exc:
                    error = exc  # save the clean lanes before reporting
            writer.dumps()
        finally:
            if writer.open_lanes:
                writer.discard_episodes(writer.open_lanes)
            writer.close()
            self._writer = None

        if self.video and self.episodes and self.episodes[-1].dataset == writer.cache_path:
            from ..recording.episode import export_lerobot

            features = {f"observation.images.{name}": ("video", name) for name in self.video}
            export_lerobot(writer.cache_path, writer.cache_path / "video", features=features)

        if error is not None:
            raise error

    def close_recordings(self):
        """Save ended episodes, closing automatic episodes and dropping undecided ones."""
        self.clear_staged()
        self._close_dataset()

    def close(self):
        self.close_recordings()
