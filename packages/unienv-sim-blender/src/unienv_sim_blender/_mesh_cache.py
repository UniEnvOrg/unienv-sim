"""Process-local cache of Blender libraries for the static GLBs we export.

Libraries are appended as local datablocks on every build. The scene can edit
or delete those datablocks without changing future imports or other leases.
"""
from collections import OrderedDict
from contextlib import ExitStack
from hashlib import file_digest
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple
import warnings
from weakref import finalize

from unienv_sim.assets._cache_store import cache_home, lock


def _integer_limit(name, default):
    value = os.environ.get(name, default)
    try:
        result = int(value)
    except ValueError:
        raise ValueError(f'{name} must be a non-negative integer, got {value!r}') from None
    if result < 0:
        raise ValueError(f'{name} must be a non-negative integer, got {value!r}')
    return result


def _pid_is_live(pid):
    if os.name != 'posix':
        # os.kill(pid, 0) is not a liveness probe on Windows. The owner
        # lock is sufficient for directories created by this cache there.
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _sweep(root):
    for path in root.glob('process-*-*'):
        if path.is_symlink() or not path.is_dir():
            continue
        _, _, rest = path.name.partition('-')
        pid, _, _ = rest.partition('-')
        if not pid.isascii() or not pid.isdecimal() or int(pid) < 1:
            continue
        # An owner lock also protects a live host in another PID namespace.
        # Creation, lock acquisition and sweeping share the root lock.
        try:
            if _pid_is_live(int(pid)):
                continue
            if (path / 'owner.lock').is_file():
                with lock(path / 'owner.lock', blocking=False) as acquired:
                    if not acquired:
                        continue
            # Also catch an interrupted creator that died before taking its
            # owner lock. The sweep lock precludes a simultaneous creator.
            shutil.rmtree(path, ignore_errors=True)
        except (OSError, OverflowError):
            continue


class Part(NamedTuple):
    mesh: str
    matrix: tuple
    link: str
    visual: str


class MeshCache:
    def __init__(self, *, max_entries=None, max_bytes=None):
        if max_entries is None:
            max_entries = _integer_limit('UNIENV_BLENDER_MESH_CACHE_ENTRIES', '64')
        if max_bytes is None:
            max_bytes = _integer_limit('UNIENV_BLENDER_MESH_CACHE_MB', '128') * 1024**2
        if min(max_entries, max_bytes) < 0:
            raise ValueError('Blender mesh cache limits must be non-negative')
        self._limit = max_entries, max_bytes
        self._entries = OrderedDict()
        self._directory = None
        self._bytes = 0

    def _open_directory(self):
        root = cache_home() / 'blender-meshes'
        resources = ExitStack()
        try:
            with lock(root / '.sweep.lock'):
                _sweep(root)
                directory = Path(resources.enter_context(TemporaryDirectory(prefix=f'process-{os.getpid()}-', dir=root)))
                resources.enter_context(lock(directory / 'owner.lock'))
        except BaseException:
            resources.close()
            raise
        finalize(self, resources.close)
        return directory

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
        if key in self._entries:
            if self._entries[key][0].is_file():
                self._entries.move_to_end(key)
                return
            self._remove(key)
        path = None
        try:
            if self._directory is None:
                self._directory = self._open_directory()
            path = self._directory / f'{key}.blend'
            bpy.data.libraries.write(str(path), set(meshes), fake_user=False, compress=False)
            size = path.stat().st_size
            if size > self._limit[1]:
                path.unlink()
                return
        except (OSError, RuntimeError) as exc:
            if path is not None:
                try:
                    path.unlink(missing_ok=True)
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
