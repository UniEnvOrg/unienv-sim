"""Opt-in raw CoACD results for offline package builders, not runtime exporters."""
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile

import numpy as np

from .cache_store import entry_lock, lock

_RECIPE = 'intake-coacd-v1'


def _key(vertices, faces, options):
    inputs = [_RECIPE, version('coacd'), options]
    digest = sha256(json.dumps(inputs, sort_keys=True, allow_nan=False).encode())
    for array in (vertices, faces):
        digest.update(repr((array.dtype.str, array.shape)).encode())
        digest.update(memoryview(array).cast('B'))
    return digest.hexdigest()


def _read(path, key):
    with np.load(path, allow_pickle=False) as data:
        count = (len(data.files) - 1) // 2
        if count < 1 or len(data.files) != 1 + 2 * count or data['key'].item() != key:
            raise ValueError('Invalid CoACD cache entry')
        parts = [[data[f'v{i}'], data[f'f{i}']] for i in range(count)]
        for v, f in parts:
            if (v.ndim != 2 or v.shape[1] != 3 or not np.isfinite(v).all()
                    or f.ndim != 2 or f.shape[1] != 3 or f.dtype.kind not in 'iu'
                    or f.min() < 0 or f.max() >= len(v)):
                raise ValueError('Invalid cached triangle mesh')
        return parts


def check_directory(*trees):
    """Never let transient entries enter a recipe or its intake tree."""
    if folder := os.environ.get('UNIENV_COACD_CACHE'):
        root = Path(folder).expanduser().resolve()
        if any((p / '.git').exists() for p in (root, *root.parents)) or any(
                root.is_relative_to(tree.resolve()) for tree in trees):
            raise ValueError('UNIENV_COACD_CACHE must point outside Git and package trees')


def decompose(vertices, faces, options, stats, *, run=None):
    """Memoize only the native call; the caller still validates all pieces."""
    vertices, faces = np.ascontiguousarray(vertices), np.ascontiguousarray(faces)

    def fit():
        if run is not None:
            return run(vertices, faces, options)
        import coacd
        return coacd.run_coacd(coacd.Mesh(vertices, faces), **options)

    folder = os.environ.get('UNIENV_COACD_CACHE')
    if not folder:
        return fit()
    check_directory()
    root = Path(folder).expanduser().resolve()
    key = _key(vertices, faces, options)
    path = root / (key + '.npz')
    with lock(entry_lock(path)):
        if path.is_file():
            try:
                parts = _read(path, key)
            except (OSError, ValueError, BadZipFile, EOFError, KeyError, TypeError):
                pass  # regenerate incomplete or corrupt entries
            else:
                if stats is not None:
                    stats['coacd_cache_hits'] = stats.get('coacd_cache_hits', 0) + 1
                return parts
        parts = fit()
        if parts:
            arrays = {f'{label}{i}': a for i, pair in enumerate(parts) for label, a in zip('vf', pair)}
            tmp = NamedTemporaryFile(dir=root, delete=False)
            pending = Path(tmp.name)
            try:
                with tmp:
                    np.savez(tmp, key=key, **arrays)
                pending.replace(path)
            finally:
                pending.unlink(missing_ok=True)
        return parts
