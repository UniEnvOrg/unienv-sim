"""CPU recorder benchmark: one child process per trial, Linux /proc FD sampling.

Run with both source trees on PYTHONPATH. Example:
  taskset -c 18-25 python scripts/benchmark_recording.py --output /tmp/record.jsonl
  python scripts/benchmark_recording.py --case MJ64 --save-steps 31
"""
from __future__ import annotations

import argparse
import gc
import json
import os
from pathlib import Path
import resource
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter_ns, sleep

# backend, lanes, ticks, repetitions
CASES = {"MJ1": ("mujoco", 1, 62, 1), "MJ64": ("mujoco", 64, 62, 3),
         "MJ1024": ("mujoco", 1024, 62, 1), "Ref8": ("reference", 8, 1500, 3)}


def trial(name, save_steps, result_path):
    import numpy as np
    import unienv_data
    from unienv_sim import make_env, make_world
    from unienv_sim.conformance.helpers import ReachTask
    from unienv_sim.conformance.scenes import arm_scene
    from unienv_sim.nodes import ActuatorTargetNode, RecordingNode
    from unienv_sim.recording import Episode

    print(f"{name} unienv_data={unienv_data.__file__}", flush=True)
    physics, n, ticks, _ = CASES[name]
    with tempfile.TemporaryDirectory() as out:
        world = make_world(arm_scene(), physics=physics, num_envs=n, seed=4)
        rec = RecordingNode(world, directory=out, task="perf", save_steps=save_steps)
        env = make_env(world, [ActuatorTargetNode(world, "targets", "arm"), ReachTask(world, "reach"), rec])
        start = perf_counter_ns()
        env.reset()
        reset = (perf_counter_ns() - start) / 1e6
        action = world.backend.asarray(np.tile([.17, 0.], (n, 1)), dtype=env.action_space.dtype, device=world.device)
        steps, saves, peak = [], [], 0
        for i in range(ticks):
            start = perf_counter_ns()
            env.step(action)
            steps.append((perf_counter_ns() - start) / 1e6)
            if rec._since_save == 0:
                saves.append(i)
            peak = max(peak, len(os.listdir("/proc/self/fd")) - 1)  # omit the listing's descriptor
            if i == 1:
                gc.collect()
        start = perf_counter_ns()
        if physics == "reference":
            env.reset()
        env.close()
        end = (perf_counter_ns() - start) / 1e6
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        regular = np.delete(steps, saves)
        result = dict(case=name, unienv_data=unienv_data.__file__, reset=reset, steps=steps, ending=end,
                      inclusive=(sum(steps) + end) / ticks, median=median(regular),
                      p99=float(np.percentile(regular, 99)), save_ticks={i+1: steps[i] for i in saves},
                      peak_fds=peak, rss_mib=rss, episodes=len(rec.episodes))
        result_path.write_text(json.dumps(result), encoding="utf-8")
        assert len(rec.episodes) == n
        with Episode(rec.episodes[-1]) as ep:
            assert len(ep) == ticks


def run(name, save_steps):
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "trial.json"
        cmd = [sys.executable, __file__, "--case", name, "--trial", str(output), "--save-steps", str(save_steps)]
        env = dict(os.environ, CUDA_VISIBLE_DEVICES="", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                   OMP_NUM_THREADS="1", PXR_WORK_THREAD_LIMIT="2")
        peak = 0
        with subprocess.Popen(cmd, env=env) as child:
            while child.poll() is None:
                if not output.exists():
                    try:
                        peak = max(peak, len(os.listdir(f"/proc/{child.pid}/fd")))
                    except FileNotFoundError:
                        pass
                sleep(.001)
            if child.returncode:
                raise subprocess.CalledProcessError(child.returncode, cmd)
        row = json.loads(output.read_text(encoding="utf-8"))
        row["peak_fds"] = max(row["peak_fds"], peak)
        return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES)
    parser.add_argument("--save-steps", type=int, default=1000)
    parser.add_argument("--trial", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--output", type=Path, help="Write raw trials to a new JSON lines file")
    args = parser.parse_args()
    if args.save_steps < 2:
        parser.error("need at least one non-save tick: --save-steps >= 2")
    if args.trial:
        trial(args.case, args.save_steps, args.trial)
        return
    results = []
    for name in ([args.case] if args.case else CASES):
        trials = [run(name, args.save_steps) for _ in range(CASES[name][-1])]
        results.extend(trials)
        summary = {key: round(median(t[key] for t in trials), 3) for key in ("inclusive", "median", "p99", "ending")}
        saves = [ms for t in trials for ms in t["save_ticks"].values()]
        print(name, summary, "peak FDs", max(t["peak_fds"] for t in trials),
              "save tick ms", round(median(saves), 3) if saves else "none", flush=True)
    if args.output:
        with args.output.open("x", encoding="utf-8") as file:
            for row in results:
                print(json.dumps(row), file=file)


if __name__ == "__main__":
    main()
