"""Portable on-disk simulation episodes backed by UniEnv's segmented ReplayBuffer."""
from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

import numpy as np
from unienv_interface.backends import NumpyComputeBackend as NP
from unienv_interface.space import DictSpace
from unienv_interface.space.space_utils import batch_utils as batches

SCHEMA_VERSION = 1


def numpy_tree(tree, backend):
    if isinstance(tree, Mapping):
        return {k: numpy_tree(v, backend) for k, v in tree.items()}
    if isinstance(tree, tuple):
        return tuple(numpy_tree(v, backend) for v in tree)
    if backend.is_backendarray(tree):
        return np.asarray(backend.to_numpy(tree)).copy()
    return tree


def recording_snapshot(tree, backend):
    """Copy a recording snapshot to CPU, coalescing small same-dtype CUDA leaves."""
    import sys

    torch = sys.modules.get("torch")
    if torch is None:
        return numpy_tree(tree, backend)
    groups = {}

    def collect(value):
        if isinstance(value, Mapping):
            return {key: collect(leaf) for key, leaf in value.items()}
        if isinstance(value, tuple):
            return tuple(map(collect, value))
        if isinstance(value, torch.Tensor) and value.is_cuda and backend.is_backendarray(value):
            group = groups.setdefault((value.device, value.dtype), [])
            slot = len(group)
            group.append(value.detach())
            return (marker, (value.device, value.dtype), slot)
        return numpy_tree(value, backend)

    def replace(value):
        if isinstance(value, dict):
            return {key: replace(leaf) for key, leaf in value.items()}
        if isinstance(value, tuple):
            if value and value[0] is marker:
                return arrays[value[1]][value[2]]
            return tuple(map(replace, value))
        return value

    marker = object()
    skeleton = collect(tree)
    arrays = {}
    for key, group in groups.items():
        if len(group) == 1:
            arrays[key] = [numpy_tree(group[0], backend)]
        else:
            host = backend.to_numpy(torch.cat([v.reshape(-1) for v in group]))
            start, views = 0, []
            for v in group:
                end = start + v.numel()
                views.append(host[start:end].reshape(v.shape))
                start = end
            arrays[key] = views
    return replace(skeleton)


def row(tree, i):
    if isinstance(tree, Mapping):
        return {k: row(v, i) for k, v in tree.items()}
    if isinstance(tree, tuple):
        return tuple(row(v, i) for v in tree)
    return tree[i] if isinstance(tree, np.ndarray) else tree


def row_info(tree, i, n):
    if isinstance(tree, Mapping):
        return {k: row_info(v, i, n) for k, v in tree.items()}
    return tree[i] if isinstance(tree, np.ndarray) and tree.ndim and len(tree) == n else tree


def plain(value):
    """Stable JSON for event metadata; preserve non-finite numbers explicitly."""
    if hasattr(value, "to_metadata"):
        return plain(value.to_metadata())
    if isinstance(value, Mapping):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, np.ndarray):
        return plain(value.tolist())
    if isinstance(value, np.generic):
        return plain(value.item())
    if isinstance(value, float) and not np.isfinite(value):
        return {"$float": str(value)}
    if isinstance(value, Path):
        return str(value)
    return value


def json_text(value):
    return json.dumps(plain(value), allow_nan=False, separators=(",", ":"))


def storage_packet(packet):
    # HDF5 paths use string keys, like the scene sampler.
    if isinstance(packet, Mapping):
        return {str(k): storage_packet(v) for k, v in packet.items()}
    return packet


def storage_space(space):
    if isinstance(space, DictSpace):
        return DictSpace(NP, {str(k): storage_space(space[k]) for k in space.keys()}, metadata=space.metadata)
    return space.to(NP)


def playback_packet(packet):
    # Empty groups can be omitted by HDF5 (e.g. a camera-only scene).
    return {"physics": {}, **packet}


def singleton_space(space):
    if isinstance(space, DictSpace):
        return DictSpace(NP, {k: singleton_space(space[k]) for k in space.keys()}, metadata=space.metadata)
    return next(iter(batches.unbatch_spaces(space.to(NP))))


class Episode:
    """A completed single-environment segment. Frames are post-action; initial is separate."""

    def __init__(self, path):
        from unienv_data.replay_buffer import ReplayBuffer

        self.path = Path(path)
        self.buffer = ReplayBuffer.load_from(self.path, backend=NP, read_only=True)
        try:
            segments = self.buffer.get_episode_segments()
            if len(segments) != 1 or segments[0][:2] != (0, len(self.buffer)):
                raise ValueError(f"{self.path}: expected one completed simulation episode")
            self._episode = self.buffer.get_episode_data(segments[0][2])
            self.metadata = json.loads(self._episode["manifest"])
            if self.metadata.get("schema_version") != SCHEMA_VERSION:
                raise ValueError(f"Unsupported simulation episode version: {self.metadata.get('schema_version')!r}")
        except BaseException:
            self.buffer.close()
            raise

    def __len__(self):
        return len(self.buffer)

    @property
    def initial(self):
        return playback_packet(self._episode.get("initial", {}))

    @property
    def state_space(self):
        try:
            return self.buffer.single_space["state"]["physics"]
        except KeyError:
            return DictSpace(NP, {})

    def frame(self, index):
        frame = self.buffer[index]
        return {**frame, "state": playback_packet(frame.get("state", {})), "info": json.loads(frame["info"])}

    def scene(self):
        from ..scene import SceneSpec

        return SceneSpec.from_dict(self.metadata["scene"])

    def close(self):
        self.buffer.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def export_lerobot(episodes, root, *, task=None, features=None, videos=True, batch_frames=128, **options):
    """Export completed episodes through UniEnv's LeRobot writer; keep provenance alongside it.

    Call with open ``Episode`` objects with the same feature schema/control rate.
    The replay buffers remain the authoritative source (e.g. for frame info or
    unsupported LeRobot features). ``task`` overrides per-episode task text.
    """
    from unienv_data.integrations.lerobot_writer import LeRobotDatasetWriter

    episodes = list(episodes)
    if not episodes or batch_frames < 1:
        raise ValueError("Provide at least one episode and a positive batch_frames")
    first = episodes[0]
    dt = first.metadata["scene"]["control_dt"]
    fps = round(1 / dt)
    if not np.isclose(fps * dt, 1):
        raise ValueError(f"LeRobot requires integer fps; episode control_dt is {dt}")
    for ep in episodes:
        if ep.metadata["scene"]["control_dt"] != dt or ep.buffer.single_space != first.buffer.single_space:
            raise ValueError("LeRobot export requires episodes with the same control rate and step space")
    # Text info is not a LeRobot feature. Let the writer select supported numeric/image leaves.
    with LeRobotDatasetWriter.create(root, first.buffer.single_space, fps, features=features,
                                     videos=videos, **options) as writer:
        for ep in episodes:
            text = task if task is not None else ep.metadata.get("task", "")
            for start in range(0, len(ep), batch_frames):
                writer.add_frames(ep.buffer[start:min(start + batch_frames, len(ep))], text)
            writer.save_episode()
    path = Path(root) / "meta" / "unienv_episodes.json"
    path.write_text(json_text([ep.metadata for ep in episodes]) + "\n", encoding="utf-8")
    return writer
