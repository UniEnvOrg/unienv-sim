"""Process isolation and report collection for the loaded asset parity CLI."""
import argparse
import json
from math import isfinite
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory

from ._cache_store import cache_home
from ._parity_triage import classify_build


def _error(path, backend, detail, *, stage="native_build", cause=None):
    cause = cause or classify_build(backend, detail, imported=stage != 'import')
    excluded = stage == 'import' and cause in ('non_standalone_candidate', 'asset_defect')
    return {'source': str(path), 'backend': backend, 'status': 'excluded' if excluded else 'failed', 'items': [
        {'check': stage, 'subject': str(path), 'category': 'refused', 'status': 'excluded' if excluded else 'failed',
         'cause': cause, 'detail': detail}]}


def _not_run(path, backend, detail):
    return {'source': str(path), 'backend': backend, 'status': 'incomplete', 'items': [
        {'check': 'worker', 'subject': str(path), 'category': 'refused', 'status': 'unavailable',
         'cause': 'worker_interrupted', 'detail': detail}]}


def _names(groups):
    return tuple(dict.fromkeys(name for group in groups or () for name in group.split(',') if name))


def _files(args):
    from .corpus import CorpusSource, _assets
    from .manifest import package_manifests

    items = [str(m.path) for package in args.package for m in package_manifests(package)]
    for root in args.source:
        items += [str(path) for _,_,path in _assets((CorpusSource(root.name, str(root), tuple(args.pattern)),), cache_home() / 'corpus')]
    return sorted(set(items))


def _publish(out, reports):
    # The last completed backend is always usable, even if a later simulator
    # gets stuck in a native compile or the nightly deadline interrupts it.
    from collections import Counter

    failed = sum(r['status'] == 'failed' for r in reports)
    incomplete = sum(r['status'] == 'incomplete' for r in reports)
    causes = Counter(i.get('cause', 'unexplained') for r in reports for i in r['items'] if i['status'] == 'failed')
    exclusions = Counter(i['cause'] for r in reports for i in r['items'] if i['status'] == 'excluded')
    approximations = Counter(i['cause'] for r in reports for i in r['items'] if i['status'] == 'approximated')
    payload = {'schema': 1, 'reports': reports, 'failed': failed, 'incomplete': incomplete,
               'excluded': sum(r['status'] == 'excluded' for r in reports), 'exclusion_causes': dict(exclusions),
               'failure_causes': dict(causes), 'approximation_causes': dict(approximations)}
    with NamedTemporaryFile('w', dir=out.parent, delete=False, encoding='utf-8') as f:
        stage = Path(f.name)
        try:
            json.dump(payload, f, indent=2, allow_nan=False)
        except BaseException:
            f.close()
            stage.unlink(missing_ok=True)
            raise
    stage.replace(out)
    return failed, incomplete


def run(args):
    if args.samples < 1 or not isfinite(args.timeout) or args.timeout <= 0:
        raise ValueError('Loaded parity requires positive --samples and finite positive --timeout')
    paths = _files(args)
    backends = _names(args.backends)
    if not backends or not paths:
        raise ValueError('Loaded asset parity needs at least one asset and backend')
    from ..plugins import get_backend

    for backend in backends:
        get_backend(backend)
    host_envs = {}
    devices = {}
    for keys, store in ((args.host_env, host_envs), (args.backend_device, devices)):
        for definition in keys:
            key, _, value = definition.partition('=')
            if key not in backends or not value:
                raise ValueError(f'Expected backend=value for an active backend, got {definition!r}')
            store[key] = value
    args.out.parent.mkdir(parents=True, exist_ok=True)
    reports = []
    interrupted = False
    with TemporaryDirectory(prefix='unienv-loaded-parity-') as d:
        tmp = Path(d)
        for backend in backends:
            if backend == 'isaaclab' and os.environ.get('OMNI_KIT_ACCEPT_EULA', '').upper() != 'YES':
                detail = 'PhysX host not started: set OMNI_KIT_ACCEPT_EULA=YES only if you accept NVIDIA’s EULA'
                reports.extend(_error(path, backend, detail, cause='environment') for path in paths)
                _publish(args.out, reports)
                continue
            config = {'paths': paths, 'backend': backend, 'device': devices.get(backend, args.device),
                      'host_env': host_envs.get(backend), 'timeout': args.timeout, 'visual': args.visuals,
                      'samples': args.samples, 'seed': args.seed}
            request, journal = tmp/'request.json', tmp/f'{backend}.jsonl'
            request.write_text(json.dumps(config))
            command = [sys.executable,'-m','unienv_sim.assets._parity_runner',str(request),str(journal)]
            error_log = ''
            # A single backend worker and, if selected, a single long-lived
            # hosted simulator per backend. Its stdin pipe tears down on exit.
            try:
                with (tmp/'worker.log').open('w+b') as log:
                    subprocess.run(command, stdout=log, stderr=log, check=True,
                                   timeout=args.timeout * (1 + len(paths)))
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                with (tmp/'worker.log').open('rb') as log:
                    log.seek(max(0, log.seek(0, os.SEEK_END)-4096))
                    error_log = f'{type(exc).__name__}: {exc}\n' + log.read().decode(errors='replace')
            completed = {}
            if journal.is_file():
                for row in journal.read_text().splitlines():
                    try:
                        report = json.loads(row)
                    except ValueError:
                        continue
                    completed[report['source']] = report
            missing = [p for p in paths if p not in completed]
            interrupted |= bool(missing)
            # The first missing input may have triggered a native crash; its
            # successors were never reached. Neither is an observed mismatch.
            first_missing = missing[0] if missing else None
            for path in paths:
                if path in completed:
                    reports.append(completed[path])
                else:
                    detail = ((error_log or 'worker did not return a report') if path == first_missing else
                              f'Not checked after worker interruption at {first_missing}')
                    reports.append(_not_run(path, backend, detail))
            _publish(args.out, reports)
    failed, incomplete = _publish(args.out, reports)
    excluded = sum(r['status'] == 'excluded' for r in reports)
    print(f'Loaded parity: {len(reports)} inputs ({failed} failed, {incomplete} incomplete, {excluded} excluded) '
          f'→ {args.out}', flush=True)
    return int(bool(failed or interrupted or (args.require_coverage and (incomplete or excluded))))


def _worker(config, journal):
    from ..plugins import get_backend
    from ..remote import HostConfig
    from ..remote.launch import HostCallUncertain, Session
    from .asset import Asset
    from .loaded_parity import run_loaded

    backend, timeout = config['backend'], config['timeout']
    launcher = None
    spec = get_backend(backend)
    if config['host_env']:
        launcher = Session(spec, HostConfig(env=config['host_env'], startup_timeout=timeout, call_timeout=timeout))
    try:
        host = HostConfig(address=launcher.address, startup_timeout=timeout, call_timeout=timeout) if launcher else None
        with journal.open('a') as log:
            for path in config['paths']:
                try:
                    asset = Asset.load(path)
                except Exception as exc:
                    r = _error(path, backend, f'{type(exc).__name__}: {exc}', stage='import')
                else:
                    try:
                        r = run_loaded(asset, backend, device=config['device'], host=host,
                                       samples=config['samples'], seed=config['seed'], visual=config['visual'])
                        r['source'] = path
                    except HostCallUncertain as exc:
                        # An attached client cannot safely continue on a lease
                        # whose previous build/step may still be running.
                        raise RuntimeError(f'Parity host interrupted while auditing {path}') from exc
                    except Exception as exc:
                        r = _error(path, backend, f'{type(exc).__name__}: {exc}')
                log.write(json.dumps(_finite(r), allow_nan=False) + '\n')
                log.flush()
    finally:
        if launcher:
            launcher.close()


def _finite(value):
    if isinstance(value, float) and not isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {k: _finite(v) for k,v in value.items()}
    if isinstance(value, (list,tuple)):
        return [_finite(v) for v in value]
    return value


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('request', type=Path)
    p.add_argument('journal', type=Path)
    args = p.parse_args()
    _worker(json.loads(args.request.read_text()), args.journal)
