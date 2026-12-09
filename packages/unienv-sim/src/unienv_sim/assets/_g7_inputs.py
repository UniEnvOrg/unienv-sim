"""Stock G7 runtime observations and a simulator-free environment probe."""
from csv import reader
from hashlib import sha256
from importlib import machinery, metadata
import json
import logging
import os
from pathlib import Path
from platform import machine
import stat
import sys
from time import monotonic


CHECKOUT = 'UNIENV_SIM_G7_CHECKOUT'
LOG = logging.getLogger(__name__)
PYCACHE = 'UNIENV_SIM_G7_PYCACHE'
_INJECT = ('LD_PRELOAD', 'LD_AUDIT', 'DYLD_INSERT_LIBRARIES')


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def injectable(env):
    system = Path('/etc/ld.so.preload')
    return any(env.get(k) for k in _INJECT) or (system.exists() and bool(system.read_bytes().strip()))


def _registrations(*, enumerate_files=True):
    """Versions + manifest content, not a walk of installed wheel payloads."""
    versions, records = [], {}
    for dist in metadata.distributions():
        if not dist.metadata['Name'] or not dist.version:
            raise ValueError('An installed distribution is missing its identity')
        index = dist.read_text('RECORD')
        root = dist.locate_file('').absolute()
        files = dist.read_text('entry_points.txt') or ''
        versions.append((dist.metadata['Name'], dist.version, None if index is None else sha256(index.encode()).hexdigest(),
                         sha256(files.encode()).hexdigest()))
        if index is not None and enumerate_files:
            rows = []
            for path, checksum, _ in reader(index.splitlines()):
                if checksum.startswith(('sha256=', 'sha384=', 'sha512=')):
                    rows.append(os.path.abspath(root / path))
            records.setdefault(root, set()).update(rows)
    return _digest((sys.version, sys.platform, machine(), sorted(versions, key=str))), set().union(*records.values())


def _origins(root):
    paths = []
    for entry in sys.path:
        path = Path(entry).resolve()
        paths.append('<checkout>/' + path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path))
    return _digest(paths)


def _file_digest(path):
    with path.open('rb') as stream:
        digest = sha256()
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def _native_mappings():
    """Identify mapped executable objects without tracing or starting an engine."""
    paths = set()
    with Path('/proc/self/maps').open() as stream:
        for row in stream:
            fields = row.rstrip('\n').split(maxsplit=5)
            if len(fields) != 6 or 'x' not in fields[1] or fields[5].startswith('['):
                continue  # Anonymous executable/JIT memory is not an input file.
            path = Path(fields[5])
            if not path.is_absolute():
                raise ValueError('Native executable mapping is not a file')
            info = path.stat()  # A stale/deleted/anonymous-file mapping must fail closed.
            major, minor = fields[3].split(':')
            if (info.st_dev, info.st_ino) != (os.makedev(int(major, 16), int(minor, 16)), int(fields[4])):
                raise ValueError('Native executable mapping was replaced')
            paths.add(path)
    if not paths:
        raise ValueError('Cannot identify native executable mappings')
    return paths


def isolated_bytecode():
    prefix = os.environ.get(PYCACHE)
    if not prefix or sys.pycache_prefix != prefix or not Path(prefix).is_absolute() or not Path(prefix).is_dir():
        return False
    try:
        return all(Path(cached).is_relative_to(prefix) for module in sys.modules.copy().values()
                   if (cached := getattr(module, '__cached__', None)))
    except (TypeError, ValueError):
        return False


def parameters(args, backend):
    from dataclasses import asdict

    from .loaded_parity import ParityTolerances

    devices = dict(value.split('=', 1) for value in args.backend_device)
    return {'samples': args.samples, 'seed': args.seed, 'visual': args.visuals,
            'device': devices.get(backend, args.device), 'tolerances': asdict(ParityTolerances())}


def cli_parameters(argv, backend):
    import argparse

    from .commands import install_parser

    parser = argparse.ArgumentParser()
    install_parser(parser.add_subparsers(dest='command', required=True))
    return parameters(parser.parse_args(argv), backend)


def snapshot(role):
    """Observe modules/environment before returning a completed stock verdict."""
    if not os.environ.get(CHECKOUT):
        return None
    start = monotonic()
    result = None
    try:
        root = Path(os.environ[CHECKOUT]).resolve(strict=True)
        if injectable(os.environ) or not isolated_bytecode():
            return None
        environment, owners = _registrations()
        repo, external, data = {}, {}, set()
        for alias, module in sys.modules.copy().items():
            spec = getattr(module, '__spec__', None)
            origin = getattr(spec, 'origin', None) or getattr(module, '__file__', None)
            project = alias.split('.', 1)[0].startswith('unienv_sim')
            if not origin or origin in ('built-in', 'frozen') or origin.startswith('<'):
                if project:
                    raise ValueError('No on-disk project module')
                continue
            path = Path(origin).resolve(strict=True)
            if path.suffix in ('.pyc', '.pyo'):
                raise ValueError('Sourceless module cannot seed reuse')
            if path.is_relative_to(root):
                if path.suffix != '.py':
                    raise ValueError('Ambiguous checkout module')
                repo[path.relative_to(root).as_posix()] = _file_digest(path)
                continue
            if project:
                raise ValueError('Project module did not load from this checkout')
            if os.path.abspath(origin) in owners or str(path) in owners:
                continue  # Immutable wheel files are represented by RECORD.
            if not path.is_file():
                raise ValueError('No source for an external module')
            name = getattr(spec, 'name', None) or alias
            # Preserve the path Python selected as well as resolve it again
            # from this environment before use. Multiple aliases are allowed.
            if name in external and external[name] != str(path):
                raise ValueError('Ambiguous external module identity')
            external[name] = str(path)
            top = sys.modules.get(name.split('.', 1)[0])
            for location in getattr(top, '__path__', ()):
                location = Path(location).resolve(strict=True)
                if path.is_relative_to(location):
                    data.add(str(location))
        native = sorted(str(p) for p in _native_mappings() if str(p) not in owners)
        result = {'modules': repo, 'environment': environment, 'import_path': _origins(root),
                  'external': external, 'package_dirs': sorted(data), 'native': native, 'isolated_bytecode': True}
        return result
    except (AttributeError, OSError, RuntimeError, TypeError, ValueError) as exc:
        LOG.debug('G7 %s input capture unavailable: %s', role, exc)
        return None
    finally:
        print(f'G7 input capture {role}: {monotonic() - start:.3f}s ({"recorded" if result else "fresh-only"})',
              file=sys.stderr, flush=True)


def _find(name):
    """Resolve file/namespace origins without importing a parent package."""
    search = None
    prefix = []
    for part in name.split('.'):
        prefix.append(part)
        spec = machinery.PathFinder.find_spec('.'.join(prefix), search)
        if spec is None:
            raise ValueError('External loaded module is not importable in this environment')
        search = spec.submodule_search_locations
    if not spec.origin:
        raise ValueError('External loaded module has no source file')
    return str(Path(spec.origin).resolve(strict=True))


def probe(root, argv, backend, external):
    if injectable(os.environ) or not isolated_bytecode():
        raise ValueError('Native loader or bytecode is not attestable')
    environment, _ = _registrations(enumerate_files=False)
    return {'environment': environment, 'import_path': _origins(Path(root)),
            'external': {name: _find(name) for name in external},
            'parameters': cli_parameters(argv, backend) if argv else None}


def _raise(error):
    raise error


class FileDigests:
    """Verify-scoped byte cache shared by cells; every lookup checks file identity."""
    def __init__(self):
        self._seen = {}

    def file(self, path):
        path = Path(path)
        info = path.stat()
        if not stat.S_ISREG(info.st_mode):
            raise ValueError('Nonregular G7 input')
        def key(s):
            return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns
        identity = key(info)
        if identity not in self._seen:
            digest = _file_digest(path)
            if key(path.stat()) != identity:
                raise ValueError('G7 input changed while hashing')
            self._seen[identity] = digest
        return self._seen[identity]

    def inputs(self, observed):
        files = set(observed['external'].values()) | set(observed['native'])
        for entry in observed['package_dirs']:
            root = Path(entry)
            # Don't allow a symlinked directory to hide an unscanned data tree.
            for base, dirs, names in os.walk(root, onerror=_raise):
                dirs[:] = [name for name in dirs if name != '__pycache__']
                if any((Path(base) / name).is_symlink() for name in dirs):
                    raise ValueError('Ambiguous external package data directory')
                files.update(str(Path(base) / name) for name in names if not name.endswith(('.py', '.pyc', '.pyo')))
        return {name: self.file(name) for name in sorted(files)}
