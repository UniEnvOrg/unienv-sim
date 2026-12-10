"""Shared P5 measurement loop (no dependency on either simulator stack)."""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import os
import subprocess
import sys
import tempfile
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from statistics import median
from time import perf_counter_ns

POLICIES = ('goto', 'pickplace', 'open_joint')
BACKENDS = ('mujoco', 'mjwarp', 'mjx', 'genesis', 'isaaclab', 'isaaclab-newton', 'ovphysx')
MODES = ('policy', 'env_policy')
DT = .02
CUBE_SIZE = .04
CUBE_MASS = .064
START = (.49, -.10, .02)
GOAL = (.48, .13, .02)
TABLE_SIZE = (.65, .65, .05)
TABLE_POS = (.55, 0., -.025)
TRAVEL = .035
ASSET = ('hf://UniEnvOrg/unienv-sim-assets/robots/assembled/fr3__robotiq_2f85@0.1.0'
         '#sha256:59f24b3af41ef34a24bde6f8521a0645824414e1e71db1a8f008da48d7b66b2e')
NO_OPEN_JOINT = ('Legacy drawer example stops at the open-gripper pregrasp; '
                 'there is no legacy grasp-and-pull policy to time.')
MIB = 1024**2


def positive(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError('expected a positive integer')
    return value


def options(parser):
    parser.add_argument('--policy', choices=POLICIES, required=True)
    parser.add_argument('--envs', nargs='+', type=positive, default=[1, 64, 1024])
    parser.add_argument('--steps', type=positive, default=500)
    parser.add_argument('--runs', type=positive, default=5)
    parser.add_argument('--warmup', type=positive, default=50)
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--out', type=Path, required=True)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    temp.replace(path)


def cells(args, script, run, *extra):
    if len(args.envs) == 1:
        return [run(args, args.envs[0])]
    # Never build the next cell inside the previous native runtime.
    result = []
    with tempfile.TemporaryDirectory() as tmp:
        receipt = Path(tmp) / 'cell.json'
        for count in args.envs:
            subprocess.run([sys.executable, script, '--device', args.device, '--policy', args.policy,
                            '--envs', str(count), '--steps', str(args.steps), '--runs', str(args.runs),
                            '--warmup', str(args.warmup), '--seed', str(args.seed), '--out', str(receipt), *extra],
                           check=True)
            result.extend(json.loads(receipt.read_text()))
    return result


def gpu_clients():
    """Rows for live CUDA clients; unknown memory is not treated as zero."""
    text = subprocess.check_output(['nvidia-smi', '--query-compute-apps=gpu_uuid,pid,used_memory',
                                    '--format=csv,noheader,nounits'], text=True, timeout=5)
    return [(gpu, int(pid), int(mem) * MIB if mem.isdecimal() else None)
            for gpu, pid, mem in csv.reader(text.splitlines(), skipinitialspace=True)]


def rss(pid='self'):
    for line in Path(f'/proc/{pid}/status').read_text().splitlines():
        if line.startswith('VmRSS:'):
            return int(line.split()[1]) * 1024
    return None


def counters(device):
    vram = None
    if device.startswith('cuda'):
        own = [mem for _, pid, mem in gpu_clients() if pid == os.getpid()]
        if own and all(mem is not None for mem in own):
            vram = sum(own)
    return {'rss_bytes': rss(), 'vram_bytes': vram}


def identity(names):
    installed = {}
    for name in names:
        try:
            installed[name] = version(name)
        except PackageNotFoundError:
            continue
    return {'python': sys.executable, 'python_version': sys.version.split()[0], 'distributions': installed}


def growth(samples, noise, window):
    """Flag repeatable growth, not a first-use allocation followed by a plateau."""
    if any(value is None for value in samples):
        return {'peak_delta_bytes': None, 'growth_bytes_per_step': None, 'suspected_growth': None}
    # Six equally-spaced observations (including step zero). Early lazy
    # allocations do not qualify: each of the last three intervals must rise.
    tail = samples[-4:]
    return {'peak_delta_bytes': max(samples) - samples[0],
            'growth_bytes_per_step': (tail[-1] - tail[0]) / (3 * window),
            'suspected_growth': all(b > a for a, b in itertools.pairwise(tail)) and tail[-1] - tail[0] >= noise}


def measure(reset, sync, sample, args, *, clock=perf_counter_ns):
    """Pass final outputs to the fence; never synchronize inside the step loop.

    reset(mode) returns a step callable and an end-of-run diagnostic callable.
    """
    result = {}
    for mode in MODES:
        step, _ = reset(mode)
        for _ in range(args.warmup):
            last = step()
        sync(last)
        values, end_states = [], []
        for _ in range(args.runs):
            step, status = reset(mode)
            sync(None)  # drain reset before starting the clock
            start = clock()
            for _ in range(args.steps):
                last = step()
            sync(last)  # the only explicit sync inside this timed interval
            values.append((clock() - start) / (args.steps * 1e3))
            end_states.append(status())
        # Memory counters are sampled in a separate (untimed) run. They are
        # observed peaks, not a guarantee of catching a between-window spike.
        step, _ = reset(mode)
        sync(None)
        window = max(1, args.steps // 5)
        samples = [sample()]
        for _ in range(5):
            for _ in range(window):
                last = step()
            sync(last)
            samples.append(sample())
        memory = {}
        for key, noise in [('rss_bytes', 2 * MIB), ('vram_bytes', 3 * MIB)]:
            rows = [row[key] for row in samples]
            memory[key] = {**growth(rows, noise, window), 'samples': rows}
        result[mode] = {'median_us_per_step': median(values), 'samples_us_per_step': values,
                        'final_states': end_states, 'memory_sample_every_steps': window, 'memory': memory}
    return result


def kernel_sync(device):
    if device == 'cpu':
        return lambda _outputs: None
    import torch

    return lambda _outputs: torch.cuda.synchronize(device)
