"""Write bounded frame blocks into unpublished, destination-side episode storage."""
import shutil
from collections import OrderedDict
from collections.abc import Mapping
from contextlib import ExitStack
from uuid import UUID, uuid4

import numpy as np
from unienv_interface.space.space_utils import batch_utils

from ..assets._cache_store import lock

_PREFIX = ".unienv-recording-"
_STORAGE = "storage.hdf5"


def _size(tree):
    if isinstance(tree, Mapping):
        return sum(_size(value) for value in tree.values())
    if isinstance(tree, tuple):
        return sum(_size(value) for value in tree)
    if isinstance(tree, np.ndarray):
        return tree.nbytes
    if isinstance(tree, str):
        return len(tree.encode("utf-8"))
    return 8


class RecordingSpool:
    """Own a run's unpublished episodes; reap only unlocked directories we named."""

    def __init__(self, directory):
        # Keep the shared lock inode stable for concurrent openers, but put
        # it in a hidden staging directory, not among episode outputs.
        self._catalog = directory / ".unienv-recording" / "catalog.lock"
        self._leases = ExitStack()
        self._storages = OrderedDict()
        self.path = directory / (_PREFIX + uuid4().hex)
        with lock(self._catalog):
            for candidate in directory.glob(_PREFIX + "*"):
                if candidate.is_symlink() or not candidate.is_dir():
                    continue
                try:
                    uid = UUID(candidate.name.removeprefix(_PREFIX))
                except ValueError:
                    continue
                lease = candidate / "owner.lock"
                if candidate.name != _PREFIX + uid.hex or not lease.is_file() or lease.is_symlink():
                    continue
                with lock(lease, blocking=False) as orphaned:
                    pass
                if orphaned:
                    shutil.rmtree(candidate)
            self._leases.enter_context(lock(self.path / "owner.lock"))

    def storage(self, path, space, *, capacity=None, compression="lzf"):
        from unienv_data.storages.hdf5 import HDF5Storage

        if path not in self._storages:
            # Leave FD headroom for independent recorders, video, and hosts.
            if len(self._storages) >= 64:
                _, oldest = self._storages.popitem(last=False)
                oldest.close()
            path.parent.mkdir(exist_ok=True)
            self._storages[path] = (HDF5Storage.load_from(path, space, capacity=capacity, read_only=False) if path.is_file() else
                                    HDF5Storage.create(space, capacity, cache_path=path, compression=compression))
        self._storages.move_to_end(path)
        return self._storages[path]

    def release(self, path):
        storage = self._storages.pop(path, None)
        if storage is not None:
            storage.close()

    def close(self):
        for storage in self._storages.values():
            storage.close()
        self._storages.clear()
        with lock(self._catalog):
            self._leases.close()
            shutil.rmtree(self.path, ignore_errors=True)


class EpisodeBlocks:
    """Bound memory and publish exactly one contiguous replay segment per env."""

    def __init__(self, spool, path, space, episode_space, *, byte_limit):
        self._spool = spool
        self._directory = spool.path / path.name
        self._path = self._directory / _STORAGE
        self._space = space
        self._episode_space = episode_space
        self._episode_path = self._directory / "episodes" / _STORAGE
        self._byte_limit = byte_limit
        self._frames = []
        self._bytes = 0
        self._written = 0
        self.length = 0

    def append(self, frame):
        size = _size(frame)
        if self._frames and (len(self._frames) >= 32 or self._bytes + size > self._byte_limit):
            self._flush()
        self._frames.append(frame)
        self._bytes += size
        self.length += 1
        if self._bytes >= self._byte_limit or len(self._frames) == 32:
            self._flush()

    def _flush(self):
        if not self._frames:
            return
        rows = len(self._frames)
        data = batch_utils.concatenate(self._space, self._frames)
        storage = self._spool.storage(self._path, self._space)
        storage.extend_length(rows)
        try:
            storage.set(slice(self._written, self._written + rows), data)
        except BaseException:
            storage.shrink_length(rows)
            raise
        # Flush dirty compressed chunks during the rollout as well; otherwise
        # HDF5 can defer much of the write to episode completion.
        storage.dumps(self._path)
        if self._written == 0:
            # Precreate the one-row episode storage without publishing metadata.
            self._episode_path.parent.mkdir(exist_ok=True)
            self._spool.storage(self._episode_path, self._episode_space, capacity=1, compression=None)
        self._written += rows
        self._frames.clear()
        self._bytes = 0

    def publish(self, path, episode_data):
        from unienv_data.replay_buffer import ReplayBuffer

        self._flush()
        storage = self._spool.storage(self._path, self._space)
        episode_storage = self._spool.storage(self._episode_path, self._episode_space, capacity=1, compression=None)
        episodes = ReplayBuffer(episode_storage, _STORAGE, cache_path=self._episode_path.parent)
        try:
            episodes.extend(batch_utils.concatenate(self._episode_space, [episode_data]))
            # Playback files use the same public ReplayBuffer schema as before.
            # All frame slices are already on disk, so only metadata is published.
            buffer = ReplayBuffer(storage, _STORAGE, count=self.length, cache_path=self._directory,
                                  physical_segments=[(0, self.length - 1)], episode_buffer=episodes,
                                  step_episode_ids=np.zeros(self.length, dtype=np.int64), next_episode_id=1)
            buffer.dumps(self._directory)
        finally:
            self._spool.release(self._episode_path)
            self._spool.release(self._path)
        self._directory.rename(path)

    def close(self):
        self._frames.clear()
        self._spool.release(self._episode_path)
        self._spool.release(self._path)
        if self._directory.exists():
            shutil.rmtree(self._directory)
