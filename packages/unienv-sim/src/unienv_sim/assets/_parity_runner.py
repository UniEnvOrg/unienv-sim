"""Process isolation and report collection for the loaded asset parity CLI."""
import argparse
import json
from math import isfinite
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import monotonic

from .cache_store import cache_home
from ._parity_triage import classify_build, empty_mjcf_fragment, import_exclusion, mjcf_include_sites


def _error(path, backend, detail, *, stage="native_build", cause=None):
    cause = cause or classify_build(backend, detail, imported=stage != 'import')
    excluded = stage == 'import' and cause in ('non_standalone_candidate', 'asset_defect')
    status = ('excluded' if excluded else 'incomplete' if cause == 'resource_budget' else 'failed')
    return {'source': str(path), 'backend': backend, 'status': status, 'items': [
        {'check': stage, 'subject': str(path), 'category': None if excluded else 'refused',
         'status': 'unavailable' if status == 'incomplete' else status, 'cause': cause, 'detail': detail}]}


# These causes invalidate even a non-strict run. An unknown worker failure is
# not a known coverage limitation; expose it as unexplained in the report.
_WORKER_FAILURES = {'worker_timeout', 'resource_budget', 'unexplained'}


def _not_run(path, backend, detail, *, timeout=False):
    cause = classify_build(backend, detail)
    if cause != 'resource_budget':
        cause = 'worker_timeout' if timeout else 'unexplained'
    return {'source': str(path), 'backend': backend, 'status': 'incomplete', 'items': [
        {'check': 'worker', 'subject': str(path), 'category': 'refused', 'status': 'unavailable',
         'cause': cause, 'detail': detail}]}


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
    # Atomically preserve a usable snapshot on interruptions and deadlines.
    from collections import Counter

    commits = {r.get('audit_commit') for r in reports}
    if len(commits) > 1:
        raise ValueError('Refusing to combine asset parity rows from different or unstamped commits')
    totals = Counter(r['status'] for r in reports)
    failed = sum(r['status'] == 'failed' for r in reports)
    incomplete = sum(r['status'] == 'incomplete' for r in reports)
    causes = Counter(i.get('cause', 'unexplained') for r in reports for i in r['items'] if i['status'] == 'failed')
    exclusions = Counter(i['cause'] for r in reports for i in r['items'] if i['status'] == 'excluded')
    approximations = Counter(i['cause'] for r in reports for i in r['items'] if i['status'] == 'approximated')
    # An asset can have more than one cause. Count each cause once per
    # incomplete asset, even if several actuator channels hit the same bound.
    incomplete_causes = Counter(cause for r in reports if r['status'] == 'incomplete'
                                for cause in ({i.get('cause') or 'unexplained' for i in r['items']
                                               if i['status'] == 'unavailable' and 'limitation' not in i} or {'unexplained'}))
    limitations = Counter(i['limitation'] for r in reports for i in r['items']
                          if i['status'] == 'unavailable' and 'limitation' in i)
    payload = {'schema': 1, 'reports': reports, 'failed': failed, 'incomplete': incomplete,
               'counts': dict(totals), 'audit_commit': next(iter(commits), None),
               'excluded': totals['excluded'], 'exclusion_causes': dict(exclusions),
               'failure_causes': dict(causes), 'approximation_causes': dict(approximations),
               'incomplete_causes': dict(incomplete_causes), 'documented_unavailable': dict(limitations)}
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


def _interrupt(signum, frame):
    # Unwind owned subprocesses/host leases on a supervisor's SIGTERM.
    raise SystemExit(128 + signum)


def run(args):
    from threading import current_thread, main_thread

    if current_thread() is not main_thread():
        return _run(args)
    previous = signal.signal(signal.SIGTERM, _interrupt)
    try:
        return _run(args)
    finally:
        signal.signal(signal.SIGTERM, previous)


def _emit_progress(line):
    try:
        print('Loaded parity progress ' + line, file=sys.stderr, flush=True)
    except OSError:
        pass  # Observability must not alter the verdict.


def _progress_event(start, stage, *, backend=None, pair=None, emit=_emit_progress):
    event = {'schema': 1, 'stage': stage, 'elapsed_s': round(monotonic() - start, 6)}
    if backend is not None:
        event.update(backend=backend, pair=pair)
    emit(json.dumps(event, separators=(',', ':')))


def _run(args):
    if args.samples < 1 or not isfinite(args.timeout) or args.timeout <= 0:
        raise ValueError('Loaded parity requires positive --samples and finite positive --timeout')
    progress = getattr(args, 'progress', False)
    start = monotonic() if progress else None
    if progress:
        _progress_event(start, 'discovery.begin')
    paths = _files(args)
    xml_files = set(paths)
    for root in getattr(args, 'source', ()):
        if root.is_dir():
            xml_files.update(root.rglob('*.xml'))
            xml_files.update(root.rglob('*.mjcf'))
    include_sites = mjcf_include_sites(xml_files)
    if progress:
        _progress_event(start, 'discovery.end')
    backends = _names(args.backends)
    if not backends or not paths:
        raise ValueError('Loaded asset parity needs at least one asset and backend')
    from ..plugins import get_backend

    for backend in backends:
        get_backend(backend)
    host_envs, host_pythons, devices = {}, {}, {}
    for keys, store in ((args.host_env, host_envs), (getattr(args, 'host_python', ()), host_pythons),
                        (args.backend_device, devices)):
        for definition in keys:
            key, _, value = definition.partition('=')
            if key not in backends or not value:
                raise ValueError(f'Expected backend=value for an active backend, got {definition!r}')
            store[key] = value
    if overlap := host_envs.keys() & host_pythons.keys():
        raise ValueError(f'Choose either --host-env or --host-python for {", ".join(sorted(overlap))}')
    for backend, value in host_pythons.items():
        path = Path(value).expanduser()
        if not path.is_absolute() or not path.is_file() or not os.access(path, os.X_OK):
            raise ValueError(f'{backend}: --host-python must be an absolute executable path, got {value!r}')
        host_pythons[backend] = str(path)  # Keep the interpreter's environment symlink.
    args.out.parent.mkdir(parents=True, exist_ok=True)
    reports = list(getattr(args, 'completed', ()))
    planned = {(backend, path) for backend in backends for path in paths}
    done = {(row['backend'], row['source']) for row in reports}
    if len(done) != len(reports) or not done <= planned:
        raise ValueError('Resume rows contain duplicate or unplanned asset/backend pairs')
    interrupted = any(item['status'] == 'unavailable' and item.get('cause') in _WORKER_FAILURES
                      for row in reports for item in row['items'])
    last_report = float('-inf')
    pair = 0
    try:
        with TemporaryDirectory(prefix='unienv-loaded-parity-') as d:
            tmp = Path(d)
            for backend in backends:
                if backend == 'isaaclab' and os.environ.get('OMNI_KIT_ACCEPT_EULA', '').upper() != 'YES':
                    detail = 'PhysX host not started: set OMNI_KIT_ACCEPT_EULA=YES only if you accept NVIDIA’s EULA'
                    reports.extend(_error(path, backend, detail, cause='environment') for path in paths
                                   if (backend, path) not in done)
                    _publish(args.out, reports)
                    continue
                config = {'backend': backend, 'device': devices.get(backend, args.device),
                          'timeout': args.timeout, 'visual': args.visuals,
                          'samples': args.samples, 'seed': args.seed,
                          'ovphysx_smoke': getattr(args, 'ovphysx_smoke', False) and backend == 'ovphysx'}
                from ._g7_inputs import CHECKOUT, parameters, snapshot

                controller = snapshot('controller')
                effective = parameters(args, backend) if os.environ.get(CHECKOUT) and controller is not None else None
                if backend in host_pythons:
                    config['host_python'] = host_pythons[backend]
                for path in paths:
                    if (backend, path) in done:
                        continue
                    pair += 1
                    context = {'start': start, 'backend': backend, 'pair': pair} if progress else None
                    if context is not None:
                        _progress_event(stage='pair.begin', **context)
                    report = _run_asset(tmp, {**config, 'path': path,
                                               'included_by': include_sites.get(str(Path(path).resolve()), ())},
                                        host_envs.get(backend), **({'progress': context} if progress else {}))
                    if context is not None:
                        _progress_event(stage='pair.end', **context)
                    if report.get('_g7_inputs'):
                        if controller is None:
                            report.pop('_g7_inputs')
                        else:
                            report['_g7_inputs']['controller'] = {**controller, 'parameters': effective}
                    interrupted |= any(item['status'] == 'unavailable' and item.get('cause') in _WORKER_FAILURES
                                       for item in report['items'])
                    reports.append(report)
                    # Periodic atomic snapshots retain progress without rewriting
                    # the aggregate on every pair. No simulator heap is shared.
                    now = monotonic()
                    if getattr(args, 'snapshot_each_pair', False) or now - last_report >= 15:
                        _publish(args.out, reports)
                        last_report = now
                _publish(args.out, reports)
    finally:
        # Preserve each completed pair on a supervisor's SIGTERM.
        failed, incomplete = _publish(args.out, reports)
    excluded = sum(r['status'] == 'excluded' for r in reports)
    print(f'Loaded parity: {len(reports)} inputs ({failed} failed, {incomplete} incomplete, {excluded} excluded) '
          f'→ {args.out}', flush=True)
    return int(bool(failed or interrupted or (args.require_coverage and (incomplete or excluded))))


def _pair_timeout(backend, timeout):
    # A fresh Kit audit cache can spend >150 s compiling shaders before the
    # probe starts. Cache presence cannot establish that this cell is warm.
    return max(300., timeout) if backend == 'isaaclab' else timeout


def _run_asset(tmp, config, host_env, *, worker_python=None, progress=None):
    from contextlib import ExitStack

    path, backend, timeout = config['path'], config['backend'], config['timeout']
    host_python = config.get('host_python')
    config = {k: v for k, v in config.items() if k != 'host_python'}
    deadline = monotonic() + _pair_timeout(backend, timeout)
    request, result = tmp / 'request.json', tmp / 'result.json'
    trace = tmp / 'progress.jsonl'

    def phase(*, surrogate=False):
        # The supervisor owns one host at a time. RepX consumes its process;
        # even a new lease at the old address cannot make it safe to reuse.
        result.unlink(missing_ok=True)
        budget = deadline - monotonic()
        if budget <= 0.:
            return _not_run(path, backend, 'Native audit pair deadline expired', timeout=True)
        packet = {**config, 'disposable': not surrogate, 'surrogate_only': surrogate}
        if progress is not None:
            trace.unlink(missing_ok=True)
            packet['progress'] = progress
        if backend == 'isaaclab' and not surrogate:
            packet['defer_surrogate'] = True
        try:
            with ExitStack() as stack:
                if host_env or host_python:
                    if progress is not None:
                        _progress_event(stage='host.startup.begin', **progress)
                    from ..plugins import get_backend
                    from ..remote import HostConfig
                    from ..remote.launch import Session

                    host = Session(get_backend(backend), HostConfig(env=host_env, interpreter=host_python,
                                   startup_timeout=budget, call_timeout=budget), kill_on_owner_exit=True,
                                   disposable_asset_audit=backend == 'isaaclab' and not surrogate)
                    stack.callback(host.close)
                    packet['address'] = host.address
                    if progress is not None:
                        _progress_event(stage='host.startup.end', **progress)
                packet['timeout'] = max(.001, deadline - monotonic())
                request.write_text(json.dumps(packet))
                command = [worker_python or sys.executable, '-m', 'unienv_sim.assets._parity_runner',
                           '--owner', str(os.getpid()), str(request), str(result)]
                with (tmp / ('surrogate.log' if surrogate else 'worker.log')).open('w+b') as log:
                    try:
                        options = {'trace': trace} if progress is not None else {}
                        if progress is not None:
                            stage = 'worker.surrogate.launch' if surrogate else 'worker.launch'
                            _progress_event(stage=stage, **progress)
                        if backend == 'isaaclab' and 'address' not in packet:
                            root = stack.enter_context(TemporaryDirectory(prefix='kit-', dir=tmp))
                            _run_process(command, log, packet['timeout'], kit_audit_root=root, **options)
                        else:
                            _run_process(command, log, packet['timeout'], **options)
                    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                        log.seek(max(0, log.seek(0, os.SEEK_END) - 4096))
                        detail = f'{type(exc).__name__}: {exc}\n' + log.read().decode(errors='replace')
                        return _not_run(path, backend, detail, timeout=isinstance(exc, subprocess.TimeoutExpired))
                log_path = tmp / ('surrogate.log' if surrogate else 'worker.log')
                with log_path.open(errors='replace') as log:
                    for line in log:
                        if line.startswith('G7 input capture'):
                            print(line.rstrip(), flush=True)
                report = json.loads(result.read_text())
                if report['source'] != path or report['backend'] != backend:
                    raise ValueError('worker returned a result for a different asset/backend pair')
                return report
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            detail = f'{type(exc).__name__}: {exc}'
            timed_out = isinstance(exc, TimeoutError) or ' host did not start (exit=None).' in detail
            return _not_run(path, backend, detail, timeout=timed_out)

    report = phase()
    if report.pop('_request_surrogate', False):
        # A second native process contributes diagnostics; don't claim that the
        # first process's observations cover both.
        report.pop('_g7_inputs', None)
        # Keep all original outcomes. Diagnostic results cannot turn the loaded
        # asset's failed or missing measurements into passing observations.
        assert backend == 'isaaclab'
        diagnostic = phase(surrogate=True)
        report.setdefault('evidence', {})['actuator_surrogate'] = {
            'evidence_only': True, 'fresh_process_after_repx': True,
            **{k: diagnostic[k] for k in ('status', 'checks', 'items', 'evidence') if k in diagnostic},
        }
    return report


def _wait_with_progress(proc, timeout, trace):
    # Tail only the explicitly emitted events, not simulator stdout/stderr.
    # The normal worker log, deadlines and interruption handling are unchanged.
    offset, deadline = 0, monotonic() + timeout

    def drain():
        nonlocal offset
        try:
            with trace.open(encoding='utf-8') as stream:
                stream.seek(offset)
                while (line := stream.readline()).endswith('\n'):
                    offset = stream.tell()
                    _emit_progress(line.rstrip('\n'))
        except OSError:
            pass

    try:
        while True:
            left = deadline - monotonic()
            if left <= 0:
                return proc.wait(timeout=0)
            try:
                return proc.wait(timeout=min(left, .20))
            except subprocess.TimeoutExpired:
                drain()
    finally:
        drain()


def _run_process(command, log, timeout, *, kit_audit_root=None, trace=None):
    # The worker may start a compiler/converter. On timeout close the whole
    # worker process group before the next asset, not just the Python parent.
    env = None if kit_audit_root is None else {**os.environ, 'UNIENV_SIM_KIT_AUDIT_ROOT': kit_audit_root}
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=log, stderr=log, env=env,
                          start_new_session=os.name == 'posix') as proc:
        try:
            code = proc.wait(timeout=timeout) if trace is None else _wait_with_progress(proc, timeout, trace)
        finally:
            try:
                if os.name == 'posix':
                    os.killpg(proc.pid, signal.SIGKILL)
                elif proc.poll() is None:
                    proc.kill()
            except ProcessLookupError:
                pass
        if code:
            raise subprocess.CalledProcessError(code, command)


def _worker(config, result):
    context = config.get('progress')

    def write_event(line):
        try:
            with result.with_name('progress.jsonl').open('a', encoding='utf-8') as stream:
                stream.write(line + '\n')
        except OSError:
            pass

    def note(stage):
        if context is not None:
            _progress_event(stage=stage, emit=write_event, **context)

    note('worker.entry')
    from .asset import Asset

    path, backend, timeout = config['path'], config['backend'], config['timeout']
    address = config.get('address')
    note('asset.load.begin')
    try:
        asset = Asset.load(path)
    except Exception as exc:
        note('asset.load.error')
        cause, evidence = import_exclusion(path, exc, config.get('included_by', ()))
        report = _error(path, backend, f'{type(exc).__name__}: {exc}', stage='import', cause=cause)
        if evidence is not None:
            report['evidence'] = {'input_exclusion': evidence}
    else:
        note('asset.load.end')
        if empty_mjcf_fragment(asset.ir):
            report = _error(path, backend, 'MJCF include sections compile to an empty world; audit the including model',
                            stage='import', cause='non_standalone_candidate')
            report['evidence'] = {'input_exclusion': {'empty_mjcf_include_sections': True,
                                                       'included_by': config.get('included_by', ())}}
            note('row.write.begin')
            result.write_text(json.dumps(report, allow_nan=False))
            note('row.write.end')
            return
        note('audit.setup.begin')
        from ..remote import HostConfig
        from ..remote.launch import HostCallUncertain
        from .loaded_parity import run_loaded, run_actuator_surrogate

        host = HostConfig(address=address, startup_timeout=timeout, call_timeout=timeout) if address else None
        try:
            note('audit.begin')
            if config.get('surrogate_only'):
                report = run_actuator_surrogate(asset, backend, device=config['device'], host=host, seed=config['seed'])
            else:
                report = run_loaded(asset, backend, device=config['device'], host=host, samples=config['samples'],
                                    seed=config['seed'], visual=config['visual'], disposable=config['disposable'],
                                    defer_surrogate=config.get('defer_surrogate', False),
                                    ovphysx_smoke=config.get('ovphysx_smoke', False),
                                    **({'_progress': note} if context is not None else {}))
            note('audit.end')
            report['source'] = path
        except HostCallUncertain as exc:
            # A timed-out or disconnected call can have committed. Report the
            # interrupted pair and let its owner close the native process;
            # do not retry the operation on the same host.
            report = _not_run(path, backend, f'{type(exc).__name__}: {exc}',
                              timeout=isinstance(exc.__cause__, TimeoutError))
        except Exception as exc:
            report = _error(path, backend, f'{type(exc).__name__}: {exc}')
    note('row.capture.begin')
    from ._g7_inputs import snapshot

    inputs = report.pop('_g7_inputs', {})
    if inputs is not None and (not address or 'host' in inputs) and (observed := snapshot('worker')) is not None:
        report['_g7_inputs'] = {**inputs, 'worker': observed}
    note('row.write.begin')
    result.write_text(json.dumps(_finite(report), allow_nan=False))
    note('row.write.end')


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
    p.add_argument('--owner', required=True, type=int)
    p.add_argument('request', type=Path)
    p.add_argument('result', type=Path)
    args = p.parse_args()
    from .._owned_process import arm_worker

    arm_worker(args.owner)
    _worker(json.loads(args.request.read_text()), args.result)
