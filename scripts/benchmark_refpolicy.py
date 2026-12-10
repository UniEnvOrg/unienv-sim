#!/usr/bin/env python3
"""Collect P5 results serially using separate current and legacy interpreters (Linux/NVIDIA)."""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from _interpreters import config_path, python_path, read_config
from _repo import ROOT
from nightly import source_overlay, terminate
from nightly_gpu import probe

BENCH = ROOT / 'packages/unienv-sim-collection/benchmarks'
sys.path.insert(0, str(BENCH))
from _measure import (
    ASSET,
    BACKENDS,
    DT,
    MIB,
    MODES,
    NO_OPEN_JOINT,
    POLICIES,
    gpu_clients,
    positive,
    rss,
    write_json,
)

LEGACY = Path('~/micromamba/envs/unienv-sim-legacy-baseline/bin/python').expanduser()


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args], text=True).strip()


def compare(rows):
    legacy = {(r['device'], r['envs'], r['policy']): r for r in rows if r['stack'] == 'legacy'}
    for row in rows:
        if row['stack'] != 'current' or row['status'] != 'measured':
            continue
        baseline = legacy.get((row['device'], row['envs'], row['policy']))
        if row['policy'] == 'open_joint':
            row['vs_legacy'] = {'status': 'not_comparable', 'reason': NO_OPEN_JOINT}
        elif row.get('asset') != ASSET:
            row['vs_legacy'] = {'status': 'not_comparable', 'reason': 'The asset is not the pinned default legacy comparison fixture.'}
        elif not baseline or baseline['status'] != 'measured':
            row['vs_legacy'] = {'status': 'unavailable', 'reason': 'No measured legacy row on the same device and batch size.'}
        else:
            comparison = {'status': 'matched_fixture', 'basis': 'fixed_horizon_tick_cost', 'speedup': {
                mode: baseline['modes'][mode]['median_us_per_step'] / row['modes'][mode]['median_us_per_step']
                for mode in MODES}}
            if row['policy'] == 'pickplace':
                comparison.update(task_work='unequal', current_task='ObjectRelocateTask contact and dwell',
                                  legacy_task='bare fixture without task contact or dwell')
            row['vs_legacy'] = comparison


def memory_findings(rows):
    return [{**{key: row[key] for key in ('stack', 'backend', 'device', 'policy', 'envs')},
             'mode': mode, 'counter': counter, 'bytes_per_step': memory['growth_bytes_per_step']}
            for row in rows if row['status'] == 'measured'
            for mode, sample in row['modes'].items() for counter, memory in sample['memory'].items()
            if memory['suspected_growth']]


def watched(command, env, cwd, log, card, args):
    if card and any(gpu == card.uuid for gpu, _, _ in gpu_clients()):
        return 'another CUDA client is using the selected GPU; no benchmark was started'
    with log.open('w', encoding='utf-8') as stream:
        proc = subprocess.Popen(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, start_new_session=True)
        deadline = time.monotonic() + args.timeout
        try:
            while True:
                try:
                    code = proc.wait(timeout=1)
                    return f'exit {code}' if code else None
                except subprocess.TimeoutExpired:
                    pass
                if time.monotonic() >= deadline:
                    return f'exceeded {args.timeout} seconds'
                try:
                    memory = rss(proc.pid)
                except FileNotFoundError:
                    continue  # exited while sampling
                if memory is not None and memory > args.max_rss_mib * MIB:
                    return f'process RSS exceeded {args.max_rss_mib} MiB'
                if card:
                    for gpu, pid, mem in gpu_clients():
                        if pid != proc.pid and gpu == card.uuid:
                            return f'contended GPU: CUDA PID {pid} appeared during the cell'
                        if pid == proc.pid and gpu != card.uuid:
                            return f'benchmark opened a CUDA context on another GPU ({gpu})'
                        if pid == proc.pid and mem is not None and mem > args.max_vram_mib * MIB:
                            return f'process VRAM exceeded {args.max_vram_mib} MiB'
        finally:
            if proc.poll() is None:
                terminate(proc)


def load_cell(path, row):
    value, = json.loads(path.read_text())
    if any(value.get(key) != field for key, field in row.items()) or value.get('status') != 'measured':
        raise ValueError(f'mismatched benchmark receipt for {row}')
    return value


def bench(args, card, specifications):
    logs = args.logs
    logs.mkdir(parents=True, exist_ok=False)
    current_paths = source_overlay(logs / 'checkout-metadata')
    if args.uni_env_source:
        current_paths.append(Path(args.uni_env_source).expanduser().absolute())
    current_paths.extend(filter(None, os.environ.get('PYTHONPATH', '').split(os.pathsep)))
    workdir = logs / 'cwd'
    workdir.mkdir()  # no ambient unienv_sim.toml selecting external simulator hosts
    env = dict(os.environ, CUDA_VISIBLE_DEVICES='', PYTHONUNBUFFERED='1',
               PYTHONFAULTHANDLER='1', HF_HUB_DISABLE_IMPLICIT_TOKEN='1', MUJOCO_GL='disable',
               XLA_PYTHON_CLIENT_PREALLOCATE='false', OMP_NUM_THREADS=str(args.threads),
               OPENBLAS_NUM_THREADS=str(args.threads))
    env.pop('PYTHONPATH', None)
    env.pop('JAX_PLATFORMS', None)
    env.pop('UNIENV_SIM_KIT_AUDIT_ROOT', None)
    env.pop('PYTHONNOUSERSITE', None)  # the retained legacy interpreter uses its ordinary user-site dependencies
    driver = (subprocess.check_output(['nvidia-smi', '--query-gpu=driver_version', '--format=csv,noheader',
                                       '-i', card.uuid], text=True, timeout=5).strip() if card else None)
    report = {'schema_version': 1, 'status': 'running', 'profile': 'cpu_smoke' if args.cpu else 'benchmark',
              'utc': datetime.now(UTC).isoformat(), 'source_commit': git('rev-parse', 'HEAD'),
              'source_dirty': bool(git('status', '--porcelain', '--untracked-files=normal')),
              'host': {'architecture': platform.machine(), 'kernel': platform.release(), 'cpus': os.cpu_count()},
              'gpu': {'index': card.index, 'uuid': card.uuid, 'name': card.name, 'driver': driver} if card else None,
              'settings': {'control_dt_s': DT, 'steps': args.steps, 'runs': args.runs, 'warmup': args.warmup,
                           'seed': args.seed, 'threads': args.threads, 'asset': args.asset,
                           'envs': args.envs, 'policies': args.policy, 'backends': args.backend,
                           'timeout_s': args.timeout, 'max_rss_mib': args.max_rss_mib, 'max_vram_mib': args.max_vram_mib},
              'rows': []}
    rows = report['rows']
    for stack, backend, device, py in specifications:
        for policy in args.policy:
            for count in args.envs:
                row = {'stack': stack, 'backend': backend, 'device': device, 'policy': policy, 'envs': count}
                if stack == 'legacy' and policy == 'open_joint':
                    rows.append({**row, 'status': 'not_comparable', 'reason': NO_OPEN_JOINT})
                    continue
                label = f'{stack}-{backend}-{device.split(":")[0]}-{policy}-{count}'
                receipt, log = logs / f'{label}.json', logs / f'{label}.log'
                script = 'policies.py' if stack == 'current' else 'legacy_refpolicy.py'
                command = [py, BENCH / script, '--device', device, '--policy', policy, '--envs', str(count),
                           '--steps', str(args.steps), '--runs', str(args.runs), '--warmup', str(args.warmup),
                           '--seed', str(args.seed), '--out', receipt]
                child_env = dict(env)
                if stack == 'current':
                    child_env.update(PYTHONPATH=os.pathsep.join(map(str, current_paths)), PYTHONNOUSERSITE='1')
                    command.extend(('--backend', backend, '--asset', args.asset))
                    if backend == 'isaaclab':
                        child_env['UNIENV_SIM_KIT_AUDIT_ROOT'] = str(logs / f'{label}-kit')
                else:
                    # Both the retained interpreter prefix and its editable checkout are read-only.
                    child_env['PYTHONDONTWRITEBYTECODE'] = '1'
                cell_gpu = card if device.startswith('cuda') else None
                if cell_gpu:
                    child_env.update(cell_gpu.environment())
                else:
                    child_env['JAX_PLATFORMS'] = 'cpu'
                print(label, flush=True)
                try:
                    reason = watched(command, child_env, workdir, log, cell_gpu, args)
                    if reason:
                        raise ValueError(reason)
                    rows.append(load_cell(receipt, {**row, 'asset': args.asset} if stack == 'current' else row))
                except (ValueError, OSError, subprocess.SubprocessError) as exc:
                    rows.append({**row, 'status': 'unmeasured', 'reason': str(exc), 'log': str(log)})
                    print(f'  unmeasured: {exc}', flush=True)
                compare(rows)
                write_json(args.out, report)
    report['status'] = 'incomplete' if any(row['status'] == 'unmeasured' for row in rows) else 'complete'
    report['memory_findings'] = memory_findings(rows)
    for finding in report['memory_findings']:
        print(f"  suspected per-step memory growth: {finding}", flush=True)
    write_json(args.out, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--cpu', action='store_true', help='CPU-only validation; never produces P5 GPU evidence')
    mode.add_argument('--gpu', type=int, metavar='INDEX', help='physical NVIDIA GPU in an exclusive booked window')
    parser.add_argument('--backend', choices=BACKENDS, nargs='+')
    parser.add_argument('--policy', choices=POLICIES, nargs='+', default=list(POLICIES))
    parser.add_argument('--envs', nargs='+', type=positive, default=[1, 64, 1024])
    parser.add_argument('--steps', type=positive, default=500)
    parser.add_argument('--runs', type=positive, default=5)
    parser.add_argument('--warmup', type=positive, default=50)
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--threads', type=positive, default=1)
    parser.add_argument('--timeout', type=positive, default=1800, help='seconds allowed per cell')
    parser.add_argument('--max-rss-mib', type=positive, default=23437)
    parser.add_argument('--max-vram-mib', type=positive, default=19531)
    parser.add_argument('--config', type=Path, default=config_path())
    parser.add_argument('--uni-env-source')
    parser.add_argument('--legacy-python', default=str(LEGACY))
    parser.add_argument('--asset', default=ASSET)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--logs', type=Path, required=True, help='new scratch folder; retains per-cell logs and receipts')
    args = parser.parse_args()
    for name in ('out', 'logs'):
        setattr(args, name, getattr(args, name).absolute())
    if '://' not in args.asset:
        args.asset = str(Path(args.asset).absolute())
    args.backend = args.backend or (['mujoco'] if args.cpu else list(BACKENDS))
    for key in ('backend', 'policy', 'envs'):
        if len(set(getattr(args, key))) != len(getattr(args, key)):
            parser.error(f'--{key} does not accept duplicates')
    if args.logs.exists() or args.out.exists():
        parser.error('--logs and --out must be new paths; existing evidence is never overwritten')
    try:
        runtime, src = read_config(args.config)
        args.uni_env_source = args.uni_env_source or src
        specs = [('current', name, 'cpu' if args.cpu or name == 'mujoco' else 'cuda:0', python_path(runtime[name]))
                 for name in args.backend]
        legacy = python_path(args.legacy_python) if set(args.policy) - {'open_joint'} else None
        specs[:0] = [('legacy', 'genesis', device, legacy) for device in dict.fromkeys(row[2] for row in specs)]
        card = None if args.cpu else probe()[args.gpu]
        if card and (card.utilization or any(gpu == card.uuid for gpu, _, _ in gpu_clients())):
            parser.error(f'GPU {card.index} is not idle')
    except (KeyError, ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.error(f'benchmark configuration: {exc}')
    report = bench(args, card, specs)
    # Informational benchmark: no speed or memory-growth threshold gates the result.
    return int(report['status'] == 'incomplete')


if __name__ == '__main__':
    raise SystemExit(main())
