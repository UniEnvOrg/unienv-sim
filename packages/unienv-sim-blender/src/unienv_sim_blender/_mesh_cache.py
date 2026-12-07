"""Process-local cache of Blender libraries for the static GLBs we export.

Libraries are appended as local datablocks on every build. The scene can edit
or delete those datablocks without changing future imports or other leases.
"""
from collections import OrderedDict
from hashlib import file_digest
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple
import warnings

from unienv_sim.assets._cache_store import cache_home


class Part(NamedTuple):
    mesh: str
    matrix: tuple
    link: str
    visual: str


class MeshCache:
    def __init__(self, *, max_entries=None, max_bytes=None):
        if max_entries is None:
            max_entries = int(os.environ.get('UNIENV_BLENDER_MESH_CACHE_ENTRIES', '64'))
        if max_bytes is None:
            max_bytes = int(os.environ.get('UNIENV_BLENDER_MESH_CACHE_MB', '128')) * 1024**2
        if min(max_entries, max_bytes) < 0:
            raise ValueError('Blender mesh cache limits must be non-negative')
        self._limit = max_entries, max_bytes
        self._entries = OrderedDict()
        self._tmp = None
        self._bytes = 0

    def key(self, path):
        if not all(self._limit):
            return None
        with path.open('rb') as source:
            return file_digest(source, 'sha256').hexdigest()

    def restore(self, bpy, key):
        if key not in self._entries:
            return None
        path, _, parts = self._entries[key]
        names = list(dict.fromkeys(part.mesh for part in parts))
        previous = {lib.as_pointer() for lib in bpy.data.libraries}
        try:
            with bpy.data.libraries.load(str(path), link=False) as (_, library):
                library.meshes = list(names)
            if any(mesh is None for mesh in library.meshes):
                raise ValueError('missing cached mesh')
        except (OSError, RuntimeError, ValueError):
            self._remove(key)
            return None
        finally:
            # An append installs local meshes and dependencies, but bpy also
            # registers a source Library. Our generated GLBs have no linked
            # dependencies; drop the new Library record now, never a user's.
            for lib in list(bpy.data.libraries):
                if lib.as_pointer() not in previous:
                    bpy.data.libraries.remove(lib)
        self._entries.move_to_end(key)
        return dict(zip(names, library.meshes, strict=True)), parts

    def remember(self, bpy, key, parts, meshes):
        # Store only complete imports. A read-only/full temporary filesystem
        # should never make a scene that Blender can import fail to build.
        if not all(self._limit):
            return
        try:
            if self._tmp is None:
                root = cache_home() / 'blender-meshes'
                root.mkdir(parents=True, exist_ok=True)
                self._tmp = TemporaryDirectory(prefix='process-', dir=root)
            path = Path(self._tmp.name) / f'{key}.blend'
            bpy.data.libraries.write(str(path), set(meshes), fake_user=False, compress=False)
            size = path.stat().st_size
            if size > self._limit[1]:
                path.unlink()
                return
        except (OSError, RuntimeError) as exc:
            if self._tmp is not None:
                try:
                    (Path(self._tmp.name) / f'{key}.blend').unlink(missing_ok=True)
                except OSError:
                    pass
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
