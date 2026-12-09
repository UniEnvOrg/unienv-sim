"""Per-backend G7 receipts. Missing or ambiguous observations are a cache miss."""
from dataclasses import asdict
from hashlib import sha256
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

from .. import store
from ..spec import _json_bytes
from .common import LOADED_REPORT, LOCK, REPORT, SIDECAR, VERIFY_REPORT_SCHEMA, staged, write_bytes
from .pack import record


# Bump for G7 contract changes not reflected in the observed source bytes.
SPEC = 1
HARNESS = 1
_HEX = re.compile(r"[0-9a-f]{64}")
_POLICY = ("_g7_reuse.py", "verify.py", "parity.py", "checks.py", "common.py")
_POLICY_ROOT = Path(__file__).resolve().parent


def _digest(value):
    return sha256(_json_bytes(value)).hexdigest()


def _read(path, expected=None):
    if path.parent.is_symlink() or not store._regular(path):
        raise ValueError("G7 receipt is not a regular file")
    data = path.read_bytes()
    if expected is not None and sha256(data).hexdigest() != expected:
        raise ValueError("G7 receipt hash does not match")
    return store.parse_json(data)


def loaded_record(path, payload):
    """Bind the raw matrix evaluated for a gave_up disposition."""
    try:
        if store._regular(path):
            data = path.read_bytes()
            if store.parse_json(data) == payload:
                return {'sha256': sha256(data).hexdigest(), 'size': len(data)}
    except (OSError, ValueError):
        pass
    return None


def package_inputs(envelope, sidecar):
    return {**{name: sidecar[name] for name in ('id', 'version', 'digest', 'parts', 'tier')},
            'authored': {name: record(envelope / name) for name in (LOCK, 'package.toml')}}


def _git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.DEVNULL, timeout=30)


def _src(path):
    parts = PurePosixPath(path).parts
    if len(parts) >= 4 and parts[0] == 'packages' and parts[2] == 'src':
        return '/'.join(parts[:3])
    return None


class Checkout:
    """Compare the exact Git blob bytes, not just an edit list or a clean index."""
    def __init__(self, root):
        self.root = root
        self.tip = _git(root, 'rev-parse', 'HEAD').decode().strip()
        self.main = frozenset(_git(root, 'rev-list', '--first-parent', 'origin/main').decode().splitlines())
        if self.tip not in self.main or _git(root, 'status', '--porcelain', '--untracked-files=no'):
            raise ValueError('G7 reuse requires a clean first-parent origin/main checkout')
        self.tree = self._tree(self.tip)
        self._trees = {self.tip: self.tree}
        self._hashes = {}
        # Untracked/ignored source or data could shadow a tracked dependency.
        # Python bytecode caches are derived artifacts, not authored inputs.
        if any(path not in self.tree for path in _git(root, 'ls-files', '-z', '--others', '--', 'packages')
               .decode().split('\0') if _src(path) and '__pycache__' not in PurePosixPath(path).parts):
            raise ValueError('Unexpected files under a G7 source tree')

    def _tree(self, tip):
        result = {}
        for entry in _git(self.root, 'ls-tree', '-rz', tip).decode().split('\0'):
            if entry:
                key, name = entry.split('\t', 1)
                mode, kind, blob = key.split()
                result[name] = (mode, kind, blob)
        return result

    def _blob(self, blob):
        if blob not in self._hashes:
            self._hashes[blob] = sha256(_git(self.root, 'cat-file', 'blob', blob)).hexdigest()
        return self._hashes[blob]

    def files(self, modules, backend):
        if not isinstance(modules, list) or not modules or not all(isinstance(p, str) for p in modules):
            raise ValueError('No verified G7 module set')
        files = set(modules)
        if not all(_src(path) and path.endswith('.py') for path in files):
            raise ValueError('Unresolved G7 module source')
        roots = {_src(path) for path in files}
        files.update(path for path in self.tree if _src(path) in roots and not path.endswith('.py'))
        files.update((_POLICY_ROOT / name).relative_to(self.root).as_posix() for name in _POLICY)
        ledger = f'docs/backends/upstream/{backend}.yaml'
        if ledger in self.tree:
            files.add(ledger)
        elif (self.root / ledger).exists():
            raise ValueError('Untracked G7 coverage policy')
        return files

    def live_hash(self, path):
        source = self.root / path
        if source.resolve() != source or not source.is_file():
            raise ValueError('Unresolved G7 repo input')
        return record(source)['sha256']

    def tree_hash(self, tree, path):
        mode, kind, blob = tree[path]
        if kind != 'blob' or mode not in {'100644', '100755'}:
            raise ValueError('Ambiguous G7 repo input')
        return self._blob(blob)

    def matches(self, files, origin, modules, backend):
        if origin not in self.main or set(files) != self.files(modules, backend):
            return False
        if origin not in self._trees:
            self._trees[origin] = self._tree(origin)
        base = self._trees[origin]
        # A new or removed non-Python input must also invalidate reuse.
        roots = {_src(p) for p in modules}
        if any(_src(p) in roots and not p.endswith('.py') and p not in files for p in base):
            return False
        return all(digest == self.tree_hash(base, path) == self.tree_hash(self.tree, path) == self.live_hash(path)
                   for path, digest in files.items())


def checkout():
    root = Path(__file__).resolve().parents[5]
    try:
        if _git(root, 'rev-parse', '--show-toplevel').decode().strip() != str(root):
            return None
        return Checkout(root)
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError):
        return None


class Runtime:
    """Use the same worker and owned-host interpreters as stock dispatch."""
    def __init__(self, host_env, supervisor):
        self.host_env = dict(value.split('=', 1) for value in host_env)
        self.supervisor = supervisor
        self.cwd, self.env = supervisor._context if supervisor else (Path.cwd(), dict(os.environ))

    def _environment(self, interpreter, patch):
        from unienv_sim.assets import _g7_inputs

        probe = subprocess.check_output([interpreter, '-c',
            f'from {_g7_inputs.__name__} import environment, _origins; print(environment(), _origins())'],
            cwd=self.cwd, env={**self.env, **dict(patch)}, stderr=subprocess.DEVNULL, timeout=60).decode().strip()
        version, imports = probe.split()
        if not all(_HEX.fullmatch(value) for value in (version, imports)):
            raise ValueError('G7 environment returned no digest')
        return {'environment': version, 'import_path': imports}

    def probe(self, backend):
        from unienv_sim.remote.launch import _env_interpreter

        try:
            cell = self.supervisor.cells[backend] if self.supervisor else None
            worker, patch = (cell.interpreter, cell.env) if cell else (sys.executable, ())
            host = cell.host_python if cell else (_env_interpreter(self.host_env[backend]) if backend in self.host_env else None)
            # Don't expose values in the evidence. Include knobs that affect the
            # backend or configure its import/loader. PYTHONPATH ordering is
            # preserved; only relocation of the checkout itself is ignored.
            prefixes = ('CUDA_', 'NVIDIA_', 'JAX_', 'XLA_', 'WARP_', 'GENESIS_', 'ISAAC_', 'ISAACLAB_',
                        'OVPHYSX_', 'NEWTON_', 'MUJOCO_', 'UNIENV_SIM_', 'OMNI_KIT_')
            keys = {'PYTHONPATH', 'LD_LIBRARY_PATH', 'DYLD_LIBRARY_PATH', 'PATH'}
            relevant = {key: value for key, value in {**self.env, **dict(patch)}.items()
                        if key in keys or key.startswith(prefixes)}
            root = str(Path(__file__).resolve().parents[5])
            relevant = {key: value.replace(root, '<checkout>') for key, value in relevant.items()}
            cell_spec = asdict(cell) if cell else None
            if cell_spec:
                cell_spec['env'] = sorted((key, value.replace(root, '<checkout>')) for key, value in patch)
            cfg = self.cwd / 'unienv_sim.toml'
            return {'worker': self._environment(worker, patch),
                    **({'host': self._environment(host, patch)} if host else {}),
                    'dispatch': _digest((worker, host, cell_spec, relevant,
                                         record(cfg) if cfg.is_file() else None))}
        except (KeyError, OSError, RuntimeError, TypeError, ValueError, subprocess.SubprocessError):
            return None


def _binding(checkout, runtime, backend, observed):
    if checkout is None or runtime is None or not isinstance(observed, dict):
        return None
    try:
        expected = runtime.probe(backend)
        if expected is None or set(observed) != set(expected) - {'dispatch'}:
            return None
        module_digests = {}
        for role, actual in observed.items():
            if {k: actual[k] for k in ('environment', 'import_path')} != expected[role]:
                return None
            for path, digest in actual['modules'].items():
                if module_digests.setdefault(path, digest) != digest:
                    return None
        modules = sorted(module_digests)
        files = {path: checkout.live_hash(path) for path in sorted(checkout.files(modules, backend))}
        if any(files.get(path) != digest for path, digest in module_digests.items()) or not checkout.matches(
                files, checkout.tip, modules, backend):
            return None
        return {'modules': modules, 'files': files, 'environment': expected, 'spec': SPEC, 'harness': HARNESS}
    except (AttributeError, KeyError, OSError, TypeError, ValueError, UnicodeError, subprocess.SubprocessError):
        return None


def seal(envelope, package, backend, raw, verdict, checkout, runtime, observed):
    fingerprint = _binding(checkout, runtime, backend, observed) if checkout is not None and observed else None
    if fingerprint is None:
        return None
    receipt = {'source_sha': checkout.tip, 'package': package, 'backend': backend,
               'fingerprint': fingerprint, 'row': raw, 'verdict': verdict}
    data = _json_bytes(receipt) + b'\n'
    digest = sha256(data).hexdigest()
    claim = {'source_sha': checkout.tip, 'receipt_sha256': digest}
    copy_receipt(envelope, claim, data)
    return claim


def copy_receipt(envelope, claim, data):
    digest = claim['receipt_sha256']
    if sha256(data).hexdigest() != digest:
        raise ValueError('G7 receipt changed while verifying')
    path = _receipt_path(envelope, digest)
    if path.parent.is_symlink() or path.parent.parent.is_symlink():
        raise ValueError('G7 receipt directory cannot be a symlink')
    path.parent.mkdir(parents=True, exist_ok=True)
    write_bytes(path, data)


def _receipt_path(envelope, digest):
    if not _HEX.fullmatch(digest):
        raise ValueError('Invalid G7 receipt digest')
    return envelope / 'reports/g7' / (digest + '.json')


def _validate(envelope, backend, claim, package, checkout, runtime):
    if checkout is None or runtime is None:
        raise ValueError('G7 reuse requires a merged main checkout and its launch environment')
    path = _receipt_path(envelope, claim['receipt_sha256'])
    if path.parent.parent.is_symlink():
        raise ValueError('G7 receipt directory cannot be a symlink')
    body = _read(path, claim['receipt_sha256'])
    fingerprint = body['fingerprint']
    origin = claim['source_sha']
    if (body['package'] != package or body['backend'] != backend or body['row']['backend'] != backend
            or body['source_sha'] != origin or not body['verdict']['admissible']
            or 'gave_up' in (body['row']['status'], body['verdict']['status'])
            or fingerprint['spec'] != SPEC or fingerprint['harness'] != HARNESS
            or fingerprint['environment'] != runtime.probe(backend)
            or not checkout.matches(fingerprint['files'], origin, fingerprint['modules'], backend)):
        raise ValueError(f'{backend}: G7 reuse fingerprint or receipt does not match')
    return body


def candidates(roots, package, backends, checkout, runtime):
    """Find valid checked originals, even when a prior verify reused them."""
    rows = {}
    if checkout is None:
        return rows
    for root in roots:
        try:
            envelopes = staged(Path(root))
        except (OSError, ValueError):
            continue
        for envelope in envelopes:
            try:
                previous = _read(envelope / REPORT)
                sidecar = _read(envelope / SIDECAR)
                if (previous['schema'] != VERIFY_REPORT_SCHEMA or not previous['ok']
                        or previous['gates']['G7']['status'] != 'passed' or LOADED_REPORT in previous['inputs']
                        or any(row['status'] == 'gave_up' for row in sidecar['parity'].values())
                        or previous['inputs'][SIDECAR] != record(envelope / SIDECAR)
                        or previous['parity'] != sidecar['parity'] or previous.get('g7_sha') not in checkout.main
                        or package_inputs(envelope, sidecar) != package):
                    continue
                cells = previous['g7_cells']
            except (AttributeError, KeyError, OSError, TypeError, ValueError):
                continue
            for backend in set(backends) - rows.keys():
                try:
                    cell = cells[backend]
                    claim = {key: cell[key] for key in ('source_sha', 'receipt_sha256')}
                    verdict = dict(previous['parity'][backend])
                    reuse = verdict.pop('reused_from', None)
                    if (cell['mode'] == 'fresh' and (claim['source_sha'] != previous['g7_sha'] or reuse is not None)
                            or cell['mode'] == 'reused' and reuse != claim or cell['mode'] not in ('fresh', 'reused')):
                        continue
                    body = _validate(envelope, backend, claim, package, checkout, runtime)
                    if body['verdict'] == verdict:
                        rows[backend] = claim, body, _receipt_path(envelope, claim['receipt_sha256']).read_bytes()
                except (AttributeError, KeyError, OSError, TypeError, ValueError, UnicodeError, subprocess.SubprocessError):
                    continue
    return rows


def validate_publish(envelope, report, sidecar, checkout, runtime):
    cells = report.get('g7_cells', {})
    reused = {b: row['reused_from'] for b, row in sidecar['parity'].items() if 'reused_from' in row}
    if report.get('g7_reused_from'):
        raise ValueError('Legacy G7 reuse requires fresh verification')
    if not reused and not cells:
        return
    try:
        if (LOADED_REPORT in report.get('inputs', {}) or any(row['status'] == 'gave_up' for row in sidecar['parity'].values())):
            raise ValueError('G7 disposition matrices cannot contain reuse receipts')
        if (set(cells) != set(sidecar['parity']) or any(c['mode'] not in ('fresh', 'reused') for c in cells.values())
                or set(reused) != {b for b, c in cells.items() if c['mode'] == 'reused'}):
            raise ValueError('G7 reuse claims do not match the verified rows')
        if reused and (checkout is None or report['g7_sha'] != checkout.tip):
            raise ValueError('G7 reuse must be published from its verified merged main checkout')
        if reused:
            package = package_inputs(envelope, sidecar)
            for backend, claim in reused.items():
                if cells[backend] != {'mode': 'reused', **claim}:
                    raise ValueError('G7 reuse claim disagrees with the verification report')
                body = _validate(envelope, backend, claim, package, checkout, runtime)
                if sidecar['parity'][backend] != {**body['verdict'], 'reused_from': claim}:
                    raise ValueError('G7 reused verdict differs from the original receipt')
    except (AttributeError, KeyError, OSError, TypeError, ValueError, UnicodeError, subprocess.SubprocessError) as exc:
        raise ValueError(f'Invalid G7 reuse: {exc}') from exc


def clear_outputs(envelope):
    for name in ('portable.json', 'portable-manifests.json', 'loaded.json'):
        (envelope / 'reports' / name).unlink(missing_ok=True)
