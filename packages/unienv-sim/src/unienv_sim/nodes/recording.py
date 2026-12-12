"""Passive environment node recording complete per-environment episodes."""
from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from uuid import uuid4

import numpy as np
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace, TextSpace
from unienv_interface.world import WorldNode

from ..recording.episode import (
    NP,
    SCHEMA_VERSION,
    Episode,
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
    from ..assets._resources import fingerprint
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


class RecordingNode(WorldNode):
    """Record post-action steps and the initial packet, one UniEnv buffer per env episode.

    ``observations`` selects non-image observations (all, none, or top-level
    keys); ``video`` selects RGB camera names. RGB is never requested otherwise.
    Use ``include_render=True`` when runtime edits will be made after reset even
    though none of the authored specs has ``runtime_control=True``. Frames are
    staged in bounded blocks and the episode becomes readable only at completion.
    """

    interval_fusable = True

    def __init__(self, world, name="recording", *, directory, mask=None, level="L1", canonical=True, observations=False,
                 video=(), include_render=None, task=""):
        if level not in {"L0", "L1", "L2"}:
            raise ValueError("Recording level must be L0, L1 or L2")
        if not canonical and level != "L2":
            raise ValueError("canonical=False requires recording level L2")
        self.world, self.name = world, name
        self.directory, self.mask, self.level = Path(directory), mask, level
        self.canonical = canonical
        self.video = (video,) if isinstance(video, str) else tuple(dict.fromkeys(video))
        self.observations, self.include_render, self.task = observations, include_render, task
        self.episodes = []
        self._active, self._finished = {}, set()
        self._metadata = None
        self._spool = None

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
        if not ids:
            return
        from ..recording._batch import EpisodeBlocks, RecordingSpool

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
        if self._spool is None:
            self._spool = RecordingSpool(self.directory)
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
        step_space = DictSpace(NP, step)
        # Bound resident staging across a batch, not just within one episode.
        byte_limit = max(1, min(8 << 20, (64 << 20) // len(self.world.env_ids(self.mask))))
        for i in ids:
            path = self.directory / f"env-{i}-{uuid4().hex}"
            seeds = {"world": w.sampler.seed, "reset": reset_seed, "stream_key": int(w.sampler._seeds[i]),
                     "simulator_env": w.sampler.env_seed(i), "simulator_global": w.sampler.global_seed,
                     "phase_counters": w.sampler._counts[:, i].tolist()}
            sampled = row(phase, i)
            meta = {**self._metadata, "env_index": i, "source_batch_size": w.batch_size, "seed": seeds,
                    "sampled_scene": sampled, "level": self.level, "task": self.task, "video": list(self.video)}
            if native_metadata is not None:
                meta["canonical"] = self.canonical
                meta["native_state"] = native_metadata
            manifest = json_text(meta)
            episode_space = DictSpace(NP, {"episode_index": BoxSpace(NP, shape=(), dtype=NP.int64, low=0, high=np.iinfo(np.int64).max),
                                           "manifest": TextSpace(NP, len(manifest) + 1024), "initial": state_space})
            self._active[i] = dict(blocks=EpisodeBlocks(self._spool, path, step_space, episode_space, byte_limit=byte_limit), path=path,
                                   manifest=manifest, initial=row(packet, i, copy=True),
                                   step_space=step_space, success=False, reward=0., render=include)

    def before_step(self, env, action):
        """Open due episodes and capture action before the solver runs."""
        ids = [int(i) for i in self.world.env_ids(self.mask) if i not in self._active and i not in self._finished]
        self._begin(env, ids)
        return numpy_tree(action, self.world.backend) if self._active else None

    def on_reset(self, env, mask, *, rebuilt=False, seed=None):
        """Publish affected episodes and start the next ones."""
        if rebuilt:
            self._metadata = None
        ids = sorted(set(self.world.env_ids(self.mask)) & set(self.world.env_ids(mask)))
        for i in ids:
            self._finish(i, "reload" if rebuilt else "reset")
            self._finished.discard(i)
        self._begin(env, list(map(int, ids)), reset_seed=seed)

    def after_step(self, action, result):
        """Record the completed step for all active rows."""
        if not self._active:
            return
        w = self.world
        obs, reward, terminated, truncated, info = result
        step_space = next(iter(self._active.values()))["step_space"]
        action_selected = "action" in step_space.keys()
        observation_selected = "observation" in step_space.keys()

        def selected(space, value):
            if isinstance(space, DictSpace):
                return {key: selected(space[key], value[key]) for key in space.keys()}
            return value

        obs = selected(step_space["observation"], obs) if observation_selected else None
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
            packets[include] = storage_packet(w.record_state(mask=mask, level=self.level, canonical=self.canonical, include_render=include))
        rgb = {}
        if self.video:
            frames, _ = w.render_pipeline.render_with_rows({name: {"rgb"} for name in self.video}, mask=valid)
            # Split cameras can return arrays owned by another compute backend.
            for name in self.video:
                value = frames[name]["rgb"]
                rgb[name] = to_numpy(value)
        obs, reward, terminated, truncated, info, packets = numpy_tree(
            (obs, reward, terminated, truncated, info, packets), w.backend)
        video_rows = {i: j for j, i in enumerate(ids)} if self.video else {}
        for i, active in list(self._active.items()):
            event = row_info(info, i, w.batch_size)
            success = bool(event.get("success", False))
            end, timeout = bool(row(terminated, i)), bool(row(truncated, i))
            r = float(row(reward, i))
            text = json_text(event)
            if len(text) > 16384:
                raise ValueError("Recording step info exceeds 16384 JSON characters")
            frame = {"state": row(packets[active["render"]], positions[i], copy=True), "info": text, "success": success,
                     "reward": r, "terminated": end, "truncated": timeout}
            if action_selected:
                frame["action"] = row(action, i, copy=True)
            if observation_selected:
                frame["observation"] = row(obs, i, copy=True)
            if self.video:
                frame["video"] = row(rgb, video_rows[i], copy=True)
            active["blocks"].append(frame)
            active["success"] |= success
            active["reward"] += r
            if end or timeout:
                self._finish(i, "terminated" if end else "truncated")

    def _finish(self, i, reason):
        active = self._active.pop(i, None)
        if active is None:
            return
        blocks = active["blocks"]
        self._finished.add(i)
        count = blocks.length
        try:
            if count:
                outcome = {"reason": reason, "success": active["success"], "return": active["reward"], "steps": count}
                blocks.publish(active["path"], {
                    "episode_index": i, "manifest": active["manifest"][:-1] + ',"outcome":' + json_text(outcome) + "}",
                    "initial": active["initial"],
                })
        finally:
            blocks.close()
        if count:
            self.episodes.append(active["path"])
            if self.video:
                from ..recording.episode import export_lerobot

                with Episode(active["path"]) as episode:
                    export_lerobot([episode], active["path"] / "video", features={f"observation.images.{name}": ("video", name)
                                                                                  for name in self.video})

    def close_recordings(self):
        """Publish active episodes and release their staging storage."""
        failure = None
        try:
            for i in list(self._active):
                try:
                    self._finish(i, "closed")
                except Exception as exc:
                    # A failed publication must not strand the other rows' spools.
                    if failure is None:
                        failure = exc
        finally:
            if self._spool is not None:
                self._spool.close()
                self._spool = None
        if failure is not None:
            raise failure
