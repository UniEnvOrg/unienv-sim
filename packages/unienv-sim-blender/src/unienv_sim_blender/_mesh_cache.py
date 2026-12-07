"""Process-local cache of Blender libraries for the static GLBs we export.

Libraries are appended as local datablocks on every build. The scene can edit
or delete those datablocks without changing future imports or other leases.
"""
from collections import OrderedDict
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple
import warnings


class Part(NamedTuple):
    mesh: str
    matrix: tuple
    link: str
    visual: str


class MeshCache:
    def __init__(self, *, max_entries=64, max_bytes=128 * 1024**2):
        self._limit = max_entries, max_bytes
        self._entries = OrderedDict()
        self._tmp = None
        self._bytes = 0

    @staticmethod
    def key(path):
        with path.open('rb') as source:
            return file_digest(source, 'sha256').hexdigest()

    def restore(self, bpy, key):
        if key not in self._entries:
            return None
        path, size, parts = self._entries[key]
        names = list(dict.fromkeys(part.mesh for part in parts))
        try:
            with bpy.data.libraries.load(str(path), link=False) as (_, library):
                library.meshes = list(names)
            if any(mesh is None for mesh in library.meshes):
                raise ValueError('missing cached mesh')
        except (OSError, RuntimeError, ValueError):
            self._remove(key)
            return None
        self._entries.move_to_end(key)
        return dict(zip(names, library.meshes, strict=True)), parts

    def remember(self, bpy, key, parts, meshes):
        # Store only complete imports. A read-only/full temporary filesystem
        # should never make a scene that Blender can import fail to build.
        try:
            if self._tmp is None:
                self._tmp = TemporaryDirectory(prefix='unienv-blender-assets-')
            path = Path(self._tmp.name) / f'{key}.blend'
            bpy.data.libraries.write(str(path), set(meshes), fake_user=False, compress=False)
            size = path.stat().st_size
            if size > self._limit[1] or not self._limit[0]:
                path.unlink()
                return
        except (OSError, RuntimeError) as exc:
            warnings.warn(f'Optional Blender mesh cache could not write a library: {exc}', RuntimeWarning, stacklevel=2)
            return
        self._entries[key] = path, size, tuple(parts)
        self._bytes += size
        while len(self._entries) > self._limit[0] or self._bytes > self._limit[1]:
            self._remove(next(iter(self._entries)))

    def _remove(self, key):
        path, size, _ = self._entries.pop(key)
        self._bytes -= size
        path.unlink(missing_ok=True)


CACHE = MeshCache()
