"""Per-backend G7 receipts. Missing or ambiguous observations are a cache miss."""
from dataclasses import asdict
from hashlib import sha256
import os
from pathlib import Path, PurePosixPath
from time import monotonic
import re
import subprocess
import sys

from .. import store
from ..spec import _json_bytes
from .common import LOADED_REPORT, LOCK, REPORT, SIDECAR, VERIFY_REPORT_SCHEMA, staged, write_bytes
from .pack import record


# Bump for G7 contract changes not reflected in the observed source bytes.
SPEC = 1
HARNESS = 2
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
        from unienv_sim.assets._g7_inputs import FileDigests

        self.host_env = dict(value.split('=', 1) for value in host_env)
        self.supervisor = supervisor
        self.cwd, self.env = supervisor._context if supervisor else (Path.cwd(), dict(os.environ))
        self.root = Path(__file__).resolve().parents[5]
        self.files = FileDigests()
        self.probe_env = None
        self._probed = {}
        self._gpus = {}

    def _environment(self, interpreter, env, argv, backend, external):
        from unienv_sim.assets import _g7_inputs
        from contextlib import nullcontext
        from .parity import private_python

        key = interpreter, tuple(sorted(env.items())), tuple(argv), backend if argv else None
        if key in self._probed:
            previous = self._probed[key]
            if set(external) <= previous['external'].keys():
                return {**previous, 'external': {name: previous['external'][name] for name in external}}
        else:
            previous = None
        if previous is None or not set(external) <= previous['external'].keys():
            import json

            start = monotonic()
            if self.probe_env is not None:
                current = {**env, **{k: self.probe_env[k] for k in ('PYTHONPYCACHEPREFIX', _g7_inputs.PYCACHE)}}
                current.pop('PYTHONDONTWRITEBYTECODE', None)
                context = nullcontext(current)
            else:
                context = private_python(env, use_current=True)
            with context as isolated:
                raw = subprocess.check_output([interpreter, '-c',
                    f'from {_g7_inputs.__name__} import probe; import json, sys; '
                    'print(json.dumps(probe(*json.loads(sys.argv[1]))))',
                    json.dumps([str(self.root), argv, backend, sorted(set(external) | (previous['external'].keys() if previous else set()))])],
                    cwd=self.cwd, env=isolated, stderr=subprocess.PIPE, timeout=90)
            self._probed[key] = store.parse_json(raw)
            print(f'G7 input reprobe {backend}: {monotonic() - start:.3f}s', flush=True)
        result = self._probed[key]
        return {**result, 'external': {name: result['external'][name] for name in external}}

    def _devices(self, effective, env, backend):
        # With no visible GPU, the cell cannot have a CUDA device input. On
        # GPU lanes conservatively bind every physical device visible to the
        # machine (Kit graphics can ignore CUDA_VISIBLE_DEVICES), order/UUID,
        # and the driver. The effective device/env are bound separately.
        if (env.get('CUDA_VISIBLE_DEVICES') in ('', '-1')
                and (str(effective['device']).startswith('cpu') or backend == 'mujoco' and effective['device'] is None)):
            return None
        if 'all' not in self._gpus:
            raw = subprocess.check_output(['nvidia-smi', '--query-gpu=index,uuid,name,driver_version,pci.bus_id',
                                           '--format=csv,noheader'], env=env, cwd=self.cwd, timeout=15)
            rows = [line.split(', ') for line in raw.decode().splitlines()]
            if not rows or any(len(row) != 5 or not row[1].startswith('GPU-') for row in rows):
                raise ValueError('Cannot identify the accelerator and driver')
            self._gpus['all'] = _digest(rows)
        return self._gpus['all']

    def _plan(self, backend):
        from unienv_sim.assets._g7_inputs import PYCACHE, injectable
        from unienv_sim.remote.launch import _env_interpreter
        from .parity import _command

        cell = self.supervisor.cells[backend] if self.supervisor else None
        worker, patch = (cell.interpreter, dict(cell.env)) if cell else (sys.executable, {})
        host = cell.host_python if cell else (_env_interpreter(self.host_env[backend]) if backend in self.host_env else None)
        env = {**self.env, **patch}
        if injectable(env):
            raise ValueError('Native loader injection is not attestable')
        # Keep the externally visible metadata path-free. User-owned arbitrary
        # env values (including secrets) aren't needed in the public claim.
        prefixes = ('CUDA_', 'NVIDIA_', 'JAX_', 'XLA_', 'WARP_', 'GENESIS_', 'ISAAC_', 'ISAACLAB_',
                    'OVPHYSX_', 'NEWTON_', 'MUJOCO_', 'UNIENV_SIM_', 'OMNI_KIT_', 'OMP_', 'MKL_',
                    'OPENBLAS_', 'BLIS_', 'VECLIB_', 'NUMEXPR_', 'TBB_', 'GOMP_', 'KMP_', 'LD_',
                    'DYLD_', 'PYTHON', 'PXR_', 'EGL_', 'VK_')
        skip = {PYCACHE, 'PYTHONPYCACHEPREFIX', 'PYTHONDONTWRITEBYTECODE', 'UNIENV_SIM_G7_CHECKOUT',
                'UNIENV_SIM_KIT_AUDIT_ROOT'}
        relevant = {key: value.replace(str(self.root), '<checkout>') for key, value in env.items()
                    if key not in skip and (key == 'PATH' or key.startswith(prefixes))}
        cell_spec = asdict(cell) if cell else None
        if cell_spec:
            cell_spec['env'] = sorted((key, value.replace(str(self.root), '<checkout>'))
                                      for key, value in patch.items() if key not in skip)
        cfg = self.cwd / 'unienv_sim.toml'
        argv = _command('g7-input', 'g7-output', backends=(backend,), interpreter=worker,
                        host_env=(f'{backend}={self.host_env[backend]}',) if backend in self.host_env else (),
                        host_python=cell.host_python if cell else None, device=cell.device if cell else None,
                        timeout=cell.timeout if cell else None)[3:]
        dispatch = _digest((worker, host, cell_spec, relevant, record(cfg) if cfg.is_file() else None))
        return worker, host, env, argv, dispatch

    def probe(self, backend, observed):
        worker, host, env, argv, dispatch = self._plan(backend)
        roles = {'controller': worker, 'worker': worker, **({'host': host} if host else {})}
        if set(roles) != set(observed):
            raise ValueError('Missing G7 process observation')
        signature = {}
        for role, interpreter in roles.items():
            packet = observed[role]
            if packet['isolated_bytecode'] is not True:
                raise ValueError('Unattested Python cache')
            inputs = self._environment(interpreter, env, argv if role == 'controller' else (), backend, packet['external'])
            if any(inputs[k] != packet[k] for k in ('environment', 'import_path', 'external')):
                raise ValueError('G7 environment or source routing changed')
            if role == 'controller' and packet['parameters'] != inputs['parameters']:
                raise ValueError('Effective G7 run parameters changed')
            signature[role] = inputs
        effective = signature['controller']['parameters']
        return {'dispatch': dispatch, 'devices': self._devices(effective, env, backend), 'processes': signature}


def _binding(checkout, runtime, backend, observed):
    if checkout is None or runtime is None or not isinstance(observed, dict):
        return None
    try:
        expected = runtime.probe(backend, observed)
        module_digests = {}
        external = {}
        start = monotonic()
        for role, actual in observed.items():
            for path, digest in actual['modules'].items():
                if module_digests.setdefault(path, digest) != digest:
                    return None
            external[role] = runtime.files.inputs(actual)
        print(f'G7 native and external input hashing {backend}: {monotonic() - start:.3f}s', flush=True)
        modules = sorted(module_digests)
        files = {path: checkout.live_hash(path) for path in sorted(checkout.files(modules, backend))}
        if any(files.get(path) != digest for path, digest in module_digests.items()) or not checkout.matches(
                files, checkout.tip, modules, backend):
            return None
        return {'modules': modules, 'files': files, 'environment': expected, 'external': external,
                'observed': {role: {k: v for k, v in actual.items() if k != 'modules'} for role, actual in observed.items()},
                'spec': SPEC, 'harness': HARNESS}
    except (AttributeError, KeyError, OSError, TypeError, ValueError, UnicodeError, subprocess.SubprocessError) as exc:
        print(f'G7 {backend} receipt fresh-only: {type(exc).__name__}: {exc}', flush=True)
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
            or fingerprint['environment'] != runtime.probe(backend, fingerprint['observed'])
            or fingerprint['external'] != {role: runtime.files.inputs(actual)
                                           for role, actual in fingerprint['observed'].items()}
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
