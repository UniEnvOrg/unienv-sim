"""Best-effort latest milestone for a disposable loaded-parity worker."""

import json
from math import isfinite
import os
from pathlib import Path
import re
import stat
from threading import Condition, Thread
from time import monotonic
from uuid import uuid4


# At most two worker phases per pair; never queue more than one pending sample.
_MAX_PAIRS = 256
_MAX_UPDATES = 48
_STAGES = frozenset({
    'worker.entry', 'asset.load.begin', 'asset.load.end', 'audit.setup.begin',
    'probe.prepare.begin', 'world.create.begin', 'world.initialize.begin', 'world.initialize.end',
    'model.readback.begin', 'model.readback.end', 'representation_evidence.begin', 'representation_evidence.end',
    'world.close.begin', 'world.close.end', 'report.finalize.begin',
    'row.capture.begin', 'row.write.begin', 'row.write.end',
} | {f'check.{name}.{side}' for name in ('rest', 'model', 'kinematics', 'collision_geometry', 'actuator_response')
     for side in ('begin', 'end')})


def new_run(directory):
    """Allocate a run identity without touching a file in the controller."""
    base, run = str(Path(os.path.abspath(directory))), uuid4().hex
    return lambda pair: {'progress': {'base': base, 'run': run, 'pair': pair}} if pair <= _MAX_PAIRS else {}


def _private(fd):
    info = os.fstat(fd)
    return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077


def _open_run(base, run):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    root = os.open(base, flags)
    try:
        if not _private(root):
            raise PermissionError('progress base is not private')
        name = f'parity-progress-{run}'
        try:
            os.mkdir(name, 0o700, dir_fd=root)
        except FileExistsError:
            pass  # Other pairs of this same run use the same snapshot.
        fd = os.open(name, flags, dir_fd=root)
        if not _private(fd):
            os.close(fd)
            raise PermissionError('progress run is not private')
        return fd
    finally:
        os.close(root)


def _replace(fd, payload):
    # A killed worker may leave one bounded temp file, never a torn latest.json.
    # The next phase discards that file without opening/reading its contents.
    tmp = '.latest.tmp'
    try:
        os.unlink(tmp, dir_fd=fd)
    except FileNotFoundError:
        pass
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd), 'wb') as stream:
        stream.write(payload)
    os.replace(tmp, 'latest.json', src_dir_fd=fd, dst_dir_fd=fd)


def worker_notes(config, *, surrogate=False):
    """Write on an unjoined daemon. A slow target never backpressures the audit."""
    if (os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW') or not hasattr(os, 'O_DIRECTORY')
            or not isinstance(config, dict)
            or set(config) != {'base', 'run', 'pair'}):
        return None
    base, run, pair = (config[k] for k in ('base', 'run', 'pair'))
    if (not isinstance(base, str) or not os.path.isabs(base) or not isinstance(run, str)
            or not re.fullmatch(r'[0-9a-f]{32}', run) or type(pair) is not int or not 1 <= pair <= _MAX_PAIRS):
        return None
    condition, start = Condition(), monotonic()
    pending, disabled, count = None, False, 0
    phase = 'surrogate' if surrogate else 'primary'

    def writer():
        nonlocal pending, disabled
        try:
            fd = _open_run(base, run)
            try:
                while True:
                    with condition:
                        condition.wait_for(lambda: pending is not None)
                        payload, pending = pending, None
                    _replace(fd, payload)
            finally:
                os.close(fd)
        except (OSError, ValueError):
            with condition:
                disabled = True
                pending = None

    try:
        Thread(target=writer, daemon=True, name='parity-progress').start()
    except RuntimeError:
        return None

    def note(stage):
        nonlocal pending, count
        if type(stage) is not str or len(stage) > 48 or stage not in _STAGES or count >= _MAX_UPDATES:
            return
        elapsed = monotonic() - start
        if not isfinite(elapsed) or not 0 <= elapsed <= 1_000_000:
            return
        with condition:
            if disabled:
                return
            count += 1
            pending = (json.dumps({'schema': 1, 'pair': pair, 'phase': phase, 'sequence': count, 'stage': stage,
                                   'worker_elapsed_s': round(elapsed, 6)}, separators=(',', ':')) + '\n').encode('ascii')
            condition.notify()

    return note
