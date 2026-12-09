"""Private process observations for stock G7 receipts; never starts a backend."""
from hashlib import sha256
from importlib import metadata
import json
import os
from pathlib import Path
from platform import machine
import sys


CHECKOUT = 'UNIENV_SIM_G7_CHECKOUT'


def environment():
    versions = sorted((dist.metadata['Name'], dist.version) for dist in metadata.distributions()
                      if dist.metadata['Name'] and dist.version)
    return sha256(json.dumps((sys.version, sys.platform, machine(), versions)).encode()).hexdigest()


def _file_digest(path):
    with path.open('rb') as stream:
        digest = sha256()
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def _origins():
    # Env/version probing must also reproduce the import-root search after a
    # worktree relocation. Reject ambiguity rather than accepting installed
    # code from a different tree under the same package version.
    root = Path(__file__).resolve().parents[5]
    paths = []
    for entry in sys.path:
        path = Path(entry).resolve()
        paths.append('<checkout>/' + path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path))
    return sha256(json.dumps(paths).encode()).hexdigest()


def snapshot():
    """The local stock process's repo Python modules and installed versions."""
    if not os.environ.get(CHECKOUT):
        return None
    try:
        root = Path(os.environ[CHECKOUT]).resolve(strict=True)
        paths = {}
        for name, module in sys.modules.copy().items():
            spec = getattr(module, '__spec__', None)
            origin = getattr(spec, 'origin', None) or getattr(module, '__file__', None)
            project = name.split('.', 1)[0].startswith('unienv_sim')
            if not origin or origin in ('built-in', 'frozen'):
                if project:
                    return None
                continue
            if origin.startswith('<'):
                if project:
                    return None
                continue
            path = Path(origin).resolve()
            if not path.is_relative_to(root):
                # An installed copy or a different worktree is not this source.
                if project:
                    return None
                continue
            if not path.is_file() or path.suffix != '.py':
                return None
            paths[path.relative_to(root).as_posix()] = _file_digest(path)
        return {'modules': paths, 'environment': environment(), 'import_path': _origins()}
    except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
        return None
