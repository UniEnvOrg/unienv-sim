#!/usr/bin/env python3
"""Strict, single-revision Linux/NVIDIA loaded parity sweep with RSS and VRAM guards."""
import argparse
from contextlib import contextmanager
import ctypes
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import sleep

from _repo import ROOT

HOST_LIMIT = 24_000_000_000
HOST_RSS_STOP = 23_500_000_000  # Leave headroom between RSS samples.
GPU_LIMIT = 20_000_000_000
BACKENDS = ('mujoco', 'mjwarp', 'genesis', 'isaaclab', 'isaaclab-newton', 'mjx')


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args], text=True).strip()


def revision(expected=None):
    commit = git('rev-parse', 'HEAD')
    if git('status', '--porcelain') or (expected and expected != commit):
        raise RuntimeError('Sweep requires a clean, unchanged checkout; do not mix revisions')
    return commit


def cgroup():
    """Use a dedicated cgroup for extra kernel enforcement when one is configured."""
    try:
        child = next(line.removeprefix('0::') for line in Path('/proc/self/cgroup').read_text().splitlines()
                     if line.startswith('0::'))
        scope = Path('/sys/fs/cgroup') / child.lstrip('/')
        limit = int((scope / 'memory.max').read_text())
        if limit <= HOST_LIMIT and (scope / 'memory.swap.max').read_text().strip() == '0':
            return scope, limit
    except (OSError, StopIteration, ValueError):
        pass
    return None, None


def process_stat(path):
    # comm is parenthesized and can contain a space or a closing parenthesis.
    fields = (path / 'stat').read_text().rpartition(') ')[2].split()
    return int(fields[1]), int(fields[19])  # PPID and start time


def descendants(root, exclude):
    children = {}
    for path in Path('/proc').iterdir():
        if not path.name.isdecimal() or int(path.name) in exclude:
            continue
        try:
            parent, start = process_stat(path)
        except (OSError, IndexError, ValueError):  # process exited or is inaccessible
            continue
        children.setdefault(parent, []).append((int(path.name), start))
    pending = [root]
    while pending:
        for pid, start in children.get(pending.pop(), ()):
            yield pid, start
            pending.append(pid)


def _pidfd_api():
    try:
        return os.pidfd_open, signal.pidfd_send_signal
    except AttributeError:
        # Some Linux simulator Python builds omit the stdlib bindings.
        libc = ctypes.CDLL(None, use_errno=True)

        def checked(result):
            if result < 0:
                code = ctypes.get_errno()
                raise OSError(code, os.strerror(code))
            return result

        def open_pid(pid):
            return checked(libc.pidfd_open(pid, 0))

        def send(fd, sig):
            checked(libc.pidfd_send_signal(fd, int(sig), None, 0))

        return open_pid, send


def kill_owned(pids):
    open_pid, send = _pidfd_api()
    for pid, start in reversed(tuple(pids)):
        try:
            # A pidfd also closes the race with PID reuse after reading /proc.
            fd = open_pid(pid)
            try:
                if process_stat(Path(f'/proc/{pid}'))[1] == start:
                    send(fd, signal.SIGKILL)
            finally:
                os.close(fd)
        except (OSError, IndexError, ValueError):  # captured process is gone
            pass


def _reserve(ready):
    import torch

    # Reserve against total, not currently free, memory: unrelated users
    # could release their allocations while the sweep is running. This gives a physical bound
    # below even 20 decimal GB, including non-CUDA/Kit graphics allocations.
    free, capacity = torch.cuda.mem_get_info()
    if capacity > 22 * 1024**3:
        raise RuntimeError('Select a GPU with at most 22 GiB total VRAM')
    allocation = torch.empty(max(1, capacity - GPU_LIMIT + 512 * 1024**2), device='cuda:0', dtype=torch.uint8)
    allocation.fill_(0)
    torch.cuda.synchronize()
    free, _ = torch.cuda.mem_get_info()
    if free >= GPU_LIMIT:
        raise RuntimeError('GPU reservation failed to cap available VRAM')
    ready.write_text(str(free))
    while True:
        sleep(1)


@contextmanager
def reservation(gpu, folder):
    if gpu is None:
        yield None, 0
        return
    ready = folder / 'gpu-ready'
    ready.unlink(missing_ok=True)
    with subprocess.Popen([sys.executable, __file__, '--reserve', str(ready)]) as proc:
        try:
            for _ in range(300):
                if ready.is_file() and ready.stat().st_size:
                    break
                if proc.poll() is not None:
                    raise RuntimeError('GPU reservation process died')
                sleep(.1)
            else:
                raise RuntimeError('GPU reservation did not become ready')
            yield proc, int(ready.read_text())
        finally:
            proc.terminate()


def measured_pair(run_pair, scope, limit, gpu, reserve, free, commit):
    def measured(tmp, cfg, host_env):
        revision(commit)
        if reserve and reserve.poll() is not None:
            raise RuntimeError('GPU reservation was lost')
        done = Event()
        peaks = dict(host_rss_kib=0, gpu_mib=0, host_budget_hit=False, gpu_budget_hit=False)
        owner = os.getpid()
        excluded = {reserve.pid} if reserve else set()

        def children():
            return dict(descendants(owner, excluded))

        def events():
            return dict(line.split() for line in (scope / 'memory.events').read_text().splitlines()) if scope else {}

        def rss():
            try:
                while not done.is_set():
                    pids = children()
                    for pid in pids:
                        try:
                            fields = Path(f'/proc/{pid}/status').read_text().splitlines()
                        except OSError:
                            continue
                        for line in fields:
                            if line.startswith('VmHWM:'):
                                high = int(line.split()[1])
                                peaks['host_rss_kib'] = max(peaks['host_rss_kib'], high)
                                if high * 1024 >= HOST_RSS_STOP:
                                    peaks['host_budget_hit'] = True
                    if peaks['host_budget_hit']:
                        kill_owned(pids.items())
                        return
                    done.wait(.04)
            except (OSError, ValueError) as exc:
                peaks['rss_monitor_unavailable'] = str(exc)
                kill_owned(children().items())

        def vram():
            while not done.is_set():
                pids = children()
                try:
                    output = subprocess.check_output(['nvidia-smi', 'pmon', '-c', '1', '-s', 'm'],
                                                     text=True, timeout=4)
                except (OSError, subprocess.SubprocessError):
                    peaks['gpu_monitor_unavailable'] = True
                    kill_owned(children().items())
                    return
                pids.update(children())
                by_pid = {}
                for line in output.splitlines():
                    fields = line.split()
                    if len(fields) >= 4 and fields[1].isdigit() and int(fields[1]) in pids and fields[3].isdigit():
                        device, pid, usage = int(fields[0]), fields[1], int(fields[3])
                        by_pid[pid] = by_pid.get(pid, 0) + usage
                        # A context on another card isn't proof of compute
                        # use, but significant allocation breaks isolation.
                        peaks['gpu_budget_hit'] |= device != gpu and usage > 512
                peaks['gpu_mib'] = max(peaks['gpu_mib'], max(by_pid.values(), default=0))
                peaks['gpu_budget_hit'] |= peaks['gpu_mib'] * 1024**2 > GPU_LIMIT or reserve.poll() is not None
                if peaks['gpu_budget_hit']:
                    kill_owned(children().items())
                    return

        before = events()
        threads = [Thread(target=target, daemon=True) for target in ([rss, vram] if gpu is not None else [rss])]
        for thread in threads:
            thread.start()
        try:
            row = run_pair(tmp, cfg, host_env)
        finally:
            done.set()
            for thread in threads:
                thread.join()
        revision(commit)
        kills = int(events().get('oom_kill', 0)) - int(before.get('oom_kill', 0))
        row.update(audit_commit=commit, resources=dict(peaks, host_rss_stop_bytes=HOST_RSS_STOP,
                                                       cgroup_limit_bytes=limit, oom_kills=kills,
                                                       gpu_device=gpu, reserved_free_bytes=free))
        if kills or any(peaks.get(key) for key in ('host_budget_hit', 'gpu_budget_hit',
                                                   'rss_monitor_unavailable', 'gpu_monitor_unavailable')):
            row['status'] = 'incomplete'
            row['items'].append(dict(check='resource_limit', subject=row['source'], category='refused',
                                     status='unavailable', cause='resource_budget', detail=str(row['resources'])))
        print(f"{cfg['backend']} {row['status']} RSS={peaks['host_rss_kib']}KiB GPU={peaks['gpu_mib']}MiB {row['source']}",
              flush=True)
        return row
    return measured


def _start_plan(out, plan, resume):
    if not resume:
        out.mkdir(parents=True, exist_ok=False)
        (out / 'plan.json').write_text(json.dumps(plan, indent=2))
        return
    existing = json.loads((out / 'plan.json').read_text())
    # `command` contains --resume and the executable location is provenance,
    # not a substitute for exact backend/input/setting identity.
    if {k: v for k, v in existing.items() if k != 'command'} != {k: v for k, v in plan.items() if k != 'command'}:
        raise ValueError('Cannot resume: sweep plan, input hashes, or checkout revision changed')


def _read_progress(path, commit, backend, inputs):
    if not path.exists():
        return []
    report = json.loads(path.read_text())
    rows = report['reports']
    if (report['schema'] != 1 or len(rows) > len(inputs)
            or report['audit_commit'] != (commit if rows else None)
            or any(row.get('audit_commit') != commit or row['backend'] != backend
                   for row in rows)
            or [row['source'] for row in rows] != inputs[:len(rows)]):
        raise ValueError(f'{backend}: refusing changed, mixed-revision, duplicate, or non-prefix progress')
    return rows


def python_paths(values, backends):
    paths = {}
    for value in values:
        backend, sep, executable = value.partition('=')
        path = Path(executable).expanduser()
        if (not sep or backend not in backends or backend in paths or not path.is_absolute()
                or not path.is_file() or not os.access(path, os.X_OK)):
            raise ValueError(f'Expected one BACKEND=/absolute/executable per selected backend, got {value!r}')
        # Keep the configured path rather than resolving the environment's link.
        paths[backend] = str(path)
    return paths


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out-dir', type=Path, required=True, help='output directory for this exact sweep plan')
    cli.add_argument('--resume', action='store_true', help='resume an interrupted sweep with unchanged inputs/settings/commit')
    cli.add_argument('--source', type=Path, action='append', default=[])
    cli.add_argument('--package', type=Path, action='append', default=[])
    cli.add_argument('--pattern', action='append', default=[])
    cli.add_argument('--backends', nargs='+', choices=BACKENDS, default=BACKENDS)
    cli.add_argument('--worker-python', action='append', default=[], metavar='BACKEND=PATH',
                     help='run this backend in a dedicated interpreter; inherit the supervisor if omitted')
    cli.add_argument('--host-python', action='append', default=[], metavar='BACKEND=PATH')
    cli.add_argument('--gpu-index', type=int)
    cli.add_argument('--timeout', type=float, default=180.)
    cli.add_argument('--samples', type=int, default=4)
    cli.add_argument('--seed', type=int, default=0)
    cli.add_argument('--visuals', action='store_true')
    args = cli.parse_args()
    if (not args.source and not args.package) or len(args.backends) != len(set(args.backends)):
        cli.error('Provide a source or package and unique backend names')
    if set(args.backends) - {'mujoco'} and args.gpu_index is None:
        cli.error('GPU backends require --gpu-index')
    if 'isaaclab' in args.backends:
        os.environ.setdefault('OMNI_KIT_ACCEPT_EULA', 'YES')  # Approved for this verification launcher.
        if os.environ['OMNI_KIT_ACCEPT_EULA'].upper() != 'YES':
            cli.error('Kit is selected but NVIDIA’s EULA was explicitly declined')
    try:
        hosted = python_paths(args.host_python, args.backends)
        workers = python_paths(args.worker_python, args.backends)
    except ValueError as exc:
        cli.error(str(exc))
    if {'isaaclab', 'isaaclab-newton'} & set(args.backends) - hosted.keys():
        cli.error('Provide an explicit --host-python for each Isaac backend')
    try:
        open_pid, _ = _pidfd_api()
        os.close(open_pid(os.getpid()))
        process_stat(Path('/proc/self'))
    except (AttributeError, OSError) as exc:
        cli.error(f'Cannot monitor local worker processes (requires Linux with pidfd support): {exc}')
    scope, limit = cgroup()
    commit = revision()
    out = args.out_dir.resolve()
    sys.path[:0] = paths = sorted(str(p) for p in ROOT.glob('packages/*/src'))
    os.environ.update(PYTHONPATH=os.pathsep.join([*paths, os.getenv('PYTHONPATH', '')]),
                      OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', PXR_WORK_THREAD_LIMIT='2', MUJOCO_GL='egl',
                      XLA_PYTHON_CLIENT_PREALLOCATE='false', XLA_PYTHON_CLIENT_ALLOCATOR='platform')
    from unienv_sim.assets import _parity_runner as runner

    primary_run = runner._run_asset
    args.source, args.package = ([p.resolve() for p in args.source], [p.resolve() for p in args.package])
    inputs = runner._files(args)
    if not inputs:
        cli.error('No inputs discovered')
    sources = {}
    for path in args.source:
        if (path / '.git').exists():
            if subprocess.check_output(['git', '-C', str(path), 'status', '--porcelain'], text=True).strip():
                raise RuntimeError(f'Corpus source checkout is dirty: {path}')
            sources[str(path)] = subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip()
    manifests = {path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
                 for path in inputs if Path(path).name == 'manifest.json'}
    plan = dict(commit=commit, backends=args.backends, inputs=inputs, source_revisions=sources,
                manifest_sha256=manifests, command=sys.argv, python=sys.executable,
                settings=dict(gpu=args.gpu_index, samples=args.samples, timeout=args.timeout, seed=args.seed,
                              visuals=args.visuals, hosts=hosted, workers=workers,
                              host_memory_bytes=HOST_LIMIT, host_rss_stop_bytes=HOST_RSS_STOP,
                              cgroup_limit_bytes=limit))
    status = 0
    from unienv_sim.assets.cache_store import cache_home

    lock_path = cache_home() / 'corpus' / '.loaded-parity-sweep.lock'
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open('w') as lock, TemporaryDirectory() as tmp:
        fcntl.flock(lock, fcntl.LOCK_EX)
        revision(commit)
        _start_plan(out, plan, args.resume)
        os.chdir(tmp)  # Native scratch/log files must not dirty the audit checkout.
        for backend in args.backends:
            report_path = out / f'{backend}.json'
            completed = _read_progress(report_path, commit, backend, inputs)
            if len(completed) == len(inputs):
                status |= int(any(row['status'] in {'failed', 'incomplete', 'excluded'} for row in completed))
                continue
            gpu = None if backend == 'mujoco' else args.gpu_index
            if gpu is None:
                os.environ['CUDA_VISIBLE_DEVICES'] = ''
            else:
                from nightly_gpu import probe

                card = probe()[gpu]
                os.environ.update(card.environment())
            with reservation(gpu, Path(tmp)) as (keeper, free):
                def run_pair(tmp, cfg, host_env):
                    return primary_run(tmp, cfg, host_env, worker_python=workers.get(backend))

                runner._run_asset = measured_pair(run_pair, scope, limit, gpu, keeper, free, commit)
                # The plan fixes the expected sources before switching cwd.
                runner._files = lambda _: inputs
                args_json = argparse.Namespace(**vars(args))
                args_json.backends, args_json.out = [backend], report_path
                args_json.completed, args_json.snapshot_each_pair = completed, True
                args_json.device, args_json.backend_device = ('cpu' if gpu is None else 'cuda:0'), []
                args_json.host_env, args_json.require_coverage = [], True
                args_json.host_python = [f'{backend}={hosted[backend]}'] if backend in hosted else []
                status |= runner.run(args_json)
                if len(_read_progress(report_path, commit, backend, inputs)) != len(inputs):
                    raise RuntimeError(f'{backend}: incomplete sweep')
    revision(commit)
    return status


if __name__ == '__main__':
    if sys.argv[1:2] == ['--reserve']:
        _reserve(Path(sys.argv[2]))
    else:
        raise SystemExit(main())
