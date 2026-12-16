"""Bound native CoACD and quadric simplification to one disposable process per call."""
import errno
import json
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


PART_SECONDS = 600
_MEMORY = 71
_NO_COPY = 72


class PartFailure(Exception):
    """A resource failure or native crash confined to a single collider part."""


def run(vertices, faces, options, *, deadline=None):
    """Run a cache miss, or produce a decimated copy (options=None) for a retry."""
    import numpy as np

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        np.savez(root / 'part.npz', vertices=vertices, faces=faces)
        cmd = [sys.executable, __file__, tmp, json.dumps(options)]
        seconds = PART_SECONDS if deadline is None else deadline - time.monotonic()
        try:
            result = subprocess.run(cmd, timeout=max(0., seconds))
        except subprocess.TimeoutExpired as exc:  # run kills and reaps before raising
            raise PartFailure('timeout') from exc
        except OSError as exc:
            if exc.errno != errno.ENOMEM:
                raise
            raise PartFailure('out of memory') from exc
        if result.returncode < 0:
            raise PartFailure(signal.Signals(-result.returncode).name)
        if result.returncode == _MEMORY:
            raise PartFailure('out of memory')
        if result.returncode == _NO_COPY:
            raise PartFailure('decimation failed')
        result.check_returncode()  # e.g. missing dependencies are not bad geometry
        with np.load(root / 'result.npz', allow_pickle=False) as data:
            return [(data[f'v{i}'], data[f'f{i}']) for i in range(len(data.files) // 2)]


def _worker(root, options):
    import numpy as np

    with np.load(root / 'part.npz', allow_pickle=False) as data:
        vertices, faces = data['vertices'], data['faces']
    if options is None:
        import fast_simplification
        # Even small meshes can crash native code; don't retry an identical input.
        target = min(20_000, max(4, len(faces) // 2))
        if target >= len(faces):
            return _NO_COPY
        v, f = fast_simplification.simplify(vertices, faces, target_count=target)
        if not 4 <= len(f) <= 20_000 or len(f) >= len(faces) or not np.isfinite(v).all():
            return _NO_COPY
        parts = [(v, f)]
    else:
        import coacd
        coacd.set_log_level('warn')
        parts = coacd.run_coacd(coacd.Mesh(vertices, faces), **options)
    arrays = {f'{label}{i}': a for i, pair in enumerate(parts) for label, a in zip('vf', pair)}
    np.savez(root / 'result.npz', **arrays)
    return 0


if __name__ == '__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    limit = 32 << 30
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    limit = min(n for n in (limit, soft, hard) if n != resource.RLIM_INFINITY)
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    try:
        sys.exit(_worker(Path(sys.argv[1]), json.loads(sys.argv[2])))
    except MemoryError:
        sys.exit(_MEMORY)
    except OSError as exc:
        if exc.errno != errno.ENOMEM:
            raise
        sys.exit(_MEMORY)
