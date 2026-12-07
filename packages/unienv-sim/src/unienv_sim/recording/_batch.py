"""Bounded staging for one completed HDF5 replay segment."""
from collections.abc import Mapping
import pickle
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from unienv_data.base.storage import SegmentWriter
from unienv_interface.space.space_utils import batch_utils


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


class EpisodeBlocks:
    """Retain a small block of detached rows; spill complete blocks locally.

    The private spool holds only our own NumPy/string payloads, never input
    files. Close it between blocks so large batches do not hold one fd per env. The final ReplayBuffer still contains one contiguous episode.
    """

    def __init__(self, space, *, byte_limit):
        self._space = space
        self._byte_limit = byte_limit
        self._frames = []
        self._bytes = 0
        self._spool = None
        self._blocks = 0
        self.length = 0

    def append(self, frame):
        size = _size(frame)
        if self._frames and (len(self._frames) >= 32 or self._bytes + size > self._byte_limit):
            self._spill()
        self._frames.append(frame)
        self._bytes += size
        self.length += 1
        if self._bytes > self._byte_limit:
            self._spill()

    def _batch(self):
        return len(self._frames), batch_utils.concatenate(self._space, self._frames)

    def _spill(self):
        if self._spool is None:
            with NamedTemporaryFile(prefix="unienv-record-", delete=False) as file:
                self._spool = Path(file.name)
                pickle.dump(self._batch(), file, protocol=pickle.HIGHEST_PROTOCOL)
        else:
            with self._spool.open("ab") as file:
                pickle.dump(self._batch(), file, protocol=pickle.HIGHEST_PROTOCOL)
        self._blocks += 1
        self._frames.clear()
        self._bytes = 0

    def blocks(self):
        if self._spool is not None:
            with self._spool.open("rb") as file:
                for _ in range(self._blocks):
                    yield pickle.load(file)
        if self._frames:
            yield self._batch()

    def close(self):
        self._frames.clear()
        if self._spool is not None:
            self._spool.unlink(missing_ok=True)
            self._spool = None


class EpisodeBlockWriter(SegmentWriter):
    """Publish staged blocks with one storage extension and one segment index."""

    def __init__(self, storage, blocks):
        super().__init__(storage)
        if storage.capacity is not None:
            raise ValueError("Recording requires an unlimited episode storage")
        self._blocks = blocks
        self.length = blocks.length
        self.finish()

    def _append(self, value):
        raise RuntimeError("EpisodeBlockWriter only commits staged frames")

    def commit(self, start_index):
        for rows, data in self._blocks.blocks():
            end = start_index + rows
            self.storage.set(slice(start_index, end), data)
            start_index = end

    def abort(self):
        self._blocks.close()
